import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { BookOpen } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { errMessage } from "../lib/utils";
import { btnPrimary, ErrorBox, Field, inputCls } from "../components/ui";

function AuthShell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: React.ReactNode; footer: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-cream px-4 py-10">
      <div className="w-full max-w-md rounded-3xl border border-ink/10 bg-white p-8 shadow-lift">
        <Link to="/" className="mb-6 flex items-center gap-2 text-ink">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-ink font-display text-lg font-bold text-cream">B</span>
          <span className="font-display text-xl font-semibold">BookMind</span>
          <BookOpen className="h-4 w-4 text-clay" />
        </Link>
        <h1 className="font-display text-3xl font-semibold text-ink">{title}</h1>
        <p className="mt-1 text-sm text-inksoft">{subtitle}</p>
        <div className="mt-6">{children}</div>
        <div className="mt-6 text-center text-sm text-inksoft">{footer}</div>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
      navigate("/dashboard");
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Welcome back"
      subtitle="Sign in to continue your reading."
      footer={<>New to BookMind? <Link className="font-semibold text-claydark" to="/register">Create an account</Link></>}
    >
      <form onSubmit={onSubmit} className="space-y-4">
        {error ? <ErrorBox message={error} /> : null}
        <Field label="Email">
          <input className={inputCls} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
        </Field>
        <Field label="Password">
          <input className={inputCls} type="password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
        </Field>
        <div className="text-right">
          <Link to="/forgot-password" className="text-xs font-semibold text-claydark hover:underline">Forgot password?</Link>
        </div>
        <button className={`${btnPrimary} w-full`} disabled={busy} type="submit">
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <div className="mt-5 rounded-2xl border border-clay/30 bg-parchment/70 px-4 py-3 text-sm">
        <p className="font-semibold text-ink">Demo account for judges</p>
        <p className="mt-1 text-inksoft">
          Email: <code className="font-semibold text-ink">bookmind.demo@example.com</code>
          <br />
          Password: <code className="font-semibold text-ink">DemoBook123!</code>
        </p>
        <button
          type="button"
          className="mt-2 text-xs font-bold text-claydark hover:underline"
          onClick={() => {
            setEmail("bookmind.demo@example.com");
            setPassword("DemoBook123!");
          }}
        >
          Use demo credentials
        </button>
      </div>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", preferred_language: "en-IN", daily_reading_goal: 20 });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form);
      navigate("/dashboard");
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Start your library"
      subtitle="Create an account — your books, plans and reviews stay private to you."
      footer={<>Already have an account? <Link className="font-semibold text-claydark" to="/login">Sign in</Link></>}
    >
      <form onSubmit={onSubmit} className="space-y-4">
        {error ? <ErrorBox message={error} /> : null}
        <Field label="Full name">
          <input className={inputCls} required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="Your name" />
        </Field>
        <Field label="Email">
          <input className={inputCls} type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="you@example.com" />
        </Field>
        <Field label="Password (8+ characters)">
          <input className={inputCls} type="password" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="••••••••" />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Language">
            <select className={inputCls} value={form.preferred_language} onChange={(e) => setForm({ ...form, preferred_language: e.target.value })}>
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
          <Field label="Daily goal (min)">
            <input className={inputCls} type="number" min={1} max={480} value={form.daily_reading_goal} onChange={(e) => setForm({ ...form, daily_reading_goal: Number(e.target.value) || 20 })} />
          </Field>
        </div>
        <button className={`${btnPrimary} w-full`} disabled={busy} type="submit">
          {busy ? "Creating account…" : "Create account"}
        </button>
      </form>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [devToken, setDevToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ message?: string; dev_reset_token?: string }>("/api/auth/password/forgot", { email: email.trim() });
      setMessage(res.message || "If that email is registered, a reset link has been sent.");
      setDevToken(res.dev_reset_token || null);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Reset password"
      subtitle="Enter your account email and we'll prepare a reset link."
      footer={<Link className="font-semibold text-claydark" to="/login">Back to sign in</Link>}
    >
      <form onSubmit={onSubmit} className="space-y-4">
        {error ? <ErrorBox message={error} /> : null}
        {message ? <div className="rounded-xl bg-parchment px-4 py-3 text-sm text-ink">{message}</div> : null}
        {devToken ? (
          <div className="rounded-xl bg-yellow-50 px-4 py-3 text-sm text-yellow-900">
            Development mode — reset token: <code className="break-all font-semibold">{devToken}</code>{" "}
            <Link className="font-semibold underline" to={`/reset-password?token=${encodeURIComponent(devToken)}`}>Use it now</Link>
          </div>
        ) : null}
        <Field label="Email">
          <input className={inputCls} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
        </Field>
        <button className={`${btnPrimary} w-full`} disabled={busy} type="submit">
          {busy ? "Sending…" : "Send reset link"}
        </button>
      </form>
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [token, setToken] = useState(params.get("token") || "");
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/auth/password/reset", { token: token.trim(), password });
      setDone(true);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Choose a new password"
      subtitle="Paste your reset token (or use the link from your email) and set a new password."
      footer={<Link className="font-semibold text-claydark" to="/login">Back to sign in</Link>}
    >
      {done ? (
        <div className="space-y-4">
          <div className="rounded-xl bg-parchment px-4 py-3 text-sm text-ink">Password updated. You can now sign in.</div>
          <button className={`${btnPrimary} w-full`} onClick={() => navigate("/login")} type="button">Go to sign in</button>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          {error ? <ErrorBox message={error} /> : null}
          <Field label="Reset token">
            <input className={inputCls} required value={token} onChange={(e) => setToken(e.target.value)} placeholder="Token from reset email" />
          </Field>
          <Field label="New password (8+ characters)">
            <input className={inputCls} type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
          </Field>
          <button className={`${btnPrimary} w-full`} disabled={busy} type="submit">
            {busy ? "Updating…" : "Update password"}
          </button>
        </form>
      )}
    </AuthShell>
  );
}
