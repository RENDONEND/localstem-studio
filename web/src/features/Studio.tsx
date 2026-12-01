import { useEffect, useRef, useState, useCallback } from "react";
import { useTranslation } from "react-i18next";
import { Download, GripVertical, Loader2, Pause, Play, Redo2, Square, Undo2, X } from "lucide-react";
import { api, type Analysis, type AnalysisPatch, type Job, type Peaks, type RenderResult, type Stem } from "../api";
import WaveView from "../components/WaveView";
import Meter from "../components/Meter";
import { Metronome, StudioAudio } from "../audio";
import { useApp } from "../store";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { toast } from "@/hooks/use-toast";
import { cn, fmtTime } from "@/lib/utils";

const TONICS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const MODES = ["minor", "major"];

interface TrackConfUi {
  gain: number;
  pan: number;
  mute: boolean;
  solo: boolean;
}

interface SessionState {
  conf: Record<string, TrackConfUi>;
  loopOn: boolean;
  loopA: number;
  loopB: number;
  tempo: number;
  pitch: number;
  selected: string | null;
  viewStart: number;
  viewEnd: number;
  trackOrder: string[];
}

const STORAGE_KEY = "localstem_studio_session";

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
  const [renderProgress, setRenderProgress] = useState<{ stage: string; pct: number } | null>(null);
  const [showRenderDialog, setShowRenderDialog] = useState(false);
  const [renderFormat, setRenderFormat] = useState<"wav" | "flac" | "mp3">("wav");
  const [renderStems, setRenderStems] = useState<Record<string, boolean>>({});
  const [viewStart, setViewStart] = useState(0);
  const [viewEnd, setViewEnd] = useState(0);
  const [trackOrder, setTrackOrder] = useState<string[]>([]);
  const [draggingTrack, setDraggingTrack] = useState<string | null>(null);
  const [masterGain, setMasterGain] = useState(0.9);
  const [showSessionRestore, setShowSessionRestore] = useState(false);

  const audioRef = useRef<StudioAudio | null>(null);
  const engineEl = useRef<StudioAudio | null>(null);
  const metroRef = useRef<Metronome | null>(null);
  const bpmTimer = useRef<number | null>(null);
  const tapsRef = useRef<number[]>([]);
  const undoStack = useRef<Record<string, TrackConfUi>[]>([]);
  const redoStack = useRef<Record<string, TrackConfUi>[]>([]);
  const maxUndo = 50;
  const sessionLoadedRef = useRef(false);

  // Session persistence
  const saveSession = useCallback(() => {
    if (!jobId) return;
    const session: SessionState = {
      conf,
      loopOn,
      loopA,
      loopB,
      tempo,
      pitch,
      selected,
      viewStart,
      viewEnd,
      trackOrder,
    };
    try {
      localStorage.setItem(`${STORAGE_KEY}_${jobId}`, JSON.stringify(session));
    } catch {
      // ignore quota errors
    }
  }, [jobId, conf, loopOn, loopA, loopB, tempo, pitch, selected, viewStart, viewEnd, trackOrder]);

  const loadSession = useCallback(() => {
    if (!jobId) return null;
    try {
      const stored = localStorage.getItem(`${STORAGE_KEY}_${jobId}`);
      if (stored) return JSON.parse(stored) as SessionState;
    } catch {
      // ignore
    }
    return null;
  }, [jobId]);

  const cloneConf = (value: Record<string, TrackConfUi>) =>
    JSON.parse(JSON.stringify(value)) as Record<string, TrackConfUi>;

  const saveUndo = (currentConf: Record<string, TrackConfUi>) => {
    undoStack.current.push(cloneConf(currentConf));
    if (undoStack.current.length > maxUndo) undoStack.current.shift();
    redoStack.current = [];
  };

  const undo = () => {
    if (undoStack.current.length === 0) return;
    const prev = undoStack.current.pop()!;
    redoStack.current.push(cloneConf(conf));
    setConf(prev);
    if (engineEl.current) {
      for (const [name, c] of Object.entries(prev)) engineEl.current.setConf(name, c);
    }
  };

  const redo = () => {
    if (redoStack.current.length === 0) return;
    const next = redoStack.current.pop()!;
    undoStack.current.push(cloneConf(conf));
    setConf(next);
    if (engineEl.current) {
      for (const [name, c] of Object.entries(next)) engineEl.current.setConf(name, c);
    }
  };

  useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    setLoading(true);
    void (async () => {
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
        undoStack.current = [];
        redoStack.current = [];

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
        const initialOrder = stems.map((s) => s.name);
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
          setTrackOrder(initialOrder);

          // Load session after initial state is set
          if (!sessionLoadedRef.current) {
            sessionLoadedRef.current = true;
            const session = loadSession();
            if (session) {
              // Only restore if stems match
              const sessionStems = Object.keys(session.conf).sort().join(",");
              const currentStems = stems
                .map((s) => s.name)
                .sort()
                .join(",");
              if (sessionStems === currentStems) {
                setConf(session.conf);
                setLoopOn(session.loopOn);
                setLoopA(session.loopA);
                setLoopB(session.loopB);
                setTempo(session.tempo);
                setPitch(session.pitch);
                setSelected(session.selected);
                setViewStart(session.viewStart);
                setViewEnd(session.viewEnd || an?.source.duration_s || 0);
                setTrackOrder(session.trackOrder.length === stems.length ? session.trackOrder : initialOrder);
                // Apply to engine
                Object.entries(session.conf).forEach(([name, c]) => engine.setConf(name, c));
                engine.setTempoPitch(session.tempo, session.pitch * 100);
                if (session.loopOn) {
                  engine.loop.enabled = true;
                  engine.loop.a = session.loopA;
                  engine.loop.b = session.loopB;
                }
                setShowSessionRestore(true);
                setTimeout(() => setShowSessionRestore(false), 3000);
              } else {
                setViewEnd(an?.source.duration_s || 0);
              }
            } else {
              setViewEnd(an?.source.duration_s || 0);
            }
          }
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
  }, [jobId, loadSession]);

  // Auto-save session on changes
  useEffect(() => {
    if (sessionLoadedRef.current && jobId) {
      saveSession();
    }
  }, [conf, loopOn, loopA, loopB, tempo, pitch, selected, viewStart, viewEnd, trackOrder, jobId, saveSession]);

  const stems = job?.stems ?? [];
  const hasStems = stems.length > 0;
  const maxDur = analysis?.source.duration_s ?? 0;
  const orderedStems =
    trackOrder.length === stems.length
      ? trackOrder.map((name) => stems.find((s) => s.name === name)!).filter(Boolean)
      : stems;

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
    setConf((c) => {
      const next = { ...c, [name]: { ...c[name], ...patch } };
      saveUndo(c);
      return next;
    });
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

  const openRenderDialog = () => {
    const initialStems: Record<string, boolean> = {};
    orderedStems.forEach((st) => {
      initialStems[st.name] = !conf[st.name]?.mute && !conf[st.name]?.solo;
    });
    setRenderStems(initialStems);
    setRenderFormat("wav");
    setRenderRes(null);
    setRenderErr("");
    setRenderProgress(null);
    setShowRenderDialog(true);
  };

  const shortcutHandlers = useRef({ openRenderDialog, redo, setTrack, toggleLoop, togglePlay, undo });
  shortcutHandlers.current = { openRenderDialog, redo, setTrack, toggleLoop, togglePlay, undo };

  const handleRender = async () => {
    if (!jobId || !stems.length) return;
    setRendering(true);
    setRenderErr("");
    setRenderRes(null);
    setRenderProgress({ stage: t("preparing"), pct: 0 });
    try {
      const specs = orderedStems
        .filter((st) => renderStems[st.name])
        .map((st) => {
          const c = conf[st.name] ?? { gain: 0.9, pan: 0, mute: false, solo: false };
          return { name: st.name, gain: c.gain, pan: c.pan, mute: c.mute, solo: c.solo };
        });
      const res = await api.render(jobId, { stems: specs, tempo, pitch, format: renderFormat });
      setRenderRes(res);
      setRenderProgress({ stage: t("renderComplete"), pct: 100 });
      toast({ title: t("renderComplete"), description: `${res.filename} · ${(res.size / 1048576).toFixed(1)} MB` });
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setRenderErr(message);
      setRenderProgress(null);
      toast({ variant: "destructive", title: t("error"), description: message });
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
      toast({ title: t("saved") });
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setError(message);
      toast({ variant: "destructive", title: t("error"), description: message });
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
    return v > 0 ? v : (analysis?.tempo.bpm ?? 120);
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

  // Drag and drop reordering
  const handleDragStart = (e: React.DragEvent, trackName: string) => {
    setDraggingTrack(trackName);
    e.dataTransfer.effectAllowed = "move";
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
  };

  const handleDrop = (e: React.DragEvent, targetTrack: string) => {
    e.preventDefault();
    if (!draggingTrack || draggingTrack === targetTrack) {
      setDraggingTrack(null);
      return;
    }
    setTrackOrder((prev) => {
      const fromIdx = prev.indexOf(draggingTrack);
      const toIdx = prev.indexOf(targetTrack);
      if (fromIdx === -1 || toIdx === -1) return prev;
      const next = [...prev];
      const [removed] = next.splice(fromIdx, 1);
      next.splice(toIdx, 0, removed);
      return next;
    });
    setDraggingTrack(null);
  };

  const handleDragEnd = () => setDraggingTrack(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLSelectElement ||
        e.target instanceof HTMLTextAreaElement
      )
        return;
      if (showRenderDialog) return;
      if (e.target instanceof HTMLElement && e.target.closest("[role='dialog'], [role='slider']")) return;

      if ((e.metaKey || e.ctrlKey) && e.key === "z") {
        if (e.shiftKey) {
          e.preventDefault();
          shortcutHandlers.current.redo();
        } else {
          e.preventDefault();
          shortcutHandlers.current.undo();
        }
        return;
      }

      if ((e.metaKey || e.ctrlKey) && e.key === "y") {
        e.preventDefault();
        shortcutHandlers.current.redo();
        return;
      }

      if ((e.metaKey || e.ctrlKey) && e.key === "e") {
        e.preventDefault();
        shortcutHandlers.current.openRenderDialog();
        return;
      }

      if (e.key === "Escape") {
        if (showRenderDialog) {
          setShowRenderDialog(false);
          return;
        }
        if (showSessionRestore) {
          setShowSessionRestore(false);
          return;
        }
      }

      switch (e.key) {
        case " ":
          e.preventDefault();
          void shortcutHandlers.current.togglePlay();
          break;
        case "l":
        case "L":
          shortcutHandlers.current.toggleLoop();
          break;
        case "ArrowRight":
          engineEl.current?.seek((engineEl.current?.currentTime ?? 0) + (e.shiftKey ? 10 : 5));
          break;
        case "ArrowLeft":
          engineEl.current?.seek((engineEl.current?.currentTime ?? 0) - (e.shiftKey ? 10 : 5));
          break;
        case "m":
        case "M":
          if (selected) shortcutHandlers.current.setTrack(selected, { mute: !(conf[selected]?.mute ?? false) });
          break;
        case "s":
        case "S":
          if (selected) shortcutHandlers.current.setTrack(selected, { solo: !(conf[selected]?.solo ?? false) });
          break;
        case "=":
        case "+":
          if (e.ctrlKey || e.metaKey) {
            e.preventDefault();
            setViewStart((v) => Math.max(0, v - (viewEnd - viewStart) * 0.1));
          }
          break;
        case "-":
        case "_":
          if (e.ctrlKey || e.metaKey) {
            e.preventDefault();
            setViewEnd((v) => Math.min(maxDur, v + (viewEnd - viewStart) * 0.1));
          }
          break;
        case "0":
          if (e.ctrlKey || e.metaKey) {
            e.preventDefault();
            setViewStart(0);
            setViewEnd(maxDur);
          }
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected, conf, showRenderDialog, showSessionRestore, maxDur, viewStart, viewEnd]);

  if (loading)
    return (
      <div className="empty-state" style={{ minHeight: 200 }}>
        <div className="icon">⋯</div>
        <div className="title">{t("loadingStudio")}</div>
      </div>
    );
  if (error)
    return (
      <div className="err statusline" role="alert">
        {error}
      </div>
    );
  if (!job)
    return (
      <div className="empty-state" style={{ minHeight: 200 }}>
        <div className="icon">📁</div>
        <div className="title">{t("noJob")}</div>
      </div>
    );

  return (
    <div className="studio" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Session restore toast */}
      {showSessionRestore && (
        <div
          className="card animate-in fade-in slide-in-from-top-2"
          style={{ background: "var(--success-muted)", borderColor: "var(--success)" }}
        >
          <div className="row justify-between" style={{ alignItems: "center" }}>
            <span className="success mono">{t("sessionRestore")}</span>
            <Button variant="ghost" size="icon" onClick={() => setShowSessionRestore(false)} aria-label={t("close")}>
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>
      )}

      <div className="card toolbar" style={{ padding: 16, gap: 16 }}>
        <div className="transport" style={{ gap: 8 }}>
          <Button
            disabled={!hasStems}
            onClick={() => void togglePlay()}
            aria-pressed={playing}
            aria-label={playing ? t("pause") : t("play")}
            style={{ minWidth: 100 }}
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            {playing ? t("pause") : t("play")}
            <span className="shortcut-chip" style={{ marginLeft: 8, opacity: 0.6 }}>
              <kbd>Space</kbd>
            </span>
          </Button>
          <Button
            variant="secondary"
            disabled={!hasStems}
            onClick={() => {
              engineEl.current?.stop();
              setPlaying(false);
            }}
            aria-label={t("stopBtn")}
          >
            <Square className="h-3.5 w-3.5" />
            {t("stopBtn")}
            <span className="shortcut-chip" style={{ marginLeft: 8, opacity: 0.6 }}>
              <kbd>S</kbd>
            </span>
          </Button>
          <span
            className="time mono"
            aria-live="off"
            aria-label={`${t("time")}: ${fmtTime(time)} / ${fmtTime(maxDur)}`}
            style={{ minWidth: 120, textAlign: "center" }}
          >
            {fmtTime(time)} / {fmtTime(maxDur)}
          </span>
          <div className="row" style={{ gap: 8, alignItems: "center", marginLeft: "auto" }}>
            <Switch id="studio-loop" checked={loopOn} onCheckedChange={toggleLoop} />
            <Label htmlFor="studio-loop" className="cursor-pointer font-normal">
              {t("loop")}
            </Label>
            <Button variant="secondary" size="sm" disabled={!loopOn} onClick={setPointA} style={{ minWidth: 80 }}>
              {t("loopA")} {fmtTime(loopA)}
            </Button>
            <Button variant="secondary" size="sm" disabled={!loopOn} onClick={setPointB} style={{ minWidth: 80 }}>
              {t("loopB")} {fmtTime(loopB)}
            </Button>
          </div>
        </div>

        {/* Master fader */}
        <div
          className="fader"
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 6,
            height: "130px",
            marginLeft: "auto",
            borderLeft: "1px solid var(--hairline)",
            paddingLeft: 16,
          }}
        >
          <span className="fval mono" style={{ fontSize: "10px" }}>
            {Math.round(masterGain * 100)}%
          </span>
          <span
            className="muted mono"
            style={{ fontSize: "10px", textTransform: "uppercase", letterSpacing: "0.05em" }}
          >
            {t("masterFader")}
          </span>
          <Slider
            orientation="vertical"
            min={0}
            max={1}
            step={0.01}
            value={[masterGain]}
            title={t("masterVolume")}
            aria-label={t("masterVolume")}
            className="h-[92px]"
            onValueChange={([v]) => {
              setMasterGain(v);
              engineEl.current?.setMasterGain(v);
            }}
          />
        </div>

        <Meter analyser={engineEl.current?.analyser ?? null} />

        <div className="transport" style={{ alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div className="field" style={{ margin: 0, minWidth: 100 }}>
            <Input
              type="number"
              min={20}
              max={400}
              value={bpmDraft}
              disabled={!analysis}
              title={t("editBpm")}
              onChange={(e) => onBpmChange(e.target.value)}
              aria-label={t("editBpm")}
            />
          </div>
          <Button variant="secondary" size="sm" disabled={!analysis} onClick={() => commitBpm(baseBpm() / 2)}>
            {t("halve")}
          </Button>
          <Button variant="secondary" size="sm" disabled={!analysis} onClick={() => commitBpm(baseBpm() * 2)}>
            {t("double")}
          </Button>
          <Button variant="secondary" size="sm" disabled={!analysis} onClick={tapTempo}>
            {t("tapTempo")}
          </Button>
          {analysis && (
            <>
              <span className="chip primary">
                {Math.round(baseBpm())} {t("bpm")}
                {analysis.tempo.confidence < 0.5 ? " ~" : ""} · {Math.round(analysis.tempo.confidence * 100)}%
              </span>
              <span className="chip neutral">
                {analysis.key.tonic} {analysis.key.mode} · {analysis.key.camelot}
              </span>
            </>
          )}
          <Button
            variant="secondary"
            size="sm"
            className={cn(metroOn && "border-primary bg-primary/15 text-primary hover:bg-primary/20")}
            disabled={!hasStems || !analysis}
            onClick={() => setMetroOn((v) => !v)}
            title={t("metronome")}
            aria-pressed={metroOn}
          >
            {t("metronome")}
            <span className="shortcut-chip" style={{ marginLeft: 6, opacity: 0.6 }}>
              <kbd>M</kbd>
            </span>
          </Button>
        </div>

        <div className="transport" style={{ alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div
            className="row"
            style={{
              gap: 10,
              alignItems: "center",
              background: "var(--surface-2)",
              border: "1px solid var(--hairline)",
              borderRadius: "var(--radius-sm)",
              padding: "6px 12px",
            }}
          >
            <span className="mono" style={{ color: "var(--text-muted)" }}>
              {t("tempoPct")}
            </span>
            <Slider
              min={50}
              max={200}
              step={1}
              value={[Math.round(tempo * 100)]}
              className="w-[140px]"
              aria-label={t("tempoPct")}
              onValueChange={([v]) => applyTempoPitch(v / 100, pitch)}
            />
            <b className="mono" style={{ minWidth: 50, textAlign: "right" }}>
              {Math.round(tempo * 100)}%
            </b>
          </div>
          <div
            className="row"
            style={{
              gap: 10,
              alignItems: "center",
              background: "var(--surface-2)",
              border: "1px solid var(--hairline)",
              borderRadius: "var(--radius-sm)",
              padding: "6px 12px",
            }}
          >
            <span className="mono" style={{ color: "var(--text-muted)" }}>
              {t("pitch")}
            </span>
            <Slider
              min={-12}
              max={12}
              step={1}
              value={[pitch]}
              className="w-[120px]"
              aria-label={t("pitch")}
              onValueChange={([v]) => applyTempoPitch(tempo, v)}
            />
            <b className="mono" style={{ minWidth: 50, textAlign: "right" }}>
              {pitch > 0 ? `+${pitch}` : pitch} st
            </b>
          </div>
          <Button
            variant="secondary"
            size="sm"
            className={cn(specOn && "border-primary bg-primary/15 text-primary hover:bg-primary/20")}
            onClick={() => setSpecOn((v) => !v)}
            title={t("spectrogram")}
            aria-pressed={specOn}
          >
            {t("spectrogram")}
          </Button>
          <Button disabled={rendering || !hasStems} onClick={openRenderDialog}>
            {rendering ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            {rendering ? t("rendering") : t("renderMix")}
            <span className="shortcut-chip" style={{ marginLeft: 8, opacity: 0.6 }}>
              <kbd>⌘</kbd>
              <span className="sep">+</span>
              <kbd>E</kbd>
            </span>
          </Button>
          {renderRes && (
            <Button asChild variant="secondary" size="sm" className="border-emerald-600/40 text-emerald-500">
              <a href={api.renderUrl(jobId!, renderRes.format)} download>
                <Download className="h-3.5 w-3.5" />
                {renderRes.filename} · {(renderRes.size / 1048576).toFixed(1)} MB
              </a>
            </Button>
          )}
          {renderErr && (
            <span className="err" style={{ fontSize: "12px" }}>
              {renderErr}
            </span>
          )}
        </div>

        <div className="transport" style={{ alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <Button
            variant="secondary"
            size="sm"
            className={cn(sampleMode && "border-primary bg-primary/15 text-primary hover:bg-primary/20")}
            disabled={!hasStems}
            onClick={() => void toggleSampleMode()}
            title={t("sampleMode")}
            aria-pressed={sampleMode}
          >
            {t("sampleMode")}
          </Button>
          {sampleMode && (
            <span className="chip muted mono" style={{ fontSize: "11px" }}>
              {t("samplePreview")} 0–{fmtTime(Math.min(8, maxDur))}
              {selected ? ` · ${selected}` : ""}
            </span>
          )}
          <div style={{ flex: 1 }} />
          {(undoStack.current.length > 0 || redoStack.current.length > 0) && (
            <div className="row" style={{ gap: 8 }}>
              <Button
                variant="ghost"
                size="sm"
                onClick={undo}
                disabled={undoStack.current.length === 0}
                aria-label={t("undo")}
              >
                <Undo2 className="h-4 w-4" />
                <span>{t("undo")}</span>
                <span className="shortcut-chip" style={{ marginLeft: 6 }}>
                  <kbd>⌘</kbd>
                  <span className="sep">+</span>
                  <kbd>Z</kbd>
                </span>
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={redo}
                disabled={redoStack.current.length === 0}
                aria-label={t("redo")}
              >
                <Redo2 className="h-4 w-4" />
                <span>{t("redo")}</span>
                <span className="shortcut-chip" style={{ marginLeft: 6 }}>
                  <kbd>⌘</kbd>
                  <span className="sep">+</span>
                  <kbd>Y</kbd>
                </span>
              </Button>
            </div>
          )}
          <Button variant="secondary" size="sm" onClick={close}>
            {t("close")}
          </Button>
        </div>
      </div>

      {!hasStems && (
        <div className="card empty-state">
          <div className="icon">
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M9 18V5l12-2v13" />
              <circle cx="6" cy="18" r="3" />
              <circle cx="18" cy="16" r="3" />
            </svg>
          </div>
          <div className="title">{t("noStems")}</div>
        </div>
      )}

      <div className="card" style={{ padding: 0 }}>
        <div
          className="row justify-between"
          style={{ padding: "12px 16px", borderBottom: "1px solid var(--hairline)" }}
        >
          <b>{t("stems")}</b>
          <span className="muted mono">
            {job.title} · {stems.length} {t("stems")}
          </span>
        </div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          {orderedStems.map((st: Stem) => (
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
              onViewChange={(start, end) => {
                setViewStart(start);
                setViewEnd(end);
              }}
              viewStart={viewStart}
              viewEnd={viewEnd || maxDur}
              t={t}
              jobId={jobId!}
              isDragging={draggingTrack === st.name}
              onDragStart={(e) => handleDragStart(e, st.name)}
              onDragOver={handleDragOver}
              onDrop={(e) => handleDrop(e, st.name)}
              onDragEnd={handleDragEnd}
              draggable={true}
            />
          ))}
        </div>
      </div>

      {specOn && hasStems && (
        <div className="card">
          <div className="row justify-between" style={{ marginBottom: 12 }}>
            <b>{t("spectrogram")}</b>
          </div>
          <div style={{ marginTop: 8 }}>
            <Spectrogram analyser={engineEl.current?.analyser ?? null} />
          </div>
        </div>
      )}

      {analysis && (
        <AnalysisPanel
          a={analysis}
          t={t}
          saving={saving}
          saved={saved}
          onSave={(p) => void patchAnalysis(p).catch(() => undefined)}
        />
      )}

      {/* Render Dialog */}
      <Dialog open={showRenderDialog} onOpenChange={setShowRenderDialog}>
        <DialogContent className="max-w-[480px] gap-0 p-0">
          <DialogHeader className="border-b border-border p-5 pr-12">
            <DialogTitle>{t("renderDialog")}</DialogTitle>
            <DialogDescription className="sr-only">{t("renderDialog")}</DialogDescription>
          </DialogHeader>
          <div style={{ padding: "20px", display: "flex", flexDirection: "column", gap: 16 }}>
            <div className="field">
              <Label>{t("renderFormat")}</Label>
              <div className="row" style={{ gap: 8 }}>
                {(["wav", "flac", "mp3"] as const).map((f) => (
                  <Button
                    key={f}
                    variant={renderFormat === f ? "default" : "secondary"}
                    size="sm"
                    onClick={() => setRenderFormat(f)}
                    className="flex-1"
                  >
                    {f.toUpperCase()}
                  </Button>
                ))}
              </div>
            </div>

            <div className="field">
              <Label>{t("renderStems")}</Label>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 200, overflow: "auto" }}>
                {orderedStems.map((st) => (
                  <div
                    key={st.name}
                    className="row justify-between"
                    style={{
                      padding: "8px 12px",
                      background: "var(--surface-2)",
                      border: "1px solid var(--hairline)",
                      borderRadius: "var(--radius-sm)",
                    }}
                  >
                    <Label htmlFor={`render-stem-${st.name}`} className="cursor-pointer font-normal">
                      {st.name.replace(/_/g, " ")}
                    </Label>
                    <Switch
                      id={`render-stem-${st.name}`}
                      checked={!!renderStems[st.name]}
                      onCheckedChange={(checked) => setRenderStems((prev) => ({ ...prev, [st.name]: checked }))}
                    />
                  </div>
                ))}
              </div>
            </div>

            {renderProgress && (
              <div className="card" style={{ background: "var(--accent-muted)", borderColor: "var(--accent-solid)" }}>
                <div className="row justify-between" style={{ marginBottom: 8 }}>
                  <span className="mono">{renderProgress.stage}</span>
                  <span className="mono">{renderProgress.pct}%</span>
                </div>
                <Progress value={renderProgress.pct} className="h-2" />
              </div>
            )}

            {renderRes && (
              <Button asChild className="bg-emerald-600 text-white hover:bg-emerald-500">
                <a href={api.renderUrl(jobId!, renderRes.format)} download>
                  <Download className="h-4 w-4" />
                  {t("renderComplete")}: {renderRes.filename} · {(renderRes.size / 1048576).toFixed(1)} MB
                </a>
              </Button>
            )}

            {renderErr && <div className="err">{renderErr}</div>}

            <div className="row justify-between" style={{ marginTop: 8 }}>
              <Button variant="secondary" onClick={() => setShowRenderDialog(false)} disabled={rendering}>
                {t("close")}
              </Button>
              <Button
                onClick={() => void handleRender()}
                disabled={rendering || Object.values(renderStems).every((v) => !v)}
              >
                {rendering ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {rendering ? t("rendering") : t("renderMix")}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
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
  onViewChange: (start: number, end: number) => void;
  viewStart: number;
  viewEnd: number;
  t: (k: string, o?: Record<string, unknown>) => string;
  jobId: string;
  isDragging: boolean;
  onDragStart: (e: React.DragEvent) => void;
  onDragOver: (e: React.DragEvent) => void;
  onDrop: (e: React.DragEvent) => void;
  onDragEnd: () => void;
  draggable: boolean;
}

function TrackRow({
  stem,
  conf,
  peaks,
  duration,
  current,
  loop,
  selected,
  onSelect,
  onChange,
  onSeek,
  onViewChange,
  viewStart,
  viewEnd,
  t,
  jobId,
  isDragging,
  onDragStart,
  onDragOver,
  onDrop,
  onDragEnd,
  draggable,
}: RowProps) {
  const c = conf ?? { gain: 0.9, pan: 0, mute: false, solo: false };
  const [playhead, setPlayhead] = useState<number | null>(null);
  return (
    <div
      className="trackrow"
      role="group"
      aria-label={stem.name}
      onClick={onSelect}
      onDoubleClick={(e) => {
        e.stopPropagation();
        onChange({ solo: !c.solo, mute: false });
      }}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDrop={onDrop}
      onDragEnd={onDragEnd}
      draggable={draggable}
      style={{
        outline: selected
          ? "1px solid color-mix(in srgb, var(--accent-solid) 60%, transparent)"
          : "1px solid transparent",
        background: isDragging ? "rgba(94,106,210,.15)" : selected ? "rgba(94,106,210,.08)" : "transparent",
        borderRadius: 8,
        transition: "background 150ms ease-out, outline 150ms ease-out",
        borderBottom: "1px solid var(--hairline)",
        opacity: isDragging ? 0.5 : 1,
        cursor: "grab",
      }}
    >
      <div
        className="tracklabel"
        style={{ padding: "12px 16px", minWidth: 0, display: "flex", alignItems: "center", gap: 12 }}
      >
        {/* Drag handle */}
        <Button
          variant="ghost"
          size="sm"
          className="h-8 w-8 shrink-0 p-0 opacity-40 hover:opacity-100"
          onClick={(e) => e.stopPropagation()}
          onMouseDown={(e) => e.stopPropagation()}
          aria-label={t("dragToReorder")}
          tabIndex={-1}
        >
          <GripVertical className="h-4 w-4" />
        </Button>
        <div className="row justify-between" style={{ alignItems: "center", gap: 12, flex: 1, minWidth: 0 }}>
          <div className="row" style={{ gap: 10, alignItems: "center", minWidth: 0, flex: 1 }}>
            <b style={{ fontSize: "13px", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {stem.name.replace(/_/g, " ")}
            </b>
            <span className="muted mono" style={{ fontSize: "11px" }}>
              {fmtTime(duration)} · {stem.format.toUpperCase()}
            </span>
          </div>
          <Button asChild variant="ghost" size="sm">
            <a href={api.stemUrl(jobId, stem.name, stem.format)} download onClick={(e) => e.stopPropagation()}>
              <Download className="h-3.5 w-3.5" />
              {t("downloadStem")}
            </a>
          </Button>
        </div>
      </div>
      <div className="wavewrap" style={{ position: "relative", height: "72px", cursor: "pointer" }}>
        {peaks ? (
          <WaveView
            peaks={peaks}
            duration={duration}
            current={current}
            playhead={playhead ?? undefined}
            loop={loop}
            onSeek={onSeek}
            onHover={(tk) => setPlayhead(tk)}
            onViewChange={onViewChange}
            viewStart={viewStart}
            viewEnd={viewEnd}
            accent="#5e6ad2"
            interactive={true}
          />
        ) : (
          <div className="empty-state" style={{ height: "100%", minHeight: 0, padding: 0 }}>
            <div className="icon" style={{ marginBottom: 4 }}>
              {t("loadFailure")}
            </div>
          </div>
        )}
      </div>
      <div
        className="mixer"
        style={{ display: "flex", gap: 16, alignItems: "flex-start", padding: "12px 16px" }}
        onPointerDown={(e) => e.stopPropagation()}
      >
        {/* Mini meter */}
        <div className="meter-col" style={{ width: "14px", height: "130px", flexShrink: 0 }} />
        <div
          className="fader"
          style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6, height: "130px" }}
        >
          <span className="fval mono" style={{ fontSize: "10px" }}>
            {Math.round(c.gain * 100)}%
          </span>
          <Slider
            orientation="vertical"
            min={0}
            max={1}
            step={0.01}
            value={[c.gain]}
            className="h-[92px]"
            title={t("fader")}
            aria-label={`${t("fader")} ${stem.name}`}
            onValueChange={([v]) => onChange({ gain: v })}
          />
        </div>
        <div
          className="fader"
          style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 8, paddingTop: 20 }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="row" style={{ gap: 8 }}>
            <Button
              variant={c.mute ? "default" : "ghost"}
              size="sm"
              className="min-w-9 px-2"
              title={`${t("mute")} ${stem.name}`}
              aria-label={`${t("mute")} ${stem.name}`}
              aria-pressed={c.mute}
              onClick={() => onChange({ mute: !c.mute })}
            >
              M
            </Button>
            <Button
              variant="ghost"
              size="sm"
              className={cn("min-w-9 px-2", c.solo && "bg-emerald-600 text-white hover:bg-emerald-500")}
              title={`${t("solo")} ${stem.name}`}
              aria-label={`${t("solo")} ${stem.name}`}
              aria-pressed={c.solo}
              onClick={() => onChange({ solo: !c.solo, mute: false })}
            >
              S
            </Button>
          </div>
          <div
            className="panbox"
            style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4, marginTop: 8 }}
          >
            <span className="fval mono" style={{ fontSize: "10px" }}>
              {c.pan === 0 ? "C" : c.pan < 0 ? `${Math.round(c.pan * 100)}L` : `${Math.round(c.pan * 100)}R`}
            </span>
            <Slider
              min={-1}
              max={1}
              step={0.01}
              value={[c.pan]}
              className="w-[100px]"
              title={`${t("pan")} ${stem.name}`}
              aria-label={`${t("pan")} ${stem.name}`}
              onValueChange={([v]) => onChange({ pan: v })}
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

  return <canvas ref={ref} width={720} height={height} className="spectrogram-canvas" aria-label="Live spectrogram" />;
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
      <div className="row justify-between" style={{ marginBottom: 16 }}>
        <b>{t("analysis")}</b>
      </div>
      <div className="grid grid-auto" style={{ gap: 16, marginTop: 8 }}>
        <div className="metric">
          <div className="label">{t("keyName")}</div>
          <div className="row" style={{ gap: 8, alignItems: "center", marginTop: 8 }}>
            <Select value={tonic} onValueChange={setTonic}>
              <SelectTrigger className="flex-1" aria-label={t("keyName")}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {TONICS.map((x) => (
                  <SelectItem key={x} value={x}>
                    {x}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={mode} onValueChange={setMode}>
              <SelectTrigger className="flex-1" aria-label={t("mode")}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {MODES.map((x) => (
                  <SelectItem key={x} value={x}>
                    {x}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="muted mono" style={{ marginTop: 8, fontSize: "11px" }}>
            {t("camelot")}: <b>{a.key.camelot}</b> · {t("confidence")}: {(a.key.confidence * 100).toFixed(0)}%
          </div>
        </div>
        {a.time_signature && (
          <div className="metric">
            <div className="label">{t("timeSignature")}</div>
            <div className="row" style={{ gap: 8, alignItems: "center", marginTop: 8 }}>
              <Input
                type="text"
                value={ts}
                placeholder="4/4"
                className="w-[100px]"
                aria-label={t("timeSignature")}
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
          <div className="label">{t("loudness")}</div>
          <div className="row" style={{ alignItems: "center", gap: 12, marginTop: 8, flexWrap: "wrap" }}>
            <div className="value mono">{a.loudness.lufs != null ? `${a.loudness.lufs.toFixed(1)} LUFS` : "—"}</div>
            <span className="muted mono" style={{ fontSize: "12px" }}>
              {t("peak")}: {a.loudness.peak_db != null ? `${a.loudness.peak_db.toFixed(1)} dB` : "—"}
            </span>
            {a.loudness.dynamic_range != null && (
              <span className="muted mono" style={{ fontSize: "12px" }}>
                DR: {a.loudness.dynamic_range.toFixed(1)}
              </span>
            )}
          </div>
        </div>
        {(a.chords?.length ?? 0) > 0 && (
          <div className="metric" style={{ gridColumn: "1 / -1" }}>
            <div className="label">{t("chords")}</div>
            <div className="row" style={{ flexWrap: "wrap", gap: 6, marginTop: 8, fontSize: "12px" }}>
              {(a.chords ?? []).map((c, i) => (
                <span key={i} className="chip neutral" title={`${fmtTime(c.t)} · ${(c.confidence * 100).toFixed(0)}%`}>
                  {c.label}
                </span>
              ))}
            </div>
          </div>
        )}
        {(a.sections?.length ?? 0) > 0 && (
          <div className="metric" style={{ gridColumn: "1 / -1" }}>
            <div className="label">{t("sections")}</div>
            <div className="row" style={{ flexWrap: "wrap", gap: 6, marginTop: 8, fontSize: "12px" }}>
              {(a.sections ?? []).map((s, i) => (
                <span key={i} className="chip primary" title={`${fmtTime(s.t)} · ${s.dur.toFixed(1)}s`}>
                  {t(`section_${s.label}`)} <span className="muted">{fmtTime(s.t)}</span>
                </span>
              ))}
            </div>
          </div>
        )}
        {(a.mood?.length ?? 0) > 0 && (
          <div className="metric">
            <div className="label">{t("mood")}</div>
            <div className="row" style={{ flexWrap: "wrap", gap: 6, marginTop: 8, fontSize: "12px" }}>
              {(a.mood ?? []).map((m, i) => (
                <span key={i} className="chip warning" title={`${(m.confidence * 100).toFixed(0)}%`}>
                  {t(`mood_${m.label}`)}
                </span>
              ))}
            </div>
          </div>
        )}
        {(a.genres ?? []).length > 0 && (
          <div className="metric" style={{ gridColumn: "1 / -1" }}>
            <div className="label">{t("stylesTitle")}</div>
            <div className="row" style={{ flexDirection: "column", gap: 6, marginTop: 8 }}>
              {(a.genres ?? []).map((g) => (
                <span
                  key={g.name}
                  className="chip warning"
                  style={{ justifyContent: "space-between", padding: "6px 10px" }}
                >
                  <span>
                    {g.name} · {Math.round(g.probability * 100)}%{g.approximate ? ` ~${t("approximateStyle")}` : ""}
                  </span>
                  <span className="muted mono" style={{ fontSize: "10px" }}>
                    {g.path}
                  </span>
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
      <div className="row" style={{ marginTop: 16, justifyContent: "flex-end", gap: 8 }}>
        <Button disabled={saving} onClick={() => onSave({ tonic, mode })}>
          {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          {t("saveAnalysis")}
        </Button>
        {saved && <span className="ok mono">{t("saved")}</span>}
      </div>
    </div>
  );
}
