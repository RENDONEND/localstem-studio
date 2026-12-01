import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Download, Loader2, ShieldCheck, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "@/hooks/use-toast";

export interface ModelRow {
  id: string;
  engine_id: string;
  name: string;
  description: string;
  license: string;
  license_url: string;
  source_url: string | null;
  presets: string[];
  downloadable: boolean;
  managed: boolean;
  status: string;
  installed: boolean;
  file: string | null;
  path: string | null;
  sha256: string | null;
  verified: boolean;
  size: number | null;
}

export default function Models() {
  const { t } = useTranslation();
  const [rows, setRows] = useState<ModelRow[]>([]);
  const [busy, setBusy] = useState<Record<string, boolean>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    const r = await fetch("/api/models");
    if (r.ok) {
      const body = (await r.json()) as { models: ModelRow[] };
      setRows(body.models);
    }
  }, []);

  useEffect(() => {
    refresh().catch(() => undefined);
  }, [refresh]);

  const act = async (id: string, method: string, path: string) => {
    setBusy((b) => ({ ...b, [id]: true }));
    setError("");
    setNotice("");
    try {
      const r = await fetch(`/api/models/${id}${path}`, { method });
      const body = await r.text();
      if (!r.ok) throw new Error(body || `${r.status}`);
      setNotice(`${id}: ${t("saved")}`);
      toast({ title: t("saved"), description: `${id}${body ? ` · ${body.slice(0, 120)}` : ""}` });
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
      <div className="empty-state" style={{ minHeight: 300 }}>
        <div className="icon">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <path d="M12 8v8M8 12h8" />
          </svg>
        </div>
        <div className="title">{t("noModels")}</div>
        <div className="desc">{t("noModelsDesc")}</div>
      </div>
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
        <div key={m.id} className="card jobcard elevated">
          <div className="head">
            <span className="title" style={{ flex: 1, minWidth: 0 }}>
              {m.name}
            </span>
            {getStatusChip(m)}
            <span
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
            </span>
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
              <Button size="sm" disabled={busy[m.id]} onClick={() => void act(m.id, "POST", "/download")}>
                {busy[m.id] ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                {t("download")}
              </Button>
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
                  {busy[m.id] ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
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
        </div>
      ))}

      {notice && (
        <div className="ok statusline" style={{ marginTop: 8 }}>
          {notice}
        </div>
      )}
      {error && (
        <div className="err statusline" style={{ marginTop: 8 }}>
          {error}
        </div>
      )}
    </div>
  );
}
