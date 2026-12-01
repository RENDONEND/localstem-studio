import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { RefreshCw } from "lucide-react";
import { api } from "../api";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { MetricCard } from "@/components/ui/metric-card";
import { EmptyState } from "@/components/ui/empty-state";
import { ActionButton } from "@/components/ui/action-button";
import { useApi } from "@/hooks/use-api";

interface Sys {
  platform: string;
  python: string;
  cpu: { cores: number; load1: number; load5: number; load15: number };
  memory: { percent: number; used: number; total: number };
  disk_data: { percent: number; used: number; total: number };
  gpu: { present: boolean; vendor: string | null; name: string | null; vram_mb: number | null };
  engines: { engine_id: string; available: boolean; reason?: string }[];
}

export default function System() {
  const { t } = useTranslation();
  const { call } = useApi();
  const [sys, setSys] = useState<Sys | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setRefreshing(true);
    setError("");
    try {
      setSys(await call(() => api.sys()));
    } catch {
      setError("No se pudo leer el sistema");
    } finally {
      setRefreshing(false);
    }
  }, [call]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!sys) {
    if (!error) return <EmptyState icon="⋯" title={t("loading")} />;
    return (
      <EmptyState
        icon="⚠"
        title={t("error")}
        description={error}
        action={<ActionButton onClick={() => void load()}>{t("retry")}</ActionButton>}
      />
    );
  }

  const mb = (b: number) => `${(b / 1024 / 1024).toFixed(0)} MiB`;
  const gb = (b: number) => `${(b / 1024 / 1024 / 1024).toFixed(1)} GiB`;

  const getUsageColor = (percent: number) => {
    if (percent >= 90) return "hsl(var(--destructive))";
    if (percent >= 70) return "hsl(38 92% 50%)";
    return "hsl(142 76% 36%)";
  };

  const getUsageClass = (percent: number) => {
    if (percent >= 90) return "bg-destructive";
    if (percent >= 70) return "bg-amber-500";
    return "bg-emerald-500";
  };

  const UsageBar = ({
    percent,
    label,
    used,
    total,
    unit,
  }: {
    percent: number;
    label: string;
    used: number;
    total: number;
    unit: (b: number) => string;
  }) => (
    <div className="field" style={{ flex: 1, minWidth: 200 }}>
      <label className="row justify-between" style={{ marginBottom: 6 }}>
        <span>{label}</span>
        <span className="mono" style={{ color: getUsageColor(percent) }}>
          {percent.toFixed(1)}%
        </span>
      </label>
      <Progress
        value={Math.min(100, percent)}
        className="h-2"
        indicatorClassName={getUsageClass(percent)}
        aria-label={`${label}: ${percent.toFixed(1)}%`}
      />
      <div className="meta mono" style={{ marginTop: 4, fontSize: "11px" }}>
        {unit(used)} / {unit(total)}
      </div>
    </div>
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="card">
        <div className="row justify-between" style={{ marginBottom: 16 }}>
          <h3>{t("system")}</h3>
          <Button variant="secondary" size="sm" onClick={() => void load()} disabled={refreshing}>
            <RefreshCw className={refreshing ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} />
            {t("refresh")}
          </Button>
        </div>

        <div className="grid grid-auto" style={{ gap: 16 }}>
          <MetricCard label={t("platform")} value={`${sys.platform} · Python ${sys.python}`} />
          <MetricCard
            label={t("cpu")}
            value={`${sys.cpu.cores}c · ${sys.cpu.load1.toFixed(2)} / ${sys.cpu.load5.toFixed(2)} / ${sys.cpu.load15.toFixed(2)}`}
          />
        </div>

        <div style={{ marginTop: 16 }}>
          <div className="grid grid-auto" style={{ gap: 16 }}>
            <UsageBar
              percent={sys.memory.percent}
              label={t("memory")}
              used={sys.memory.used}
              total={sys.memory.total}
              unit={mb}
            />
            <UsageBar
              percent={sys.disk_data.percent}
              label={t("diskData")}
              used={sys.disk_data.used}
              total={sys.disk_data.total}
              unit={gb}
            />
          </div>
        </div>

        <MetricCard
          label={t("gpu")}
          value={sys.gpu.present ? `${sys.gpu.vendor} ${sys.gpu.name} · ${sys.gpu.vram_mb} MiB` : t("noGpu")}
        />
      </div>

      <div className="card">
        <h3 style={{ marginBottom: 12 }}>{t("enginesTitle")}</h3>
        <ul style={{ listStyle: "none", padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          {sys.engines.map((e) => (
            <li
              key={e.engine_id}
              className="row justify-between"
              style={{
                padding: "10px 12px",
                background: "hsl(var(--surface-2))",
                border: "1px solid hsl(var(--border))",
                borderRadius: "var(--radius-sm)",
              }}
            >
              <div className="row" style={{ gap: 10, alignItems: "center" }}>
                <span className={`mono ${e.available ? "success" : "error"}`} style={{ fontSize: "13px" }}>
                  {e.engine_id}
                </span>
                <span className={e.available ? "success" : "error"}>
                  {e.available ? t("available") : (e.reason ?? t("unavailable"))}
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
