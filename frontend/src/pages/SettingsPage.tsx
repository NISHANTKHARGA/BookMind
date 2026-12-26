import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { errMessage } from "../lib/utils";
import { Card, ErrorBox, Field, PageHeader, Spinner, btnGhost, btnPrimary, inputCls } from "../components/ui";
import { useAuth } from "../context/AuthContext";

interface Prefs {
  theme: string;
  font_size: number;
  reading_days: number[];
  notifications_enabled: boolean;
  email_reminders: boolean;
  reminder_time: string | null;
  pages_per_minute: number;
  audio_speed: number;
}

export default function SettingsPage() {
  const { user, refresh, logout } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [profile, setProfile] = useState({ full_name: "", preferred_language: "en-IN", daily_reading_goal: 20 });
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [interests, setInterests] = useState("");

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [me, pr] = await Promise.all([
          api.get<{ full_name: string; preferred_language: string; daily_reading_goal: number; reading_interests?: string[] }>("/api/auth/me"),
          api.get<Prefs>("/api/users/me/preferences").catch(() => null),
        ]);
        if (!alive) return;
        setProfile({ full_name: me.full_name, preferred_language: me.preferred_language, daily_reading_goal: me.daily_reading_goal });
        setInterests((me.reading_interests || []).join(", "));
        setPrefs(pr);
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

  async function saveProfile() {
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      await api.patch("/api/users/me", {
        full_name: profile.full_name,
        preferred_language: profile.preferred_language,
        daily_reading_goal: profile.daily_reading_goal,
        preferred_reading_duration: profile.daily_reading_goal,
        reading_interests: interests.split(",").map((s) => s.trim()).filter(Boolean),
      });
      await refresh();
      setSaved("Profile saved.");
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function savePrefs() {
    if (!prefs) return;
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      await api.patch("/api/users/me/preferences", prefs);
      setSaved("Preferences saved.");
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Spinner label="Loading settings…" />;

  return (
    <div>
      <PageHeader title="Settings" subtitle="Your profile, reading rhythm and reminder preferences." />
      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}
      {saved ? <div className="mb-4 rounded-xl bg-parchment px-4 py-2.5 text-sm text-ink">{saved}</div> : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="font-display text-lg font-semibold text-ink">Profile</h2>
          <p className="mt-1 text-sm text-inksoft">{user?.email}</p>
          <div className="mt-4 space-y-3">
            <Field label="Full name">
              <input className={inputCls} value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Preferred language">
                <select className={inputCls} value={profile.preferred_language} onChange={(e) => setProfile({ ...profile, preferred_language: e.target.value })}>
                  <option value="en-IN">English</option>
                  <option value="hi-IN">Hindi</option>
                  <option value="bn-IN">Bengali</option>
                  <option value="ta-IN">Tamil</option>
                  <option value="te-IN">Telugu</option>
                  <option value="mr-IN">Marathi</option>
                  <option value="gu-IN">Gujarati</option>
                  <option value="kn-IN">Kannada</option>
                  <option value="ml-IN">Malayalam</option>
                  <option value="pa-IN">Punjabi</option>
                  <option value="od-IN">Odia</option>
                </select>
              </Field>
              <Field label="Daily goal (minutes)">
                <input className={inputCls} type="number" min={1} max={480} value={profile.daily_reading_goal} onChange={(e) => setProfile({ ...profile, daily_reading_goal: Number(e.target.value) || 20 })} />
              </Field>
            </div>
            <Field label="Reading interests (comma separated)">
              <input className={inputCls} value={interests} onChange={(e) => setInterests(e.target.value)} placeholder="history, poetry, science…" />
            </Field>
            <button type="button" className={btnPrimary} disabled={busy} onClick={() => void saveProfile()}>Save profile</button>
          </div>

          <div className="mt-8 border-t border-ink/10 pt-4">
            <button
              type="button"
              className={btnGhost}
              onClick={() => {
                logout();
                navigate("/login");
              }}
            >
              Sign out
            </button>
          </div>
        </Card>

        <Card>
          <h2 className="font-display text-lg font-semibold text-ink">Reading preferences</h2>
          {prefs ? (
            <div className="mt-4 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <Field label="Reader font size">
                  <input className={inputCls} type="number" min={14} max={28} value={prefs.font_size} onChange={(e) => setPrefs({ ...prefs, font_size: Number(e.target.value) || 18 })} />
                </Field>
                <Field label="Pages per minute">
                  <input className={inputCls} type="number" step="0.1" min={0.2} max={20} value={prefs.pages_per_minute} onChange={(e) => setPrefs({ ...prefs, pages_per_minute: Number(e.target.value) || 2 })} />
                </Field>
              </div>
              <Field label="Audio speed">
                <select className={inputCls} value={prefs.audio_speed} onChange={(e) => setPrefs({ ...prefs, audio_speed: Number(e.target.value) })}>
                  <option value={0.75}>0.75×</option>
                  <option value={1}>1×</option>
                  <option value={1.25}>1.25×</option>
                  <option value={1.5}>1.5×</option>
                </select>
              </Field>
              <label className="flex items-center gap-2 text-sm text-ink">
                <input type="checkbox" checked={prefs.notifications_enabled} onChange={(e) => setPrefs({ ...prefs, notifications_enabled: e.target.checked })} />
                Enable notifications
              </label>
              <label className="flex items-center gap-2 text-sm text-ink">
                <input type="checkbox" checked={prefs.email_reminders} onChange={(e) => setPrefs({ ...prefs, email_reminders: e.target.checked })} />
                Email reminders
              </label>
              <Field label="Reminder time">
                <input className={inputCls} type="time" value={prefs.reminder_time || ""} onChange={(e) => setPrefs({ ...prefs, reminder_time: e.target.value || null })} />
              </Field>
              <button type="button" className={btnPrimary} disabled={busy} onClick={() => void savePrefs()}>Save preferences</button>
            </div>
          ) : (
            <p className="mt-3 text-sm text-inksoft">Preferences could not be loaded right now.</p>
          )}
        </Card>
      </div>
    </div>
  );
}
