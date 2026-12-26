import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { BookOpen, Send, Sparkles } from "lucide-react";
import { api } from "../lib/api";
import type { Book } from "../lib/api";
import { errMessage } from "../lib/utils";
import { Card, EmptyState, ErrorBox, MockBadge, PageHeader, Spinner, btnPrimary, inputCls } from "../components/ui";

interface Citation { chapter_title?: string | null; page?: number | null; snippet: string }
interface Message { id: number; role: string; content: string; citations: Citation[]; source?: string | null; is_mock: boolean; model?: string | null }
interface Conversation { id: number; book_id: number; title: string; message_count: number }
interface AskRes { conversation_id: number; message: Message }

export default function ChatPage() {
  const [params, setParams] = useSearchParams();
  const [books, setBooks] = useState<Book[]>([]);
  const [bookId, setBookId] = useState<number | null>(params.get("book") ? Number(params.get("book")) : null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [convId, setConvId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const loadConversations = useCallback(async (bid: number | null) => {
    try {
      const query = bid ? `?book_id=${bid}` : "";
      setConversations(await api.get<Conversation[]>(`/api/chat/conversations${query}`));
    } catch {
      setConversations([]);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const bs = await api.get<Book[]>("/api/books");
        if (!alive) return;
        const ready = bs.filter((b) => b.status === "ready");
        setBooks(ready.length ? ready : bs);
        const chosen = bookId && bs.some((b) => b.id === bookId) ? bookId : (ready[0]?.id ?? bs[0]?.id ?? null);
        if (chosen) {
          setBookId(chosen);
          if (!params.get("book")) setParams({ book: String(chosen) }, { replace: true });
        }
        await loadConversations(chosen);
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
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  async function openConversation(id: number) {
    setConvId(id);
    try {
      setMessages(await api.get<Message[]>(`/api/chat/conversations/${id}/messages`));
    } catch (err) {
      setError(errMessage(err));
    }
  }

  async function ask() {
    const q = question.trim();
    if (!q || !bookId || busy) return;
    setBusy(true);
    setError(null);
    setQuestion("");
    const optimistic: Message = {
      id: Date.now(),
      role: "user",
      content: q,
      citations: [],
      is_mock: false,
    };
    setMessages((prev) => [...prev, optimistic]);
    try {
      const res = await api.post<AskRes>("/api/chat/ask", {
        book_id: bookId,
        question: q,
        conversation_id: convId,
        chapter_id: params.get("chapter") ? Number(params.get("chapter")) : null,
      });
      setConvId(res.conversation_id);
      setMessages((prev) => [...prev, res.message]);
      await loadConversations(bookId);
    } catch (err) {
      setError(errMessage(err));
      setMessages((prev) => prev.filter((m) => m.id !== optimistic.id));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Spinner label="Preparing your AI librarian…" />;

  return (
    <div>
      <PageHeader
        title="Ask the book"
        subtitle="Answers are grounded in your book's passages with citations. Anything the model adds beyond the book is labelled “additional context”."
      >
        <label className="flex items-center gap-2 rounded-full border border-ink/15 bg-white px-3 py-1.5 text-sm">
          <BookOpen className="h-4 w-4 text-clay" />
          <select
            className="bg-transparent font-medium text-ink outline-none"
            value={bookId ?? ""}
            onChange={(e) => {
              const id = Number(e.target.value) || null;
              setBookId(id);
              setConvId(null);
              setMessages([]);
              setParams(id ? { book: String(id) } : {}, { replace: true });
              void loadConversations(id);
            }}
          >
            {books.map((b) => (
              <option key={b.id} value={b.id}>{b.title}</option>
            ))}
          </select>
        </label>
      </PageHeader>

      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}

      <div className="grid gap-5 lg:grid-cols-[260px_1fr]">
        <Card className="h-fit">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-ink">Conversations</h2>
            <button
              type="button"
              className="text-xs font-semibold text-claydark hover:underline"
              onClick={() => {
                setConvId(null);
                setMessages([]);
              }}
            >
              New
            </button>
          </div>
          {conversations.length === 0 ? (
            <p className="mt-2 text-sm text-inksoft">No conversations yet for this book.</p>
          ) : (
            <ul className="mt-3 space-y-1">
              {conversations.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    onClick={() => void openConversation(c.id)}
                    className={`block w-full truncate rounded-lg px-3 py-2 text-left text-sm ${convId === c.id ? "bg-ink font-semibold text-cream" : "text-inksoft hover:bg-parchment"}`}
                  >
                    {c.title}
                    <span className="ml-2 text-[11px] opacity-70">{c.message_count} msgs</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="flex flex-col">
          {messages.length === 0 && !busy ? (
            <EmptyState
              title="Ask your first question"
              body={books.length === 0 ? "Upload and process a book first, then ask anything about it." : "Try: “Summarise the main argument” or “What does chapter 1 say about…?”"}
            />
          ) : (
            <div className="max-h-[58vh] space-y-4 overflow-y-auto pr-1">
              {messages.map((m) =>
                m.role === "user" ? (
                  <div key={m.id} className="ml-auto max-w-[80%] rounded-2xl bg-ink px-4 py-3 text-sm text-cream">
                    {m.content}
                  </div>
                ) : (
                  <div key={m.id} className="max-w-[88%]">
                    <div className="rounded-2xl bg-parchment px-4 py-3 text-sm leading-relaxed text-ink">
                      {m.is_mock ? <div className="mb-2"><MockBadge show /></div> : null}
                      <p className="whitespace-pre-wrap">{m.content}</p>
                      {m.source === "additional" ? (
                        <p className="mt-2 text-[11px] font-semibold uppercase tracking-wide text-inksoft">Includes additional context (not from the book)</p>
                      ) : null}
                      {(m.citations || []).length > 0 ? (
                        <div className="mt-3 space-y-1.5">
                          {m.citations.map((c, i) => (
                            <p key={i} className="rounded-lg bg-white/70 px-3 py-2 text-xs text-inksoft">
                              <span className="font-bold text-claydark">[{i + 1}] {c.chapter_title || "Chapter"}{c.page ? ` · p. ${c.page}` : ""}</span>
                              <span className="mt-0.5 block">“{c.snippet}”</span>
                            </p>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  </div>
                )
              )}
              {busy ? (
                <div className="flex items-center gap-2 text-sm text-inksoft">
                  <Sparkles className="h-4 w-4 animate-pulse text-clay" /> Searching the book…
                </div>
              ) : null}
              <div ref={bottomRef} />
            </div>
          )}

          <div className="mt-4 flex items-end gap-2 border-t border-ink/10 pt-4">
            <textarea
              className={`${inputCls} resize-none`}
              rows={2}
              placeholder={books.length === 0 ? "Upload a book first…" : "Ask a question about this book…"}
              value={question}
              disabled={books.length === 0}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void ask();
                }
              }}
            />
            <button type="button" className={btnPrimary} disabled={busy || !question.trim() || !bookId} onClick={() => void ask()}>
              <Send className="h-4 w-4" /> Ask
            </button>
          </div>
        </Card>
      </div>
    </div>
  );
}
