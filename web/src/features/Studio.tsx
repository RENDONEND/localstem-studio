import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, type Analysis, type AnalysisPatch, type Job, type Peaks, type RenderResult, type Stem } from "../api";
import WaveView, { fmtTime } from "../components/WaveView";
import Meter from "../components/Meter";
import { Metronome, StudioAudio } from "../audio";
import { useApp } from "../store";

const TONICS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const MODES = ["minor", "major"];

interface TrackConfUi {
  gain: number;
  pan: number;
  mute: boolean;
  solo: boolean;
}

export default function Studio() {
  const { t } = useTranslation();
  const jobId = useApp((s) => s.activeJob);
  const close = useApp((s) => s.closeStudio);

  const [job, setJob] = useState<Job | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [peaks, setPeaks] = useState<Record<string, Peaks>>({});
  const [conf, setConf] = useState<Record<string, TrackConfUi>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [loopOn, setLoopOn] = useState(false);
  const [loopA, setLoopA] = useState(0);
  const [loopB, setLoopB] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [bpmDraft, setBpmDraft] = useState("");
  const [metroOn, setMetroOn] = useState(false);
  const [tempo, setTempo] = useState(1);
  const [pitch, setPitch] = useState(0);
  const [specOn, setSpecOn] = useState(false);
  const [sampleMode, setSampleMode] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [renderRes, setRenderRes] = useState<RenderResult | null>(null);
  const [renderErr, setRenderErr] = useState("");

  const audioRef = useRef<StudioAudio | null>(null);
  const engineEl = useRef<StudioAudio | null>(null);
  const metroRef = useRef<Metronome | null>(null);
  const bpmTimer = useRef<number | null>(null);
  const tapsRef = useRef<number[]>([]);

  useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    setLoading(true);
    (async () => {
      try {
        const j = await api.job(jobId);
        if (!j.stems?.length && j.state === "done") {
          const fresh = await api.job(jobId);
          Object.assign(j, fresh);
        }
        if (cancelled) return;
        setJob(j);
        const stems = j.stems ?? [];
        setPeaks({});
        setConf({});

        const engine = new StudioAudio();
        engineEl.current = engine;
        engine.onTime = (tm) => !cancelled && setTime(tm);
        engine.onPlayState = (p) => !cancelled && setPlaying(p);
        audioRef.current = engine;

        let an: Analysis | null = j.analysis ?? null;
        if (!an && stems.length) an = await api.analysis(jobId).catch(() => null);
        if (cancelled) return;
        if (an) {
          setAnalysis(an);
          const metro = new Metronome(engine, an.tempo);
          metroRef.current = metro;
          setBpmDraft(String(Math.round(an.tempo.bpm)));
          
        }

        const pks: Record<string, Peaks> = {};
        const cfs: Record<string, TrackConfUi> = {};
        for (const st of stems) {
          cfs[st.name] = { gain: 0.9, pan: 0, mute: false, solo: false };
          if (st.peak_path) {
            pks[st.name] = await api.peaks(jobId, st.name).catch(() => ({ sr: 0, peak: 0, peaks: [] }));
          }
          if (cancelled) return;
        }
        if (!cancelled) {
          setPeaks(pks);
          setConf(cfs);
          setSelected(stems[0]?.name ?? null);
          setLoading(false);
        }
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : String(e));
          setLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
      if (bpmTimer.current) clearTimeout(bpmTimer.current);
      metroRef.current?.dispose();
      audioRef.current?.dispose();
    };
  }, [jobId]);

  const stems = job?.stems ?? [];
  const hasStems = stems.length > 0;
  const maxDur = analysis?.source.duration_s ?? 0;

  useEffect(() => {
    if (!analysis) return;
    const m = metroRef.current;
    if (m) m.setGrid(analysis.tempo);
  }, [analysis]);

  useEffect(() => {
    const m = metroRef.current;
    if (!m) return;
    if (playing && metroOn) m.start();
    else m.stop();
  }, [playing, metroOn]);

  const loadBuffers = async () => {
    const engine = engineEl.current;
    if (!engine || engine.allLoaded) return;
    for (const st of stems) {
      await engine.load(st.name, api.stemUrl(jobId!, st.name, st.format));
    }
  };

  const togglePlay = async () => {
    const engine = engineEl.current;
    if (!engine) return;
    await loadBuffers();
    if (engine.isPlaying) engine.pause();
    else {
      await engine.play();
      metroRef.current?.sync();
    }
    setPlaying(engine.isPlaying);
  };

  const toggleLoop = () => {
    const engine = engineEl.current;
    const on = !loopOn;
    setLoopOn(on);
    if (engine) engine.loop.enabled = on;
  };

  const setPointA = () => {
    const engine = engineEl.current;
    const a = engine?.currentTime ?? time;
    setLoopA(a);
    if (engine) {
      engine.loop.a = a;
      if (!engine.loop.enabled) {
        engine.loop.enabled = true;
        setLoopOn(true);
      }
    }
  };
  const setPointB = () => {
    const engine = engineEl.current;
    const b = engine?.currentTime ?? time;
    setLoopB(b);
    if (engine) {
      engine.loop.b = b;
      if (!engine.loop.enabled) {
        engine.loop.enabled = true;
        setLoopOn(true);
      }
    }
  };

  const setTrack = (name: string, patch: Partial<TrackConfUi>) => {
    setConf((c) => ({ ...c, [name]: { ...c[name], ...patch } }));
    engineEl.current?.setConf(name, patch);
  };

  const applyTempoPitch = (rate: number, semis: number) => {
    setTempo(rate);
    setPitch(semis);
    engineEl.current?.setTempoPitch(rate, semis * 100);
  };

  const toggleSampleMode = async () => {
    const engine = engineEl.current;
    const on = !sampleMode;
    setSampleMode(on);
    if (!engine) return;
    if (on) {
      await loadBuffers();
      const span = Math.min(8, maxDur || 8);
      engine.loop.enabled = true;
      engine.loop.a = 0;
      engine.loop.b = span;
      setLoopOn(true);
      setLoopA(0);
      setLoopB(span);
      if (selected) {
        for (const st of stems) setTrack(st.name, { solo: st.name === selected });
      }
      engine.seek(0);
      await engine.play();
      setPlaying(true);
    } else {
      engine.loop.enabled = false;
      setLoopOn(false);
      for (const st of stems) setTrack(st.name, { solo: false });
    }
  };

  const handleRender = async () => {
    if (!jobId || !stems.length) return;
    setRendering(true);
    setRenderErr("");
    setRenderRes(null);
    try {
      const specs = stems.map((st) => {
        const c = conf[st.name] ?? { gain: 0.9, pan: 0, mute: false, solo: false };
        return { name: st.name, gain: c.gain, pan: c.pan, mute: c.mute, solo: c.solo };
      });
      const res = await api.render(jobId, { stems: specs, tempo, pitch, format: "wav" });
      setRenderRes(res);
    } catch (e) {
      setRenderErr(e instanceof Error ? e.message : String(e));
    }
    setRendering(false);
  };

  const patchAnalysis = async (payload: AnalysisPatch) => {
    if (!jobId) return;
    setSaving(true);
    setSaved(false);
    try {
      const a = await api.patchAnalysis(jobId, payload);
      setAnalysis(a);
      setSaved(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    setTimeout(() => setSaved(false), 2000);
    setSaving(false);
  };

  const commitBpm = (v: number) => {
    if (!(v > 0)) return;
    const b = Math.min(400, Math.max(20, Math.round(v)));
    metroRef.current?.setBpm(b);
    if (bpmTimer.current) clearTimeout(bpmTimer.current);
    bpmTimer.current = window.setTimeout(() => {
      patchAnalysis({ bpm: b }).catch(() => undefined);
    }, 400);
  };

  const onBpmChange = (raw: string) => {
    setBpmDraft(raw);
    const v = Number(raw);
    if (raw.trim() !== "" && Number.isFinite(v)) commitBpm(v);
  };

  const baseBpm = (): number => {
    const v = Number(bpmDraft);
    return v > 0 ? v : analysis?.tempo.bpm ?? 120;
  };

  const tapTempo = () => {
    const now = Date.now() / 1000;
    const taps = [...tapsRef.current, now].filter((ts) => now - ts < 3);
    tapsRef.current = taps;
    if (taps.length < 2) return;
    const ivls: number[] = [];
    for (let i = 1; i < taps.length; i++) ivls.push(taps[i] - taps[i - 1]);
    const recent = ivls.slice(-8);
    if (!recent.length) return;
    const avg = recent.reduce((s, x) => s + x, 0) / recent.length;
    commitBpm(Math.round(60 / avg));
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
      switch (e.key) {
        case " ":
          e.preventDefault();
          togglePlay();
          break;
        case "l":
        case "L":
          toggleLoop();
          break;
        case "ArrowRight":
          engineEl.current?.seek((engineEl.current?.currentTime ?? 0) + 5);
          break;
        case "ArrowLeft":
          engineEl.current?.seek((engineEl.current?.currentTime ?? 0) - 5);
          break;
        case "m":
        case "M":
          if (selected) setTrack(selected, { mute: !(conf[selected]?.mute ?? false) });
          break;
        case "s":
        case "S":
          if (selected) setTrack(selected, { solo: !(conf[selected]?.solo ?? false) });
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (loading) return <div className="muted">{t("loadingStudio")}</div>;
  if (error) return <div className="err" role="alert">{error}</div>;
  if (!job) return <div className="muted">{t("noJob")}</div>;

  return (
    <div className="studio">
      <div className="card toolbar">
        <div className="transport">
          <button
            className="btn"
            disabled={!hasStems}
            onClick={togglePlay}
            aria-pressed={playing}
            aria-label={playing ? t("pause") : t("play")}
          >
            {playing ? t("pause") : t("play")}
          </button>
          <button
            className="btn secondary"
            disabled={!hasStems}
            onClick={() => {
              engineEl.current?.stop();
              setPlaying(false);
            }}
          >
            {t("stopBtn")}
          </button>
          <span className="time" aria-live="off" aria-label={`${t("time")}: ${fmtTime(time)} / ${fmtTime(maxDur)}`}>
            {fmtTime(time)} / {fmtTime(maxDur)}
          </span>
          <label className="loopbox">
            <input type="checkbox" checked={loopOn} onChange={toggleLoop} />
            {t("loop")}
            <button onClick={setPointA} disabled={!loopOn}>
              {t("loopA")} {fmtTime(loopA)}
            </button>
            <button onClick={setPointB} disabled={!loopOn}>
              {t("loopB")} {fmtTime(loopB)}
            </button>
          </label>
        </div>
        <Meter analyser={engineEl.current?.analyser ?? null} />
        <div className="transport" style={{ alignItems: "center" }}>
          <input
            type="number"
            min={20}
            max={400}
            value={bpmDraft}
            disabled={!analysis}
            title={t("editBpm")}
            style={{ width: 76 }}
            onChange={(e) => onBpmChange(e.target.value)}
          />
          <button className="btn secondary" disabled={!analysis} onClick={() => commitBpm(baseBpm() / 2)}>
            {t("halve")}
          </button>
          <button className="btn secondary" disabled={!analysis} onClick={() => commitBpm(baseBpm() * 2)}>
            {t("double")}
          </button>
          <button className="btn secondary" disabled={!analysis} onClick={tapTempo}>
            {t("tapTempo")}
          </button>
          {analysis && (
            <>
              <span className="chip">
                {Math.round(baseBpm())} {t("bpm")}
                {analysis.tempo.confidence < 0.5 ? " ~" : ""} · {Math.round(analysis.tempo.confidence * 100)}%
              </span>
              <span className="chip">
                {analysis.key.tonic} {analysis.key.mode} · {analysis.key.camelot}
              </span>
            </>
          )}
          <button
            className="btn secondary"
            disabled={!hasStems || !analysis}
            onClick={() => setMetroOn((v) => !v)}
            title={t("metronome")}
            style={metroOn ? { background: "var(--accent)", color: "#fff", borderColor: "var(--accent)" } : undefined}
          >
            {t("metronome")}
          </button>
        </div>
        <div className="transport" style={{ alignItems: "center", gap: 8 }}>
          <label className="chip" title={t("tempoPct")}>
            {t("tempoPct")}
            <input
              type="range" min={50} max={200} step={1}
              value={Math.round(tempo * 100)}
              style={{ width: 110 }}
              aria-label={t("tempoPct")}
              onChange={(e) => applyTempoPitch(Number(e.target.value) / 100, pitch)}
            />
            <b>{Math.round(tempo * 100)}%</b>
          </label>
          <label className="chip" title={t("pitch")}>
            {t("pitch")}
            <input
              type="range" min={-12} max={12} step={1}
              value={pitch}
              style={{ width: 90 }}
              aria-label={t("pitch")}
              onChange={(e) => applyTempoPitch(tempo, Number(e.target.value))}
            />
            <b>{pitch > 0 ? `+${pitch}` : pitch} st</b>
          </label>
          <button
            className="btn secondary"
            onClick={() => setSpecOn((v) => !v)}
            title={t("spectrogram")}
            style={specOn ? { background: "var(--accent)", color: "#fff", borderColor: "var(--accent)" } : undefined}
          >
            {t("spectrogram")}
          </button>
          <button className="btn" disabled={rendering || !hasStems} onClick={handleRender}>
            {rendering ? t("rendering") : t("renderMix")}
          </button>
          {renderRes && (
            <a className="btn secondary ok" style={{ textDecoration: "none" }} href={api.renderUrl(jobId!, renderRes.format)} download>
              {renderRes.filename} · {(renderRes.size / 1048576).toFixed(1)} MB
            </a>
          )}
          {renderErr && <span className="err" style={{ fontSize: 12 }}>{renderErr}</span>}
        </div>
<button
            className="btn secondary"
            disabled={!hasStems}
            onClick={toggleSampleMode}
            title={t("sampleMode")}
            style={sampleMode ? { background: "var(--accent)", color: "#fff", borderColor: "var(--accent)" } : undefined}
          >
            {t("sampleMode")}
          </button>
          <button className="btn secondary" onClick={close} style={{ marginLeft: "auto" }}>
            {t("close")}
          </button>
        {sampleMode && (
          <span className="chip muted" style={{ fontSize: 11 }}>
            {t("samplePreview")} 0–{fmtTime(Math.min(8, maxDur))}{selected ? ` · ${selected}` : ""}
          </span>
        )}
      </div>

      {!hasStems && (
        <div className="card">
          <span className="muted">{t("noStems")}</span>
        </div>
      )}

      <div className="row">
        <b>{t("stems")}</b>
        <span className="muted">
          {job.title} · {stems.length}
        </span>
      </div>

      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {stems.map((st: Stem) => (
          <TrackRow
            key={st.name}
            stem={st}
            conf={conf[st.name]}
            peaks={peaks[st.name]}
            duration={maxDur}
            current={time}
            loop={loopOn ? { enabled: true, a: loopA, b: loopB } : undefined}
            selected={selected === st.name}
            onSelect={() => setSelected(st.name)}
            onChange={(p) => setTrack(st.name, p)}
            onSeek={(tk) => {
              engineEl.current?.seek(tk);
              metroRef.current?.sync();
            }}
            t={t}
            jobId={jobId!}
          />
        ))}
      </div>

      {specOn && hasStems && (
        <div className="card">
          <b>{t("spectrogram")}</b>
          <div style={{ marginTop: 8 }}>
            <Spectrogram analyser={engineEl.current?.analyser ?? null} />
          </div>
        </div>
      )}

      {analysis && <AnalysisPanel a={analysis} t={t} saving={saving} saved={saved} onSave={patchAnalysis} />}
    </div>
  );
}

interface RowProps {
  stem: Stem;
  conf: TrackConfUi;
  peaks?: Peaks;
  duration: number;
  current: number;
  loop?: { enabled: boolean; a: number; b: number };
  selected: boolean;
  onSelect: () => void;
  onChange: (p: Partial<TrackConfUi>) => void;
  onSeek: (t: number) => void;
  t: (k: string, o?: Record<string, unknown>) => string;
  jobId: string;
}

function TrackRow({ stem, conf, peaks, duration, current, loop, selected, onSelect, onChange, onSeek, t, jobId }: RowProps) {
  const c = conf ?? { gain: 0.9, pan: 0, mute: false, solo: false };
  const [playhead, setPlayhead] = useState<number | null>(null);
  return (
    <div
      className="trackrow"
      role="group"
      aria-label={stem.name}
      onClick={onSelect}
      style={{ outline: selected ? "1px solid color-mix(in srgb, var(--accent) 60%, transparent)" : "1px solid transparent", background: selected ? "rgba(79,140,255,.05)" : "transparent", borderRadius: 8 }}
    >
      <div className="tracklabel">
        <b>{stem.name.replace(/_/g, " ")}</b>
        <span className="dur">{fmtTime(duration)} · {stem.format.toUpperCase()}</span>
        <div className="row" style={{ gap: 6 }}>
          <a className="btn secondary" style={{ padding: "3px 9px", fontSize: 11, textDecoration: "none" }} href={api.stemUrl(jobId, stem.name, stem.format)} download>
            {t("downloadStem")}
          </a>
        </div>
      </div>
      <div className="wavewrap">
        {peaks ? (
          <WaveView 
            peaks={peaks}
            duration={duration}
            current={current}
            playhead={playhead ?? undefined}
            loop={loop}
            onSeek={onSeek}
            onHover={(tk) => setPlayhead(tk)}
          />
        ) : (
          <div className="muted" style={{ textAlign: "center", lineHeight: "72px" }}>{t("loadFailure")}</div>
        )}
      </div>
      <div className="mixer">
        <div className="fader">
          <span className="fval">{Math.round(c.gain * 100)}</span>
          <input
            type="range"
            min={0}
            max={1}
            step={0.01}
            value={c.gain}
            title={t("fader")}
            aria-label={`${t("fader")} ${stem.name}`}
            aria-valuetext={`${Math.round(c.gain * 100)}%`}
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => onChange({ gain: Number(e.target.value) })}
          />
        </div>
        <div className="fader" onClick={(e) => e.stopPropagation()}>
          <div style={{ display: "flex", gap: 4 }}>
            <button
              className={c.mute ? "on" : ""}
              title={`${t("mute")} ${stem.name}`}
              aria-label={`${t("mute")} ${stem.name}`}
              aria-pressed={c.mute}
              onClick={() => onChange({ mute: !c.mute })}
            >
              M
            </button>
            <button
              className={c.solo ? "on" : ""}
              title={`${t("solo")} ${stem.name}`}
              aria-label={`${t("solo")} ${stem.name}`}
              aria-pressed={c.solo}
              onClick={() => onChange({ solo: !c.solo })}
            >
              S
            </button>
          </div>
          <div className="panbox">
            <span className="fval">{c.pan === 0 ? "C" : c.pan < 0 ? `${Math.round(c.pan * 100)}L` : `${Math.round(c.pan * 100)}R`}</span>
            <input
              type="range" min={-1} max={1} step={0.01} data-pan value={c.pan}
              title={`${t("pan")} ${stem.name}`}
              aria-label={`${t("pan")} ${stem.name}`}
              aria-valuetext={c.pan === 0 ? "C" : c.pan < 0 ? `${Math.round(c.pan * 100)}L` : `${Math.round(c.pan * 100)}R`}
              onChange={(e) => onChange({ pan: Number(e.target.value) })}
            />
          </div>
        </div>
      </div>
    </div>
  );
}

/** Espectrograma en vivo: columnas espectrales que se desplazan a la izquierda.
 *  Usa el AnalyserNode del motor (sin librerías externas). */
function Spectrogram({ analyser, height = 140 }: { analyser: AnalyserNode | null; height?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!analyser) return;
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const W = canvas.width;
    const H = canvas.height;
    const bins = analyser.frequencyBinCount;
    const data = new Uint8Array(bins);
    let raf = 0;
    let disposed = false;

    ctx.fillStyle = "#0b0f16";
    ctx.fillRect(0, 0, W, H);

    const draw = () => {
      if (disposed) return;
      raf = requestAnimationFrame(draw);
      analyser.getByteFrequencyData(data);
      ctx.drawImage(canvas, 1, 0, W - 1, H, 0, 0, W - 1, H);
      ctx.fillStyle = "#0b0f16";
      ctx.fillRect(W - 1, 0, 1, H);
      let peak = 0;
      for (let i = 0; i < bins; i++) if (data[i] > peak) peak = data[i];
      const heat = Math.round((peak / 255) * 210) + 30;
      ctx.fillStyle = `rgb(${heat},${Math.min(255, 50 + heat)},255)`;
      for (let i = 0; i < bins; i++) {
        const v = data[i] / 255;
        if (v < 0.02) continue;
        const y = H - Math.round(v * (H - 4 * Math.log1p(i)));
        ctx.fillRect(W - 1, y, 1, H - y);
      }
    };
    raf = requestAnimationFrame(draw);
    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
    };
  }, [analyser]);

  return (
    <canvas
      ref={ref}
      width={720}
      height={height}
      style={{ width: "100%", background: "#0b0f16", borderRadius: 8, display: "block" }}
    />
  );
}

function AnalysisPanel({
  a,
  t,
  saving,
  saved,
  onSave,
}: {
  a: Analysis;
  t: (k: string) => string;
  saving: boolean;
  saved: boolean;
  onSave: (p: AnalysisPatch) => void;
}) {
  const [tonic, setTonic] = useState(a.key.tonic);
  const [mode, setMode] = useState(a.key.mode);
  const [ts, setTs] = useState(a.time_signature ?? "");

  return (
    <div className="card">
      <b>{t("analysis")}</b>
      <div className="analysis-panel" style={{ marginTop: 10 }}>
        <div className="metric">
          <div className="k">{t("keyName")}</div>
          <div className="edit">
            <select value={tonic} onChange={(e) => setTonic(e.target.value)}>
              {TONICS.map((x) => (
                <option key={x} value={x}>{x}</option>
              ))}
            </select>
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              {MODES.map((x) => (
                <option key={x} value={x}>{x}</option>
              ))}
            </select>
          </div>
          <div className="muted" style={{ marginTop: 4 }}>
            {t("camelot")}: <b>{a.key.camelot}</b> · {t("confidence")}: {(a.key.confidence * 100).toFixed(0)}%
          </div>
        </div>
        {a.time_signature && (
          <div className="metric">
            <div className="k">{t("timeSignature")}</div>
            <div className="edit">
              <input
                type="text"
                value={ts}
                placeholder="4/4"
                onChange={(e) => setTs(e.target.value)}
                onBlur={() => {
                  const v = ts.trim();
                  if (v && v !== a.time_signature) onSave({ time_signature: v });
                }}
              />
            </div>
          </div>
        )}
        <div className="metric">
          <div className="k">{t("stylesTitle")}</div>
          <div className="v" style={{ fontSize: 13, fontWeight: 500, display: "flex", flexDirection: "column", gap: 4 }}>
            {(a.genres ?? []).length
              ? (a.genres ?? []).map((g) => (
                  <span key={g.name}>
                    {g.name} · {Math.round(g.probability * 100)}%{g.approximate ? ` ~${t("approximateStyle")}` : ""}
                    <span className="muted" style={{ display: "block", fontSize: 11, fontWeight: 400 }}>{g.path}</span>
                  </span>
                ))
              : "—"}
          </div>
        </div>
        <div className="metric">
          <div className="k">{t("loudness")}</div>
          <div className="v">
            {a.loudness.lufs != null ? `${a.loudness.lufs.toFixed(1)} LUFS` : "—"}
            <span className="muted" style={{ fontSize: 12, marginLeft: 8 }}>{t("peak")}: {a.loudness.peak_db != null ? `${a.loudness.peak_db.toFixed(1)} dB` : "—"}</span>
          </div>
        </div>
        {a.time_signature && (
          <div className="metric">
            <div className="k">{t("timeSignature")}</div>
            <div className="v">{a.time_signature}</div>
          </div>
        )}
        {(a.chords?.length ?? 0) > 0 && (
          <div className="metric" style={{ gridColumn: "1 / -1" }}>
            <div className="k">{t("chords")}</div>
            <div className="v" style={{ display: "flex", flexWrap: "wrap", gap: 6, fontSize: 13 }}>
              {(a.chords ?? []).map((c, i) => (
                <span key={i} className="chip" title={`${fmtTime(c.t)} · ${(c.confidence * 100).toFixed(0)}%`}>
                  {c.label}
                </span>
              ))}
            </div>
          </div>
        )}
        {(a.sections?.length ?? 0) > 0 && (
          <div className="metric" style={{ gridColumn: "1 / -1" }}>
            <div className="k">{t("sections")}</div>
            <div className="v" style={{ display: "flex", flexWrap: "wrap", gap: 6, fontSize: 13 }}>
              {(a.sections ?? []).map((s, i) => (
                <span key={i} className="chip" title={`${fmtTime(s.t)} · ${s.dur.toFixed(1)}s`}>
                  {t(`section_${s.label}`)} <span className="muted">{fmtTime(s.t)}</span>
                </span>
              ))}
            </div>
          </div>
        )}
        {(a.mood?.length ?? 0) > 0 && (
          <div className="metric">
            <div className="k">{t("mood")}</div>
            <div className="v" style={{ display: "flex", flexWrap: "wrap", gap: 6, fontSize: 13 }}>
              {(a.mood ?? []).map((m, i) => (
                <span key={i} className="chip" title={`${(m.confidence * 100).toFixed(0)}%`}>
                  {t(`mood_${m.label}`)}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn" disabled={saving} onClick={() => onSave({ tonic, mode })}>
          {saving ? "…" : t("saveAnalysis")}
        </button>
        {saved && <span className="ok">{t("saved")}</span>}
      </div>
    </div>
  );
}
