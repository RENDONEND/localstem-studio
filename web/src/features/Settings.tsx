import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Loader2, Save, Trash2 } from "lucide-react";
import { api } from "../api";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { FormCard } from "@/components/ui/form-card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { ActionButton } from "@/components/ui/action-button";
import { toast } from "@/hooks/use-toast";
import { positiveInt, required, validate } from "@/lib/validations";

export default function Settings() {
  const { t, i18n } = useTranslation();
  const LS_THEME_KEY = "ls-theme";
  const LS_LANG_KEY = "ls-lang";
  type Theme = "dark" | "light" | "system";
  const [allow, setAllow] = useState(true);
  const [maxUp, setMaxUp] = useState(2048);
  const [preset, setPreset] = useState("dsp");
  const [device, setDevice] = useState("cpu");
  const [theme, setTheme] = useState<Theme>(() => {
    const saved = localStorage.getItem(LS_THEME_KEY);
    return saved === "dark" || saved === "light" || saved === "system" ? saved : "system";
  });
  const [language, setLanguage] = useState(() => {
    const saved = localStorage.getItem(LS_LANG_KEY);
    return saved === "es" || saved === "en" ? saved : i18n.language;
  });
  const [presets, setPresets] = useState<{ name: string; spec: unknown }[]>([]);
  const [name, setName] = useState("");
  const [spec, setSpec] = useState("{}");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .settings()
      .then((s) => {
        setAllow(s.allowDownloads);
        setMaxUp(s.maxUploadMb);
        setPreset(s.defaultPreset);
        setDevice(s.device);
      })
      .catch(() => undefined);
    api
      .listUserPresets()
      .then((p) => setPresets(p))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const saved = localStorage.getItem(LS_LANG_KEY);
    if (saved === "es" || saved === "en") setLanguage(saved);
  }, []);

  useEffect(() => {
    localStorage.setItem(LS_THEME_KEY, theme);
    window.dispatchEvent(new Event("theme-changed"));
  }, [theme]);

  useEffect(() => {
    localStorage.setItem(LS_LANG_KEY, language);
    void i18n.changeLanguage(language);
    window.dispatchEvent(new Event("lang-changed"));
  }, [language, i18n]);

  useEffect(() => {
    const onThemeChanged = () => {
      const saved = localStorage.getItem(LS_THEME_KEY);
      const next: Theme = saved === "dark" || saved === "light" || saved === "system" ? saved : "system";
      setTheme(next);
    };
    window.addEventListener("theme-changed", onThemeChanged);
    return () => window.removeEventListener("theme-changed", onThemeChanged);
  }, []);

  const reportError = (e: unknown) => {
    toast({
      variant: "destructive",
      title: t("error"),
      description: e instanceof Error ? e.message : String(e),
    });
  };

  const save = async () => {
    const maxUpValidation = validate(positiveInt("Ingresa un tamaño válido en MB"), maxUp);
    if (maxUpValidation.error) {
      toast({ variant: "destructive", title: t("error"), description: maxUpValidation.error });
      return;
    }
    const presetValidation = validate(required("Selecciona un preset"), preset);
    if (presetValidation.error) {
      toast({ variant: "destructive", title: t("error"), description: presetValidation.error });
      return;
    }
    const deviceValidation = validate(required("Selecciona un dispositivo"), device);
    if (deviceValidation.error) {
      toast({ variant: "destructive", title: t("error"), description: deviceValidation.error });
      return;
    }

    setSaving(true);
    try {
      await api.saveSettings({
        allowDownloads: allow,
        maxUploadMb: maxUpValidation.data as number,
        defaultPreset: presetValidation.data as string,
        device: deviceValidation.data as string,
      });
      toast({ title: t("saved"), description: t("settingsSaved") });
    } catch (e) {
      reportError(e);
    } finally {
      setSaving(false);
    }
  };

  const addPreset = async () => {
    try {
      const specObj = JSON.parse(spec) as Record<string, unknown>;
      await api.saveUserPreset({ name, spec: specObj });
      toast({ title: t("saved"), description: name });
      setPresets(await api.listUserPresets());
      setName("");
      setSpec("{}");
    } catch (e) {
      reportError(e);
    }
  };

  const delPreset = async (n: string) => {
    try {
      await api.deleteUserPreset(n);
      setPresets((p) => p.filter((x) => x.name !== n));
      toast({ title: t("delete"), description: n });
    } catch (e) {
      reportError(e);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="row justify-between" style={{ marginBottom: 4 }}>
        <h3>{t("settings")}</h3>
        <span className="shortcut-chip" style={{ opacity: 0.6 }}>
          <kbd>⌘</kbd>
          <span className="sep">+</span>
          <kbd>7</kbd>
        </span>
      </div>

      {/* --- General --- */}
      <FormCard title={t("settingsGeneral")}>
        <Field label={t("allowDownloads")} hint={t("allowDownloadsHint")}>
          <Switch id="settings-allow-downloads" checked={allow} onCheckedChange={setAllow} />
        </Field>

        <Field label={t("maxUploadMb")} hint={t("maxUploadMbHint")}>
          <Input
            id="settings-max-upload"
            type="number"
            value={maxUp}
            onChange={(e) => setMaxUp(Number(e.target.value))}
            min={1}
            max={8192}
            step={1}
          />
        </Field>

        <Field label={t("defaultPreset")} hint={t("defaultPresetHint")}>
          <Input
            id="settings-default-preset"
            value={preset}
            onChange={(e) => setPreset(e.target.value)}
            placeholder="dsp"
          />
        </Field>

        <Field label={t("device")} hint={t("deviceHint")}>
          <Select value={device} onValueChange={setDevice}>
            <SelectTrigger id="settings-device">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="cpu">CPU</SelectItem>
              <SelectItem value="cuda">CUDA</SelectItem>
              <SelectItem value="mps">MPS</SelectItem>
            </SelectContent>
          </Select>
        </Field>

        <Field label={t("language")} hint={t("languageHint")}>
          <Select value={language} onValueChange={setLanguage}>
            <SelectTrigger id="settings-language">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="es">Español</SelectItem>
              <SelectItem value="en">English</SelectItem>
            </SelectContent>
          </Select>
        </Field>

        <ActionButton onClick={() => void save()} disabled={saving} loading={saving}>
          {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
          {t("saveSettings")}
        </ActionButton>
      </FormCard>

      {/* --- Apariencia --- */}
      <FormCard title={t("settingsAppearance")}>
        <Field label={t("theme")} hint={t("themeHint")}>
          <Select value={theme} onValueChange={(v) => setTheme(v as Theme)}>
            <SelectTrigger id="settings-theme">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="system">{t("themeSystem")}</SelectItem>
              <SelectItem value="dark">{t("themeDark")}</SelectItem>
              <SelectItem value="light">{t("themeLight")}</SelectItem>
            </SelectContent>
          </Select>
        </Field>
      </FormCard>

      {/* --- Presets de usuario --- */}
      <FormCard title={t("userPresets")}>
        <div style={{ display: "grid", gap: 12 }}>
          <div className="row" style={{ gap: 12 }}>
            <div className="field" style={{ flex: 1, minWidth: 0 }}>
              <Label htmlFor="preset-name">{t("presetName")}</Label>
              <Input
                id="preset-name"
                placeholder={t("presetName")}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div className="field" style={{ flex: 2, minWidth: 0 }}>
              <Label htmlFor="preset-spec">{t("presetSpec")}</Label>
              <Textarea
                id="preset-spec"
                placeholder='{ "stems": ["vocals", "drums", "bass", "other"] }'
                value={spec}
                onChange={(e) => setSpec(e.target.value)}
                className="font-mono text-xs"
              />
            </div>
          </div>
          <Button variant="secondary" onClick={() => void addPreset()} disabled={!name.trim()}>
            {t("savePreset")}
          </Button>

          {presets.length > 0 && (
            <div style={{ marginTop: 16 }}>
              <h4
                style={{
                  fontSize: "13px",
                  fontWeight: 600,
                  letterSpacing: "-0.01em",
                  color: "hsl(var(--muted-foreground))",
                  marginBottom: 8,
                }}
              >
                {t("savedPresets")}
              </h4>
              <ul style={{ listStyle: "none", padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
                {presets.map((p) => (
                  <li
                    key={p.name}
                    className="row justify-between"
                    style={{
                      padding: "10px 12px",
                      background: "hsl(var(--surface-2))",
                      border: "1px solid hsl(var(--border))",
                      borderRadius: "var(--radius-sm)",
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <code style={{ fontFamily: "var(--font-mono)", fontSize: "13px" }}>{p.name}</code>
                      <div
                        className="muted mono"
                        style={{
                          fontSize: "11px",
                          marginTop: 2,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {JSON.stringify(p.spec).slice(0, 80)}…
                      </div>
                    </div>
                    <Button variant="destructive" size="sm" onClick={() => void delPreset(p.name)}>
                      <Trash2 className="h-3.5 w-3.5" /> {t("delete")}
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </FormCard>
    </div>
  );
}
