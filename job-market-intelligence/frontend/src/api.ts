export type Role = "candidate" | "recruiter" | "admin";

export interface User {
  id: string;
  email: string;
  role: Role;
  active: boolean;
}

export interface Offer {
  id: string;
  title: string;
  company: string;
  city: string;
  region: string;
  sector: string;
  contract_type: string;
  salary_min_mad: number | null;
  salary_max_mad: number | null;
  experience_years: number | null;
  education_level: string;
  languages: string[];
  skills: string[];
  required_skills: string[];
  optional_skills: string[];
  description: string;
  publication_date: string;
  application_deadline?: string;
  source?: string;
  data_quality?: "real" | "fallback" | "unverified";
  url?: string;
  can_apply?: boolean;
  application_mode?: "platform" | "external";
}

export interface CandidateProfile {
  id?: string;
  city: string;
  region: string;
  role: string;
  experience_years: number;
  education_level: string;
  languages: string[];
  skills: string[];
  summary?: string;
  status?: string;
}

export interface ExtractedCandidateProfile {
  city?: string;
  region?: string;
  role?: string;
  experience_years?: number;
  education_level?: string;
  languages?: string[];
  skills?: string[];
  summary?: string;
}

export interface MatchResult {
  offer_id: string;
  candidate_id: string;
  score: number;
  coverage: number;
  criteria: Record<string, { score: number; weight: number; contribution: number }>;
  similarity_method: string;
  skills_in_common: string[];
  missing_required_skills: string[];
  missing_optional_skills: string[];
}

export interface CandidateResult extends CandidateProfile {
  id: string;
  role: string;
}

export interface Application {
  id: string;
  offer_id: string;
  candidate_id: string;
  candidate_email?: string;
  cv_filename: string;
  status: string;
  created_at: string;
  candidate?: CandidateProfile;
  offer?: { id: string; title: string; company: string } | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export interface OfferSourceRefreshStatus {
  status: "updated" | "stale" | "unavailable";
  offers: number;
  retained: number;
  error?: string | null;
}

export interface OfferRefreshStatus {
  status: "idle" | "running" | "complete" | "partial" | "failed";
  started_at?: string | null;
  finished_at?: string | null;
  total_offers: number;
  sources: Record<string, OfferSourceRefreshStatus>;
  error?: string | null;
}

export interface DashboardSummary {
  market: {
    offers_count: number;
    top_skills: [string, number][];
    by_sector: Record<string, number>;
    by_region: Record<string, number>;
    salary_mad: { count: number; mean: number | null; median: number | null };
  };
  forecast: {
    history_months?: string[];
    forecast?: { skill: string; forecast: Record<string, number>; trend: string }[];
    limitation?: string | null;
  };
  clusters: { cluster: number; size: number; dominant_terms: string[] }[];
  model_evaluation: {
    classification: Record<string, { f1_macro_mean: number; f1_macro_std: number }>;
    salary_regression: { cv_mae_mad?: number; training_r2?: number };
  };
}

export interface ApiError extends Error {
  status?: number;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
const TOKEN_KEY = "jmi_access_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function saveToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch {
    const error = new Error(
      "Impossible de joindre l’API. Vérifiez que le backend est démarré et accessible.",
    ) as ApiError;
    throw error;
  }

  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null) as
    | { detail?: string | { msg?: string }[] }
    | T
    | null;
  if (!response.ok) {
    const detail = payload && typeof payload === "object" && "detail" in payload
      ? payload.detail
      : null;
    const message = typeof detail === "string"
      ? detail
      : Array.isArray(detail)
        ? detail.map((item) => item.msg).filter(Boolean).join(", ")
        : `Erreur API (${response.status})`;
    const error = new Error(message) as ApiError;
    error.status = response.status;
    if (response.status === 401) saveToken(null);
    throw error;
  }
  return payload as T;
}

export async function login(email: string, password: string): Promise<User> {
  const token = await apiRequest<{ access_token: string }>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  saveToken(token.access_token);
  return apiRequest<User>("/api/v1/auth/me");
}

export function logout(): void {
  saveToken(null);
}

export async function downloadCv(applicationId: string, filename: string): Promise<void> {
  const token = getToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE}/api/v1/recruiter/applications/${encodeURIComponent(applicationId)}/cv`,
      { headers },
    );
  } catch {
    throw new Error("Impossible de joindre l’API pour télécharger le CV.");
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(payload?.detail ?? `Erreur API (${response.status})`);
  }
  const objectUrl = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(objectUrl);
}

export function formatMoney(value: number | null | undefined): string {
  if (value == null) return "Non communiqué";
  return new Intl.NumberFormat("fr-MA", {
    style: "currency",
    currency: "MAD",
    maximumFractionDigits: 0,
  }).format(value);
}

export function formatRole(role: Role): string {
  const labels: Record<Role, string> = {
    candidate: "Candidat",
    recruiter: "Recruteur",
    admin: "Administrateur",
  };
  return labels[role];
}
