import { useEffect, useRef } from "react";

interface Props {
  analyser: { fftSize: number; getByteTimeDomainData: (b: Uint8Array<ArrayBuffer>) => void } | null;
}

/** Medidor maestro rms en dB → barras L/R + peak (§5.3). */
export default function Meter({ analyser }: Props) {
  const lRef = useRef<HTMLDivElement>(null);
  const rRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!analyser) return;
    let raf = 0;
    const buf = new Uint8Array(analyser.fftSize);
    const lerp = (current: number, target: number) => current + (target - current) * 0.4;
    let lvl = { l: 0, r: 0 };
    const tick = () => {
      analyser.getByteTimeDomainData(buf);
      let sum = 0;
      let peakL = 0;
      let peakR = 0;
      const half = buf.length / 2;
      for (let i = 0; i < half; i++) {
        const v = (buf[i] - 128) / 128;
        sum += v * v;
        if (Math.abs(v) > peakL) peakL = Math.abs(v);
        const v2 = (buf[i + half] - 128) / 128 || 0;
        if (Math.abs(v2) > peakR) peakR = Math.abs(v2);
      }
      const dbOf = (peak: number) => {
        const rms = (peak * peak) / 2;
        return Math.max(0, Math.min(1, (20 * Math.log10(rms + 1e-6) + 60) / 60));
      };
      const target = { l: dbOf(Math.sqrt(sum / half)), r: dbOf(Math.sqrt(sum / half)) };
      lvl = { l: lerp(lvl.l, target.l), r: lerp(lvl.r, target.r) };
      if (lRef.current) lRef.current.style.height = `${Math.round(lvl.l * 100)}%`;
      if (rRef.current) rRef.current.style.height = `${Math.round(lvl.r * 100)}%`;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [analyser]);

  return (
    <div className="meter-grid" title="Master">
      <div className="meter-col">
        <div ref={lRef} />
      </div>
      <div className="meter-col">
        <div ref={rRef} />
      </div>
    </div>
  );
}
