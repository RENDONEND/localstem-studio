import { useEffect, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Download, FileText, Trash2, X } from "lucide-react";
import { api, type Job, type JobState } from "../api";
import { useApp, useQueue } from "../store";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { toast } from "@/hooks/use-toast";

const stageLabel = (job: Job) => job.stage || "…";

export default function Queue() {
  const { t } = useTranslation();
  const jobsById = useQueue((s) => s.jobs);
  const jobs = useMemo(() => Object.values(jobsById).sort((a, b) => b.created_at - a.created_at), [jobsById]);
  const refresh = useQueue((s) => s.refresh);
  const remove = useQueue((s) => s.remove);
  const cancel = useQueue((s) => s.cancel);
  const openStudio = useApp((s) => s.openStudio);

  useEffect(() => {
    refresh().catch(() => undefined);
    const iv = setInterval(() => void refresh().catch(() => undefined), 4000);
    return () => clearInterval(iv);
  }, [refresh]);

  const handleRemove = (id: string) => {
    remove(id).catch((e) => {
      toast({
        variant: "destructive",
        title: t("error"),
        description: e instanceof Error ? e.message : String(e),
      });
    });
  };

  const getChipClass = (state: JobState) => {
    switch (state) {
      case "done":
        return "success";
      case "error":
        return "error";
      case "cancelled":
        return "neutral";
      case "running":
        return "warning";
      default:
        return "primary";
    }
  };

  const getStateLabel = (state: JobState) => {
    const labels: Record<Job["state"], string> = {
      queued: t("queued"),
      running: t("running"),
      done: t("done"),
      error: t("error"),
      cancelled: t("cancelled"),
    };
    return labels[state];
  };

  const formatDuration = (created: number, finished?: number | null) => {
    if (!finished) return "";
    const diff = finished - created;
    const m = Math.floor(diff / 60);
    const s = diff % 60;
    return `${m}m ${s}s`;
  };

  if (jobs.length === 0) {
    return (
      <div className="empty-state" style={{ minHeight: 300 }}>
        <div className="icon">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <path d="M9 9h6v6H9z" />
          </svg>
        </div>
        <div className="title">{t("emptyQueue")}</div>
        <div className="desc">{t("emptyQueueDesc")}</div>
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="row justify-between" style={{ marginBottom: 8 }}>
        <h2>
          {t("queue")} <span className="chip neutral">{jobs.length}</span>
        </h2>
        <span className="shortcut-chip" style={{ opacity: 0.6 }}>
          <kbd>⌘</kbd>
          <span className="sep">+</span>
          <kbd>2</kbd>
        </span>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {jobs.map((j) => (
          <div key={j.id} className="card jobcard elevated" style={{ transition: "box-shadow 150ms ease-out" }}>
            <div className="head">
              <span className="title" style={{ flex: 1, minWidth: 0 }}>
                {j.title || "—"}
              </span>
              <span className={`chip ${getChipClass(j.state)}`}>{getStateLabel(j.state)}</span>
              {(j.state === "running" || j.state === "queued") && (
                <span className="muted mono" style={{ fontSize: "11px" }}>
                  {t("stage")}: {stageLabel(j)}
                </span>
              )}
              <span className="meta mono" style={{ fontSize: "11px" }}>
                {t("job")} {j.id.slice(0, 8)} · {j.preset} · {new Date(j.created_at * 1000).toLocaleTimeString()}
                {j.state === "done" && j.finished_at && ` · ${formatDuration(j.created_at, j.finished_at)}`}
              </span>
            </div>

            <Progress value={j.pct} className="mt-2 h-1.5" aria-label={`${t("job")} ${j.id.slice(0, 8)}`} />

            {j.state === "error" && (
              <div className="err statusline" role="alert" style={{ marginTop: 8 }}>
                {j.error_code ?? t("loadFailure")}
              </div>
            )}

            <div className="row" style={{ marginTop: 8, gap: 8 }}>
              {j.state === "queued" || j.state === "running" ? (
                <Button variant="secondary" size="sm" onClick={() => void cancel(j.id)}>
                  <X className="h-3.5 w-3.5" /> {t("cancel")}
                </Button>
              ) : null}
              {j.state === "done" && (
                <>
                  <Button size="sm" onClick={() => openStudio(j.id)}>
                    {t("openStudio")}
                    <span className="shortcut-chip" style={{ marginLeft: 6, opacity: 0.7 }}>
                      <kbd>⌘</kbd>
                      <span className="sep">+</span>
                      <kbd>3</kbd>
                    </span>
                  </Button>
                  <Button asChild variant="secondary" size="sm">
                    <a href={api.zipUrl(j.id)} download>
                      <Download className="h-3.5 w-3.5" /> {t("downloadZip")}
                    </a>
                  </Button>
                </>
              )}
              <Button asChild variant="secondary" size="sm">
                <a href={`/api/jobs/${j.id}/log?download=1`} download>
                  <FileText className="h-3.5 w-3.5" /> {t("log")}
                </a>
              </Button>
              <Button variant="destructive" size="sm" onClick={() => handleRemove(j.id)}>
                <Trash2 className="h-3.5 w-3.5" /> {t("delete")}
              </Button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
