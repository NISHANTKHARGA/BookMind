const _env = (import.meta as unknown as { env?: Record<string, string | boolean> }).env;
// Production builds talk to the same origin (frontend + API on one Vercel
// deployment); local dev talks to the FastAPI server on :8000.
const API_BASE: string =
  (_env?.VITE_API_URL as string) || (_env?.PROD ? "" : "http://localhost:8000");

const TOKEN_KEY = "bookmind_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (data && typeof data === "object") {
      if (typeof data.detail === "string") return data.detail;
      if (Array.isArray(data.detail))
        return data.detail.map((d: { msg?: string }) => d?.msg || JSON.stringify(d)).join("; ");
      if (typeof data.message === "string") return data.message;
    }
    return `Request failed (${res.status})`;
  } catch {
    return `Request failed (${res.status})`;
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: {
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function upload<T>(path: string, form: FormData): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: form,
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return (await res.json()) as T;
}

export async function fetchAudioBlob(objectPath: string): Promise<string> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${objectPath}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body ?? {}),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body ?? {}),
  del: <T>(path: string) => request<T>("DELETE", path),
};

export interface User {
  id: number;
  email: string;
  full_name: string;
  preferred_language: string;
  daily_reading_goal: number;
  preferred_reading_duration: number;
  reading_interests: string[];
  profile_picture: string | null;
  created_at: string;
}

export interface Book {
  id: number;
  title: string;
  author: string | null;
  description?: string | null;
  language: string;
  category: string | null;
  cover_url: string | null;
  file_type: string | null;
  page_count: number | null;
  status: string;
  processing_stage: string | null;
  error_message: string | null;
  is_favorite: boolean;
  is_archived: boolean;
  collection: string | null;
  created_at: string;
  updated_at?: string | null;
  chapter_count?: number;
  progress_percent?: number;
}

export interface Chapter {
  id: number;
  position: number;
  title: string;
  page_start: number | null;
  page_end: number | null;
  char_count: number;
  content?: string;
}
