import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, type LibraryEntry } from "../api";
import { useApp } from "../store";

interface Filters {
  q: string;
  bpm_min: string;
  bpm_max: string;
  key: string;
  genre: string;
}

const EMPTY: Filters = { q: "", bpm_min: "", bpm_max: "", key: "", genre: "" };

export default function Library() {
  const { t, i18n } = useTranslation();
  const openStudio = useApp((s) => s.openStudio);
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [entries, setEntries] = useState<LibraryEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const firstRun = useRef(true);

  const load = useCallback(async (f: Filters) => {
    setLoading(true);
    setError("");
    try {
      const res = await api.listLibrary({
        q: f.q.trim() || undefined,
        bpm_min: f.bpm_min ? Number(f.bpm_min) : undefined,
        bpm_max: f.bpm_max ? Number(f.bpm_max) : undefined,
        key: f.key.trim() || undefined,
        genre: f.genre.trim() || undefined,
      });
      setEntries(res.entries);
      setTotal(res.total);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(EMPTY).catch(() => undefined);
  }, [load]);

  useEffect(() => {
    if (firstRun.current) {
      firstRun.current = false;
      return;
    }
    const id = setTimeout(() => load(filters).catch(() => undefined), 300);
    return () => clearTimeout(id);
  }, [filters, load]);

  const set = (k: keyof Filters, v: string) => setFilters((f) => ({ ...f, [k]: v }));

  const clear = () => {
    setFilters(EMPTY);
    load(EMPTY).catch(() => undefined);
  };

  const remove = async (id: string) => {
    setError("");
    try {
      await api.deleteLibraryJob(id);
      await load(filters);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const open = async (e: LibraryEntry) => {
    setError("");
    setNotice("");
    try {
      const j = await api.job(e.id);
      if (!j.stems?.length) {
        setNotice(t("noStems"));
        return;
      }
      openStudio(j.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const fmtDate = (ts: number) =>
    new Date(ts * 1000).toLocaleDateString(i18n.language, { year: "numeric", month: "short", day: "numeric" });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <b>{t("libraryTitle")}</b>
        <span className="muted">{t("openInStudio")}</span>
      </div>

      <div className="card">
        <div className="row" style={{ gap: 10 }}>
          <div className="field" style={{ flex: "1 1 220px" }}>
            <label>{t("search")}</label>
            <input type="text" value={filters.q} placeholder={t("searchPlaceholder")} onChange={(e) => set("q", e.target.value)} />
          </div>
          <div className="field">
            <label>{t("tempo")} min</label>
            <input type="number" min={0} max={300} value={filters.bpm_min} onChange={(e) => set("bpm_min", e.target.value)} />
          </div>
          <div className="field">
            <label>{t("tempo")} max</label>
            <input type="number" min={0} max={300} value={filters.bpm_max} onChange={(e) => set("bpm_max", e.target.value)} />
          </div>
          <div className="field">
            <label>{t("key")}</label>
            <input type="text" value={filters.key} placeholder='8A / A minor' onChange={(e) => set("key", e.target.value)} />
          </div>
          <div className="field">
            <label>{t("genreLabel")}</label>
            <input type="text" value={filters.genre} onChange={(e) => set("genre", e.target.value)} />
          </div>
          <button className="btn secondary" onClick={clear}>
            {t("clearFilters")}
          </button>
        </div>
      </div>

      <div className="row">
        <span className="muted">
          {t("results", { n: total })}
          {loading ? " · …" : ""}
        </span>
      </div>

      {error && <div className="err">{error}</div>}
      {notice && <div className="statusline">{notice}</div>}

      {entries.length === 0 && !loading && <div className="muted">{t("emptyLibrary")}</div>}

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {entries.map((e) => {
          const a = e.analysis;
          const bpm = a?.tempo?.bpm;
          const conf = a?.tempo?.confidence;
          const key = a?.key;
          return (
            <div key={e.id} className="card jobcard" style={{ cursor: "pointer" }} onClick={() => open(e)} title={t("openInStudio")}>
              <div className="head">
                <span className="title">{e.title || "—"}</span>
                <span className="chip done">{t("done")}</span>
                <span className="meta">
                  {e.preset} · {e.stems_count} {t("stems")} · {fmtDate(e.created_at)}
                </span>
              </div>
              <div className="row">
                {bpm != null && (
                  <span className="chip">
                    {Math.round(bpm)} {t("bpm")}
                    {conf != null ? ` · ${Math.round(conf * 100)}%` : ""}
                  </span>
                )}
                {key && (
                  <span className="chip">
                    {key.tonic} {key.mode}
                    {key.camelot ? ` · ${key.camelot}` : ""}
                  </span>
                )}
                {(a?.genres ?? []).map((g) => (
                  <span key={g.name} className="chip">
                    {g.name} {g.approximate ? `~\u00A0${t("approximateStyle")}` : ""}
                    <span className="muted"> · {g.path}</span>
                  </span>
                ))}
              </div>
              <div className="row" style={{ marginTop: 6 }}>
                <button
                  className="btn danger"
                  onClick={(ev) => {
                    ev.stopPropagation();
                    remove(e.id).catch(() => undefined);
                  }}
                >
                  {t("delete")}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}