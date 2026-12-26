import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Flame, Target } from "lucide-react";
import { api } from "../lib/api";
import { errMessage, formatDate } from "../lib/utils";
import { Card, EmptyState, ErrorBox, PageHeader, Spinner } from "../components/ui";

interface Overview {
  books_count: number;
  books_finished: number;
  current_streak_days: number;
  active_today: boolean;
  total_reading_minutes: number;
  total_pages_read: number;
  reading_sessions: number;
  quizzes_taken: number;
  average_quiz_accuracy: number;
  flashcards_due: number;
  flashcard_reviews_total: number;
  audio_items_completed: number;
}
interface DayRow { date: string; minutes: number; seconds: number }
interface BookProg { book_id: number; book_title: string; percent_complete: number; total_pages_read: number; total_minutes: number; completed: boolean; last_read_at: string | null }
interface WeakRow { concept: string; quiz_misses: number; flashcard_lapses: number; score: number }

export default function AnalyticsPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [series, setSeries] = useState<DayRow[]>([]);
  const [books, setBooks] = useState<BookProg[]>([]);
  const [weak, setWeak] = useState<WeakRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [ov, rt, bp, wc] = await Promise.all([
          api.get<Overview>("/api/analytics/overview"),
          api.get<{ series: DayRow[] }>("/api/analytics/reading-time?days=30"),
          api.get<BookProg[]>("/api/analytics/books-progress"),
          api.get<{ weak_concepts: WeakRow[] }>("/api/analytics/weak-concepts"),
        ]);
        if (!alive) return;
        setOverview(ov);
        setSeries(rt.series);
        setBooks(bp);
        setWeak(wc.weak_concepts);
      } catch (err) {
        if (alive) setError(errMessage(err));
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  if (loading) return <Spinner label="Crunching your real reading data…" />;
  if (error) return <ErrorBox message={error} />;
  if (!overview) return <EmptyState title="No analytics yet" />;

  const cards = [
    { label: "Books finished", value: `${overview.books_finished}/${overview.books_count}` },
    { label: "Reading sessions", value: `${overview.reading_sessions}` },
    { label: "Minutes read", value: `${Math.round(overview.total_reading_minutes)}` },
    { label: "Pages read", value: `${Math.round(overview.total_pages_read)}` },
    { label: "Quiz accuracy", value: overview.quizzes_taken ? `${overview.average_quiz_accuracy}%` : "—" },
    { label: "Flashcard reviews", value: `${overview.flashcard_reviews_total}` },
    { label: "Cards due now", value: `${overview.flashcards_due}` },
    { label: "Audio completed", value: `${overview.audio_items_completed}` },
  ];

  return (
    <div>
      <PageHeader
        title="Your reading analytics"
        subtitle="Every number is computed from your stored sessions, attempts and reviews — nothing invented."
      >
        <span className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-sm font-semibold text-cream">
          <Flame className="h-4 w-4" /> {overview.current_streak_days}-day streak{overview.active_today ? " · active today" : ""}
        </span>
      </PageHeader>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((c) => (
          <Card key={c.label}>
            <p className="text-xs font-bold uppercase tracking-widest text-inksoft">{c.label}</p>
            <p className="mt-1 font-display text-3xl font-semibold text-ink">{c.value}</p>
          </Card>
        ))}
      </div>

      <Card className="mt-6">
        <h2 className="flex items-center gap-2 font-display text-lg font-semibold text-ink">
          <Target className="h-5 w-5 text-clay" /> Reading minutes — last 30 days
        </h2>
        {series.every((d) => d.minutes === 0) ? (
          <p className="mt-3 text-sm text-inksoft">No timed reading sessions yet. Open a book in the reader and your minutes will chart here.</p>
        ) : (
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={series}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(v: string) => v.slice(5)} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(value: number) => [`${value} min`, "Reading"]} labelFormatter={(label: string) => label} />
                <Bar dataKey="minutes" fill="#C96F4A" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="font-display text-lg font-semibold text-ink">Progress by book</h2>
          {books.length === 0 ? (
            <p className="mt-2 text-sm text-inksoft">Start a book and its progress will appear here.</p>
          ) : (
            <ul className="mt-3 space-y-3">
              {books.map((b) => (
                <li key={b.book_id} className="border-b border-ink/5 pb-3 last:border-0">
                  <div className="flex items-center justify-between gap-3">
                    <p className="font-medium text-ink">{b.book_title}</p>
                    <span className="text-xs font-semibold text-claydark">{b.percent_complete}%{b.completed ? " · finished" : ""}</span>
                  </div>
                  <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-parchment">
                    <div className="h-full bg-clay" style={{ width: `${Math.min(100, b.percent_complete)}%` }} />
                  </div>
                  <p className="mt-1 text-[11px] text-inksoft">
                    {Math.round(b.total_pages_read)} pages · {Math.round(b.total_minutes)} min{b.last_read_at ? ` · last read ${formatDate(b.last_read_at)}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="font-display text-lg font-semibold text-ink">Weak concepts</h2>
          <p className="mt-1 text-sm text-inksoft">Ranked from your missed quiz questions and lapsed flashcards.</p>
          {weak.length === 0 ? (
            <p className="mt-3 text-sm text-inksoft">Nothing flagged yet — take a quiz or review flashcards to surface weak spots.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {weak.map((w) => (
                <li key={w.concept} className="flex items-center justify-between rounded-xl bg-parchment px-4 py-2.5 text-sm">
                  <span className="font-medium text-ink">{w.concept}</span>
                  <span className="text-xs text-inksoft">
                    {w.quiz_misses > 0 ? `${w.quiz_misses} quiz misses` : ""}
                    {w.quiz_misses > 0 && w.flashcard_lapses > 0 ? " · " : ""}
                    {w.flashcard_lapses > 0 ? `${w.flashcard_lapses} card lapses` : ""}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
