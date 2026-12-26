import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { useAuth } from "./context/AuthContext";
import HomePage from "./pages/HomePage";
import {
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
} from "./pages/AuthPages";
import DashboardPage from "./pages/DashboardPage";
import { BookDetailPage, LibraryPage } from "./pages/LibraryPages";
import ReaderPage from "./pages/ReaderPage";
import ChatPage from "./pages/ChatPage";
import PlannerPage from "./pages/PlannerPage";
import { AudiobooksPage, VoicePage } from "./pages/AudioPages";
import TranslationPage from "./pages/TranslationPage";
import { FlashcardsPage, QuizPage } from "./pages/LearnPages";
import KnowledgePage from "./pages/KnowledgePage";
import AnalyticsPage from "./pages/AnalyticsPage";
import SettingsPage from "./pages/SettingsPage";
import NotificationsPage from "./pages/NotificationsPage";

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <Spinner label="Restoring your session…" />;
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/library" element={<LibraryPage />} />
        <Route path="/books/:bookId" element={<BookDetailPage />} />
        <Route path="/read/:bookId" element={<ReaderPage />} />
        <Route path="/read/:bookId/:chapterId" element={<ReaderPage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/planner" element={<PlannerPage />} />
        <Route path="/audiobooks" element={<AudiobooksPage />} />
        <Route path="/voice" element={<VoicePage />} />
        <Route path="/translate" element={<TranslationPage />} />
        <Route path="/quiz" element={<QuizPage />} />
        <Route path="/flashcards" element={<FlashcardsPage />} />
        <Route path="/knowledge" element={<KnowledgePage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
