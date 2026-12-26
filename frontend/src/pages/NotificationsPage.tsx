import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { errMessage, formatDate } from "../lib/utils";
import { Card, EmptyState, ErrorBox, PageHeader, Spinner, btnGhost } from "../components/ui";

interface NotificationRow {
  id: number;
  kind: string;
  title: string;
  body: string | null;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export default function NotificationsPage() {
  const [rows, setRows] = useState<NotificationRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await api.get<NotificationRow[]>("/api/notifications?limit=100"));
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function act(fn: () => Promise<unknown>) {
    try {
      await fn();
      await load();
    } catch (err) {
      setError(errMessage(err));
    }
  }

  if (loading) return <Spinner label="Loading notifications…" />;

  return (
    <div>
      <PageHeader title="Notifications" subtitle="Reading reminders, revision dues and plan updates.">
        <button type="button" className={btnGhost} onClick={() => void act(() => api.post("/api/notifications/read-all"))}>
          <CheckCheck className="h-4 w-4" /> Mark all read
        </button>
      </PageHeader>

      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}
      {rows.length === 0 ? (
        <EmptyState title="All caught up" body="No notifications yet. Streak reminders and revision prompts will show up here." />
      ) : (
        <div className="space-y-3">
          {rows.map((n) => (
            <Card key={n.id} className={n.is_read ? "opacity-70" : "border-clay/40"}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="flex items-center gap-2 font-medium text-ink">
                    <Bell className={`h-4 w-4 ${n.is_read ? "text-inksoft" : "text-clay"}`} />
                    {n.title}
                    {!n.is_read ? <span className="rounded-full bg-clay px-2 py-0.5 text-[10px] font-bold text-white">NEW</span> : null}
                  </p>
                  {n.body ? <p className="mt-1 text-sm text-inksoft">{n.body}</p> : null}
                  <p className="mt-1 text-[11px] uppercase tracking-wide text-inksoft">{n.kind} · {formatDate(n.created_at)}</p>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  {!n.is_read ? (
                    <button type="button" className="text-xs font-bold text-claydark hover:underline" onClick={() => void act(() => api.post(`/api/notifications/${n.id}/read`))}>
                      Mark read
                    </button>
                  ) : null}
                  <button
                    type="button"
                    title="Delete"
                    className="rounded-full p-1.5 text-inksoft hover:bg-red-50 hover:text-red-700"
                    onClick={() => void act(() => api.del(`/api/notifications/${n.id}`))}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
