import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Bell,
  BookOpen,
  CalendarRange,
  Headphones,
  Home,
  Languages,
  Layers,
  LibraryBig,
  LogOut,
  MessageSquareText,
  Mic,
  Network,
  Settings,
  Sparkles,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { cn } from "../lib/utils";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: Home },
  { to: "/library", label: "Library", icon: LibraryBig },
  { to: "/planner", label: "Planner", icon: CalendarRange },
  { to: "/chat", label: "AI Chat", icon: MessageSquareText },
  { to: "/audiobooks", label: "Audiobooks", icon: Headphones },
  { to: "/voice", label: "Voice", icon: Mic },
  { to: "/translate", label: "Translation", icon: Languages },
  { to: "/quiz", label: "Quizzes", icon: Sparkles },
  { to: "/flashcards", label: "Flashcards", icon: Layers },
  { to: "/knowledge", label: "Knowledge Map", icon: Network },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    let alive = true;
    api
      .get<{ count: number }>("/api/notifications/unread-count")
      .then((r) => {
        if (alive) setUnread(r.count);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  const linkCls = ({ isActive }: { isActive: boolean }) =>
    cn(
      "flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition",
      isActive ? "bg-ink text-cream shadow-card" : "text-inksoft hover:bg-parchment hover:text-ink"
    );

  return (
    <div className="min-h-screen bg-cream lg:grid lg:grid-cols-[272px_1fr]">
      <aside className="sticky top-0 z-20 border-b border-ink/10 bg-cream/90 backdrop-blur lg:h-screen lg:border-b-0 lg:border-r">
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-ink font-display text-xl font-bold text-cream">
            B
          </div>
          <div>
            <p className="font-display text-xl font-semibold leading-none text-ink">BookMind</p>
            <p className="mt-1 flex items-center gap-1 text-[11px] font-medium uppercase tracking-widest text-clay">
              <BookOpen className="h-3 w-3" /> Read deeper
            </p>
          </div>
        </div>

        <nav className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col lg:overflow-visible lg:px-4">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} className={linkCls}>
              <item.icon className="h-4.5 w-4.5 shrink-0" />
              <span className="whitespace-nowrap">{item.label}</span>
            </NavLink>
          ))}
          <NavLink to="/notifications" className={linkCls}>
            <Bell className="h-4.5 w-4.5 shrink-0" />
            <span className="whitespace-nowrap">Notifications</span>
            {unread > 0 ? (
              <span className="ml-auto rounded-full bg-clay px-2 py-0.5 text-[11px] font-bold text-white">
                {unread}
              </span>
            ) : null}
          </NavLink>
        </nav>

        <div className="hidden px-4 pb-5 lg:mt-auto lg:block">
          <div className="rounded-2xl bg-parchment p-4">
            <p className="text-sm font-semibold text-ink">{user?.full_name || "Reader"}</p>
            <p className="truncate text-xs text-inksoft">{user?.email}</p>
            <button
              type="button"
              onClick={() => {
                logout();
                navigate("/login");
              }}
              className="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-claydark hover:underline"
            >
              <LogOut className="h-3.5 w-3.5" /> Sign out
            </button>
          </div>
        </div>
      </aside>

      <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 lg:px-10 lg:py-10">
        <Outlet />
      </main>
    </div>
  );
}
