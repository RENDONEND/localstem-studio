import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, type Analysis, type Preset } from "../api";
import { useApp } from "../store";

const ACCEPT = "audio/*,.wav,.mp3,.flac,.m4a,.ogg,.aac,.opus";

export default function Upload() {
  const { t } = useTranslation();
  const setTab = useApp((s) => s.setTab);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [preset, setPreset] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [format, setFormat] = useState("wav");
  const [bitDepth, setBitDepth] = useState(24);
  const [analyzeOnlyFlag, setAnalyzeOnlyFlag] = useState(false);
  const [preprocessFlag, setPreprocessFlag] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<Analysis | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const dirRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.presets().then((p) => {
      setPresets(p);
      const first = p.find((x) => x.available);
      if (first) setPreset(first.id);
    });
  }, []);

  const onDrop = useCallback((list: FileList | null) => {
    if (!list) return;
    const arr = Array.from(list).filter(
      (f) => f.type.startsWith("audio/") || /\.(wav|mp3|flac|m4a|ogg|aac|opus)$/i.test(f.name)
    );
    if (arr.length) setFiles((prev) => [...prev, ...arr]);
  }, []);

  const selected = presets.find((p) => p.id === preset) ?? presets[0];
  const enabled = files.length > 0 && !!selected?.available && !busy;

  const enqueue = async () => {
    setBusy(true);
    setError("");
    const opts = {
      analyze_only: analyzeOnlyFlag || undefined,
      preprocess: preprocessFlag || undefined,
      output: { format, bit_depth: Number(bitDepth) },
    };
    const res = await api.upload(files, selected?.id ?? "dsp", opts);
    setBusy(false);
    if ("error" in res) {
      setError(res.error);
      return;
    }
    setTab("queue");
  };

  const analyze = async () => {
    if (!files.length) return;
    setBusy(true);
    setError("");
    try {
      setPreview(await api.analyzeOnly(files[0]));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
  };

  return (
    <div>
      <div
        className={`dropzone${dragging ? " over" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          onDrop(e.dataTransfer.files);
        }}
      >
        <div style={{ fontSize: 16 }}>{t("dropHere")}</div>
        <div className="hint">{t("dropHint")}</div>
        <div className="row" style={{ marginTop: 12, justifyContent: "center" }}>
          <button className="btn secondary" onClick={() => inputRef.current?.click()}>
            {t("browse")}
          </button>
          <button className="btn secondary" onClick={() => dirRef.current?.click()}>
            {t("selectFolder")}
          </button>
          <input
            ref={inputRef}
            type="file"
            multiple
            accept={ACCEPT}
            hidden
            onChange={(e) => onDrop(e.target.files)}
          />
          <input
            ref={dirRef}
            type="file"
            multiple
            accept={ACCEPT}
            hidden
            // @ts-expect-error webkitdirectory no está tipado
            webkitdirectory=""
            onChange={(e) => onDrop(e.target.files)}
          />
          {files.length > 0 && (
            <button
              className="btn danger"
              onClick={() => {
                setFiles([]);
                setPreview(null);
              }}
            >
              {t("reset")}
            </button>
          )}
        </div>
        {files.length > 0 && (
          <div className="filelist">
            <b className="muted">{t("filesSelected", { n: files.length })}· {t("folderUploadHint")}</b>
            {files.slice(0, 8).map((f, i) => (
              <div key={i}>{f.name} · {(f.size / 1048576).toFixed(1)} MB</div>
            ))}
          </div>
        )}
      </div>

      <div className="options">
        <div className="field">
          <label>{t("preset")}</label>
          <select value={preset} onChange={(e) => setPreset(e.target.value)}>
            {presets.map((p) => (
              <option key={p.id} value={p.id} disabled={!p.available}>
                {p.name}
                {!p.available ? ` — ${t("presetUnavailable")}` : ""}
              </option>
            ))}
          </select>
          {selected && <span className="hint">{selected.description}</span>}
        </div>
        <div className="field">
          <label>{t("format")}</label>
          <select value={format} onChange={(e) => setFormat(e.target.value)}>
            <option value="wav">WAV</option>
            <option value="flac">FLAC</option>
            <option value="mp3">MP3</option>
          </select>
        </div>
        <div className="field">
          <label>{t("bitDepth")}</label>
          <input
            type="number"
            min={8}
            max={32}
            step={8}
            value={bitDepth}
            onChange={(e) => setBitDepth(Number(e.target.value))}
          />
        </div>
      </div>

      <div className="row" style={{ marginTop: 14 }}>
        <button className="btn" disabled={!enabled} onClick={enqueue}>
          {t("enqueue")}
        </button>
        <button className="btn secondary" disabled={!files.length || busy} onClick={analyze}>
          {t("analyzeOnly")}
        </button>
        <label className="loopbox">
          <input type="checkbox" checked={analyzeOnlyFlag} onChange={(e) => setAnalyzeOnlyFlag(e.target.checked)} />
          {t("analyzeOnlyLabel")}
        </label>
        <label className="loopbox" title={t("preprocessHint")}>
          <input type="checkbox" checked={preprocessFlag} onChange={(e) => setPreprocessFlag(e.target.checked)} />
          {t("preprocess")}
        </label>
      </div>
      {error && <div className="err statusline" role="alert" style={{ marginTop: 10 }}>{error}</div>}

      {preview && (
        <div className="analysis-preview">
          <div className="metric">
            <div className="k">{t("tempo")}</div>
            <div className="v">{Math.round(preview.tempo.bpm)} BPM</div>
          </div>
          <div className="metric">
            <div className="k">{t("keyName")}</div>
            <div className="v">{preview.key.tonic} {preview.key.mode}</div>
          </div>
          <div className="metric">
            <div className="k">{t("camelot")}</div>
            <div className="v">{preview.key.camelot}</div>
          </div>
          <div className="metric">
            <div className="k">{t("duration")}</div>
            <div className="v">{preview.source.duration_s.toFixed(1)} s</div>
          </div>
        </div>
      )}
    </div>
  );
}