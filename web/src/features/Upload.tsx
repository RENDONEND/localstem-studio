import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { FolderOpen, Loader2, UploadCloud } from "lucide-react";
import { api, type Analysis, type Preset } from "../api";
import { useApp } from "../store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Field } from "@/components/ui/field";
import { FormCard } from "@/components/ui/form-card";
import { MetricCard } from "@/components/ui/metric-card";
import { FileItem } from "@/components/ui/file-item";
import { EmptyState } from "@/components/ui/empty-state";
import { ActionButton } from "@/components/ui/action-button";
import { toast } from "@/hooks/use-toast";
import { range, required, validate } from "@/lib/validations";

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
  const dropzoneRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    void api.presets().then((p) => {
      setPresets(p);
      const first = p.find((x) => x.available);
      if (first) setPreset(first.id);
    });
  }, []);

  const onDrop = useCallback((list: FileList | null) => {
    if (!list) return;
    const arr = Array.from(list).filter(
      (f) => f.type.startsWith("audio/") || /\.(wav|mp3|flac|m4a|ogg|aac|opus)$/i.test(f.name),
    );
    if (arr.length) setFiles((prev) => [...prev, ...arr]);
  }, []);

  const selected = presets.find((p) => p.id === preset) ?? presets[0];
  const enabled = files.length > 0 && !!selected?.available && !busy;

  const enqueue = async () => {
    if (files.length === 0) {
      toast({ variant: "destructive", title: t("error"), description: t("error") });
      return;
    }
    const presetValidation = validate(required("Selecciona un preset"), preset);
    if (presetValidation.error) {
      toast({ variant: "destructive", title: t("error"), description: presetValidation.error });
      return;
    }
    const formatValidation = validate(required("Selecciona un formato"), format);
    if (formatValidation.error) {
      toast({ variant: "destructive", title: t("error"), description: formatValidation.error });
      return;
    }
    const bitDepthValidation = validate(range(8, 32, "La profundidad debe estar entre 8 y 32"), Number(bitDepth));
    if (bitDepthValidation.error) {
      toast({ variant: "destructive", title: t("error"), description: bitDepthValidation.error });
      return;
    }

    setBusy(true);
    setError("");
    try {
      const opts = {
        analyze_only: analyzeOnlyFlag || undefined,
        preprocess: preprocessFlag || undefined,
        output: {
          format: formatValidation.data as string,
          bit_depth: bitDepthValidation.data as number,
        },
      };
      const res = await api.upload(files, presetValidation.data as string, opts);
      if ("error" in res) {
        setError(res.error);
        toast({ variant: "destructive", title: t("error"), description: res.error });
        return;
      }
      toast({ title: t("queued"), description: t("filesSelected", { n: files.length }) });
      setTab("queue");
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setError(message);
      toast({ variant: "destructive", title: t("error"), description: message });
    } finally {
      setBusy(false);
    }
  };

  const analyze = async () => {
    if (!files.length) return;
    setBusy(true);
    setError("");
    try {
      setPreview(await api.analyzeOnly(files[0]));
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setError(message);
      toast({ variant: "destructive", title: t("error"), description: message });
    } finally {
      setBusy(false);
    }
  };

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const clearFiles = () => {
    setFiles([]);
    setPreview(null);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <FormCard title={t("dropHere")} description={t("dropHint")}>
        <div
          ref={dropzoneRef}
          className={`dropzone${dragging ? " over" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setDragging(true);
          }}
          onDragLeave={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setDragging(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setDragging(false);
            onDrop(e.dataTransfer.files);
          }}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          tabIndex={0}
        >
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
            <UploadCloud className="muted" size={44} strokeWidth={1.4} style={{ opacity: 0.6 }} />
            <div style={{ textAlign: "center" }}>
              <div className="hint">{t("dropHint")}</div>
            </div>
          </div>

          <div className="row" style={{ marginTop: 16, justifyContent: "center", gap: 12 }}>
            <Button
              type="button"
              variant="secondary"
              onClick={(e) => {
                e.stopPropagation();
                inputRef.current?.click();
              }}
            >
              <UploadCloud className="h-4 w-4" /> {t("browse")}
            </Button>
            <Button
              type="button"
              variant="secondary"
              onClick={(e) => {
                e.stopPropagation();
                dirRef.current?.click();
              }}
            >
              <FolderOpen className="h-4 w-4" /> {t("selectFolder")}
            </Button>
            {files.length > 0 && (
              <Button
                type="button"
                variant="destructive"
                onClick={(e) => {
                  e.stopPropagation();
                  clearFiles();
                }}
              >
                {t("reset")}
              </Button>
            )}
          </div>

          <input ref={inputRef} type="file" multiple accept={ACCEPT} hidden onChange={(e) => onDrop(e.target.files)} />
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
        </div>

        {files.length > 0 && (
          <div style={{ marginTop: 16 }}>
            <div className="row justify-between" style={{ marginBottom: 8 }}>
              <span className="muted">{t("filesSelected", { n: files.length })}</span>
              <span className="hint">{t("folderUploadHint")}</span>
            </div>
            {files.slice(0, 10).map((f, i) => (
              <FileItem key={i} name={f.name} size={f.size} disabled={busy} onRemove={() => removeFile(i)} />
            ))}
            {files.length > 10 && (
              <div className="hint" style={{ textAlign: "center", paddingTop: 8 }}>
                +{files.length - 10} {t("moreFiles")}
              </div>
            )}
          </div>
        )}
      </FormCard>

      <FormCard title={t("options")}>
        <Field label={t("preset")}>
          <Select value={preset} onValueChange={setPreset} disabled={busy}>
            <SelectTrigger id="upload-preset">
              <SelectValue placeholder={t("preset")} />
            </SelectTrigger>
            <SelectContent>
              {presets.map((p) => (
                <SelectItem key={p.id} value={p.id} disabled={!p.available}>
                  {p.name}
                  {!p.available ? ` — ${t("presetUnavailable")}` : ""}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {selected && <span className="hint">{selected.description}</span>}
        </Field>

        <Field label={t("format")}>
          <Select value={format} onValueChange={setFormat} disabled={busy}>
            <SelectTrigger id="upload-format">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="wav">WAV</SelectItem>
              <SelectItem value="flac">FLAC</SelectItem>
              <SelectItem value="mp3">MP3</SelectItem>
            </SelectContent>
          </Select>
        </Field>

        <Field label={t("bitDepth")}>
          <Input
            id="upload-bit-depth"
            type="number"
            min={8}
            max={32}
            step={8}
            value={bitDepth}
            onChange={(e) => setBitDepth(Number(e.target.value))}
            disabled={busy}
          />
        </Field>
      </FormCard>

      <div style={{ marginTop: 16, gap: 12, flexWrap: "wrap" }}>
        <ActionButton disabled={!enabled} onClick={() => void enqueue()} loading={busy}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : t("enqueue")}
        </ActionButton>
        <Button variant="secondary" disabled={!files.length || busy} onClick={() => void analyze()}>
          {t("analyzeOnly")}
        </Button>
        <div className="flex items-center gap-2">
          <Switch
            id="upload-analyze-only"
            checked={analyzeOnlyFlag}
            onCheckedChange={setAnalyzeOnlyFlag}
            disabled={busy}
          />
          <Label htmlFor="upload-analyze-only" className="cursor-pointer font-normal">
            {t("analyzeOnlyLabel")}
          </Label>
        </div>
        <div className="flex items-center gap-2" title={t("preprocessHint")}>
          <Switch id="upload-preprocess" checked={preprocessFlag} onCheckedChange={setPreprocessFlag} disabled={busy} />
          <Label htmlFor="upload-preprocess" className="cursor-pointer font-normal">
            {t("preprocess")}
          </Label>
        </div>
      </div>

      {error && (
        <div className="err statusline" role="alert" style={{ marginTop: 12 }}>
          {error}
        </div>
      )}

      {preview && (
        <FormCard title={t("analysisPreview")} description={t("analyzeOnly")}>
          <div className="grid grid-4" style={{ gap: 12 }}>
            <MetricCard label={t("tempo")} value={Math.round(preview.tempo.bpm)} suffix="BPM" />
            <MetricCard label={t("keyName")} value={`${preview.key.tonic} ${preview.key.mode}`} />
            <MetricCard label={t("camelot")} value={preview.key.camelot} />
            <MetricCard label={t("duration")} value={preview.source.duration_s.toFixed(1)} suffix="s" />
          </div>
        </FormCard>
      )}

      {presets.length === 0 && (
        <EmptyState
          icon={
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <path d="M12 8v8M8 12h8" />
            </svg>
          }
          title={t("noAvailablePresets")}
          description={t("modelsHint")}
        />
      )}
    </div>
  );
}
