import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { BookmarkPlus, ChevronLeft, ChevronRight, Highlighter, Languages, ListOrdered, Sparkles, StickyNote } from "lucide-react";
import { api } from "../lib/api";
import type { Book, Chapter } from "../lib/api";
import { errMessage } from "../lib/utils";
import { Card, EmptyState, ErrorBox, MockBadge, Spinner, btnGhost, btnPrimary, inputCls } from "../components/ui";

interface NoteRow { id: number; title: string | null; body: string; source: string }
interface ExplainRes { result: string; is_mock: boolean; action: string }
interface TranslateRes { translated_text: string; is_mock: boolean }

export default function ReaderPage() {
  const { bookId, chapterId } = useParams();
  const navigate = useNavigate();
  const [book, setBook] = useState<Book | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [chapter, setChapter] = useState<Chapter | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fontSize, setFontSize] = useState(19);
  const [selection, setSelection] = useState<string>("");
  const [aiPanel, setAiPanel] = useState<string | null>(null);
  const [aiMock, setAiMock] = useState(false);
  const [aiBusy, setAiBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [notes, setNotes] = useState<NoteRow[]>([]);
  const [noteTitle, setNoteTitle] = useState("");
  const [noteBody, setNoteBody] = useState("");
  const sessionRef = useRef<number | null>(null);
  const chapterRef = useRef<number | null>(null);

  const loadNotes = useCallback(async () => {
    if (!bookId) return;
    try {
      setNotes(await api.get<NoteRow[]>(`/api/books/${bookId}/notes`));
    } catch {
      setNotes([]);
    }
  }, [bookId]);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [b, chs] = await Promise.all([
          api.get<Book>(`/api/books/${bookId}`),
          api.get<Chapter[]>(`/api/books/${bookId}/chapters`),
        ]);
        if (!alive) return;
        setBook(b);
        setChapters(chs);
        let initialId: number | undefined = chapterId ? Number(chapterId) : undefined;
        if (!initialId) {
          try {
            const prog = await api.get<{ chapter_id: number | null }>(`/api/reading/progress/${bookId}`);
            initialId = prog.chapter_id ?? undefined;
          } catch {
            initialId = undefined;
          }
        }
        const chosen = chs.find((c) => c.id === initialId) || chs[0];
        if (chosen) {
          setChapter(chosen);
          chapterRef.current = chosen.id;
          if (String(chosen.id) !== String(chapterId)) {
            navigate(`/read/${bookId}/${chosen.id}`, { replace: true });
          }
        }
      } catch (err) {
        if (alive) setError(errMessage(err));
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [bookId, chapterId, navigate]);

  // Start a reading session once we know the first chapter; end it on unmount.
  useEffect(() => {
    if (!bookId || sessionRef.current) return;
    let cancelled = false;
    void (async () => {
      try {
        const res = await api.post<{ session_id: number }>("/api/reading/sessions/start", {
          book_id: Number(bookId),
          chapter_id: chapterRef.current,
        });
        if (!cancelled) sessionRef.current = res.session_id;
      } catch {
        /* session tracking is best-effort */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [bookId]);

  useEffect(() => {
    const bid = bookId;
    return () => {
      if (sessionRef.current && bid) {
        void api
          .post("/api/reading/sessions/end", {
            session_id: sessionRef.current,
            pages_read: 1,
            chapter_id: chapterRef.current,
          })
          .catch(() => undefined);
      }
    };
  }, [bookId]);

  useEffect(() => {
    void loadNotes();
  }, [loadNotes]);

  // The chapters list endpoint has no body text — fetch the full chapter
  // whenever the selected chapter changes to one without content.
  useEffect(() => {
    if (!bookId || !chapter?.id || chapter.content !== undefined) return;
    let alive = true;
    api
      .get<Chapter>(`/api/books/${bookId}/chapters/${chapter.id}`)
      .then((full) => {
        if (alive) setChapter(full);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [bookId, chapter?.id, chapter?.content]);

  const gotoChapter = useCallback(
    async (c: Chapter) => {
      setChapter(c);
      chapterRef.current = c.id;
      setSelection("");
      setAiPanel(null);
      navigate(`/read/${bookId}/${c.id}`);
      try {
        await api.put(`/api/reading/progress/${bookId}`, { chapter_id: c.id, char_offset: 0 });
      } catch {
        /* progress saving is best-effort */
      }
    },
    [bookId, navigate]
  );

  function captureSelection() {
    const text = window.getSelection()?.toString().trim() || "";
    setSelection(text.length >= 3 ? text : "");
  }

  async function runAi(action: "explain" | "simplify" | "translate") {
    if (!selection || !book) return;
    setAiBusy(true);
    setAiPanel(null);
    try {
      if (action === "translate") {
        const res = await api.post<TranslateRes>("/api/translate", {
          text: selection,
          source_language_code: "auto",
          target_language_code: "hi-IN",
        });
        setAiPanel(res.translated_text);
        setAiMock(res.is_mock);
      } else {
        const res = await api.post<ExplainRes>("/api/chat/explain", {
          book_id: book.id,
          chapter_id: chapter?.id ?? null,
          selected_text: selection,
          action,
        });
        setAiPanel(res.result);
        setAiMock(res.is_mock);
      }
    } catch (err) {
      setAiPanel(`Could not complete this action: ${errMessage(err)}`);
      setAiMock(false);
    } finally {
      setAiBusy(false);
    }
  }

  async function saveHighlight() {
    if (!selection || !book || !chapter) return;
    try {
      await api.post(`/api/books/${book.id}/highlights`, {
        chapter_id: chapter.id,
        selected_text: selection,
        color: "amber",
        char_start: Math.max(0, chapter.content?.indexOf(selection) ?? 0),
        char_end: 0,
      });
      setNotice("Highlight saved.");
    } catch (err) {
      setNotice(errMessage(err));
    }
  }

  async function saveBookmark() {
    if (!book || !chapter) return;
    try {
      await api.post(`/api/books/${book.id}/bookmarks`, {
        chapter_id: chapter.id,
        label: chapter.title,
        char_offset: 0,
      });
      setNotice("Bookmark saved.");
    } catch (err) {
      setNotice(errMessage(err));
    }
  }

  async function saveNote() {
    if (!book?.id) return;
    try {
      await api.post(`/api/books/${book.id}/notes`, {
        chapter_id: chapter?.id ?? null,
        title: noteTitle || null,
        body: noteBody,
        source: "manual",
      });
      setNoteTitle("");
      setNoteBody("");
      setNotice("Note saved.");
      await loadNotes();
    } catch (err) {
      setNotice(errMessage(err));
    }
  }

  if (loading) return <Spinner label="Opening the reader…" />;
  if (error) return <ErrorBox message={error} />;
  if (!book || chapters.length === 0)
    return <EmptyState title="No readable chapters yet" body="This book is still processing, or had no extractable text. Check the book page and try Reprocess." />;

  const idx = chapter ? chapters.findIndex((c) => c.id === chapter.id) : 0;
  const prev = idx > 0 ? chapters[idx - 1] : null;
  const next = idx >= 0 && idx < chapters.length - 1 ? chapters[idx + 1] : null;
  const paragraphs = (chapter?.content || "").split(/\n{2,}/).filter((p) => p.trim());

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to={`/books/${book.id}`} className="text-xs font-semibold uppercase tracking-widest text-claydark hover:underline">
            ← {book.title}
          </Link>
          <h1 className="mt-1 font-display text-2xl font-semibold text-ink">{chapter?.title || "Chapter"}</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link to={`/chat?book=${book.id}${chapter ? `&chapter=${chapter.id}` : ""}`} className={btnGhost}>
            Ask about this chapter
          </Link>
          <button type="button" className={btnGhost} onClick={() => void saveBookmark()}>
            <BookmarkPlus className="h-4 w-4" /> Bookmark
          </button>
          <div className="flex items-center gap-1 rounded-full border border-ink/15 bg-white px-2 py-1 text-sm">
            <button type="button" className="px-2 font-bold" onClick={() => setFontSize((s) => Math.max(16, s - 1))}>A−</button>
            <button type="button" className="px-2 font-bold" onClick={() => setFontSize((s) => Math.min(24, s + 1))}>A+</button>
          </div>
        </div>
      </div>

      {notice ? <div className="mb-4 rounded-xl bg-parchment px-4 py-2.5 text-sm text-ink">{notice}</div> : null}

      <div className="grid gap-6 lg:grid-cols-[260px_1fr_300px]">
        <Card className="h-fit">
          <h2 className="flex items-center gap-2 text-sm font-bold uppercase tracking-widest text-inksoft">
            <ListOrdered className="h-4 w-4" /> Contents
          </h2>
          <ol className="mt-3 max-h-[60vh] space-y-1 overflow-y-auto">
            {chapters.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => void gotoChapter(c)}
                  className={`block w-full rounded-lg px-3 py-2 text-left text-sm ${chapter?.id === c.id ? "bg-ink font-semibold text-cream" : "text-inksoft hover:bg-parchment"}`}
                >
                  <span className="mr-1 text-xs opacity-70">{c.position}.</span> {c.title}
                </button>
              </li>
            ))}
          </ol>
        </Card>

        <div>
          <Card className="px-6 py-8 sm:px-10">
            <div className="reader-body select-text" style={{ fontSize }} onMouseUp={captureSelection} onKeyUp={captureSelection}>
              {paragraphs.length === 0 ? <p className="text-inksoft">This chapter has no text.</p> : paragraphs.map((p, i) => <p key={i}>{p}</p>)}
            </div>
          </Card>

          {selection ? (
            <div className="sticky bottom-4 mt-4 flex flex-wrap items-center gap-2 rounded-2xl border border-ink/10 bg-ink px-4 py-3 text-cream shadow-lift">
              <span className="max-w-[220px] truncate text-xs opacity-80">“{selection}”</span>
              <button type="button" className="rounded-full bg-cream px-3 py-1.5 text-xs font-semibold text-ink" onClick={() => void saveHighlight()}>
                <Highlighter className="mr-1 inline h-3.5 w-3.5" /> Highlight
              </button>
              <button type="button" className="rounded-full bg-clay px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-60" disabled={aiBusy} onClick={() => void runAi("explain")}>
                <Sparkles className="mr-1 inline h-3.5 w-3.5" /> Explain
              </button>
              <button type="button" className="rounded-full bg-white/15 px-3 py-1.5 text-xs font-semibold disabled:opacity-60" disabled={aiBusy} onClick={() => void runAi("simplify")}>Simplify</button>
              <button type="button" className="rounded-full bg-white/15 px-3 py-1.5 text-xs font-semibold disabled:opacity-60" disabled={aiBusy} onClick={() => void runAi("translate")}>
                <Languages className="mr-1 inline h-3.5 w-3.5" /> Translate (हिन्दी)
              </button>
            </div>
          ) : null}

          {aiBusy ? <div className="mt-4"><Spinner label="Thinking…" /></div> : null}
          {aiPanel ? (
            <Card className="mt-4 border-clay/30 bg-parchment/60">
              <div className="flex items-center gap-2">
                <h3 className="font-display text-base font-semibold text-ink">BookMind AI</h3>
                <MockBadge show={aiMock} />
              </div>
              <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-ink">{aiPanel}</p>
            </Card>
          ) : null}

          <div className="mt-5 flex items-center justify-between">
            <button type="button" className={btnGhost} disabled={!prev} onClick={() => prev && void gotoChapter(prev)}>
              <ChevronLeft className="h-4 w-4" /> Previous
            </button>
            <span className="text-xs font-medium text-inksoft">Chapter {idx + 1} of {chapters.length}</span>
            <button type="button" className={btnPrimary} disabled={!next} onClick={() => next && void gotoChapter(next)}>
              Next <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>

        <Card className="h-fit">
          <h2 className="flex items-center gap-2 font-display text-lg font-semibold text-ink">
            <StickyNote className="h-5 w-5 text-clay" /> Notes
          </h2>
          <div className="mt-3 space-y-2">
            <input className={inputCls} placeholder="Note title (optional)" value={noteTitle} onChange={(e) => setNoteTitle(e.target.value)} />
            <textarea className={inputCls} rows={3} placeholder="Write a note about this chapter…" value={noteBody} onChange={(e) => setNoteBody(e.target.value)} />
            <button type="button" className={`${btnPrimary} w-full`} disabled={!noteBody.trim()} onClick={() => void saveNote()}>Save note</button>
          </div>
          <ul className="mt-4 space-y-3">
            {notes.slice(0, 8).map((n) => (
              <li key={n.id} className="border-b border-ink/5 pb-2 last:border-0">
                {n.title ? <p className="text-sm font-semibold text-ink">{n.title}</p> : null}
                <p className="text-sm text-inksoft">{n.body}</p>
                <p className="text-[11px] uppercase tracking-wide text-inksoft">{n.source}</p>
              </li>
            ))}
            {notes.length === 0 ? <li className="text-sm text-inksoft">No notes yet. Explanations you generate are saved here too.</li> : null}
          </ul>
        </Card>
      </div>
    </div>
  );
}
