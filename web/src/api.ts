export type JobState = "queued" | "running" | "done" | "error" | "cancelled";

export interface Stem {
  name: string;
  format: string;
  size: number;
  path: string;
  peak_path: string | null;
}

export interface Genre {
  name: string;
  path: string;
  probability: number;
  approximate: boolean;
}

export interface ChordEvent {
  t: number;
  dur: number;
  label: string;
  confidence: number;
  approximate: boolean;
}

export interface SectionEvent {
  t: number;
  dur: number;
  label: string;
  confidence: number;
  approximate: boolean;
}

export interface MoodTag {
  label: string;
  confidence: number;
}

export interface Analysis {
  schema_version: number;
  source: { filename: string; duration_s: number; sample_rate: number; channels: number };
  tempo: {
    bpm: number;
    confidence: number;
    variable: boolean;
    alternatives: { bpm: number; kind: string }[];
    beats_s: number[];
    downbeats_s: number[];
    engine: string;
  };
  key: { tonic: string; mode: string; camelot: string; confidence: number; engine: string };
  genres: Genre[] | null;
  genre_engine?: string;
  time_signature?: string | null;
  chords?: ChordEvent[] | null;
  sections?: SectionEvent[] | null;
  mood?: MoodTag[] | null;
  loudness: { lufs: number | null; peak_db: number | null; dynamic_range: number | null };
  engine_versions: Record<string, string>;
}

export type AnalysisPatch = Partial<{
  bpm: number;
  tonic: string;
  mode: string;
  genres: Genre[];
  time_signature: string;
}>;

export interface LibraryAnalysis {
  tempo?: { bpm: number; confidence: number };
  key?: { tonic: string; mode: string; camelot: string; confidence?: number };
  genres?: Genre[] | null;
  genre_engine?: string;
  time_signature?: string | null;
}

export interface LibraryEntry {
  id: string;
  title: string;
  created_at: number;
  state: JobState;
  preset: string;
  stems_count: number;
  analysis: LibraryAnalysis | null;
}

export interface LibraryResult {
  entries: LibraryEntry[];
  total: number;
}

export interface LibraryQuery {
  q?: string;
  bpm_min?: number;
  bpm_max?: number;
  key?: string;
  genre?: string;
  limit?: number;
}

export interface Job {
  id: string;
  preset: string;
  options: Record<string, unknown>;
  state: JobState;
  stage: string;
  pct: number;
  error_code: string | null;
  title: string;
  created_at: number;
  started_at?: number | null;
  finished_at?: number | null;
  stems?: Stem[];
  analysis?: Analysis | null;
  download_zip?: string;
}

export interface Preset {
  id: string;
  name: string;
  description: string;
  stems: string[];
  available: boolean;
  requires_ai: boolean;
  reason_unavailable?: string | null;
}

export interface Peaks {
  sr: number;
  peak: number;
  peaks: { t: number; rms: number }[];
}

export interface RenderStemSpec {
  name: string;
  gain: number;
  pan: number;
  mute: boolean;
  solo: boolean;
}

export interface RenderResult {
  ok: boolean;
  format: string;
  url: string;
  filename: string;
  size: number;
  duration_s: number;
  sample_rate: number;
  channels: number;
  tempo: number;
  pitch: number;
}

async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(`/api${path}`);
  if (!r.ok) throw new Error(`${r.status} ${path}`);
  return (await r.json()) as T;
}

async function jsonRes(r: Response): Promise<unknown> {
  if (!r.ok) {
    const body = await r.text().catch(() => "");
    throw new Error(`${r.status}${body ? `: ${body.slice(0, 200)}` : ""}`);
  }
  return r.json();
}

export const api = {
  presets: () => getJson<Preset[]>("/presets"),
  jobs: (state?: string) => getJson<Job[]>(`/jobs${state ? `?state=${state}` : ""}`),
  job: (id: string) => getJson<Job>(`/jobs/${id}`),
  analysis: (id: string) => getJson<Analysis>(`/jobs/${id}/analysis`),
  peaks: (id: string, name: string) => getJson<Peaks>(`/jobs/${id}/peaks/${name}`),
  cancel: (id: string) => fetch(`/api/jobs/${id}/cancel`, { method: "POST" }),
  remove: (id: string) => fetch(`/api/jobs/${id}`, { method: "DELETE" }),
  patchAnalysis: (id: string, payload: AnalysisPatch) =>
    fetch(`/api/jobs/${id}/analysis`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then((r) => jsonRes(r)) as Promise<Analysis>,
  listLibrary: (params?: LibraryQuery) => {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.bpm_min != null) qs.set("bpm_min", String(params.bpm_min));
    if (params?.bpm_max != null) qs.set("bpm_max", String(params.bpm_max));
    if (params?.key) qs.set("key", params.key);
    if (params?.genre) qs.set("genre", params.genre);
    qs.set("limit", String(params?.limit ?? 50));
    return getJson<LibraryResult>(`/library?${qs}`);
  },
  deleteLibraryJob: (id: string) => fetch(`/api/library/${id}`, { method: "DELETE" }),
  upload: async (files: File[], preset: string, options: Record<string, unknown>) => {
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    fd.set("preset", preset);
    fd.set("options_json", JSON.stringify(options));
    const r = await fetch("/api/jobs", { method: "POST", body: fd });
    if (!r.ok) return { error: await r.text() };
    return (await r.json()) as { job_ids: string[] };
  },
  analyzeOnly: async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return (await fetch("/api/analyze", { method: "POST", body: fd })).json() as Promise<Analysis>;
  },
  stemUrl: (id: string, name: string, fmt: string) => `/api/jobs/${id}/stems/${name}.${fmt}`,
  zipUrl: (id: string) => `/api/jobs/${id}/download.zip`,
  render: (id: string, body: { stems: RenderStemSpec[]; tempo: number; pitch: number; format?: string }) =>
    fetch(`/api/jobs/${id}/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonRes(r)) as Promise<RenderResult>,
  renderUrl: (id: string, fmt = "wav") => `/api/jobs/${id}/render.${fmt}`,
  settings: () => getJson<any>("/api/settings"),
  saveSettings: (s:any) => fetch("/api/settings", {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify(s)}).then(r=>jsonRes(r)),
  listUserPresets: () => getJson<any[]>("/api/settings/presets"),
  saveUserPreset: (p:{name:string;spec:any}) => fetch("/api/settings/presets", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(p)}).then(r=>jsonRes(r)),
  deleteUserPreset: (name:string) => fetch(`/api/settings/presets/${name}`, {method:"DELETE"}).then(r=>jsonRes(r)),
};

// ---- WebSocket ----
export type WsEvent =
  | { type: "progress"; job_id: string; pct: number; message: string }
  | { type: "stage"; job_id: string; stage: string }
  | { type: "done"; job_id: string; stems?: string[]; download?: string }
  | { type: "error"; job_id: string; code?: string; message?: string }
  | { type: "cancelled"; job_id: string; message?: string };

export function connectWs(onEvent: (ev: WsEvent) => void): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let backoff = 500;
  const connect = () => {
    if (closed) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/ws`);
    ws.onmessage = (e) => {
      try {
        onEvent(JSON.parse(e.data) as WsEvent);
      } catch {
        /* ignora no-JSON */
      }
    };
    ws.onclose = () => {
      if (!closed) setTimeout(connect, (backoff = Math.min(backoff * 2, 5000)));
    };
    ws.onopen = () => {
      backoff = 500;
    };
  };
  connect();
  return () => {
    closed = true;
    try {
      ws?.close();
    } catch {
      /* noop */
    }
  };
}