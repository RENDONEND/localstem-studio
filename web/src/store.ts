import { create } from "zustand";
import { api, type Job, type WsEvent } from "./api";

type Tab = "upload" | "queue" | "studio" | "models" | "library" | "system" | "settings";

interface QueueState {
  jobs: Record<string, Job>;
  list(): Job[];
  refresh: () => Promise<void>;
  applyWs: (ev: WsEvent) => void;
  remove: (id: string) => Promise<void>;
  cancel: (id: string) => Promise<void>;
}

export const useQueue = create<QueueState>((set, get) => ({
  jobs: {},
  list: () => Object.values(get().jobs).sort((a, b) => b.created_at - a.created_at),
  refresh: async () => {
    const rows = await api.jobs();
    const jobs = { ...get().jobs };
    for (const r of rows) jobs[r.id] = { ...jobs[r.id], ...r };
    set({ jobs });
  },
  applyWs: (ev) => {
    set((s) => {
      const jobs = { ...s.jobs };
      const prev = jobs[ev.job_id];
      if (!prev) return {};
      switch (ev.type) {
        case "progress":
          jobs[ev.job_id] = { ...prev, state: "running", pct: ev.pct };
          break;
        case "stage":
          jobs[ev.job_id] = { ...prev, state: "running", stage: ev.stage };
          break;
        case "done":
          jobs[ev.job_id] = { ...prev, state: "done", pct: 100, stage: "done" };
          break;
        case "error":
          jobs[ev.job_id] = { ...prev, state: "error", error_code: ev.code ?? "INTERNAL" };
          break;
        case "cancelled":
          jobs[ev.job_id] = { ...prev, state: "cancelled", stage: "cancelled" };
          break;
      }
      return { jobs };
    });
  },
  remove: async (id) => {
    await api.remove(id);
    set((s) => {
      const jobs = { ...s.jobs };
      delete jobs[id];
      return { jobs };
    });
  },
  cancel: async (id) => {
    await api.cancel(id).catch(() => undefined);
  },
}));

interface AppState {
  tab: Tab;
  setTab: (t: Tab) => void;
  activeJob: string | null;
  openStudio: (id: string) => void;
  closeStudio: () => void;
}

export const useApp = create<AppState>((set) => ({
  tab: "upload",
  setTab: (tab) => set({ tab }),
  activeJob: null,
  openStudio: (id) => set({ activeJob: id, tab: "studio" }),
  closeStudio: () => set({ activeJob: null, tab: "queue" }),
}));