import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CalendarRange, CheckCircle2, Flag } from "lucide-react";
import { api } from "../lib/api";
import type { Book } from "../lib/api";
import { errMessage } from "../lib/utils";
import { Card, EmptyState, ErrorBox, Field, PageHeader, Spinner, btnGhost, btnPrimary, inputCls } from "../components/ui";

interface PlanItem {
  id: number;
  scheduled_date: string;
  target_pages: number;
  target_minutes: number;
  pages_completed: number;
  minutes_completed: number;
  status: string;
  is_milestone: boolean;
}
interface Plan {
  id: number;
  book_id: number;
  book_title?: string | null;
  daily_minutes: number;
  days_per_week: number;
  pages_per_minute: number;
  target_date?: string | null;
  estimated_completion?: string | null;
  status: string;
  total_days: number;
  days_completed: number;
  items: PlanItem[];
}

export default function PlannerPage() {
  const [params] = useSearchParams();
  const [books, setBooks] = useState<Book[]>([]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    book_id: params.get("book") ? Number(params.get("book")) : 0,
    daily_minutes: 20,
    days_per_week: 5,
    pages_per_minute: 2,
    target_date: "",
  });

  async function loadPlans() {
    try {
      setPlans(await api.get<Plan[]>("/api/planner"));
    } catch {
      setPlans([]);
    }
  }

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const bs = await api.get<Book[]>("/api/books");
        if (!alive) return;
        setBooks(bs);
        if (!form.book_id && bs[0]) setForm((f) => ({ ...f, book_id: bs[0].id }));
        await loadPlans();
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
    setBusy(true);
    setError(null);
    try {
      await api.post<Plan>("/api/planner/generate", {
        book_id: form.book_id,
        daily_minutes: form.daily_minutes,
        days_per_week: form.days_per_week,
        pages_per_minute: form.pages_per_minute,
        target_date: form.target_date || null,
      });
      await loadPlans();
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function complete(planId: number, itemId: number) {
    try {
      await api.post(`/api/planner/${planId}/items/${itemId}/complete`, {});
      await loadPlans();
    } catch (err) {
      setError(errMessage(err));
    }
  }

  if (loading) return <Spinner label="Loading plans…" />;

  return (
    <div>
      <PageHeader
        title="Reading planner"
        subtitle="Tell BookMind your pace. It schedules pages per day from your remaining progress and marks milestones you can tick off."
      />

      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}

      <Card className="mb-6">
        <h2 className="flex items-center gap-2 font-display text-lg font-semibold text-ink">
          <CalendarRange className="h-5 w-5 text-clay" /> New plan
        </h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Book">
            <select className={inputCls} value={form.book_id} onChange={(e) => setForm({ ...form, book_id: Number(e.target.value) })}>
              {books.map((b) => (
                <option key={b.id} value={b.id}>{b.title}</option>
              ))}
            </select>
          </Field>
          <Field label="Minutes / day">
            <input className={inputCls} type="number" min={5} max={480} value={form.daily_minutes} onChange={(e) => setForm({ ...form, daily_minutes: Number(e.target.value) || 20 })} />
          </Field>
          <Field label="Days / week">
            <input className={inputCls} type="number" min={1} max={7} value={form.days_per_week} onChange={(e) => setForm({ ...form, days_per_week: Number(e.target.value) || 5 })} />
          </Field>
          <Field label="Pages / minute">
            <input className={inputCls} type="number" step="0.1" min={0.2} max={20} value={form.pages_per_minute} onChange={(e) => setForm({ ...form, pages_per_minute: Number(e.target.value) || 2 })} />
          </Field>
          <Field label="Target date (optional)">
            <input className={inputCls} type="date" value={form.target_date} onChange={(e) => setForm({ ...form, target_date: e.target.value })} />
          </Field>
        </div>
        <button type="button" className={`${btnPrimary} mt-4`} disabled={busy || !form.book_id} onClick={() => void generate()}>
          {busy ? "Building plan…" : "Generate plan"}
        </button>
        {books.length === 0 ? <p className="mt-2 text-sm text-inksoft">Upload a book first — plans need a finished extraction.</p> : null}
      </Card>

      {plans.length === 0 ? (
        <EmptyState title="No plans yet" body="Generate your first plan above. It will finish around the estimated date shown on the plan." />
      ) : (
        <div className="space-y-6">
          {plans.map((plan) => {
            const pct = plan.total_days ? Math.round((plan.days_completed / plan.total_days) * 100) : 0;
            return (
              <Card key={plan.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="font-display text-xl font-semibold text-ink">{plan.book_title || `Book #${plan.book_id}`}</h3>
                    <p className="mt-0.5 text-sm text-inksoft">
                      {plan.daily_minutes} min · {plan.days_per_week} days/week · {plan.pages_per_minute} pp/min ·{" "}
                      {plan.estimated_completion ? `finishes ~${plan.estimated_completion}` : "no schedule yet"}
                    </p>
                  </div>
                  <span className="rounded-full bg-parchment px-3 py-1 text-xs font-bold text-ink">{plan.status} · {pct}%</span>
                </div>
                <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-parchment">
                  <div className="h-full bg-clay transition-all" style={{ width: `${pct}%` }} />
                </div>
                <p className="mt-1.5 text-xs text-inksoft">{plan.days_completed} of {plan.total_days} days done</p>

                <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {plan.items.slice(0, 30).map((item) => {
                    const done = item.status === "done";
                    return (
                      <div key={item.id} className={`flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-sm ${done ? "border-sage/40 bg-sage/10" : "border-ink/10 bg-white"}`}>
                        <span>
                          <span className="font-medium text-ink">{item.scheduled_date}</span>
                          <span className="ml-2 text-xs text-inksoft">{Math.round(item.target_pages)} pages · {item.target_minutes}m</span>
                          {item.is_milestone ? <Flag className="ml-1 inline h-3.5 w-3.5 text-gold" /> : null}
                        </span>
                        {done ? (
                          <CheckCircle2 className="h-5 w-5 text-sage" />
                        ) : (
                          <button type="button" className="text-xs font-bold text-claydark hover:underline" onClick={() => void complete(plan.id, item.id)}>
                            Mark done
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
                {plan.items.length > 30 ? <p className="mt-2 text-xs text-inksoft">Showing first 30 days of {plan.items.length}.</p> : null}
                <button
                  type="button"
                  className={`${btnGhost} mt-4`}
                  onClick={async () => {
                    try {
                      await api.del(`/api/planner/${plan.id}`);
                      await loadPlans();
                    } catch (err) {
                      setError(errMessage(err));
                    }
                  }}
                >
                  Delete plan
                </button>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
