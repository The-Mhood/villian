export type LocalProject = {
  id: string;
  title: string;
  schema_version: number;
  created_at: string;
  updated_at: string;
  assets: Record<string, unknown>[];
  edit_state: Record<string, unknown>;
  references: Record<string, unknown>[];
};
const API_BASE = process.env.NEXT_PUBLIC_VILLIAN_API ?? 'http://127.0.0.1:8000';
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } });
  if (!response.ok) {
    const detail = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(detail?.detail ?? `Local API request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export const localProjects = {
  list: () => request<LocalProject[]>('/api/projects'),
  create: (title: string) => request<LocalProject>('/api/projects', { method: 'POST', body: JSON.stringify({ title }) }),
  get: (id: string) => request<LocalProject>(`/api/projects/${encodeURIComponent(id)}`),
  update: (id: string, patch: Partial<Pick<LocalProject, 'title' | 'assets' | 'edit_state' | 'references'>>) => request<LocalProject>(`/api/projects/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(patch) }),
  delete: (id: string) => request<void>(`/api/projects/${encodeURIComponent(id)}`, { method: 'DELETE' }),
};
