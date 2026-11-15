import { request, SESSION_KEY } from "./client";

export type Account = { id: string; email: string; retention_days: 7 | 30 | 90 };
export type ColumnMapping = Partial<Record<keyof CandidateRecord, string>>;
export type UploadPreview = { columns: string[]; rows: string[][]; row_count: number; mapping: ColumnMapping };

export type CandidateRecord = {
  id: string;
  name: string;
  role: string;
  company: string;
  location: string;
  years_experience: number | null;
  skills: string[];
  summary: string;
  open_to_work: boolean | null;
  github_activity: number | null;
  response_time_hours: number | null;
};

export type Dataset = {
  filename: string;
  revision: string;
  expires_at: string;
  candidates: CandidateRecord[];
  top_skills: [string, number][];
  top_roles: [string, number][];
};

export type Ranking = {
  criteria: string[];
  required_skills: string[];
  results: { id: string; matched_skills: string[]; missing_required_skills: string[]; score: number }[];
};

const LEGACY_KEY = "skillorbit-workspace-token";

export function clearSession() {
  sessionStorage.removeItem(SESSION_KEY);
}

function workspaceHeaders(): Record<string, string> {
  return { Authorization: `Bearer ${sessionStorage.getItem(SESSION_KEY) ?? ""}` };
}

export async function authenticate(mode: "register" | "login", email: string, password: string) {
  const previous = mode === "register" ? localStorage.getItem(LEGACY_KEY) : null;
  const { token } = await request<{ token: string }>(`/account/${mode}`, {
    method: "POST",
    body: JSON.stringify({
      email,
      password,
      ...(previous && /^[a-f0-9]{64}$/.test(previous) ? { previous_workspace_token: previous } : {}),
    }),
  });
  sessionStorage.setItem(SESSION_KEY, token);
  if (mode === "register") localStorage.removeItem(LEGACY_KEY);
  return loadAccount();
}

export async function loadAccount() {
  if (!sessionStorage.getItem(SESSION_KEY)) return null;
  return request<Account>("/account/me", { headers: workspaceHeaders() });
}

export async function signOut() {
  await request("/account/logout", { method: "POST", headers: workspaceHeaders() });
  clearSession();
}

export function setRetention(days: Account["retention_days"]) {
  return request<Account>("/account/retention", {
    method: "PUT",
    headers: { ...workspaceHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ retention_days: days }),
  });
}

export async function loadDataset() {
  return request<Dataset | null>("/workspace/dataset", { headers: workspaceHeaders() });
}

export function previewDataset(file: File) {
  return request<UploadPreview>(`/workspace/preview?filename=${encodeURIComponent(file.name)}`, {
    method: "POST",
    headers: { ...workspaceHeaders(), "Content-Type": "application/octet-stream" },
    body: file,
  });
}

export async function uploadDataset(file: File, mapping: ColumnMapping) {
  return request<Dataset>(`/workspace/dataset?filename=${encodeURIComponent(file.name)}`, {
    method: "PUT",
    headers: {
      ...workspaceHeaders(),
      "Content-Type": "application/octet-stream",
      "X-Column-Mapping": encodeURIComponent(JSON.stringify(mapping)),
    },
    body: file,
  });
}

export async function deleteDataset() {
  await request<{ deleted: boolean }>("/workspace/dataset", { method: "DELETE", headers: workspaceHeaders() });
}

export async function rankDataset(revision: string, jobDescription: string, requiredSkills: string, preferredSkills: string) {
  return request<Ranking>("/workspace/rank", {
    method: "POST",
    headers: { ...workspaceHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ revision, job_description: jobDescription, required_skills: requiredSkills, preferred_skills: preferredSkills }),
  });
}
