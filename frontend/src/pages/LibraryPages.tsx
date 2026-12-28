import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  BookOpen,
  CalendarRange,
  Headphones,
  Heart,
  MessageSquareText,
  Network,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { api, upload } from "../lib/api";
import type { Book, Chapter } from "../lib/api";
import { errMessage, formatDate } from "../lib/utils";
import {
  Card,
  EmptyState,
  ErrorBox,
  PageHeader,
  Spinner,
  btnGhost,
  btnPrimary,
  inputCls,
} from "../components/ui";

function StatusPill({ book }: { book: Book }) {
  const ready = book.status === "ready";
  const failed = book.status === "failed";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-bold ${
        ready ? "bg-sage/20 text-green-900" : failed ? "bg-red-100 text-red-800" : "bg-gold/25 text-yellow-900"
      }`}
    >
      {ready ? "Ready" : failed ? "Failed" : book.processing_stage || "Processing…"}
    </span>
  );
}

export function LibraryPage() {
  const [books, setBooks] = useState<Book[]>([]);
  const [query, setQuery] = useState("");
  const [onlyFavs, setOnlyFavs] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const data = await api.get<Book[]>("/api/books");
      setBooks(data);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const anyBusy = books.some(
      (b) => b.status === "pending" || b.status === "processing" || b.status === "uploading"
    );
    if (!anyBusy) return;
    const t = setInterval(() => {
      void (async () => {
        // Drive one processing slice per tick (serverless deployments);
        // locally this is a no-op while the background task is alive.
        for (const b of books) {
          if (b.status === "pending" || b.status === "processing") {
            try {
              await api.post(`/api/books/${b.id}/process-next`);
            } catch {
              /* retry next tick */
            }
          }
        }
        await load();
      })();
    }, 4000);
    return () => clearInterval(t);
  }, [books, load]);

  async function onUpload(file: File | null) {
    if (!file) return;
    setUploading(true);
    setError(null);
    setUploadMsg(null);
    try {
      const SLICE = 3_500_000;
      if (file.size <= 4_000_000) {
        const form = new FormData();
        form.append("file", file);
        await upload<Book>("/api/books", form);
      } else {
        // Chunked upload: each part stays under the platform body limit,
        // the server assembles them into storage and processing begins.
        const ext = file.name.split(".").pop()?.toLowerCase() || "pdf";
        const totalChunks = Math.ceil(file.size / SLICE);
        const init = await api.post<{ book_id: number }>("/api/books/uploads/init", {
          file_name: file.name,
          total_size: file.size,
          total_chunks: totalChunks,
          category: null,
        });
        for (let i = 0; i < totalChunks; i++) {
          setUploadMsg(`Uploading part ${i + 1} of ${totalChunks}…`);
          const part = file.slice(i * SLICE, (i + 1) * SLICE);
          const form = new FormData();
          form.append("file", part, `part-${i}`);
          await upload(`/api/books/uploads/${init.book_id}/parts/${i}`, form);
        }
        setUploadMsg("Assembling file and starting processing…");
        await api.post(`/api/books/uploads/${init.book_id}/finalize`, {});
      }
      setUploadMsg(null);
      await load();
    } catch (err) {
      setUploadMsg(null);
      setError(errMessage(err));
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function toggleFav(book: Book) {
    try {
      await api.patch(`/api/books/${book.id}`, { is_favorite: !book.is_favorite });
      setBooks((prev) => prev.map((b) => (b.id === book.id ? { ...b, is_favorite: !b.is_favorite } : b)));
    } catch (err) {
      setError(errMessage(err));
    }
  }

  const visible = books.filter((b) => {
    if (b.is_archived) return false;
    if (onlyFavs && !b.is_favorite) return false;
    const q = query.trim().toLowerCase();
    return !q || b.title.toLowerCase().includes(q) || (b.author || "").toLowerCase().includes(q);
  });

  if (loading) return <Spinner label="Loading your library…" />;

  return (
    <div>
      <PageHeader title="Your library" subtitle="Upload PDFs and EPUBs. BookMind extracts chapters, indexes passages for AI search, and prepares audio, quizzes and flashcards.">
        <div className="flex flex-wrap items-center gap-2">
          <label className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-inksoft" />
            <input className={`${inputCls} w-56 pl-9`} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search title or author" />
          </label>
          <button type="button" className={onlyFavs ? btnPrimary : btnGhost} onClick={() => setOnlyFavs((v) => !v)}>
            <Heart className="h-4 w-4" /> Favorites
          </button>
          <button type="button" className={btnPrimary} disabled={uploading} onClick={() => fileRef.current?.click()}>
            <UploadCloud className="h-4 w-4" /> {uploading ? "Uploading…" : "Upload book"}
          </button>
          <input ref={fileRef} type="file" accept=".pdf,.epub" className="hidden" onChange={(e) => void onUpload(e.target.files?.[0] ?? null)} />
        </div>
      </PageHeader>

      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}
      {uploadMsg ? <div className="mb-4 rounded-xl bg-parchment px-4 py-2.5 text-sm text-ink">{uploadMsg}</div> : null}
      {visible.length === 0 ? (
        <EmptyState title="No books found" body="Upload a PDF or EPUB to get started, or clear your search filters." />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {visible.map((book) => (
            <Card key={book.id} className="flex h-full flex-col">
              <div className="flex items-start justify-between gap-3">
                <Link to={`/books/${book.id}`} className="font-display text-lg font-semibold leading-snug text-ink hover:text-claydark">
                  {book.title}
                </Link>
                <button type="button" title="Toggle favorite" onClick={() => void toggleFav(book)} className={book.is_favorite ? "text-clay" : "text-inksoft/50 hover:text-clay"}>
                  <Heart className={`h-5 w-5 ${book.is_favorite ? "fill-current" : ""}`} />
                </button>
              </div>
              <p className="mt-1 text-sm text-inksoft">{book.author || "Unknown author"}</p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <StatusPill book={book} />
                {book.file_type ? <span className="text-[11px] font-semibold uppercase text-inksoft">{book.file_type}</span> : null}
                {book.page_count ? <span className="text-[11px] text-inksoft">{book.page_count} pages</span> : null}
              </div>
              {book.error_message ? <p className="mt-2 text-xs text-red-700">{book.error_message}</p> : null}
              <p className="mt-auto pt-4 text-xs text-inksoft">Added {formatDate(book.created_at)}</p>
              <div className="mt-3 flex gap-2 border-t border-ink/5 pt-3">
                <Link to={`/read/${book.id}`} className={`${btnGhost} flex-1`}>
                  <BookOpen className="h-4 w-4" /> Read
                </Link>
                <Link to={`/books/${book.id}`} className={`${btnGhost} flex-1`}>Details</Link>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

interface NoteRow { id: number; title: string | null; body: string; source: string; created_at: string }
interface HighlightRow { id: number; selected_text: string; color: string; created_at: string }

export function BookDetailPage() {
  const { bookId } = useParams();
  const navigate = useNavigate();
  const [book, setBook] = useState<Book | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [notes, setNotes] = useState<NoteRow[]>([]);
  const [highlights, setHighlights] = useState<HighlightRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!bookId) return;
    try {
      const [b, chs, ns, hs] = await Promise.all([
        api.get<Book>(`/api/books/${bookId}`),
        api.get<Chapter[]>(`/api/books/${bookId}/chapters`),
        api.get<NoteRow[]>(`/api/books/${bookId}/notes`).catch(() => []),
        api.get<HighlightRow[]>(`/api/books/${bookId}/highlights`).catch(() => []),
      ]);
      setBook(b);
      setChapters(chs);
      setNotes(ns);
      setHighlights(hs);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setLoading(false);
    }
  }, [bookId]);

  useEffect(() => {
    void load();
  }, [load]);

  // While processing, drive serverless slices via process-next and refresh.
  useEffect(() => {
    if (!book || (book.status !== "pending" && book.status !== "processing")) return;
    const t = setInterval(() => {
      void (async () => {
        try {
          await api.post(`/api/books/${book.id}/process-next`);
        } catch {
          /* retry next tick */
        }
        await load();
      })();
    }, 4000);
    return () => clearInterval(t);
  }, [book, load]);

  async function reprocess() {
    if (!book) return;
    setBusy(true);
    try {
      await api.post(`/api/books/${book.id}/reprocess`);
      await load();
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!book) return;
    if (!window.confirm(`Delete “${book.title}” permanently?`)) return;
    setBusy(true);
    try {
      await api.del(`/api/books/${book.id}`);
      navigate("/library");
    } catch (err) {
      setError(errMessage(err));
      setBusy(false);
    }
  }

  if (loading) return <Spinner label="Opening book…" />;
  if (error) return <ErrorBox message={error} />;
  if (!book) return <EmptyState title="Book not found" />;

  const actions = [
    { to: `/read/${book.id}`, label: "Read", icon: BookOpen },
    { to: `/chat?book=${book.id}`, label: "Ask the book", icon: MessageSquareText },
    { to: `/planner?book=${book.id}`, label: "Plan reading", icon: CalendarRange },
    { to: `/audiobooks?book=${book.id}`, label: "Listen", icon: Headphones },
    { to: `/quiz?book=${book.id}`, label: "Quiz me", icon: Sparkles },
    { to: `/knowledge?book=${book.id}`, label: "Knowledge map", icon: Network },
  ];

  return (
    <div>
      <PageHeader
        title={book.title}
        subtitle={`${book.author || "Unknown author"}${book.page_count ? ` · ${book.page_count} pages` : ""}${book.category ? ` · ${book.category}` : ""}`}
      >
        <StatusPill book={book} />
      </PageHeader>

      {book.description ? <p className="mb-5 max-w-3xl leading-relaxed text-inksoft">{book.description}</p> : null}
      {book.error_message ? <div className="mb-4"><ErrorBox message={book.error_message} /></div> : null}

      <div className="mb-6 flex flex-wrap gap-2">
        {actions.map((a) => (
          <Link key={a.label} to={a.to} className={btnGhost}>
            <a.icon className="h-4 w-4 text-clay" /> {a.label}
          </Link>
        ))}
        <button type="button" className={btnGhost} disabled={busy} onClick={() => void reprocess()}>
          <RefreshCw className="h-4 w-4" /> Reprocess
        </button>
        <button type="button" className="inline-flex items-center gap-2 rounded-full border border-red-200 bg-white px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50" disabled={busy} onClick={() => void remove()}>
          <Trash2 className="h-4 w-4" /> Delete
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <h2 className="font-display text-xl font-semibold text-ink">Chapters ({chapters.length})</h2>
          {chapters.length === 0 ? (
            <p className="mt-3 text-sm text-inksoft">Chapters are still being prepared. If it stays empty, use Reprocess above.</p>
          ) : (
            <ol className="mt-3 divide-y divide-ink/5">
              {chapters.map((c) => (
                <li key={c.id}>
                  <Link to={`/read/${book.id}/${c.id}`} className="flex items-center justify-between py-3 hover:text-claydark">
                    <span className="font-medium text-ink">
                      <span className="mr-2 text-xs font-bold text-clay">{c.position}.</span>
                      {c.title}
                    </span>
                    <span className="text-xs text-inksoft">{c.page_start ? `p. ${c.page_start}` : ""}</span>
                  </Link>
                </li>
              ))}
            </ol>
          )}
        </Card>

        <div className="space-y-6 lg:col-span-2">
          <Card>
            <h2 className="font-display text-xl font-semibold text-ink">Highlights ({highlights.length})</h2>
            {highlights.length === 0 ? (
              <p className="mt-2 text-sm text-inksoft">Select text in the reader to highlight passages.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {highlights.slice(0, 8).map((h) => (
                  <li key={h.id} className="rounded-lg bg-gold/15 px-3 py-2 text-sm text-ink">“{h.selected_text.slice(0, 160)}”</li>
                ))}
              </ul>
            )}
          </Card>
          <Card>
            <h2 className="font-display text-xl font-semibold text-ink">Notes ({notes.length})</h2>
            {notes.length === 0 ? (
              <p className="mt-2 text-sm text-inksoft">Your notes and AI explanations will appear here.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {notes.slice(0, 6).map((n) => (
                  <li key={n.id} className="border-b border-ink/5 pb-2 last:border-0">
                    {n.title ? <p className="text-sm font-semibold text-ink">{n.title}</p> : null}
                    <p className="mt-0.5 line-clamp-3 text-sm text-inksoft">{n.body}</p>
                    <p className="mt-1 text-[11px] uppercase tracking-wide text-inksoft">{n.source} · {formatDate(n.created_at)}</p>
                  </li>
                ))}
              </ul>
            )}
            <Link to={`/read/${book.id}`} className="mt-3 inline-block text-sm font-semibold text-claydark hover:underline">Open reader to add notes →</Link>
          </Card>
        </div>
      </div>
    </div>
  );
}
