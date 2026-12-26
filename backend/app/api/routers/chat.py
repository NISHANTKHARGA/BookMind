"""AI book chat: grounded RAG answers with citations, plus passage explainer."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AIUnavailableError, NotFoundError
from app.core.security import get_current_user
from app.database import get_db
from app.models.book import Book, Note
from app.models.chat import ChatConversation, ChatMessage
from app.models.user import User
from app.schemas.chat import (
    ChatAnswer,
    ChatAskRequest,
    ChatAskResponse,
    ChatConversationOut,
    ChatMessageOut,
    ExplainSelectionRequest,
)
from app.services.ai import get_provider
from app.services.ai.base import AIError
from app.services.rag import RagService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])

EXPLAIN_INSTRUCTIONS = {
    "explain": "Explain this passage in clear, simple language for a general reader.",
    "simplify": "Rewrite this passage in much simpler words, keeping the meaning.",
    "examples": "Explain this passage and give one concrete real-life example.",
    "summarize": "Summarise this passage in 2-3 sentences.",
    "translate": "Translate this passage.",
}


async def _owned_book(book_id: int, user: User, db: AsyncSession) -> Book:
    result = await db.execute(
        select(Book).where(Book.id == book_id, Book.user_id == user.id)
    )
    book = result.scalar_one_or_none()
    if book is None:
        raise NotFoundError("Book not found")
    return book


async def _owned_conversation(
    conversation_id: int, user: User, db: AsyncSession
) -> ChatConversation:
    result = await db.execute(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user.id,
        )
    )
    conv = result.scalar_one_or_none()
    if conv is None:
        raise NotFoundError("Conversation not found")
    return conv


@router.post("/ask", response_model=ChatAskResponse)
async def ask(
    payload: ChatAskRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(payload.book_id, user, db)

    if payload.conversation_id:
        conv = await _owned_conversation(payload.conversation_id, user, db)
        if conv.book_id != book.id:
            raise NotFoundError("Conversation belongs to a different book")
    else:
        conv = ChatConversation(
            user_id=user.id,
            book_id=book.id,
            title=payload.question[:80].strip() or "New conversation",
        )
        db.add(conv)
        await db.flush()

    db.add(
        ChatMessage(
            conversation_id=conv.id,
            role="user",
            content=payload.question,
        )
    )
    await db.flush()

    history_rows = (
        (
            await db.execute(
                select(ChatMessage.role, ChatMessage.content)
                .where(ChatMessage.conversation_id == conv.id)
                .order_by(ChatMessage.created_at.desc())
                .limit(11)
            )
        )
        .all()
    )
    history = [
        {"role": role, "content": content}
        for role, content in reversed(history_rows[:-1])  # drop the just-added user msg
    ]

    rag = RagService(db)
    try:
        answer = await rag.answer(
            user_id=user.id,
            book_id=book.id,
            question=payload.question,
            chapter_id=payload.chapter_id,
            history=history,
        )
    except AIError as exc:
        await db.rollback()
        raise AIUnavailableError(str(exc)) from exc

    assistant = ChatMessage(
        conversation_id=conv.id,
        role="assistant",
        content=answer.answer,
        citations=answer.citations,
        source=answer.source,
        is_mock=answer.is_mock,
        model=answer.model or None,
    )
    db.add(assistant)
    await db.commit()
    await db.refresh(assistant)

    logger.info(
        "Chat answer book=%s conv=%s mock=%s retrieved=%s",
        book.id, conv.id, answer.is_mock, answer.retrieved,
    )
    return ChatAskResponse(
        conversation_id=conv.id,
        message=ChatAnswer.model_validate(assistant),
    )


@router.post("/conversations", response_model=ChatConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book_id = int(payload.get("book_id") or 0)
    if not book_id:
        from app.core.exceptions import ValidationAppError

        raise ValidationAppError("book_id is required")
    book = await _owned_book(book_id, user, db)
    conv = ChatConversation(
        user_id=user.id,
        book_id=book.id,
        title=str(payload.get("title") or "New conversation")[:300],
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ChatConversationOut.model_validate(conv)


@router.get("/conversations", response_model=list[ChatConversationOut])
async def list_conversations(
    book_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(ChatConversation)
        .where(ChatConversation.user_id == user.id)
        .order_by(ChatConversation.updated_at.desc())
    )
    if book_id:
        stmt = stmt.where(ChatConversation.book_id == book_id)
    convs = (await db.execute(stmt)).scalars().all()

    out: list[ChatConversationOut] = []
    for conv in convs:
        count = (
            await db.execute(
                select(func.count(ChatMessage.id)).where(
                    ChatMessage.conversation_id == conv.id
                )
            )
        ).scalar_one()
        item = ChatConversationOut.model_validate(conv)
        item.message_count = int(count)
        out.append(item)
    return out


@router.get("/conversations/{conversation_id}/messages", response_model=list[ChatMessageOut])
async def list_messages(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _owned_conversation(conversation_id, user, db)
    rows = (
        (
            await db.execute(
                select(ChatMessage)
                .where(ChatMessage.conversation_id == conversation_id)
                .order_by(ChatMessage.created_at)
            )
        )
        .scalars()
        .all()
    )
    return [ChatMessageOut.model_validate(r) for r in rows]


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = await _owned_conversation(conversation_id, user, db)
    await db.delete(conv)
    await db.commit()


@router.post("/explain")
async def explain_selection(
    payload: ExplainSelectionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    book = await _owned_book(payload.book_id, user, db)
    provider = get_provider()
    action = payload.action if payload.action in EXPLAIN_INSTRUCTIONS else "explain"

    try:
        if action == "translate":
            result = await provider.translate(
                payload.selected_text,
                source_language_code="auto",
                target_language_code=payload.target_language or "hi-IN",
            )
            text, is_mock = result.translated_text, result.is_mock
        else:
            instruction = EXPLAIN_INSTRUCTIONS[action]
            chat_result = await provider.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are BookMind's reading assistant. " + instruction
                        ),
                    },
                    {"role": "user", "content": payload.selected_text},
                ],
                temperature=0.3,
                max_tokens=800,
            )
            text, is_mock = chat_result.content.strip(), chat_result.is_mock
    except AIError as exc:
        raise AIUnavailableError(str(exc)) from exc

    # Persist as a note so explanations survive in the reader.
    db.add(
        Note(
            user_id=user.id,
            book_id=book.id,
            chapter_id=payload.chapter_id,
            title=f"{action.capitalize()}: {payload.selected_text[:60]}",
            body=text,
            source="ai_explanation",
        )
    )
    await db.commit()

    return {
        "action": action,
        "result": text,
        "is_mock": is_mock,
        "source": "additional",
    }
