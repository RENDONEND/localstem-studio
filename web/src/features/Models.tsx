import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Download, Loader2, ShieldCheck, Trash2 } from "lucide-react";
import { api, type ModelRow } from "../api";
import { Button } from "@/components/ui/button";
import { JobCard } from "@/components/ui/job-card";
import { EmptyState } from "@/components/ui/empty-state";
import { ActionButton } from "@/components/ui/action-button";
import { useApi } from "@/hooks/use-api";
import { toast } from "@/hooks/use-toast";

export default function Models() {
  const { t } = useTranslation();
  const { call } = useApi();
  const [rows, setRows] = useState<ModelRow[]>([]);
  const [busy, setBusy] = useState<Record<string, boolean>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    try {
      const res = await api.models();
      setRows(res.models);
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setError(message);
      toast({ variant: "destructive", title: t("error"), description: message });
    }
  }, [t]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const act = async (id: string, method: string, path: string) => {
    setBusy((b) => ({ ...b, [id]: true }));
    setError("");
    setNotice("");
    try {
      await call(() => fetch(`/api/models/${id}${path}`, { method }));
      setNotice(`${id}: ${t("saved")}`);
      toast({ title: t("saved"), description: id });
      await refresh();
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setError(message);
      toast({ variant: "destructive", title: t("error"), description: message });
    } finally {
      setBusy((b) => ({ ...b, [id]: false }));
    }
  };

  const formatSize = (bytes: number | null) => {
    if (!bytes) return "—";
    const mb = bytes / 1024 / 1024;
    return mb >= 1 ? `${mb.toFixed(1)} MB` : `${(bytes / 1024).toFixed(1)} KB`;
  };

  const getStatusChip = (m: ModelRow) => {
    if (m.installed) {
      return m.verified ? (
        <span className="chip success">{t("installedVer")}</span>
      ) : (
        <span className="chip warning">{t("installedUnver")}</span>
      );
    }
    return <span className="chip neutral">{t("missing")}</span>;
  };

  if (rows.length === 0) {
    return (
      <EmptyState
        icon={
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <path d="M12 8v8M8 12h8" />
          </svg>
        }
        title={t("noModels")}
        description={t("noModelsDesc")}
      />
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="row justify-between">
        <h2>{t("modelsTitle")}</h2>
        <span className="shortcut-chip" style={{ opacity: 0.6 }}>
          <kbd>⌘</kbd>
          <span className="sep">+</span>
          <kbd>4</kbd>
        </span>
      </div>

      <p className="muted" style={{ fontSize: "13px" }}>
        {t("modelsHint")}
      </p>

      {rows.map((m) => (
        <JobCard key={m.id} title={m.name} status={getStatusChip(m)}>
          <div
            className="meta mono"
            style={{ fontSize: "11px", display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}
          >
            <span>{m.id}</span>
            <span>·</span>
            <span>{m.engine_id}</span>
            <span>·</span>
            <a
              href={m.license_url}
              target="_blank"
              rel="noreferrer"
              className="muted"
              style={{ textDecoration: "underline" }}
            >
              {m.license}
            </a>
          </div>
          <div className="meta muted" style={{ fontSize: "12px", marginTop: 8 }}>
            {m.description}
          </div>
          {m.sha256 && (
            <div className="meta mono" style={{ fontSize: "11px", marginTop: 4 }}>
              SHA-256: {m.sha256.slice(0, 16)}… {m.verified && <span className="success">· {t("checksumOk")}</span>}
            </div>
          )}
          <div className="meta mono" style={{ fontSize: "11px", marginTop: 4 }}>
            {m.size != null && `${t("size")}: ${formatSize(m.size)}`}
            {m.presets.length && ` · ${t("presets")}: ${m.presets.join(", ")}`}
          </div>
          <div className="row" style={{ marginTop: 12, gap: 8, flexWrap: "wrap" }}>
            {!m.installed && m.downloadable && (
              <ActionButton size="sm" disabled={busy[m.id]} onClick={() => void act(m.id, "POST", "/download")}>
                {busy[m.id] ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                {t("download")}
              </ActionButton>
            )}
            {m.installed && (
              <>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={busy[m.id]}
                  onClick={() => void act(m.id, "POST", "/verify")}
                >
                  {busy[m.id] ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
                  {t("verify")}
                </Button>
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={busy[m.id]}
                  onClick={() => void act(m.id, "DELETE", "")}
                >
                  {busy[m.id] ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-3.5 w-3.5" />}
                  {t("delete")}
                </Button>
              </>
            )}
            {!m.downloadable && (
              <span className="muted" style={{ alignSelf: "center" }}>
                — {t("engineManaged")}
              </span>
            )}
          </div>
        </JobCard>
      ))}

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
    </div>
  );
}
