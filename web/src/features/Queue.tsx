import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { api, type Job } from "../api";
import { useApp, useQueue } from "../store";

const stageLabel = (job: Job) => job.stage || "…";

export default function Queue() {
  const { t } = useTranslation();
  const jobs = useQueue((s) => s.list());
  const refresh = useQueue((s) => s.refresh);
  const remove = useQueue((s) => s.remove);
  const cancel = useQueue((s) => s.cancel);
  const openStudio = useApp((s) => s.openStudio);

  useEffect(() => {
    refresh().catch(() => undefined);
    const iv = setInterval(() => refresh().catch(() => undefined), 4000);
    return () => clearInterval(iv);
  }, [refresh]);

  const chip = (j: Job) => {
    const cls = j.state === "done" ? "done" : j.state === "error" ? "error" : j.state === "cancelled" ? "cancelled" : j.state === "running" ? "running" : "queued";
    const label = { queued: t("queued"), running: t("running"), done: t("done"), error: t("error"), cancelled: t("cancelled") }[j.state];
    return <span className={`chip ${cls}`}>{label}</span>;
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {jobs.length === 0 && <div className="muted">{t("emptyQueue")}</div>}
      {jobs.map((j) => (
        <div key={j.id} className="card jobcard">
          <div className="head">
            <span className="title">{j.title || "—"}</span>
            {chip(j)}
            {j.state === "running" || j.state === "queued" ? (
              <span className="muted">
                {t("stage")}: {stageLabel(j)}
              </span>
            ) : null}
            <span className="meta">
              {t("job")} {j.id.slice(0, 8)} · {j.preset} · {new Date(j.created_at * 1000).toLocaleTimeString()}
            </span>
          </div>
          <div className="progress">
            <div style={{ width: `${j.pct}%` }} />
          </div>
          {j.state === "error" && <div className="err" role="alert">{j.error_code ?? t("loadFailure")}</div>}
          <div className="row">
            {j.state === "queued" || j.state === "running" ? (
              <button className="btn secondary" onClick={() => cancel(j.id)}>
                {t("cancel")}
              </button>
            ) : null}
            {j.state === "done" && (
              <>
                <button className="btn" onClick={() => openStudio(j.id)}>
                  {t("openStudio")}
                </button>
                <a className="btn secondary" href={api.zipUrl(j.id)} download>
                  {t("downloadZip")}
                </a>
              </>
            )}
            <a className="btn secondary" href={`/api/jobs/${j.id}/log?download=1`} download>
              {t("log")}
            </a>
            <button className="btn danger" onClick={() => remove(j.id)}>
              {t("delete")}
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}