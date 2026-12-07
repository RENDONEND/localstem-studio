import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Search, Trash2 } from "lucide-react";
import { api, type LibraryEntry } from "../api";
import { useApp } from "../store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { FormCard } from "@/components/ui/form-card";
import { EmptyState } from "@/components/ui/empty-state";
import { ActionButton } from "@/components/ui/action-button";
import { useApi } from "@/hooks/use-api";
import { toast } from "@/hooks/use-toast";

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
  const { call } = useApi();
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [entries, setEntries] = useState<LibraryEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const firstRun = useRef(true);

  const load = useCallback(
    async (f: Filters) => {
      setLoading(true);
      setError("");
      try {
        const res = await call(() =>
          api.listLibrary({
            q: f.q.trim() || undefined,
            bpm_min: f.bpm_min ? Number(f.bpm_min) : undefined,
            bpm_max: f.bpm_max ? Number(f.bpm_max) : undefined,
            key: f.key.trim() || undefined,
            genre: f.genre.trim() || undefined,
          }),
        );
        setEntries(res.entries);
        setTotal(res.total);
      } catch (e) {
        const message = e instanceof Error ? e.message : String(e);
        setError(message);
        setEntries([]);
        setTotal(0);
      } finally {
        setLoading(false);
      }
    },
    [call],
  );

  useEffect(() => {
    load(EMPTY).catch(() => undefined);
  }, [load]);

  useEffect(() => {
    if (firstRun.current) {
      firstRun.current = false;
      return;
    }
    const id = setTimeout(() => void load(filters).catch(() => undefined), 300);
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
      await call(() => api.deleteLibraryJob(id));
      toast({ title: t("delete"), description: id.slice(0, 8) });
      await load(filters).catch(() => undefined);
    } catch {
      // error ya manejado por useApi con toast
    }
  };

  const open = async (e: LibraryEntry) => {
    setError("");
    setNotice("");
    try {
      const j = await call(() => api.job(e.id));
      if (!j.stems?.length) {
        setNotice(t("noStems"));
        return;
      }
      openStudio(j.id);
    } catch {
      // error ya manejado por useApi con toast
    }
  };

  const fmtDate = (ts: number) =>
    new Date(ts * 1000).toLocaleDateString(i18n.language, { year: "numeric", month: "short", day: "numeric" });

  const hasFilters = filters.q || filters.bpm_min || filters.bpm_max || filters.key || filters.genre;

  if (loading && entries.length === 0)
    return <EmptyState icon="⋯" title={t("loading")} description={t("openInStudio")} />;

  if (error && entries.length === 0)
    return (
      <EmptyState
        icon="⚠"
        title={t("error")}
        description={error}
        action={<ActionButton onClick={() => void load(EMPTY)}>{t("retry")}</ActionButton>}
      />
    );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <header className="row justify-between" style={{ alignItems: "flex-start" }}>
        <div>
          <h2>{t("libraryTitle")}</h2>
          <p className="muted" style={{ fontSize: "13px", marginTop: 4 }}>
            {t("openInStudio")}
          </p>
        </div>
        <span className="shortcut-chip" style={{ opacity: 0.6 }}>
          <kbd>⌘</kbd>
          <span className="sep">+</span>
          <kbd>5</kbd>
        </span>
      </header>

      <FormCard>
        <div className="grid grid-auto" style={{ gap: 12 }}>
          <div className="field" style={{ minWidth: 220 }}>
            <Label htmlFor="library-search">{t("search")}</Label>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id="library-search"
                type="text"
                className="pl-9"
                value={filters.q}
                placeholder={t("searchPlaceholder")}
                onChange={(e) => set("q", e.target.value)}
              />
            </div>
          </div>
          <div className="field" style={{ minWidth: 130 }}>
            <Label htmlFor="library-bpm-min">{t("tempo")} min</Label>
            <Input
              id="library-bpm-min"
              type="number"
              min={0}
              max={300}
              value={filters.bpm_min}
              onChange={(e) => set("bpm_min", e.target.value)}
            />
          </div>
          <div className="field" style={{ minWidth: 130 }}>
            <Label htmlFor="library-bpm-max">{t("tempo")} max</Label>
            <Input
              id="library-bpm-max"
              type="number"
              min={0}
              max={300}
              value={filters.bpm_max}
              onChange={(e) => set("bpm_max", e.target.value)}
            />
          </div>
          <div className="field" style={{ minWidth: 130 }}>
            <Label htmlFor="library-key">{t("key")}</Label>
            <Input
              id="library-key"
              type="text"
              value={filters.key}
              placeholder="8A / A minor"
              onChange={(e) => set("key", e.target.value)}
            />
          </div>
          <div className="field" style={{ minWidth: 150 }}>
            <Label htmlFor="library-genre">{t("genreLabel")}</Label>
            <Input
              id="library-genre"
              type="text"
              value={filters.genre}
              onChange={(e) => set("genre", e.target.value)}
            />
          </div>
          <Button variant="secondary" size="sm" onClick={clear} style={{ alignSelf: "flex-end", marginTop: "auto" }}>
            {t("clearFilters")}
          </Button>
        </div>
      </FormCard>

      <div className="row justify-between" style={{ alignItems: "center" }}>
        <span className="muted">{t("results", { n: total })}</span>
        {loading && (
          <span
            className="skeleton text"
            style={{ width: "60px", height: "14px", marginLeft: 8, display: "inline-block" }}
          />
        )}
        {hasFilters ? <span className="chip neutral">{t("filtersActive")}</span> : null}
      </div>

      {notice && (
        <div className="ok statusline" style={{ marginTop: 8 }}>
          {notice}
        </div>
      )}
      {error && (
        <div className="err statusline" role="alert" style={{ marginTop: 8 }}>
          {error}
        </div>
      )}

      {entries.length === 0 && !loading && (
        <EmptyState
          icon={
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <path d="M12 8v8M8 12h8" />
            </svg>
          }
          title={t("emptyLibrary")}
          description={t("emptyLibraryDesc")}
        />
      )}

      {entries.length > 0 && (
        <section style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {entries.map((e) => {
            const a = e.analysis;
            const bpm = a?.tempo?.bpm;
            const conf = a?.tempo?.confidence;
            const key = a?.key;
            return (
              <button
                key={e.id}
                type="button"
                className="card jobcard elevated"
                onClick={() => void open(e)}
                onKeyDown={(ev) => {
                  if (ev.key === "Enter" || ev.key === " ") {
                    ev.preventDefault();
                    void open(e);
                  }
                }}
                aria-label={`${t("openInStudio")}: ${e.title}`}
                style={{
                  cursor: "pointer",
                  textAlign: "left",
                  textDecoration: "none",
                  color: "inherit",
                  border: "1px solid hsl(var(--border))",
                  background: "hsl(var(--card))",
                  borderRadius: "var(--radius-md)",
                  padding: "var(--space-4)",
                  transition: "border-color 150ms ease-out, box-shadow 150ms ease-out",
                }}
              >
                <div className="head">
                  <span className="title" style={{ flex: 1, minWidth: 0, textWrap: "pretty" }}>
                    {e.title || "—"}
                  </span>
                  <span className="chip success">{t("done")}</span>
                  <span className="meta mono" style={{ fontSize: "11px" }}>
                    {e.preset} · {e.stems_count} {t("stems")} · {fmtDate(e.created_at)}
                  </span>
                </div>
                <div className="row" style={{ gap: 8, flexWrap: "wrap", marginTop: 8 }}>
                  {bpm != null && (
                    <span className="chip primary">
                      {Math.round(bpm)} {t("bpm")}
                      {conf != null ? ` · ${Math.round(conf * 100)}%` : ""}
                    </span>
                  )}
                  {key && (
                    <span className="chip neutral">
                      {key.tonic} {key.mode}
                      {key.camelot ? ` · ${key.camelot}` : ""}
                    </span>
                  )}
                  {(a?.genres ?? []).slice(0, 3).map((g) => (
                    <span key={g.name} className="chip warning" title={g.path}>
                      {g.name} {g.approximate ? `~${t("approximateStyle")}` : ""}
                    </span>
                  ))}
                  {(a?.genres ?? []).length > 3 && (
                    <span className="chip neutral">
                      +{(a?.genres ?? []).length - 3} {t("moreGenres")}
                    </span>
                  )}
                </div>
                <div className="row" style={{ marginTop: 10, justifyContent: "flex-end" }}>
                  <Button
                    variant="destructive"
                    size="sm"
                    onClick={(ev) => {
                      ev.stopPropagation();
                      void remove(e.id);
                    }}
                    aria-label={`${t("delete")} ${e.title}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" /> {t("delete")}
                  </Button>
                </div>
              </button>
            );
          })}
        </section>
      )}
    </div>
  );
}
