export interface TalkItem {
  title: string;
  category: string;
  content: string;
}

export interface SearchResult {
  nothings: string[];
  talk: TalkItem[];
  nothings_total: number;
  talk_total: number;
}

export interface MenuResult {
  categories: string[];
}

export interface RandResult {
  nothings: string[];
}

export interface TalkResult {
  talk: TalkItem[];
  total: number;
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function parse<T>(resp: Response): Promise<T> {
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new ApiError(resp.status, data?.error || `HTTP ${resp.status}`);
  }
  return data as T;
}

async function getJSON<T>(url: string): Promise<T> {
  return parse<T>(await fetch(url));
}

async function postJSON<T>(url: string, body?: unknown): Promise<T> {
  return parse<T>(
    await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  );
}

export const api = {
  menu: () => getJSON<MenuResult>("/api/menu"),
  search: (q: string) =>
    getJSON<SearchResult>("/api/search?q=" + encodeURIComponent(q)),
  rand: (count = 20) => getJSON<RandResult>(`/api/rand?count=${count}`),
  talk: (category: string) =>
    getJSON<TalkResult>("/api/talk?category=" + encodeURIComponent(category)),
  session: () => getJSON<{ authenticated: boolean }>("/api/session"),
  login: (password: string) => postJSON<{ ok: boolean }>("/api/login", { password }),
  logout: () => postJSON<{ ok: boolean }>("/api/logout"),
};
