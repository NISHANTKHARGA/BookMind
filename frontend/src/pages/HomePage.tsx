import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  BarChart3,
  Headphones,
  Languages,
  Layers,
  MessageSquareText,
  Mic,
  Network,
  Sparkles,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { btnGhost, btnPrimary } from "../components/ui";

const FEATURES = [
  { icon: MessageSquareText, title: "Ask the book anything", body: "Grounded AI answers with chapter and page citations — never invented." },
  { icon: Headphones, title: "Listen anywhere", body: "Chapter narration and two-host podcasts in Indian languages via Sarvam Bulbul." },
  { icon: Layers, title: "Remember what you read", body: "AI flashcards scheduled with spaced repetition, plus quizzes that find weak spots." },
  { icon: Network, title: "See ideas connect", body: "A living knowledge map of concepts and how they relate inside each book." },
  { icon: Mic, title: "Talk to your book", body: "Ask questions out loud in your language — Sarvam speech-to-text transcribes you." },
  { icon: Languages, title: "Read in your language", body: "Translate any passage instantly with Sarvam Mayura, right inside the reader." },
  { icon: Sparkles, title: "A plan that adapts", body: "Reading plans matched to your minutes per day, pace and deadline." },
  { icon: BarChart3, title: "Honest analytics", body: "Streaks, minutes and progress computed from your real reading sessions." },
];

export default function HomePage() {
  const { user } = useAuth();
  return (
    <div className="min-h-screen bg-cream">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-ink font-display text-xl font-bold text-cream">B</div>
          <span className="font-display text-2xl font-semibold text-ink">BookMind</span>
        </div>
        <nav className="flex items-center gap-3">
          {user ? (
            <Link to="/dashboard" className={btnPrimary}>Open dashboard</Link>
          ) : (
            <>
              <Link to="/login" className={btnGhost}>Sign in</Link>
              <Link to="/register" className={btnPrimary}>Start reading</Link>
            </>
          )}
        </nav>
      </header>

      <main className="mx-auto max-w-6xl px-5 pb-20">
        <section className="grid items-center gap-10 py-14 lg:grid-cols-2">
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}>
            <p className="text-xs font-bold uppercase tracking-[0.22em] text-clay">AI reading companion</p>
            <h1 className="mt-4 font-display text-5xl font-semibold leading-[1.05] text-ink sm:text-6xl">
              Turn every book into a conversation.
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-inksoft">
              Upload a PDF or EPUB. BookMind reads it with you — answering questions with real
              citations, narrating chapters aloud, quizzing you, and scheduling reviews so the
              ideas actually stay with you.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to={user ? "/dashboard" : "/register"} className={btnPrimary}>
                {user ? "Continue reading" : "Create free account"}
              </Link>
              <Link to={user ? "/library" : "/login"} className={btnGhost}>
                Open your library
              </Link>
            </div>
            <p className="mt-4 text-xs text-inksoft">
              Powered by Sarvam AI — 105B chat, Bulbul text-to-speech, Saaras speech-to-text,
              Mayura translation and EmbeddingGemma retrieval.
            </p>
            <p className="mt-2 text-xs text-inksoft">
              Judges: try the seeded demo account on the{" "}
              <Link to="/login" className="font-semibold text-claydark hover:underline">sign-in page</Link>{" "}
              — no registration needed.
            </p>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, rotate: 2, y: 20 }}
            animate={{ opacity: 1, rotate: 0, y: 0 }}
            transition={{ duration: 0.6, delay: 0.15 }}
            className="rounded-3xl border border-ink/10 bg-white p-7 shadow-lift"
          >
            <p className="font-display text-lg font-semibold text-ink">“Why does the author return to the river metaphor?”</p>
            <div className="mt-4 space-y-3 text-sm leading-relaxed text-inksoft">
              <p>
                The river appears in chapters 1, 4 and 9 to mark the protagonist’s changing
                relationship with home… <span className="font-semibold text-claydark">[1]</span>{" "}
                <span className="font-semibold text-claydark">[2]</span>
              </p>
              <div className="rounded-xl bg-parchment px-4 py-3 text-xs">
                <span className="font-semibold text-ink">Cited passage — Chapter 4, p. 112:</span>{" "}
                “The river kept its own counsel, and the village learned to listen…”
              </div>
            </div>
          </motion.div>
        </section>

        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f, i) => (
            <motion.div
              key={f.title}
              initial={{ opacity: 0, y: 14 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.05 }}
              className="rounded-2xl border border-ink/10 bg-white/80 p-5 shadow-card"
            >
              <f.icon className="h-6 w-6 text-clay" />
              <h3 className="mt-3 font-display text-lg font-semibold text-ink">{f.title}</h3>
              <p className="mt-1 text-sm leading-relaxed text-inksoft">{f.body}</p>
            </motion.div>
          ))}
        </section>
      </main>
    </div>
  );
}
