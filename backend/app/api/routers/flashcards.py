"""Quizzes and flashcards with SM-2 spaced repetition.

Routes live under both /api/quizzes and /api/flashcards on one router
(main.py registers this module once).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AIUnavailableError, NotFoundError, ValidationAppError
from app.core.security import get_current_user
from app.database import get_db
from app.models.book import Book, BookChapter
from app.models.learning import (
    Flashcard,
    FlashcardReview,
    Quiz,
    QuizAnswer,
    QuizAttempt,
    QuizQuestion,
)
from app.models.user import User
from app.schemas.learning import (
    FlashcardGenerateRequest,
    FlashcardOut,
    FlashcardReviewRequest,
    QuizAnswerResult,
    QuizAttemptOut,
    QuizGenerateRequest,
    QuizOut,
    QuizQuestionOut,
    QuizSubmitRequest,
    RevisionDashboard,
)
from app.services.ai import get_provider
from app.services.ai.base import AIError

logger = logging.getLogger(__name__)
router = APIRouter(tags=["quizzes", "flashcards"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------- helpers
async def _owned_book(book_id: int, user: User, db: AsyncSession) -> Book:
    result = await db.execute(
        select(Book).where(Book.id == book_id, Book.user_id == user.id)
    )
    book = result.scalar_one_or_none()
    if book is None:
        raise NotFoundError("Book not found")
    return book


async def _sample_text(
    db: AsyncSession, book_id: int, chapter_id: Optional[int], limit: int = 12000
) -> tuple[str, Optional[int]]:
    """Pick representative source text for generation."""
    if chapter_id:
        chapter = await db.get(BookChapter, chapter_id)
        if chapter is None or chapter.book_id != book_id:
            raise NotFoundError("Chapter not found")
        return chapter.content[:limit], chapter.id

    chapters = (
        (
            await db.execute(
                select(BookChapter)
                .where(BookChapter.book_id == book_id)
                .order_by(BookChapter.position)
            )
        )
        .scalars()
        .all()
    )
    if not chapters:
        return "", None
    if len(chapters) <= 3:
        return "\n\n".join(c.content for c in chapters)[:limit], chapters[0].id
    picks = [chapters[0], chapters[len(chapters) // 2], chapters[-1]]
    per = limit // len(picks)
    return "\n\n".join(c.content[:per] for c in picks), chapters[0].id


def _parse_json_obj(content: str) -> dict:
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        data = json.loads(text[start : end + 1])
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?।])\s+", text or "")
    return [p.strip() for p in parts if len(p.strip()) > 60]


def _mock_questions(text: str, count: int) -> list[dict]:
    """Labelled placeholders used only when no real AI key is configured."""
    out = []
    for i, sent in enumerate(_sentences(text)[:count]):
        out.append(
            {
                "question": (
                    f"[MOCK] According to the passage, which statement is "
                    f"supported? (excerpt {i + 1})"
                ),
                "options": [
                    sent[:160],
                    "None of the above is mentioned in the passage.",
                    "The passage states the opposite.",
                    "This cannot be determined from the passage.",
                ],
                "correct_answer": sent[:160],
                "explanation": "[MOCK] Placeholder question - no Sarvam API key configured.",
                "concept": None,
            }
        )
    return out


def _mock_flashcards(text: str, count: int) -> list[dict]:
    out = []
    for i, sent in enumerate(_sentences(text)[:count]):
        out.append(
            {
                "question": f"[MOCK] What key idea does the passage express? (excerpt {i + 1})",
                "answer": sent[:300],
                "concept": None,
            }
        )
    return out


# ----------------------------------------------------------------------- quizzes
def _is_real_question(q: dict) -> bool:
    """Reject template/placeholder questions echoed from prompt examples."""
    text = str(q.get("question") or "").strip()
    if len(text) < 15 or text in {"...", "…"}:
        return False
    options = [str(o).strip() for o in (q.get("options") or [])]
    if len(options) < 2 or any(o in {"...", "…"} or len(o) < 3 for o in options):
        return False
    correct = str(q.get("correct_answer") or "").strip()
    if not correct or correct in {"...", "…"} or "exact text" in correct.lower():
        return False
    return True


def _is_real_card(c: dict) -> bool:
    q = str(c.get("question") or "").strip()
    a = str(c.get("answer") or "").strip()
    return (
        len(q) >= 15
        and len(a) >= 15
        and q not in {"...", "…"}
        and a not in {"...", "…"}
    )


@router.post("/api/quizzes/generate", response_model=QuizOut, status_code=status.HTTP_201_CREATED)
async def generate_quiz(
    payload: QuizGenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(payload.book_id, user, db)
    text, chapter_id = await _sample_text(
        db, book.id, payload.chapter_id if payload.scope == "chapter" else None
    )
    if not text.strip():
        raise ValidationAppError("This book has no readable text yet")

    quiz = Quiz(
        user_id=user.id,
        book_id=book.id,
        chapter_id=chapter_id,
        scope=payload.scope,
        difficulty=payload.difficulty,
        question_count=payload.question_count,
        status="generating",
    )
    db.add(quiz)
    await db.flush()

    provider = get_provider()
    prompt = (
        f"Create exactly {payload.question_count} {payload.difficulty} multiple-choice "
        "questions ONLY from the passage below. Each question needs 4 plausible "
        "options, the correct option copied word-for-word from the options, a "
        "one-sentence explanation, and the main concept tested. Required format, "
        "with a concrete example (do NOT copy its content):\n"
        '{"questions": [{"question": "What do plants absorb from sunlight to make food?", '
        '"options": ["Carbon dioxide from the air", "Oxygen from the soil", "Nitrogen from rainwater", "Helium from the atmosphere"], '
        '"correct_answer": "Carbon dioxide from the air", '
        '"explanation": "Photosynthesis uses carbon dioxide taken in from the air.", '
        '"concept": "Photosynthesis"}]}\n'
        "Never use ellipsis or placeholder text. Return JSON only.\n\n"
        f"PASSAGE\n{text}"
    )
    questions: list[dict] = []
    is_mock = False
    last_exc: Exception | None = None
    for _attempt in range(2):
        try:
            result = await provider.chat(
                [
                    {"role": "system", "content": "Return valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.4,
                max_tokens=3000,
                response_format={"type": "json_object"},
            )
            data = _parse_json_obj(result.content)
            is_mock = result.is_mock
        except AIError as exc:
            last_exc = exc
            break
        raw_questions = data.get("questions") if isinstance(data.get("questions"), list) else []
        questions = [
            q for q in raw_questions if isinstance(q, dict) and _is_real_question(q)
        ]
        if len(questions) >= payload.question_count:
            break
        prompt += (
            "\nIMPORTANT: your previous reply was unusable or incomplete. "
            f"Write {payload.question_count} real, detailed questions with full "
            "answer options taken from the passage. No placeholders."
        )
    if last_exc is not None and not questions:
        quiz.status = "failed"
        quiz.error_message = str(last_exc)[:1000]
        await db.commit()
        raise AIUnavailableError(f"Quiz generation failed: {last_exc}") from last_exc
    if not questions:
        questions = _mock_questions(text, payload.question_count)
        is_mock = True

    for position, q in enumerate(questions[: payload.question_count]):
        options = [str(o) for o in (q.get("options") or [])][:6]
        correct = str(q.get("correct_answer") or "")
        if options and correct and correct not in options:
            options = options[:3] + [correct]
        db.add(
            QuizQuestion(
                quiz_id=quiz.id,
                position=position,
                question_type="mcq",
                question=str(q.get("question"))[:2000],
                options=options,
                correct_answer=correct[:2000] or (options[0] if options else ""),
                explanation=(str(q["explanation"])[:2000] if q.get("explanation") else None),
                concept=(str(q["concept"])[:300] if q.get("concept") else None),
                source_chapter_id=chapter_id,
            )
        )

    quiz.status = "ready"
    quiz.is_mock = is_mock
    quiz.question_count = min(len(questions), payload.question_count)
    await db.commit()
    await db.refresh(quiz)

    return await _quiz_out(quiz, db)


async def _quiz_out(quiz: Quiz, db: AsyncSession) -> QuizOut:
    rows = (
        (
            await db.execute(
                select(QuizQuestion)
                .where(QuizQuestion.quiz_id == quiz.id)
                .order_by(QuizQuestion.position)
            )
        )
        .scalars()
        .all()
    )
    # Build manually: model_validate would touch the lazy `questions`
    # relationship in a sync context after commit expiry (MissingGreenlet).
    return QuizOut(
        id=quiz.id,
        book_id=quiz.book_id,
        chapter_id=quiz.chapter_id,
        scope=quiz.scope,
        difficulty=quiz.difficulty,
        question_count=quiz.question_count,
        status=quiz.status,
        is_mock=quiz.is_mock,
        error_message=quiz.error_message,
        created_at=quiz.created_at,
        questions=[QuizQuestionOut.model_validate(r) for r in rows],
    )


def _attempt_out(attempt: QuizAttempt, answers: list[QuizAnswerResult]) -> QuizAttemptOut:
    # Manual construction: avoids lazy-loading `attempt.answers` in sync context.
    return QuizAttemptOut(
        id=attempt.id,
        quiz_id=attempt.quiz_id,
        score=attempt.score,
        total_questions=attempt.total_questions,
        accuracy=attempt.accuracy,
        time_taken_seconds=attempt.time_taken_seconds,
        weak_concepts=attempt.weak_concepts or [],
        completed_at=attempt.completed_at,
        answers=answers,
    )


async def _owned_quiz(quiz_id: int, user: User, db: AsyncSession) -> Quiz:
    result = await db.execute(
        select(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == user.id)
    )
    quiz = result.scalar_one_or_none()
    if quiz is None:
        raise NotFoundError("Quiz not found")
    return quiz


@router.get("/api/quizzes", response_model=list[QuizOut])
async def list_quizzes(
    book_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Quiz)
        .where(Quiz.user_id == user.id)
        .order_by(Quiz.created_at.desc())
    )
    if book_id:
        stmt = stmt.where(Quiz.book_id == book_id)
    quizzes = (await db.execute(stmt)).scalars().all()
    return [await _quiz_out(q, db) for q in quizzes]


@router.get("/api/quizzes/{quiz_id}", response_model=QuizOut)
async def get_quiz(
    quiz_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    quiz = await _owned_quiz(quiz_id, user, db)
    return await _quiz_out(quiz, db)


def _norm(value: str) -> str:
    return " ".join((value or "").strip().lower().split())


def _is_correct(question: QuizQuestion, answer: str) -> bool:
    given = _norm(answer)
    correct = _norm(question.correct_answer)
    if given and given == correct:
        return True
    options = question.options or []
    if given in ("a", "b", "c", "d"):
        idx = ord(given) - ord("a")
        if 0 <= idx < len(options):
            return _norm(str(options[idx])) == correct
    return False


@router.post("/api/quizzes/{quiz_id}/submit", response_model=QuizAttemptOut)
async def submit_quiz(
    quiz_id: int,
    payload: QuizSubmitRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    quiz = await _owned_quiz(quiz_id, user, db)
    if quiz.status != "ready":
        raise ValidationAppError("This quiz is not ready yet")

    questions = (
        (
            await db.execute(
                select(QuizQuestion).where(QuizQuestion.quiz_id == quiz.id)
            )
        )
        .scalars()
        .all()
    )
    by_id = {q.id: q for q in questions}
    submitted = {a.question_id: a.answer for a in payload.answers}

    results: list[QuizAnswerResult] = []
    weak: list[str] = []
    score = 0
    answer_rows: list[QuizAnswer] = []

    attempt = QuizAttempt(user_id=user.id, quiz_id=quiz.id, completed_at=_now())
    db.add(attempt)
    await db.flush()

    for qid, answer in submitted.items():
        question = by_id.get(qid)
        if question is None:
            continue
        correct = _is_correct(question, answer)
        if correct:
            score += 1
        elif question.concept:
            weak.append(question.concept)
        elif "Chapter comprehension" not in weak:
            weak.append("Chapter comprehension")
        answer_rows.append(
            QuizAnswer(
                attempt_id=attempt.id,
                question_id=qid,
                user_answer=answer,
                is_correct=correct,
            )
        )
        results.append(
            QuizAnswerResult(
                question_id=qid,
                user_answer=answer,
                correct_answer=question.correct_answer,
                is_correct=correct,
                explanation=question.explanation,
            )
        )

    attempt.score = score
    attempt.total_questions = len(results)
    attempt.accuracy = round(100.0 * score / len(results), 1) if results else 0.0
    attempt.time_taken_seconds = payload.time_taken_seconds
    attempt.weak_concepts = sorted(set(weak))
    db.add_all(answer_rows)
    await db.commit()
    await db.refresh(attempt)

    return _attempt_out(attempt, results)


@router.get("/api/quizzes/{quiz_id}/attempts", response_model=list[QuizAttemptOut])
async def list_attempts(
    quiz_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    quiz = await _owned_quiz(quiz_id, user, db)
    attempts = (
        (
            await db.execute(
                select(QuizAttempt)
                .where(QuizAttempt.quiz_id == quiz.id)
                .order_by(QuizAttempt.completed_at.desc())
            )
        )
        .scalars()
        .all()
    )

    out: list[QuizAttemptOut] = []
    for attempt in attempts:
        rows = (
            (
                await db.execute(
                    select(QuizAnswer, QuizQuestion)
                    .join(QuizQuestion, QuizQuestion.id == QuizAnswer.question_id)
                    .where(QuizAnswer.attempt_id == attempt.id)
                )
            )
            .all()
        )
        item = _attempt_out(
            attempt,
            [
                QuizAnswerResult(
                    question_id=ans.question_id,
                    user_answer=ans.user_answer,
                    correct_answer=q.correct_answer,
                    is_correct=ans.is_correct,
                    explanation=q.explanation,
                )
                for ans, q in rows
            ],
        )
        out.append(item)
    return out


# ------------------------------------------------------------------- flashcards
@router.post("/api/flashcards/generate", response_model=list[FlashcardOut], status_code=status.HTTP_201_CREATED)
async def generate_flashcards(
    payload: FlashcardGenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(payload.book_id, user, db)
    text, chapter_id = await _sample_text(db, book.id, payload.chapter_id)
    if not text.strip():
        raise ValidationAppError("This book has no readable text yet")

    provider = get_provider()
    prompt = (
        f"Create exactly {payload.count} flashcards ONLY from the passage below. "
        "Each card tests one key fact or concept. Required format, with a "
        "concrete example (do NOT copy its content):\n"
        '{"flashcards": [{"question": "What gas do plants absorb from the air for photosynthesis?", '
        '"answer": "Carbon dioxide", "concept": "Photosynthesis"}]}\n'
        "Never use ellipsis or placeholder text. Return JSON only.\n\n"
        f"PASSAGE\n{text}"
    )
    cards: list[dict] = []
    last_exc: Exception | None = None
    for _attempt in range(2):
        try:
            result = await provider.chat(
                [
                    {"role": "system", "content": "Return valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.4,
                max_tokens=3000,
                response_format={"type": "json_object"},
            )
            data = _parse_json_obj(result.content)
        except AIError as exc:
            last_exc = exc
            break
        raw = data.get("flashcards") if isinstance(data.get("flashcards"), list) else []
        cards = [c for c in raw if isinstance(c, dict) and _is_real_card(c)]
        if len(cards) >= payload.count:
            break
        prompt += (
            "\nIMPORTANT: your previous reply was unusable or incomplete. "
            f"Write {payload.count} real flashcards with full questions and "
            "answers from the passage. No placeholders."
        )
    if last_exc is not None and not cards:
        raise AIUnavailableError(f"Flashcard generation failed: {last_exc}") from last_exc
    if not cards:
        cards = _mock_flashcards(text, payload.count)

    created: list[Flashcard] = []
    for card in cards[: payload.count]:
        row = Flashcard(
            user_id=user.id,
            book_id=book.id,
            chapter_id=chapter_id,
            question=str(card["question"])[:2000],
            answer=str(card["answer"])[:4000],
            concept=(str(card["concept"])[:300] if card.get("concept") else None),
            next_review_at=_now(),
        )
        db.add(row)
        created.append(row)
    await db.commit()
    for row in created:
        await db.refresh(row)
    return [FlashcardOut.model_validate(r) for r in created]


@router.post("/api/flashcards", response_model=FlashcardOut, status_code=status.HTTP_201_CREATED)
async def create_flashcard(
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book_id = int(payload.get("book_id") or 0)
    question = str(payload.get("question") or "").strip()
    answer = str(payload.get("answer") or "").strip()
    if not book_id or not question or not answer:
        raise ValidationAppError("book_id, question and answer are required")
    book = await _owned_book(book_id, user, db)
    row = Flashcard(
        user_id=user.id,
        book_id=book.id,
        chapter_id=payload.get("chapter_id"),
        question=question[:2000],
        answer=answer[:4000],
        concept=(str(payload["concept"])[:300] if payload.get("concept") else None),
        next_review_at=_now(),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return FlashcardOut.model_validate(row)


@router.get("/api/flashcards", response_model=list[FlashcardOut])
async def list_flashcards(
    book_id: Optional[int] = None,
    due_only: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Flashcard)
        .where(Flashcard.user_id == user.id)
        .order_by(Flashcard.next_review_at)
    )
    if book_id:
        stmt = stmt.where(Flashcard.book_id == book_id)
    if due_only:
        stmt = stmt.where(Flashcard.next_review_at <= _now())
    rows = (await db.execute(stmt.limit(200))).scalars().all()
    return [FlashcardOut.model_validate(r) for r in rows]


@router.get("/api/flashcards/due", response_model=list[FlashcardOut])
async def due_flashcards(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        (
            await db.execute(
                select(Flashcard)
                .where(
                    Flashcard.user_id == user.id,
                    Flashcard.next_review_at <= _now(),
                )
                .order_by(Flashcard.next_review_at)
                .limit(100)
            )
        )
        .scalars()
        .all()
    )
    return [FlashcardOut.model_validate(r) for r in rows]


SM2_GRADE = {"again": 1, "hard": 3, "good": 4, "easy": 5}


@router.post("/api/flashcards/review", response_model=FlashcardOut)
async def review_flashcard(
    payload: FlashcardReviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Flashcard).where(
            Flashcard.id == payload.flashcard_id,
            Flashcard.user_id == user.id,
        )
    )
    card = result.scalar_one_or_none()
    if card is None:
        raise NotFoundError("Flashcard not found")

    previous_interval = card.interval_days or 0
    grade = SM2_GRADE[payload.rating]
    now = _now()

    if grade < 3:  # again: relearn almost immediately
        card.repetitions = 0
        card.interval_days = 0
        card.lapses = (card.lapses or 0) + 1
        card.ease_factor = max(1.3, (card.ease_factor or 2.5) - 0.2)
        next_review = now + timedelta(minutes=10)
    else:
        ease = card.ease_factor or 2.5
        ease = ease + (0.1 - (5 - grade) * (0.08 + (5 - grade) * 0.02))
        ease = max(1.3, ease)
        if payload.rating == "hard":
            interval = max(1, round((previous_interval or 1) * ease * 0.8))
        elif card.repetitions == 0:
            interval = 1
        elif card.repetitions == 1:
            interval = 6
        elif payload.rating == "easy":
            interval = max(6, round(previous_interval * ease * 1.3))
        else:
            interval = max(1, round(previous_interval * ease))
        card.ease_factor = ease
        card.repetitions = (card.repetitions or 0) + 1
        card.interval_days = interval
        next_review = now + timedelta(days=interval)

    card.next_review_at = next_review
    card.last_reviewed_at = now
    db.add(
        FlashcardReview(
            flashcard_id=card.id,
            user_id=user.id,
            rating=payload.rating,
            previous_interval=previous_interval,
            new_interval=card.interval_days,
            reviewed_at=now,
        )
    )
    db.add(card)
    await db.commit()
    await db.refresh(card)
    return FlashcardOut.model_validate(card)


@router.get("/api/flashcards/dashboard", response_model=RevisionDashboard)
async def revision_dashboard(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = _now()
    today_end = now.replace(hour=23, minute=59, second=59, microsecond=999999)
    week_end = now + timedelta(days=7)

    async def _count(stmt) -> int:
        return int((await db.execute(stmt)).scalar_one())

    due_today = await _count(
        select(func.count(Flashcard.id)).where(
            Flashcard.user_id == user.id,
            Flashcard.next_review_at <= today_end,
        )
    )
    due_week = await _count(
        select(func.count(Flashcard.id)).where(
            Flashcard.user_id == user.id,
            Flashcard.next_review_at <= week_end,
        )
    )
    total = await _count(
        select(func.count(Flashcard.id)).where(Flashcard.user_id == user.id)
    )
    learned = await _count(
        select(func.count(Flashcard.id)).where(
            Flashcard.user_id == user.id,
            Flashcard.interval_days >= 21,
        )
    )
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    reviews_today = await _count(
        select(func.count(FlashcardReview.id)).where(
            FlashcardReview.user_id == user.id,
            FlashcardReview.reviewed_at >= today_start,
        )
    )

    recent_reviews = (
        (
            await db.execute(
                select(FlashcardReview.rating).where(
                    FlashcardReview.user_id == user.id,
                    FlashcardReview.reviewed_at >= now - timedelta(days=7),
                )
            )
        )
        .scalars()
        .all()
    )
    retention = 0.0
    if recent_reviews:
        good = sum(1 for r in recent_reviews if r in ("good", "easy"))
        retention = round(good / len(recent_reviews), 3)

    weak_rows = (
        (
            await db.execute(
                select(
                    Flashcard.concept,
                    func.sum(Flashcard.lapses),
                    func.count(Flashcard.id),
                )
                .where(
                    Flashcard.user_id == user.id,
                    Flashcard.concept.is_not(None),
                    Flashcard.lapses > 0,
                )
                .group_by(Flashcard.concept)
                .order_by(func.sum(Flashcard.lapses).desc())
                .limit(10)
            )
        )
        .all()
    )
    weak_concepts = [
        {"concept": name, "lapses": int(lapses or 0), "cards": int(count)}
        for name, lapses, count in weak_rows
    ]

    upcoming_rows = (
        (
            await db.execute(
                select(Flashcard)
                .where(Flashcard.user_id == user.id)
                .order_by(Flashcard.next_review_at)
                .limit(10)
            )
        )
        .scalars()
        .all()
    )

    return RevisionDashboard(
        due_today=due_today,
        due_this_week=due_week,
        total_cards=total,
        learned_cards=learned,
        reviews_today=reviews_today,
        retention_indicator=retention,
        weak_concepts=weak_concepts,
        upcoming=[FlashcardOut.model_validate(r) for r in upcoming_rows],
        is_mock=get_provider().is_mock,
    )


@router.delete("/api/flashcards/{flashcard_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_flashcard(
    flashcard_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Flashcard).where(
            Flashcard.id == flashcard_id,
            Flashcard.user_id == user.id,
        )
    )
    card = result.scalar_one_or_none()
    if card is None:
        raise NotFoundError("Flashcard not found")
    await db.delete(card)
    await db.commit()
