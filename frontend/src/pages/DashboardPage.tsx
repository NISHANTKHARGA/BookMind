import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { BookOpen, CalendarCheck2, Flame, Layers, Sparkles, Target } from "lucide-react";
import { api } from "../lib/api";
import type { Book } from "../lib/api";
import { errMessage, formatDate } from "../lib/utils";
import { Card, EmptyState, ErrorBox, MockBadge, PageHeader, Spinner, btnGhost, btnPrimary } from "../components/ui";
import { useAuth } from "../context/AuthContext";

interface Overview {
  books_count: number;
  books_finished: number;
  current_streak_days: number;
  active_today: boolean;
  total_reading_minutes: number;
  total_pages_read: number;
  quizzes_taken: number;
  average_quiz_accuracy: number;
  flashcards_due: number;
}

interface ProgressRow {
  book_id: number;
  percent_complete: number;
  last_read_at: string | null;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [overview, setOverview] = useState<Overview | null>(null);
  const [books, setBooks] = useState<Book[]>([]);
  const [progress, setProgress] = useState<ProgressRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [ov, bs, pr] = await Promise.all([
          api.get<Overview>("/api/analytics/overview"),
          api.get<Book[]>("/api/books"),
          api.get<ProgressRow[]>("/api/reading/progress").catch(() => [] as ProgressRow[]),
        ]);
        if (!alive) return;
        setOverview(ov);
        setBooks(bs);
        setProgress(pr);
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

  if (loading) return <Spinner label="Opening your reading desk…" />;
  if (error) return <ErrorBox message={error} />;

  const progressByBook = new Map(progress.map((p) => [p.book_id, p.percent_complete]));
  const continueBook = books
    .map((b) => ({ book: b, pct: progressByBook.get(b.id) ?? b.progress_percent ?? 0 }))
    .sort((a, b2) => (b2.pct > 0 && b2.pct < 100 ? 1 : 0) - (a.pct > 0 && a.pct < 100 ? 1 : 0))[0];

  const stats = [
    { icon: Flame, label: "Day streak", value: `${overview?.current_streak_days ?? 0}`, hint: overview?.active_today ? "Read today — keep it alive" : "Read today to start a streak" },
    { icon: BookOpen, label: "Books in library", value: `${overview?.books_count ?? 0}`, hint: `${overview?.books_finished ?? 0} finished` },
    { icon: Target, label: "Reading time", value: `${Math.round(overview?.total_reading_minutes ?? 0)}m`, hint: `${Math.round(overview?.total_pages_read ?? 0)} pages read` },
    { icon: Layers, label: "Flashcards due", value: `${overview?.flashcards_due ?? 0}`, hint: "Reviews scheduled for you" },
    { icon: Sparkles, label: "Quizzes taken", value: `${overview?.quizzes_taken ?? 0}`, hint: overview?.quizzes_taken ? `${overview?.average_quiz_accuracy ?? 0}% average score` : "Generate your first quiz" },
  ];

  return (
    <div>
      <PageHeader
        title={`Good to see you, ${(user?.full_name || "reader").split(" ")[0]}`}
        subtitle="Your books, streaks and next reviews — computed from your real reading activity."
      >
        <Link to="/library" className={btnPrimary}>
          <BookOpen className="h-4 w-4" /> Open library
        </Link>
      </PageHeader>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {stats.map((s, i) => (
          <motion.div key={s.label} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }}>
            <Card className="h-full">
              <div className="flex items-center justify-between">
                <p className="text-xs font-bold uppercase tracking-widest text-inksoft">{s.label}</p>
                <s.icon className="h-5 w-5 text-clay" />
              </div>
              <p className="mt-2 font-display text-3xl font-semibold text-ink">{s.value}</p>
              <p className="mt-1 text-xs text-inksoft">{s.hint}</p>
            </Card>
          </motion.div>
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <h2 className="font-display text-xl font-semibold text-ink">Continue reading</h2>
          {continueBook?.book ? (
            <div className="mt-4">
              <p className="text-lg font-medium text-ink">{continueBook.book.title}</p>
              <p className="text-sm text-inksoft">{continueBook.book.author || "Unknown author"} · {continueBook.book.status}</p>
              <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-parchment">
                <div className="h-full rounded-full bg-clay" style={{ width: `${Math.min(100, Math.max(0, continueBook.pct))}%` }} />
              </div>
              <p className="mt-2 text-xs font-medium text-inksoft">{Math.round(continueBook.pct)}% complete</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Link to={`/read/${continueBook.book.id}`} className={btnPrimary}>Resume reading</Link>
                <Link to={`/chat?book=${continueBook.book.id}`} className={btnGhost}>Ask the book</Link>
              </div>
            </div>
          ) : books.length === 0 ? (
            <EmptyState title="No books yet" body="Upload your first PDF or EPUB and BookMind will prepare chapters, search and quizzes for you." />
          ) : (
            <div className="mt-4 space-y-3">
              {books.slice(0, 3).map((b) => (
                <Link key={b.id} to={`/books/${b.id}`} className="flex items-center justify-between rounded-xl border border-ink/10 px-4 py-3 hover:border-clay">
                  <span>
                    <span className="block font-medium text-ink">{b.title}</span>
                    <span className="text-xs text-inksoft">{b.status} · added {formatDate(b.created_at)}</span>
                  </span>
                  <span className="text-xs font-semibold text-claydark">Open →</span>
                </Link>
              ))}
            </div>
          )}
        </Card>

        <Card className="lg:col-span-2">
          <h2 className="flex items-center gap-2 font-display text-xl font-semibold text-ink">
            <CalendarCheck2 className="h-5 w-5 text-clay" /> Today
          </h2>
          <ul className="mt-4 space-y-3 text-sm text-inksoft">
            <li className="flex justify-between border-b border-ink/5 pb-2">
              <span>Daily goal</span>
              <span className="font-semibold text-ink">{user?.daily_reading_goal ?? 20} min</span>
            </li>
            <li className="flex justify-between border-b border-ink/5 pb-2">
              <span>Streak</span>
              <span className="font-semibold text-ink">{overview?.current_streak_days ?? 0} day(s)</span>
            </li>
            <li className="flex justify-between border-b border-ink/5 pb-2">
              <span>Cards due</span>
              <Link to="/flashcards" className="font-semibold text-claydark">{overview?.flashcards_due ?? 0} review now</Link>
            </li>
            <li className="flex justify-between">
              <span>Plan</span>
              <Link to="/planner" className="font-semibold text-claydark">View planner</Link>
            </li>
          </ul>
          <div className="mt-5 flex items-center gap-2 text-xs text-inksoft">
            <MockBadge show={false} />
            <span>AI features use Sarvam when a key is configured; otherwise responses are clearly labelled [MOCK].</span>
          </div>
        </Card>
      </div>
    </div>
  );
}
