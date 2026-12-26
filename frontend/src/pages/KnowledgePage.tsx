import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Network, Sparkles } from "lucide-react";
import { api } from "../lib/api";
import type { Book } from "../lib/api";
import { errMessage } from "../lib/utils";
import { Card, EmptyState, ErrorBox, Field, MockBadge, PageHeader, Spinner, btnPrimary, inputCls } from "../components/ui";

interface Concept {
  id: number;
  name: string;
  definition: string | null;
  topic: string | null;
  importance: number;
  pos_x: number;
  pos_y: number;
}
interface Relationship { id: number; source_id: number; target_id: number; label: string | null; weight: number }
interface MapRes { concepts: Concept[]; relationships: Relationship[]; is_mock: boolean }

export default function KnowledgePage() {
  const [params] = useSearchParams();
  const [books, setBooks] = useState<Book[]>([]);
  const [bookId, setBookId] = useState<number>(params.get("book") ? Number(params.get("book")) : 0);
  const [map, setMap] = useState<MapRes | null>(null);
  const [selected, setSelected] = useState<Concept | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const bs = await api.get<Book[]>("/api/books");
        if (!alive) return;
        setBooks(bs);
        const chosen = bookId && bs.some((b) => b.id === bookId) ? bookId : bs[0]?.id ?? 0;
        setBookId(chosen);
        if (chosen) {
          try {
            const res = await api.get<MapRes>(`/api/knowledge/books/${chosen}`);
            if (alive && res.concepts.length) setMap(res);
          } catch {
            /* map may not exist yet */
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function generate() {
    if (!bookId) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<MapRes>(`/api/knowledge/books/${bookId}/generate`, {});
      const full = await api.get<MapRes>(`/api/knowledge/books/${bookId}`);
      setMap(full.concepts.length ? full : res);
      setSelected(full.concepts[0] || res.concepts[0] || null);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Spinner label="Loading knowledge map…" />;

  const byId = new Map((map?.concepts || []).map((c) => [c.id, c]));
  const width = 720;
  const height = 460;
  const scaleX = (x: number) => width / 2 + x * 1.6;
  const scaleY = (y: number) => height / 2 + y * 1.6;

  return (
    <div>
      <PageHeader
        title="Knowledge map"
        subtitle="Key concepts from your book and how they connect. Click a concept to read its definition."
      >
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-2 rounded-full border border-ink/15 bg-white px-3 py-1.5 text-sm">
            <Network className="h-4 w-4 text-clay" />
            <select
              className="bg-transparent font-medium outline-none"
              value={bookId}
              onChange={async (e) => {
                const id = Number(e.target.value);
                setBookId(id);
                setSelected(null);
                setMap(null);
                if (id) {
                  try {
                    const res = await api.get<MapRes>(`/api/knowledge/books/${id}`);
                    if (res.concepts.length) setMap(res);
                  } catch {
                    /* none yet */
                  }
                }
              }}
            >
              {books.map((b) => (
                <option key={b.id} value={b.id}>{b.title}</option>
              ))}
            </select>
          </label>
          <button type="button" className={btnPrimary} disabled={busy || !bookId} onClick={() => void generate()}>
            <Sparkles className="h-4 w-4" /> {busy ? "Extracting…" : "Generate / refresh map"}
          </button>
        </div>
      </PageHeader>

      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}

      {!map || map.concepts.length === 0 ? (
        <EmptyState
          title="No map for this book yet"
          body={books.length === 0 ? "Upload a book first." : "Generate a map to extract its key concepts and relationships with AI."}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
          <Card>
            <div className="mb-2 flex items-center gap-2">
              <span className="text-sm font-medium text-inksoft">{map.concepts.length} concepts · {map.relationships.length} links</span>
              <MockBadge show={map.is_mock} />
            </div>
            <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img" aria-label="Knowledge map graph">
              {(map.relationships || []).map((r) => {
                const a = byId.get(r.source_id);
                const b = byId.get(r.target_id);
                if (!a || !b) return null;
                return (
                  <g key={r.id}>
                    <line x1={scaleX(a.pos_x)} y1={scaleY(a.pos_y)} x2={scaleX(b.pos_x)} y2={scaleY(b.pos_y)} stroke="#C96F4A" strokeOpacity={0.45} strokeWidth={1.5} />
                    {r.label ? (
                      <text x={(scaleX(a.pos_x) + scaleX(b.pos_x)) / 2} y={(scaleY(a.pos_y) + scaleY(b.pos_y)) / 2 - 4} textAnchor="middle" fontSize="11" fill="#A85838">
                        {r.label}
                      </text>
                    ) : null}
                  </g>
                );
              })}
              {map.concepts.map((c) => {
                const isSel = selected?.id === c.id;
                const r = 12 + c.importance * 22;
                return (
                  <g key={c.id} className="cursor-pointer" onClick={() => setSelected(c)}>
                    <circle cx={scaleX(c.pos_x)} cy={scaleY(c.pos_y)} r={r} fill={isSel ? "#C96F4A" : "#1B2A4A"} fillOpacity={isSel ? 0.9 : 0.82} stroke="#FAF6EF" strokeWidth={2} />
                    <text x={scaleX(c.pos_x)} y={scaleY(c.pos_y) + r + 14} textAnchor="middle" fontSize="12" fontWeight={isSel ? 700 : 500} fill="#1B2A4A">
                      {c.name.length > 22 ? `${c.name.slice(0, 22)}…` : c.name}
                    </text>
                  </g>
                );
              })}
            </svg>
          </Card>

          <div className="space-y-4">
            <Card>
              {selected ? (
                <>
                  <h2 className="font-display text-xl font-semibold text-ink">{selected.name}</h2>
                  {selected.topic ? <p className="mt-0.5 text-xs font-bold uppercase tracking-widest text-clay">{selected.topic}</p> : null}
                  <p className="mt-2 text-sm leading-relaxed text-inksoft">{selected.definition || "No definition extracted for this concept yet."}</p>
                  <p className="mt-3 text-xs text-inksoft">Importance score from extraction: {(selected.importance * 100).toFixed(0)}%</p>
                </>
              ) : (
                <p className="text-sm text-inksoft">Select a concept node to see its definition.</p>
              )}
            </Card>
            <Card>
              <h3 className="font-display text-base font-semibold text-ink">All concepts</h3>
              <ul className="mt-2 max-h-72 space-y-1 overflow-y-auto">
                {map.concepts.map((c) => (
                  <li key={c.id}>
                    <button type="button" className={`w-full rounded-lg px-3 py-1.5 text-left text-sm ${selected?.id === c.id ? "bg-ink font-semibold text-cream" : "text-inksoft hover:bg-parchment"}`} onClick={() => setSelected(c)}>
                      {c.name}
                    </button>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
