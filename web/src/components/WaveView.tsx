import { useEffect, useRef } from "react";
import type { Peaks } from "../api";

export function fmtTime(s: number): string {
  if (!Number.isFinite(s) || s < 0) s = 0;
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
}

interface Props {
  peaks: Peaks;
  duration: number;
  current: number;
  playhead?: number;
  loop?: { enabled: boolean; a: number; b: number };
  accent?: string;
  /** Etiqueta accesible del canvas (Fase 6: el canvas no es legible por lector). */
  ariaLabel?: string;
  viewStart?: number;
  viewEnd?: number;
  onSeek?: (t: number) => void;
  onHover?: (t: number | null) => void;
  onViewChange?: (start: number, end: number) => void;
}

/** Forma de onda desde peaks del servidor (§4.2): canvas propio, sin librería. */
export default function WaveView({ peaks, duration, current, playhead, loop, accent, ariaLabel, viewStart, viewEnd, onSeek, onHover, onViewChange }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const vStart = Math.max(0, viewStart ?? 0);
  const vEnd = Math.min(duration, viewEnd ?? duration);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, width, height);

    const data = peaks.peaks;
    if (!data.length) return;

    const mid = height / 2;

    // fondo
    ctx.fillStyle = "rgba(0,0,0,.25)";
    ctx.fillRect(0, 0, width, height);

    const vDur = Math.max(0.001, vEnd - vStart);
    // bucle A-B (mapeado a ventana)
    if (loop?.enabled && duration > 0) {
      const ax = (loop.a / duration) * width;
      const bx = (loop.b / duration) * width;
      ctx.fillStyle = "rgba(79,140,255,.16)";
      ctx.fillRect(Math.max(0, ax), 0, Math.max(0, bx - ax), height);
      ctx.strokeStyle = "rgba(79,140,255,.6)";
      ctx.lineWidth = 1;
      if (ax > 0 && ax > -0.5) {
        ctx.beginPath();
        ctx.moveTo(ax, 0);
        ctx.lineTo(ax, height);
        ctx.stroke();
      }
      if (bx < width) {
        ctx.beginPath();
        ctx.moveTo(bx, 0);
        ctx.lineTo(bx, height);
        ctx.stroke();
      }
    }

    // barras (una por pixel, mapea tiempo a datos)
    const col = accent ?? "#4f8cff";
    const tForX = (x: number) => vStart + (x / width) * vDur;
    for (let x = 0; x < width; x++) {
      const t0 = tForX(x);
      const t1 = tForX(x + 1);
      const i0 = Math.floor(t0 / duration * data.length);
      const i1 = Math.max(i0 + 1, Math.floor(t1 / duration * data.length));
      let a = 0;
      let p = 0;
      for (let i = i0; i < i1 && i < data.length; i++) {
        const v = data[i];
        if (v.rms > a) a = v.rms;
        if (Math.abs(v.rms) > p) p = Math.abs(v.rms);
      }
      const h = a * height;
      ctx.fillStyle = col;
      ctx.globalAlpha = Math.max(0.25, Math.min(1, (p || a) / (peaks.peak || 0.1)));
      ctx.fillRect(x, mid - h / 2, 1, Math.max(1, h));
    }
    ctx.globalAlpha = 1;

    // playhead (mapeado a ventana)
    const px = ((current - vStart) / vDur) * width;
    if (px >= 0 && px <= width) {
      ctx.fillStyle = "#fff";
      ctx.fillRect(px - 0.5, 0, 1, height);
    }
    if (playhead != null) {
      const qx = ((playhead - vStart) / vDur) * width;
      ctx.fillStyle = "rgba(255,255,255,.35)";
      ctx.fillRect(qx - 0.5, 0, 1, height);
    }
  }, [peaks, duration, current, playhead, loop, accent, vStart, vEnd]);

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    if (!onViewChange) return;
    e.preventDefault();
    const rect = (e.currentTarget as HTMLCanvasElement).getBoundingClientRect();
    const rel = (e.clientX - rect.left) / rect.width;
    const vStart = viewStart ?? 0;
    const vEnd = viewEnd ?? duration;
    const vDur = Math.max(0.001, vEnd - vStart);
    const factor = e.deltaY < 0 ? 1 / 1.15 : 1.15;
    const newDur = Math.min(duration, Math.max(0.5, vDur * factor));
    const anchor = vStart + rel * vDur;
    let ns = anchor - rel * newDur;
    let ne = ns + newDur;
    if (ns < 0) { ne -= ns; ns = 0; }
    if (ne > duration) { ns -= (ne - duration); ne = duration; }
    onViewChange(Math.max(0, ns), Math.min(duration, ne));
  };
  return (
    <canvas
      ref={ref}
      role="img"
      aria-label={ariaLabel ?? "Forma de onda"}
      style={{ width: "100%", height: "100%", display: "block" }}
      onWheel={handleWheel}
      onPointerDown={(e) => {
        if (!onSeek) return;
        const rect = e.currentTarget.getBoundingClientRect();
        const rel = (e.clientX - rect.left) / rect.width;
        const vStart = viewStart ?? 0;
        const vEnd = viewEnd ?? duration;
        const t = vStart + rel * Math.max(0.001, vEnd - vStart);
        onSeek(Math.min(duration, Math.max(0, t)));
      }}
      onPointerMove={(e) => {
        if (!onHover) return;
        const rect = e.currentTarget.getBoundingClientRect();
        const rel = (e.clientX - rect.left) / rect.width;
        const vStart = viewStart ?? 0;
        const vEnd = viewEnd ?? duration;
        const t = vStart + rel * Math.max(0.001, vEnd - vStart);
        onHover(Math.min(duration, Math.max(0, t)));
      }}
      onPointerLeave={() => onHover?.(null)}
    />
  );
}