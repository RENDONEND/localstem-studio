import { useCallback, useEffect, useRef, useState, Fragment } from "react";
import { useTranslation } from "react-i18next";
import {
  Activity,
  Command as CommandIcon,
  Keyboard,
  Library as LibraryIcon,
  List,
  Moon,
  Package,
  Settings as SettingsIcon,
  SlidersHorizontal,
  Sun,
  Upload as UploadIcon,
  type LucideIcon,
} from "lucide-react";
import Upload from "./features/Upload";
import Queue from "./features/Queue";
import Studio from "./features/Studio";
import Models from "./features/Models";
import Library from "./features/Library";
import System from "./features/System";
import Settings from "./features/Settings";
import { useApp, useQueue } from "./store";
import { connectWs } from "./api";
import ErrorBoundary from "@/components/ErrorBoundary";
import { Button } from "@/components/ui/button";

import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { Toaster } from "@/components/ui/toaster";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

type Tab = "upload" | "queue" | "studio" | "models" | "library" | "system" | "settings";

const TABS: { id: Tab; label: string; shortcut: string; icon: LucideIcon }[] = [
  { id: "upload", label: "upload", shortcut: "1", icon: UploadIcon },
  { id: "queue", label: "queue", shortcut: "2", icon: List },
  { id: "studio", label: "studio", shortcut: "3", icon: SlidersHorizontal },
  { id: "models", label: "models", shortcut: "4", icon: Package },
  { id: "library", label: "library", shortcut: "5", icon: LibraryIcon },
  { id: "system", label: "system", shortcut: "6", icon: Activity },
  { id: "settings", label: "settings", shortcut: "7", icon: SettingsIcon },
];

const SHORTCUTS = [
  {
    section: "Navigation",
    items: [
      { keys: ["⌘", "1"], desc: "uploadTab" },
      { keys: ["⌘", "2"], desc: "queueTab" },
      { keys: ["⌘", "3"], desc: "studioTab" },
      { keys: ["⌘", "4"], desc: "modelsTab" },
      { keys: ["⌘", "5"], desc: "libraryTab" },
      { keys: ["⌘", "6"], desc: "systemTab" },
      { keys: ["⌘", "7"], desc: "settingsTab" },
    ],
  },
  {
    section: "Studio",
    items: [
      { keys: ["Space"], desc: "playPause" },
      { keys: ["S"], desc: "stop" },
      { keys: ["L"], desc: "toggleLoop" },
      { keys: ["←", "→"], desc: "seek5s" },
      { keys: ["⇧←", "⇧→"], desc: "seek10s" },
      { keys: ["M"], desc: "toggleMute" },
      { keys: ["S"], desc: "toggleSolo" },
      { keys: ["⌘", "E"], desc: "exportMix" },
    ],
  },
  {
    section: "Global",
    items: [
      { keys: ["⌘", "/"], desc: "shortcutsHelp" },
      { keys: ["⌘", "K"], desc: "commandPalette" },
      { keys: ["⌘", "D"], desc: "toggleTheme" },
    ],
  },
];

const LS_THEME_KEY = "ls-theme";

type Theme = "dark" | "light" | "system";

const effectiveTheme = (mode: Theme): "dark" | "light" => {
  if (mode !== "system") return mode;
  return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
};

export default function App() {
  const { t } = useTranslation();
  const tab = useApp((s) => s.tab);
  const setTab = useApp((s) => s.setTab);
  const activeJob = useApp((s) => s.activeJob);
  const applyWs = useQueue((s) => s.applyWs);

  const storedTheme = ((): Theme => {
    const saved = localStorage.getItem(LS_THEME_KEY);
    return saved === "dark" || saved === "light" || saved === "system" ? saved : "system";
  })();

  const [theme, setTheme] = useState<Theme>(storedTheme);
  const [effTheme, setEffTheme] = useState<"dark" | "light">(() => effectiveTheme(theme));
  const [showShortcuts, setShowShortcuts] = useState(false);
  const [showCommandPalette, setShowCommandPalette] = useState(false);
  const tabRefs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({});

  useEffect(() => {
    const off = connectWs(applyWs);
    return off;
  }, [applyWs]);

  useEffect(() => {
    const apply = (mode: Theme) => {
      const eff = effectiveTheme(mode);
      setEffTheme(eff);
      document.documentElement.classList.toggle("light", eff === "light");
      document.documentElement.style.colorScheme = eff;
    };
    apply(theme);

    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const onChange = () => {
      if (theme === "system") apply("system");
    };
    mq.addEventListener("change", onChange);

    const onStorage = () => {
      setTheme((current) => {
        const saved = localStorage.getItem(LS_THEME_KEY);
        const next: Theme = saved === "dark" || saved === "light" || saved === "system" ? saved : "system";
        return next !== current ? next : current;
      });
    };
    window.addEventListener("theme-changed", onStorage);
    return () => {
      mq.removeEventListener("change", onChange);
      window.removeEventListener("theme-changed", onStorage);
    };
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((current) => {
      const next: Theme = current === "dark" ? "light" : current === "light" ? "system" : "dark";
      localStorage.setItem(LS_THEME_KEY, next);
      return next;
    });
  }, []);

  useEffect(() => {
    tabRefs.current[tab]?.scrollIntoView({
      block: "nearest",
      inline: "nearest",
      container: "nearest",
    } as ScrollIntoViewOptions);
  }, [tab]);

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      const target = e.target;
      if (
        target instanceof HTMLElement &&
        target.closest("input, textarea, select, [contenteditable='true'], [role='combobox']")
      ) {
        return;
      }
      if (showShortcuts || showCommandPalette) return;

      if ((e.metaKey || e.ctrlKey) && e.key === "/") {
        e.preventDefault();
        setShowShortcuts(true);
        return;
      }

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setShowCommandPalette(true);
        return;
      }

      if ((e.metaKey || e.ctrlKey) && e.key >= "1" && e.key <= "7") {
        e.preventDefault();
        const idx = parseInt(e.key, 10) - 1;
        if (TABS[idx]) setTab(TABS[idx].id);
        return;
      }

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "d") {
        e.preventDefault();
        toggleTheme();
      }
    };

    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [setTab, showShortcuts, showCommandPalette, theme, toggleTheme]);

  const themeLabel = theme === "dark" ? t("switchToLight") : theme === "light" ? t("switchToDark") : t("switchToDark");
  const viewErrorFallback = (
    <div className="empty-state" role="alert" style={{ minHeight: 300 }}>
      <div className="icon" aria-hidden="true">
        !
      </div>
      <h2 className="title">{t("viewError")}</h2>
      <div className="desc">{t("viewErrorDesc")}</div>
      <Button onClick={() => window.location.reload()}>{t("reload")}</Button>
    </div>
  );

  return (
    <TooltipProvider delayDuration={250}>
      <a href="#main-content" className="skip-link">
        {t("skipToContent")}
      </a>

      <div className="app">
        <header className="topbar" role="banner">
          <h1>{t("studioTitle")}</h1>
          <span className="version-badge">v0.3.0</span>

          <nav className="nav-tabs" aria-label={t("Navigation")}>
            {TABS.map(({ id, label, shortcut, icon: Icon }) => (
              <button
                key={id}
                ref={(el) => {
                  tabRefs.current[id] = el;
                }}
                type="button"
                className={cn("nav-tab", "min-w-9 gap-2 px-2 lg:min-w-[84px] lg:px-3")}
                disabled={id === "studio" && !activeJob}
                title={id === "studio" && !activeJob ? t("noJob") : `${t(label)} (⌘${shortcut})`}
                aria-label={t(label)}
                aria-current={tab === id ? "page" : undefined}
                onClick={() => setTab(id)}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="hidden lg:inline">{t(label)}</span>
              </button>
            ))}
          </nav>

          <div className="row" style={{ marginLeft: "auto", gap: "8px", flexWrap: "nowrap" }}>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" className="h-9 w-9" onClick={toggleTheme} aria-label={themeLabel}>
                  {effTheme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
                </Button>
              </TooltipTrigger>
              <TooltipContent side="bottom">{themeLabel} · ⌘D</TooltipContent>
            </Tooltip>

            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-9 w-9"
                  onClick={() => setShowShortcuts(true)}
                  aria-label={`${t("shortcutsHelp")} (⌘/)`}
                >
                  <Keyboard className="h-4 w-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="bottom">{t("shortcutsHelp")} · ⌘/</TooltipContent>
            </Tooltip>

            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-9 w-9"
                  onClick={() => setShowCommandPalette(true)}
                  aria-label={`${t("commandPalette")} (⌘K)`}
                >
                  <CommandIcon className="h-4 w-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="bottom">{t("commandPalette")} · ⌘K</TooltipContent>
            </Tooltip>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="flex-1">
          <ErrorBoundary key={`${tab}:${activeJob ?? ""}`} fallback={viewErrorFallback}>
            {tab === "upload" && <Upload />}
            {tab === "queue" && <Queue />}
            {tab === "studio" && activeJob && <Studio />}
            {tab === "models" && <Models />}
            {tab === "library" && <Library />}
            {tab === "system" && <System />}
            {tab === "settings" && <Settings />}
          </ErrorBoundary>
        </main>
      </div>

      <Dialog open={showShortcuts} onOpenChange={setShowShortcuts}>
        <DialogContent className="max-h-[85vh] max-w-[640px] gap-0 overflow-hidden p-0">
          <DialogHeader className="border-b border-border p-5 pr-12">
            <DialogTitle>{t("shortcutsTitle")}</DialogTitle>
            <DialogDescription>{t("shortcutsDescription")}</DialogDescription>
          </DialogHeader>
          <ScrollArea className="h-[min(60vh,520px)]">
            <div className="p-5">
              {SHORTCUTS.map(({ section, items }) => (
                <section key={section} className="shortcut-section">
                  <div className="shortcut-section-title">{t(section)}</div>
                  <div className="shortcut-list">
                    {items.map(({ keys, desc }) => (
                      <div key={desc} className="shortcut-item">
                        <span className="desc">{t(desc)}</span>
                        <span className="keys">
                          {keys.map((k, i) => (
                            <Fragment key={i}>
                              <kbd>{k}</kbd>
                              {i < keys.length - 1 && <span className="sep">+</span>}
                            </Fragment>
                          ))}
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              ))}
            </div>
          </ScrollArea>
        </DialogContent>
      </Dialog>

      <Dialog open={showCommandPalette} onOpenChange={setShowCommandPalette}>
        <DialogContent className="max-w-[540px] gap-0 p-0">
          <DialogHeader className="border-b border-border p-5 pr-12">
            <DialogTitle>{t("commandPalette")}</DialogTitle>
            <DialogDescription>{t("commandPaletteDescription")}</DialogDescription>
          </DialogHeader>
          <div className="space-y-2 p-4">
            {TABS.map(({ id, label, shortcut }) => (
              <Button
                key={id}
                variant="outline"
                className={cn("h-auto w-full justify-start py-2", tab === id && "border-primary/40 bg-primary/10")}
                onClick={() => {
                  setTab(id);
                  setShowCommandPalette(false);
                }}
                disabled={id === "studio" && !activeJob}
              >
                <span className="flex w-full items-center gap-2">
                  <kbd className="rounded bg-muted px-2 py-0.5 text-xs">⌘</kbd>
                  <kbd className="rounded bg-muted px-2 py-0.5 text-xs">{shortcut}</kbd>
                  <span className="flex-1 text-left">{t(label)}</span>
                  {tab === id && <span className="text-xs text-muted-foreground">{t("current")}</span>}
                </span>
              </Button>
            ))}
            <Separator className="my-2" />
            <Button
              variant="outline"
              className="h-auto w-full justify-start py-2"
              onClick={() => {
                toggleTheme();
                setShowCommandPalette(false);
              }}
            >
              <span className="flex w-full items-center gap-2">
                <kbd className="rounded bg-muted px-2 py-0.5 text-xs">⌘</kbd>
                <kbd className="rounded bg-muted px-2 py-0.5 text-xs">D</kbd>
                <span className="flex-1 text-left">{themeLabel}</span>
              </span>
            </Button>
            <Button
              variant="outline"
              className="h-auto w-full justify-start py-2"
              onClick={() => {
                setShowShortcuts(true);
                setShowCommandPalette(false);
              }}
            >
              <span className="flex w-full items-center gap-2">
                <kbd className="rounded bg-muted px-2 py-0.5 text-xs">⌘</kbd>
                <kbd className="rounded bg-muted px-2 py-0.5 text-xs">/</kbd>
                <span className="flex-1 text-left">{t("shortcutsHelp")}</span>
              </span>
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Toaster />
    </TooltipProvider>
  );
}
