import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Headphones, Mic, Square, Upload } from "lucide-react";
import { api, fetchAudioBlob, upload } from "../lib/api";
import type { Book, Chapter } from "../lib/api";
import { errMessage } from "../lib/utils";
import {
  Card,
  EmptyState,
  ErrorBox,
  Field,
  MockBadge,
  PageHeader,
  Spinner,
  btnGhost,
  btnPrimary,
  inputCls,
} from "../components/ui";

interface AudioRow {
  id: number;
  chapter_id: number | null;
  kind: string;
  language_code: string;
  speaker: string;
  duration_seconds: number;
  status: string;
  is_mock: boolean;
  text_preview: string;
  url: string;
  created_at: string;
}

// Bulbul voices are language-specific — each language offers its own
// verified speakers (ids from bulbul:v4-flash). Selecting a language
// resets the voice to that language's first/default speaker.
const SPEAKERS_BY_LANG: Record<string, Array<{ value: string; label: string }>> = {
  "en-IN": [
    { value: "simran_en_customer", label: "Simran (female)" },
    { value: "dev_en_conversational", label: "Dev (male)" },
    { value: "shubh_en_narration", label: "Shubh (male narration)" },
    { value: "ishita_en_stories", label: "Ishita (female, stories)" },
  ],
  "hi-IN": [
    { value: "kavya_hi_conversational", label: "Kavya (female)" },
    { value: "kabir_hi_conversational", label: "Kabir (male)" },
    { value: "rahul_hi_conversational", label: "Rahul (male)" },
  ],
  "bn-IN": [
    { value: "roopa_bn_conversational", label: "Roopa (female)" },
    { value: "arnab_bn_conversation", label: "Arnab (male)" },
  ],
  "ta-IN": [
    { value: "meenakshi_ta_narration", label: "Meenakshi (female)" },
    { value: "vijay_ta_narration", label: "Vijay (male)" },
    { value: "gokul_ta_narration", label: "Gokul (male)" },
  ],
  "te-IN": [
    { value: "kavitha_te_narration", label: "Kavitha (female)" },
    { value: "tarun_te_narration", label: "Tarun (male)" },
    { value: "lavanya_te_narration", label: "Lavanya (female)" },
  ],
  "mr-IN": [
    { value: "mrunal_mr_narration", label: "Mrunal (female)" },
    { value: "soham_mr_narration", label: "Soham (male)" },
    { value: "nilesh_mr_conversation", label: "Nilesh (male)" },
  ],
  "gu-IN": [
    { value: "pooja_gu_conversational", label: "Pooja (female)" },
    { value: "bhavik_gu_conversation", label: "Bhavik (male)" },
  ],
  "kn-IN": [
    { value: "chaitra_kn_narration", label: "Chaitra (female)" },
    { value: "prajwal_kn_narration", label: "Prajwal (male)" },
  ],
  "ml-IN": [
    { value: "anagha_ml_companion", label: "Anagha (female)" },
    { value: "midhun_ml_companion", label: "Midhun (male)" },
  ],
  "pa-IN": [
    { value: "harpreet_pa_narration", label: "Harpreet (narration)" },
    { value: "anand_pa_conversation", label: "Anand (male)" },
  ],
  "od-IN": [
    { value: "kavya_hi_conversational", label: "Kavya (Hindi voice)" },
    { value: "kabir_hi_conversational", label: "Kabir (Hindi voice)" },
  ],
};

const SPEAKERS = SPEAKERS_BY_LANG["en-IN"];

function AudioPlayer({ row }: { row: AudioRow }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const ref = useRef<HTMLAudioElement>(null);

  useEffect(() => {
    let alive = true;
    let objectUrl: string | null = null;
    fetchAudioBlob(`/api/audio/files/${row.id}`)
      .then((url) => {
        if (!alive) {
          URL.revokeObjectURL(url);
          return;
        }
        objectUrl = url;
        setSrc(url);
      })
      .catch(() => {
        if (alive) setFailed(true);
      });
    return () => {
      alive = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      ref.current?.pause();
    };
  }, [row.id]);

  async function saveProgress(completed: boolean) {
    try {
      await api.post("/api/audio/progress", {
        audio_file_id: row.id,
        position_seconds: ref.current?.currentTime ?? 0,
        playback_rate: ref.current?.playbackRate ?? 1,
        completed,
      });
    } catch {
      /* best-effort */
    }
  }

  if (failed) return <p className="text-xs text-red-700">Audio could not be loaded.</p>;
  if (!src) return <p className="text-xs text-inksoft">Loading audio…</p>;
  return (
    <div className="space-y-1">
      <audio
        ref={ref}
        controls
        src={src}
        className="w-full"
        onPause={() => void saveProgress(false)}
        onEnded={() => void saveProgress(true)}
      />
      <p className="text-[11px] text-inksoft">~{Math.max(1, Math.round(row.duration_seconds / 60))} min · your position is saved automatically</p>
    </div>
  );
}

export function AudiobooksPage() {
  const [params] = useSearchParams();
  const [books, setBooks] = useState<Book[]>([]);
  const [bookId, setBookId] = useState<number>(params.get("book") ? Number(params.get("book")) : 0);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [chapterId, setChapterId] = useState<number>(0);
  const [kind, setKind] = useState("chapter");
  const [speaker, setSpeaker] = useState(SPEAKERS[0].value);
  const [language, setLanguage] = useState("en-IN");
  const [generated, setGenerated] = useState<AudioRow[]>([]);
  const [existing, setExisting] = useState<AudioRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<"listen" | "podcast">("listen");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadExisting = useCallback(async (bid: number) => {
    if (!bid) return;
    try {
      setExisting(await api.get<AudioRow[]>(`/api/audio/book/${bid}`));
    } catch {
      setExisting([]);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const bs = await api.get<Book[]>("/api/books");
        if (!alive) return;
        setBooks(bs);
        const chosen = bookId && bs.some((b) => b.id === bookId) ? bookId : bs[0]?.id ?? 0;
        setBookId(chosen);
        if (chosen) await loadExisting(chosen);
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
    if (!bookId) return;
    let alive = true;
    api
      .get<Chapter[]>(`/api/books/${bookId}/chapters`)
      .then((chs) => {
        if (!alive) return;
        setChapters(chs);
        setChapterId(chs[0]?.id ?? 0);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [bookId]);

  async function generate() {
    if (!bookId || !chapterId) return;
    setBusy(true);
    setError(null);
    setGenerated([]);
    try {
      if (mode === "podcast") {
        const res = await api.post<AudioRow[]>("/api/audio/podcast", {
          book_id: bookId,
          chapter_id: chapterId,
          language_code: language,
          speakers: [speaker],
        });
        setGenerated(res);
      } else {
        const res = await api.post<AudioRow>("/api/audio/generate", {
          book_id: bookId,
          chapter_id: chapterId,
          language_code: language,
          speaker,
          kind,
          pace: 1.0,
        });
        setGenerated([res]);
      }
      await loadExisting(bookId);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Spinner label="Loading audiobooks…" />;

  const shown = generated.length ? generated : existing;

  return (
    <div>
      <PageHeader
        title="Audiobooks & podcasts"
        subtitle="Chapter narration or a two-host podcast in English or any Indian language — the text is translated first, then spoken by a native Bulbul voice. Identical requests are cached, never synthesised twice."
      />

      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}

      <Card className="mb-6">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Book">
            <select
              className={inputCls}
              value={bookId}
              onChange={(e) => {
                const id = Number(e.target.value);
                setBookId(id);
                setGenerated([]);
                void loadExisting(id);
              }}
            >
              {books.map((b) => (
                <option key={b.id} value={b.id}>{b.title}</option>
              ))}
            </select>
          </Field>
          <Field label="Chapter">
            <select className={inputCls} value={chapterId} onChange={(e) => setChapterId(Number(e.target.value))}>
              {chapters.map((c) => (
                <option key={c.id} value={c.id}>{c.position}. {c.title}</option>
              ))}
            </select>
          </Field>
          <Field label="Voice">
            <select className={inputCls} value={speaker} onChange={(e) => setSpeaker(e.target.value)}>
              {(SPEAKERS_BY_LANG[language] || SPEAKERS).map((s) => (
                <option key={s.value} value={s.value}>{s.label}</option>
              ))}
            </select>
          </Field>
          <Field label="Language">
            <select
              className={inputCls}
              value={language}
              onChange={(e) => {
                const next = e.target.value;
                setLanguage(next);
                const opts = SPEAKERS_BY_LANG[next];
                if (opts && opts.length > 0) setSpeaker(opts[0].value);
              }}
            >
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
          <Field label="Type">
            <select className={inputCls} value={mode} onChange={(e) => setMode(e.target.value as "listen" | "podcast")}>
              <option value="listen">Chapter narration</option>
              <option value="podcast">Two-host podcast</option>
            </select>
          </Field>
        </div>
        {mode === "listen" ? (
          <div className="mt-3 flex items-center gap-4 text-sm">
            <label className="flex items-center gap-1.5">
              <input type="radio" checked={kind === "chapter"} onChange={() => setKind("chapter")} /> Full chapter
            </label>
            <label className="flex items-center gap-1.5">
              <input type="radio" checked={kind === "summary"} onChange={() => setKind("summary")} /> AI summary narration
            </label>
          </div>
        ) : null}
        <button type="button" className={`${btnPrimary} mt-4`} disabled={busy || !bookId || !chapterId} onClick={() => void generate()}>
          <Headphones className="h-4 w-4" /> {busy ? "Generating audio…" : mode === "podcast" ? "Generate podcast" : "Generate audio"}
        </button>
        {books.length === 0 ? <p className="mt-2 text-sm text-inksoft">Upload a book first.</p> : null}
      </Card>

      {shown.length === 0 ? (
        <EmptyState title="Nothing to play yet" body="Generate chapter audio above, or pick narration for a chapter you have already prepared." />
      ) : (
        <div className="space-y-4">
          {shown.map((row) => (
            <Card key={row.id}>
              <div className="flex flex-wrap items-center gap-2">
                <p className="font-medium text-ink">
                  {row.kind === "podcast" ? "Podcast segment" : row.kind === "summary" ? "Summary narration" : "Chapter narration"}
                </p>
                <MockBadge show={row.is_mock} />
                <span className="text-xs text-inksoft">{row.language_code} · {row.speaker}</span>
              </div>
              {row.text_preview ? <p className="mt-1 line-clamp-2 text-xs italic text-inksoft">“{row.text_preview}”</p> : null}
              <div className="mt-3">
                <AudioPlayer row={row} />
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

interface VoiceRes {
  transcript: string;
  language_code?: string | null;
  answer?: string | null;
  citations: Array<{ chapter_title?: string | null; page?: number | null; snippet: string }>;
  is_mock: boolean;
}

export function VoicePage() {
  const [params] = useSearchParams();
  const [books, setBooks] = useState<Book[]>([]);
  const [bookId, setBookId] = useState<number>(params.get("book") ? Number(params.get("book")) : 0);
  const [result, setResult] = useState<VoiceRes | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  useEffect(() => {
    api
      .get<Book[]>("/api/books")
      .then((bs) => {
        setBooks(bs);
        if (!bookId && bs[0]) setBookId(bs[0].id);
      })
      .catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function askWithBlob(blob: Blob, filename: string) {
    if (!bookId) {
      setError("Choose a book first.");
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const form = new FormData();
      form.append("book_id", String(bookId));
      form.append("file", blob, filename);
      const res = await upload<VoiceRes>("/api/audio/voice-ask", form);
      setResult(res);
    } catch (err) {
      setError(errMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggleRecord() {
    if (recording) {
      recorderRef.current?.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setRecording(false);
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        void askWithBlob(blob, "voice-question.webm");
      };
      recorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      setError("Microphone access was denied. You can upload an audio file instead (keep it under 30 seconds).");
    }
  }

  return (
    <div>
      <PageHeader
        title="Talk to your book"
        subtitle="Record a question (Sarvam Saaras transcribes it), or upload a short audio clip. The answer is grounded in your book with citations."
      />
      {error ? <div className="mb-4"><ErrorBox message={error} /></div> : null}

      <Card className="mb-6">
        <div className="flex flex-wrap items-end gap-4">
          <Field label="Book">
            <select className={`${inputCls} w-72`} value={bookId} onChange={(e) => setBookId(Number(e.target.value))}>
              {books.map((b) => (
                <option key={b.id} value={b.id}>{b.title}</option>
              ))}
            </select>
          </Field>
          <button type="button" className={recording ? btnPrimary : btnPrimary} disabled={busy} onClick={() => void toggleRecord()}>
            {recording ? <><Square className="h-4 w-4" /> Stop & ask</> : <><Mic className="h-4 w-4" /> Record question</>}
          </button>
          <label className={btnGhost}>
            <Upload className="h-4 w-4" /> Upload audio
            <input
              type="file"
              accept="audio/*,.webm,.wav,.mp3,.m4a"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void askWithBlob(f, f.name);
                e.target.value = "";
              }}
            />
          </label>
        </div>
        <p className="mt-3 text-xs text-inksoft">
          {recording ? "Recording… tap Stop & ask when finished (max 30 seconds per Sarvam limits)." : "Tip: ask one clear question, e.g. “What does the author say about forgiveness?”"}
        </p>
        {books.length === 0 ? <p className="mt-2 text-sm text-inksoft">Upload a book first.</p> : null}
      </Card>

      {busy ? <Spinner label="Transcribing and searching your book…" /> : null}
      {result ? (
        <Card>
          <div className="flex items-center gap-2">
            <h2 className="font-display text-lg font-semibold text-ink">You asked</h2>
            <MockBadge show={result.is_mock} />
          </div>
          <p className="mt-1 font-medium text-ink">“{result.transcript}”</p>
          {result.language_code ? <p className="text-xs text-inksoft">Detected language: {result.language_code}</p> : null}
          <h3 className="mt-4 font-display text-lg font-semibold text-ink">BookMind answer</h3>
          <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-inksoft">{result.answer || "No answer was produced."}</p>
          {(result.citations || []).length > 0 ? (
            <div className="mt-3 space-y-1.5">
              {result.citations.map((c, i) => (
                <p key={i} className="rounded-lg bg-parchment px-3 py-2 text-xs text-inksoft">
                  <span className="font-bold text-claydark">[{i + 1}] {c.chapter_title || "Chapter"}{c.page ? ` · p. ${c.page}` : ""}</span>
                  <span className="mt-0.5 block">“{c.snippet}”</span>
                </p>
              ))}
            </div>
          ) : null}
        </Card>
      ) : null}
    </div>
  );
}
