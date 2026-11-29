export type ApiEnvelope<T> = { ok: boolean; data: T; error: unknown };

function formatDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === "object" && "msg" in item) {
          return String((item as { msg: string }).msg);
        }
        return JSON.stringify(item);
      })
      .join("; ");
  }
  if (detail && typeof detail === "object") return JSON.stringify(detail);
  return String(detail ?? "请求失败");
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(path);
  const ct = r.headers.get("content-type") ?? "";
  if (!ct.includes("application/json")) {
    const text = await r.text();
    throw new Error(text.slice(0, 200) || r.statusText);
  }
  const body = (await r.json()) as ApiEnvelope<T>;
  if (!body.ok) throw new Error(String(body.error ?? r.statusText));
  return body.data;
}

async function patch<T>(path: string, payload: object): Promise<T> {
  const r = await fetch(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const ct = r.headers.get("content-type") ?? "";
  if (!ct.includes("application/json")) {
    const text = await r.text();
    throw new Error(text.slice(0, 200) || r.statusText);
  }
  const body = (await r.json()) as ApiEnvelope<T> & { detail?: unknown };
  if (r.status >= 400) throw new Error(formatDetail(body.detail) || r.statusText);
  if (!body.ok) throw new Error(String(body.error));
  return body.data;
}

export const api = {
  monitorStatus: () => get<Record<string, unknown>>("/api/v1/monitor/status"),
  bridgeConfig: () =>
    get<{ default_harness: string; read_only: boolean; workspace: string }>(
      "/api/v1/config/bridge",
    ),
  harnesses: () => get<{ id: string; label: string; allowed: boolean }[]>(
    "/api/v1/harnesses",
  ),
  patchBridge: (p: { default_harness?: string; read_only?: boolean }) =>
    patch<{ default_harness: string; read_only: boolean; reloaded?: boolean }>(
      "/api/v1/config/bridge?reload=true",
      p,
    ),
  logs: (service: string, lines: number, q: string) =>
    get<{ ok: boolean; lines?: string[]; path?: string; hint?: string }>(
      `/api/v1/logs?service=${service}&lines=${lines}&q=${encodeURIComponent(q)}`,
    ),
};