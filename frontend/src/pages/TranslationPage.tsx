import { useEffect, useState } from "react";
import { ArrowRightLeft, ClipboardCopy, Check } from "lucide-react";
import { api } from "../lib/api";
import { errMessage } from "../lib/utils";
import { Card, ErrorBox, Field, MockBadge, PageHeader, btnGhost, btnPrimary, inputCls } from "../components/ui";

interface Lang { code: string; name: string }
interface TranslateRes { translated_text: string; source_language_code?: string | null; target_language_code?: string | null; is_mock: boolean }

export default function TranslationPage() {
  const [languages, setLanguages] = useState<Lang[]>([
    { code: "en-IN", name: "English" },
    { code: "hi-IN", name: "Hindi" },
  ]);
  const [text, setText] = useState("");
  const [source, setSource] = useState("auto");
  const [target, setTarget] = useState("hi-IN");
  const [mode, setMode] = useState("formal");
  const [result, setResult] = useState<TranslateRes | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api
      .get<{ languages: Lang[] }>("/api/translate/languages")
      .then((r) => setLanguages(r.languages))
      .catch(() => undefined);
  }, []);

  async function translate() {
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.post<TranslateRes>("/api/translate", {
        text,
        source_language_code: source,
        target_language_code: target,
        mode,
      });
      setResult(res);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function swap() {
    if (source === "auto") return;
    setSource(target);
    setTarget(source);
    if (result?.translated_text) setText(result.translated_text);
  }

  async function copyResult() {
    if (!result?.translated_text) return;
    try {
      await navigator.clipboard.writeText(result.translated_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard unavailable */
    }
  }

  return (
    <div>
      <PageHeader
        title="Translation studio"
        subtitle="Translate passages with Sarvam Mayura. Long text is chunked automatically under the API limit. You can also translate selections directly in the reader."
      />
      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}

      <Card>
        <div className="grid items-end gap-3 sm:grid-cols-[1fr_auto_1fr_auto]">
          <Field label="From">
            <select className={inputCls} value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="auto">Auto-detect</option>
              {languages.map((l) => (
                <option key={l.code} value={l.code}>{l.name}</option>
              ))}
            </select>
          </Field>
          <button type="button" className={btnGhost} title="Swap languages" onClick={swap} disabled={source === "auto"}>
            <ArrowRightLeft className="h-4 w-4" />
          </button>
          <Field label="To">
            <select className={inputCls} value={target} onChange={(e) => setTarget(e.target.value)}>
              {languages.map((l) => (
                <option key={l.code} value={l.code}>{l.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Style">
            <select className={inputCls} value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="formal">Formal</option>
              <option value="modern-colloquial">Modern colloquial</option>
              <option value="classic-colloquial">Classic colloquial</option>
              <option value="code-mixed">Code-mixed</option>
            </select>
          </Field>
        </div>

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-inksoft">Your text ({text.length} chars)</label>
            <textarea className={`${inputCls} min-h-44`} value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste a passage to translate…" />
          </div>
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-inksoft">Translation</span>
              {result ? (
                <button type="button" className="inline-flex items-center gap-1 text-xs font-semibold text-claydark hover:underline" onClick={() => void copyResult()}>
                  {copied ? <Check className="h-3.5 w-3.5" /> : <ClipboardCopy className="h-3.5 w-3.5" />} {copied ? "Copied" : "Copy"}
                </button>
              ) : null}
            </div>
            <div className="min-h-44 rounded-xl border border-ink/15 bg-parchment/60 px-3.5 py-2.5 text-sm leading-relaxed text-ink">
              {busy ? <span className="text-inksoft">Translating…</span> : result ? (
                <>
                  <MockBadge show={result.is_mock} />
                  <p className="mt-1 whitespace-pre-wrap">{result.translated_text}</p>
                  {result.source_language_code ? <p className="mt-3 text-[11px] text-inksoft">Detected source: {result.source_language_code}</p> : null}
                </>
              ) : (
                <span className="text-inksoft/70">Your translation will appear here.</span>
              )}
            </div>
          </div>
        </div>

        <button type="button" className={`${btnPrimary} mt-4`} disabled={busy || !text.trim()} onClick={() => void translate()}>
          {busy ? "Translating…" : "Translate"}
        </button>
      </Card>
    </div>
  );
}
