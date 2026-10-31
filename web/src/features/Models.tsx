import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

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
    if (r.ok) setRows((await r.json()).models);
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
      setNotice(`${method} ${id}: ${body.slice(0, 120)}`);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy((b) => ({ ...b, [id]: false }));
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div className="row">
        <b>{t("modelsTitle")}</b>
        <span className="muted">{t("modelsHint")}</span>
      </div>
      {rows.map((m) => (
        <div key={m.id} className="card jobcard">
          <div className="head">
            <span className="title">{m.name}</span>
            <span className={`chip ${m.installed ? "done" : "queued"}`}>
              {m.installed ? (m.verified ? t("installedVer") : t("installedUnver")) : t("missing")}
            </span>
            <span className="meta">
              {m.id} · {m.engine_id} ·{" "}
              <a href={m.license_url} target="_blank" rel="noreferrer">
                {m.license}
              </a>
            </span>
          </div>
          <div className="meta">{m.description}</div>
          {m.sha256 && <div className="meta">SHA-256: {m.sha256.slice(0, 16)}… {m.verified ? `· ${t("checksumOk")}` : ""}</div>}
          <div className="row" style={{ marginTop: 6 }}>
            {!m.installed && m.downloadable && (
              <button className="btn" disabled={busy[m.id]} onClick={() => act(m.id, "POST", "/download")}>
                {busy[m.id] ? "…" : t("download")}
              </button>
            )}
            {m.installed && (
              <>
                <button className="btn secondary" disabled={busy[m.id]} onClick={() => act(m.id, "POST", "/verify")}>
                  {busy[m.id] ? "…" : t("verify")}
                </button>
                <button className="btn danger" disabled={busy[m.id]} onClick={() => act(m.id, "DELETE", "")}>
                  {busy[m.id] ? "…" : t("delete")}
                </button>
              </>
            )}
            {!m.downloadable && <span className="muted">— {t("engineManaged")}</span>}
          </div>
        </div>
      ))}
      {notice && <span className="ok">{notice}</span>}
      {error && <span className="err">{error}</span>}
    </div>
  );
}