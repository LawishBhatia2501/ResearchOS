export type Workspace = { id: string; name: string };
export type Doc = Workspace & { space: string; count: number; created: number };
export type Source = {
  title: string;
  url?: string;
  kind: string;
  author?: string;
  year?: string;
  text: string;
  page?: number;
  score?: number;
  doc?: string;
};
export type Claim = { text: string; refs: number[]; check: string };
export type Run = {
  id: string;
  question: string;
  channel: string;
  space: string;
  mode: string;
  star: number;
  status: string;
  step: string;
  example: number;
  progress: number;
  count: number;
  created: number;
};
export type Detail = Run & {
  plan?: string[];
  docs?: string[];
  events?: string[];
  share?: string;
  coverage?: string;
  findings: Claim[];
  refs: Source[];
  chat_refs?: Source[];
  chat?: { question: string; lines: Claim[] }[];
};
export type Home = {
  runs: Run[];
  spaces: Workspace[];
  docs: Doc[];
  name: string | null;
  ready: boolean;
  hosted: boolean;
};
export const working = (r?: Run) =>
  r?.status === "running" || r?.status === "queued";
export const day = (time: number) =>
  new Date(time * 1000).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
export async function api<T = any>(
  path: string,
  data?: unknown,
  method?: string,
): Promise<T> {
  const upload = data instanceof FormData;
  const res = await fetch("/api/" + path, {
    method: method || (data ? "POST" : "GET"),
    headers: {
      "X-ResearchOS": "1",
      ...(data && !upload ? { "Content-Type": "application/json" } : {}),
    },
    body: upload ? data : data ? JSON.stringify(data) : undefined,
    cache: "no-store",
  });
  const result = await res.json().catch(() => null);
  if (!res.ok)
    throw new Error(
      typeof result?.detail === "string"
        ? result.detail
        : res.status === 413
          ? "The file is too large for this server."
          : "Could not complete the request. Please try again.",
    );
  return result;
}
