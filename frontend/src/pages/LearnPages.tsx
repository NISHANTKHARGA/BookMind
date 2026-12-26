import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckCircle2, Layers, RotateCcw, Sparkles, XCircle } from "lucide-react";
import { api } from "../lib/api";
import type { Book, Chapter } from "../lib/api";
import { errMessage } from "../lib/utils";
import {
  Card,
  EmptyState,
  ErrorBox,
  Field,
  MockBadge,
  PageHeader,
  Spinner,
  btnGhost,
  btnPrimary,
  inputCls,
} from "../components/ui";

interface QuizQuestion { id: number; position: number; question: string; options: string[]; concept?: string | null }
interface QuizRow { id: number; scope: string; difficulty: string; status: string; is_mock: boolean; questions: QuizQuestion[] }
interface AttemptResult {
  question_id: number;
  user_answer: string;
  correct_answer: string;
  is_correct: boolean;
  explanation?: string | null;
}
interface Attempt {
  id: number;
  score: number;
  total_questions: number;
  accuracy: number;
  weak_concepts: string[];
  answers: AttemptResult[];
}

export function QuizPage() {
  const [params] = useSearchParams();
  const [books, setBooks] = useState<Book[]>([]);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [bookId, setBookId] = useState<number>(params.get("book") ? Number(params.get("book")) : 0);
  const [scope, setScope] = useState("chapter");
  const [chapterId, setChapterId] = useState<number>(0);
  const [difficulty, setDifficulty] = useState("medium");
  const [count, setCount] = useState(10);
  const [quiz, setQuiz] = useState<QuizRow | null>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [attempts, setAttempts] = useState<Attempt[]>([]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const startedRef = { current: Date.now() };

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const bs = await api.get<Book[]>("/api/books");
        if (!alive) return;
        setBooks(bs);
        const chosen = bookId && bs.some((b) => b.id === bookId) ? bookId : bs[0]?.id ?? 0;
        setBookId(chosen);
      } catch (err) {
        if (alive) setError(errMessage(err));
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!bookId) return;
    api
      .get<Chapter[]>(`/api/books/${bookId}/chapters`)
      .then((chs) => {
        setChapters(chs);
        setChapterId((prev) => prev || chs[0]?.id || 0);
      })
      .catch(() => undefined);
  }, [bookId]);

  const loadAttempts = useCallback(async (quizId: number) => {
    try {
      setAttempts(await api.get<Attempt[]>(`/api/quizzes/${quizId}/attempts`));
    } catch {
      setAttempts([]);
    }
  }, []);

  async function generate() {
    setBusy(true);
    setError(null);
    setAttempt(null);
    setAnswers({});
    try {
      const res = await api.post<QuizRow>("/api/quizzes/generate", {
        book_id: bookId,
        chapter_id: scope === "chapter" ? chapterId || null : null,
        scope,
        difficulty,
        question_count: count,
      });
      setQuiz(res);
      startedRef.current = Date.now();
      await loadAttempts(res.id);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!quiz) return;
    setBusy(true);
    setError(null);
    try {
      const payload = {
        answers: Object.entries(answers).map(([qid, a]) => ({ question_id: Number(qid), answer: a })),
        time_taken_seconds: Math.max(1, Math.round((Date.now() - startedRef.current) / 1000)),
      };
      const res = await api.post<Attempt>(`/api/quizzes/${quiz.id}/submit`, payload);
      setAttempt(res);
      await loadAttempts(quiz.id);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Spinner label="Loading quizzes…" />;

  return (
    <div>
      <PageHeader
        title="Quizzes"
        subtitle="Questions generated from your book's own passages. Explanations show after you submit; missed concepts become revision targets."
      />
      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}

      <Card className="mb-6">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Book">
            <select className={inputCls} value={bookId} onChange={(e) => setBookId(Number(e.target.value))}>
              {books.map((b) => (
                <option key={b.id} value={b.id}>{b.title}</option>
              ))}
            </select>
          </Field>
          <Field label="Scope">
            <select className={inputCls} value={scope} onChange={(e) => setScope(e.target.value)}>
              <option value="chapter">Chapter</option>
              <option value="book">Whole book</option>
              <option value="section">Section</option>
            </select>
          </Field>
          {scope === "chapter" ? (
            <Field label="Chapter">
              <select className={inputCls} value={chapterId} onChange={(e) => setChapterId(Number(e.target.value))}>
                {chapters.map((c) => (
                  <option key={c.id} value={c.id}>{c.position}. {c.title}</option>
                ))}
              </select>
            </Field>
          ) : (
            <Field label="Chapter"><input className={inputCls} disabled value="Across the book" /></Field>
          )}
          <Field label="Difficulty">
            <select className={inputCls} value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </Field>
          <Field label="Questions">
            <input className={inputCls} type="number" min={3} max={30} value={count} onChange={(e) => setCount(Math.max(3, Math.min(30, Number(e.target.value) || 10)))} />
          </Field>
        </div>
        <button type="button" className={`${btnPrimary} mt-4`} disabled={busy || !bookId} onClick={() => void generate()}>
          <Sparkles className="h-4 w-4" /> {busy && !quiz ? "Generating…" : "Generate quiz"}
        </button>
        {books.length === 0 ? <p className="mt-2 text-sm text-inksoft">Upload a book first.</p> : null}
      </Card>

      {quiz ? (
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <h2 className="font-display text-xl font-semibold text-ink">
              {quiz.scope} quiz · {quiz.difficulty} · {quiz.questions.length} questions
            </h2>
            <MockBadge show={quiz.is_mock} />
          </div>

          {attempt ? (
            <Card className="border-sage/40 bg-sage/10">
              <p className="font-display text-2xl font-semibold text-ink">
                Score {attempt.score}/{attempt.total_questions} · {attempt.accuracy}% accuracy
              </p>
              {attempt.weak_concepts.length ? (
                <p className="mt-1 text-sm text-inksoft">Review these concepts: <span className="font-semibold text-ink">{attempt.weak_concepts.join(", ")}</span>. They become flashcard targets.</p>
              ) : (
                <p className="mt-1 text-sm text-inksoft">Clean sweep — no weak concepts flagged.</p>
              )}
            </Card>
          ) : null}

          {quiz.questions.map((q, qi) => {
            const result = attempt?.answers.find((a) => a.question_id === q.id);
            return (
              <Card key={q.id}>
                <p className="font-medium text-ink">
                  <span className="mr-2 font-display text-clay">{qi + 1}.</span>
                  {q.question}
                  {result ? (result.is_correct ? <CheckCircle2 className="ml-2 inline h-5 w-5 text-sage" /> : <XCircle className="ml-2 inline h-5 w-5 text-red-500" />) : null}
                </p>
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  {q.options.map((opt) => {
                    const selected = answers[q.id] === opt;
                    const isCorrect = result && result.correct_answer === opt;
                    return (
                      <button
                        key={opt}
                        type="button"
                        disabled={!!attempt}
                        onClick={() => setAnswers((prev) => ({ ...prev, [q.id]: opt }))}
                        className={`rounded-xl border px-3.5 py-2.5 text-left text-sm transition ${
                          isCorrect
                            ? "border-sage bg-sage/15 font-semibold text-ink"
                            : selected
                              ? "border-clay bg-clay/10 font-semibold text-ink"
                              : "border-ink/15 bg-white text-inksoft hover:border-clay"
                        }`}
                      >
                        {opt}
                      </button>
                    );
                  })}
                </div>
                {result ? (
                  <div className="mt-3 rounded-xl bg-parchment px-4 py-3 text-sm text-inksoft">
                    <p><span className="font-semibold text-ink">Correct answer:</span> {result.correct_answer}</p>
                    {result.explanation ? <p className="mt-1">{result.explanation}</p> : null}
                  </div>
                ) : null}
              </Card>
            );
          })}

          {!attempt ? (
            <button type="button" className={btnPrimary} disabled={busy || Object.keys(answers).length === 0} onClick={() => void submit()}>
              {busy ? "Scoring…" : `Submit (${Object.keys(answers).length}/${quiz.questions.length} answered)`}
            </button>
          ) : null}

          {attempts.length > 1 ? (
            <p className="text-sm text-inksoft">
              Past attempts on this quiz: {attempts.map((a) => `${a.score}/${a.total_questions} (${a.accuracy}%)`).join(" · ")}
            </p>
          ) : null}
        </div>
      ) : (
        <EmptyState title="No quiz yet" body="Pick a book and chapter, then generate questions drawn only from its text." />
      )}
    </div>
  );
}

interface Flashcard {
  id: number;
  book_id: number;
  question: string;
  answer: string;
  concept?: string | null;
  next_review_at: string;
  interval_days: number;
  repetitions: number;
}
interface RevisionDash {
  due_today: number;
  due_this_week: number;
  total_cards: number;
  learned_cards: number;
  reviews_today: number;
  retention_indicator: number;
  weak_concepts: Array<{ concept: string; lapses: number; cards: number }>;
}

export function FlashcardsPage() {
  const [params] = useSearchParams();
  const [books, setBooks] = useState<Book[]>([]);
  const [bookId, setBookId] = useState<number>(params.get("book") ? Number(params.get("book")) : 0);
  const [count, setCount] = useState(15);
  const [cards, setCards] = useState<Flashcard[]>([]);
  const [dash, setDash] = useState<RevisionDash | null>(null);
  const [flipped, setFlipped] = useState<Record<number, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (bid: number) => {
    try {
      const [due, dashboard] = await Promise.all([
        api.get<Flashcard[]>(bid ? `/api/flashcards?book_id=${bid}` : "/api/flashcards"),
        api.get<RevisionDash>("/api/flashcards/dashboard"),
      ]);
      setCards(due);
      setDash(dashboard);
    } catch (err) {
      setError(errMessage(err));
    }
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const bs = await api.get<Book[]>("/api/books");
        if (!alive) return;
        setBooks(bs);
        const chosen = bookId && bs.some((b) => b.id === bookId) ? bookId : bs[0]?.id ?? 0;
        setBookId(chosen);
        await load(chosen);
      } catch (err) {
        if (alive) setError(errMessage(err));
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function generate() {
    if (!bookId) return;
    setBusy(true);
    setError(null);
    try {
      await api.post<Flashcard[]>("/api/flashcards/generate", { book_id: bookId, count });
      await load(bookId);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function review(cardId: number, rating: string) {
    try {
      const updated = await api.post<Flashcard>("/api/flashcards/review", { flashcard_id: cardId, rating });
      setCards((prev) => prev.map((c) => (c.id === cardId ? updated : c)));
      setFlipped((prev) => ({ ...prev, [cardId]: false }));
      const dashboard = await api.get<RevisionDash>("/api/flashcards/dashboard");
      setDash(dashboard);
    } catch (err) {
      setError(errMessage(err));
    }
  }

  if (loading) return <Spinner label="Loading flashcards…" />;

  const now = new Date();
  const dueCards = cards.filter((c) => new Date(c.next_review_at) <= now);

  return (
    <div>
      <PageHeader
        title="Flashcards & revision"
        subtitle="Spaced repetition (SM-2) schedules each card by how well you recall it. Honest scheduling only — no invented memory percentages."
      />
      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}

      {dash ? (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { label: "Due today", value: dash.due_today },
            { label: "Due this week", value: dash.due_this_week },
            { label: "Total cards", value: dash.total_cards },
            { label: "Learned (21d+)", value: dash.learned_cards },
          ].map((s) => (
            <Card key={s.label}>
              <p className="text-xs font-bold uppercase tracking-widest text-inksoft">{s.label}</p>
              <p className="mt-1 font-display text-3xl font-semibold text-ink">{s.value}</p>
            </Card>
          ))}
        </div>
      ) : null}

      {dash && dash.weak_concepts.length ? (
        <div className="mb-6 flex flex-wrap gap-2">
          {dash.weak_concepts.map((w) => (
            <span key={w.concept} className="rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-800 ring-1 ring-red-200">
              Weak: {w.concept} · {w.lapses} lapses
            </span>
          ))}
        </div>
      ) : null}

      <Card className="mb-6">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Book">
            <select
              className={`${inputCls} w-72`}
              value={bookId}
              onChange={(e) => {
                const id = Number(e.target.value);
                setBookId(id);
                void load(id);
              }}
            >
              {books.map((b) => (
                <option key={b.id} value={b.id}>{b.title}</option>
              ))}
            </select>
          </Field>
          <Field label="Cards to generate">
            <input className={`${inputCls} w-28`} type="number" min={3} max={50} value={count} onChange={(e) => setCount(Math.max(3, Math.min(50, Number(e.target.value) || 15)))} />
          </Field>
          <button type="button" className={btnPrimary} disabled={busy || !bookId} onClick={() => void generate()}>
            <Layers className="h-4 w-4" /> {busy ? "Generating…" : "Generate flashcards"}
          </button>
          {books.length === 0 ? <p className="text-sm text-inksoft">Upload a book first.</p> : null}
        </div>
      </Card>

      {cards.length === 0 ? (
        <EmptyState title="No flashcards yet" body="Generate cards from a book, then review them here as they become due." />
      ) : (
        <div className="space-y-4">
          <p className="text-sm font-medium text-inksoft">
            {dueCards.length} due now · {cards.length} total shown
          </p>
          {cards.map((card) => {
            const due = new Date(card.next_review_at) <= now;
            const isFlipped = !!flipped[card.id];
            return (
              <Card key={card.id} className={due ? "border-clay/40" : "opacity-80"}>
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-xs font-bold uppercase tracking-widest text-inksoft">
                    {card.concept || "General"}
                  </p>
                  <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${due ? "bg-clay text-white" : "bg-parchment text-inksoft"}`}>
                    {due ? "Due now" : `Next in ${card.interval_days}d`}
                  </span>
                  <span className="text-[11px] text-inksoft">reps {card.repetitions}</span>
                </div>
                <p className="mt-3 font-display text-lg font-medium text-ink">{card.question}</p>
                {isFlipped ? (
                  <>
                    <p className="mt-2 rounded-xl bg-parchment px-4 py-3 text-sm leading-relaxed text-ink">{card.answer}</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {(["again", "hard", "good", "easy"] as const).map((r) => (
                        <button
                          key={r}
                          type="button"
                          className={r === "again" ? "rounded-full bg-red-600 px-4 py-2 text-sm font-semibold capitalize text-white" : btnGhost}
                          onClick={() => void review(card.id, r)}
                        >
                          {r}
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <button type="button" className={`${btnGhost} mt-3`} onClick={() => setFlipped((p) => ({ ...p, [card.id]: true }))}>
                    <RotateCcw className="h-4 w-4" /> Reveal answer
                  </button>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
