import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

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
  const [sys, setSys] = useState<Sys | null>(null);
  useEffect(() => {
    fetch("/api/sys").then(r => r.json()).then(setSys).catch(() => undefined);
  }, []);

  if (!sys) return <div className="muted">{t("loading")}</div>;

  const mb = (b: number) => `${(b / 1024 / 1024).toFixed(0)} MiB`;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="card">
        <b>{t("system")}</b>
        <div className="meta">{sys.platform} · Python {sys.python}</div>
        <div className="meta">
          CPU {sys.cpu.cores}c · load {sys.cpu.load1.toFixed(2)} / {sys.cpu.load5.toFixed(2)} / {sys.cpu.load15.toFixed(2)}
        </div>
        <div className="meta">
          RAM {sys.memory.percent.toFixed(1)}% ({mb(sys.memory.used)} / {mb(sys.memory.total)})
        </div>
        <div className="meta">
          Disco data {sys.disk_data.percent.toFixed(1)}% ({mb(sys.disk_data.used)} / {mb(sys.disk_data.total)})
        </div>
        <div className="meta">
          GPU {sys.gpu.present ? `${sys.gpu.vendor} ${sys.gpu.name} · ${sys.gpu.vram_mb} MiB` : t("noGpu")}
        </div>
      </div>
      <div className="card">
        <b>{t("enginesTitle")}</b>
        <ul>
          {sys.engines.map(e => (
            <li key={e.engine_id} className={e.available ? "ok" : "err"}>
              {e.engine_id} · {e.available ? t("available") : (e.reason ?? t("unavailable"))}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}