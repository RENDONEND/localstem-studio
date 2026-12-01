import { useEffect, useRef, useState } from "react";
import type { Peaks } from "../api";

interface Props {
  peaks: Peaks;
  duration: number;
  current: number;
  playhead?: number;
  loop?: { enabled: boolean; a: number; b: number };
  accent?: string;
  ariaLabel?: string;
  viewStart?: number;
  viewEnd?: number;
  onSeek?: (t: number) => void;
  onHover?: (t: number | null) => void;
  onViewChange?: (start: number, end: number) => void;
  /** Enable zoom/pan interaction */
  interactive?: boolean;
}

/** Forma de onda desde peaks del servidor (§4.2): canvas propio, sin librería. */
export default function WaveView({
  peaks,
  duration,
  current,
  playhead,
  loop,
  accent,
  ariaLabel,
  viewStart,
  viewEnd,
  onSeek,
  onHover,
  onViewChange,
  interactive = true,
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const vStart = Math.max(0, viewStart ?? 0);
  const vEnd = Math.min(duration, viewEnd ?? duration);
  const [isPanning, setIsPanning] = useState(false);
  const panStartRef = useRef<{ x: number; vStart: number; vEnd: number } | null>(null);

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
    const isZoomed = vDur < duration * 0.95;

    // indicador de zoom (mini-mapa)
    if (isZoomed && interactive) {
      const miniH = 4;
      const miniY = height - miniH - 2;
      ctx.fillStyle = "rgba(0,0,0,.3)";
      ctx.fillRect(0, miniY, width, miniH);
      ctx.fillStyle = "rgba(94,106,210,.6)";
      const ms = (vStart / duration) * width;
      const me = (vEnd / duration) * width;
      ctx.fillRect(ms, miniY, Math.max(2, me - ms), miniH);
    }

    // bucle A-B (mapeado a ventana)
    if (loop?.enabled && duration > 0) {
      const ax = (loop.a / duration) * width;
      const bx = (loop.b / duration) * width;
      ctx.fillStyle = "rgba(94,106,210,.12)";
      ctx.fillRect(Math.max(0, ax), 0, Math.max(0, bx - ax), height);
      ctx.strokeStyle = "rgba(94,106,210,.5)";
      ctx.lineWidth = 1;
      if (ax > 0) {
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
    const col = accent ?? "#5e6ad2";
    const tForX = (x: number) => vStart + (x / width) * vDur;
    for (let x = 0; x < width; x++) {
      const t0 = tForX(x);
      const t1 = tForX(x + 1);
      const i0 = Math.floor((t0 / duration) * data.length);
      const i1 = Math.max(i0 + 1, Math.floor((t1 / duration) * data.length));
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
  }, [peaks, duration, current, playhead, loop, accent, vStart, vEnd, interactive]);

  // Wheel zoom
  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    if (!onViewChange || !interactive) return;
    e.preventDefault();
    const rect = e.currentTarget.getBoundingClientRect();
    const rel = (e.clientX - rect.left) / rect.width;
    const vStart = viewStart ?? 0;
    const vEnd = viewEnd ?? duration;
    const vDur = Math.max(0.001, vEnd - vStart);
    const factor = e.deltaY < 0 ? 1 / 1.2 : 1.2;
    const newDur = Math.min(duration, Math.max(0.5, vDur * factor));
    const anchor = vStart + rel * vDur;
    let ns = anchor - rel * newDur;
    let ne = ns + newDur;
    if (ns < 0) {
      ne -= ns;
      ns = 0;
    }
    if (ne > duration) {
      ns -= ne - duration;
      ne = duration;
    }
    onViewChange(Math.max(0, ns), Math.min(duration, ne));
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!onViewChange || !interactive || !isPanning || !panStartRef.current) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const dx = e.clientX - panStartRef.current.x;
    const width = rect.width;
    const vDur = panStartRef.current.vEnd - panStartRef.current.vStart;
    const timePerPixel = vDur / width;
    const deltaTime = -dx * timePerPixel;
    let ns = panStartRef.current.vStart + deltaTime;
    let ne = panStartRef.current.vEnd + deltaTime;
    if (ns < 0) {
      ne -= ns;
      ns = 0;
    }
    if (ne > duration) {
      ns -= ne - duration;
      ne = duration;
    }
    onViewChange(Math.max(0, ns), Math.min(duration, ne));
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!isPanning) return;
    setIsPanning(false);
    panStartRef.current = null;
    e.currentTarget.releasePointerCapture(e.pointerId);
  };

  // Click to seek
  const handleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!onSeek) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const rel = (e.clientX - rect.left) / rect.width;
    const vStart = viewStart ?? 0;
    const vEnd = viewEnd ?? duration;
    const t = vStart + rel * Math.max(0.001, vEnd - vStart);
    onSeek(Math.min(duration, Math.max(0, t)));
  };

  // Hover for time tooltip
  const handlePointerMoveHover = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!onHover) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const rel = (e.clientX - rect.left) / rect.width;
    const vStart = viewStart ?? 0;
    const vEnd = viewEnd ?? duration;
    const t = vStart + rel * Math.max(0.001, vEnd - vStart);
    onHover(Math.min(duration, Math.max(0, t)));
  };

  const handlePointerLeave = () => onHover?.(null);

  const handlePointerMoveCombined = (e: React.PointerEvent<HTMLCanvasElement>) => {
    handlePointerMove(e);
    handlePointerMoveHover(e);
  };

  // Pointer down: handles both seek (when not zoomed) and pan start (when zoomed)
  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!interactive) return;
    const vDur = (viewEnd ?? duration) - (viewStart ?? 0);
    const isZoomed = vDur < duration * 0.95;

    if (isZoomed) {
      // Start panning on zoomed waveform
      if (!onViewChange) return;
      const startX = e.clientX;
      panStartRef.current = { x: startX, vStart: viewStart ?? 0, vEnd: viewEnd ?? duration };
      setIsPanning(true);
      e.currentTarget.setPointerCapture(e.pointerId);
    } else {
      // Seek on pointerdown when not zoomed (more responsive than click)
      if (!onSeek) return;
      if (isPanning) return;
      const rect = e.currentTarget.getBoundingClientRect();
      const rel = (e.clientX - rect.left) / rect.width;
      const vStart = viewStart ?? 0;
      const vEnd = viewEnd ?? duration;
      const t = vStart + rel * Math.max(0.001, vEnd - vStart);
      onSeek(Math.min(duration, Math.max(0, t)));
    }
  };

  return (
    <canvas
      ref={ref}
      role="img"
      aria-label={ariaLabel ?? "Forma de onda"}
      style={{
        width: "100%",
        height: "100%",
        display: "block",
        cursor: interactive ? (isPanning ? "grabbing" : "grab") : "crosshair",
      }}
      onWheel={handleWheel}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMoveCombined}
      onPointerUp={handlePointerUp}
      onPointerLeave={handlePointerUp}
      onClick={handleClick}
      onMouseLeave={handlePointerLeave}
    />
  );
}
