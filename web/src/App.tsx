import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import Upload from "./features/Upload";
import Queue from "./features/Queue";
import Studio from "./features/Studio";
import Models from "./features/Models";
import Library from "./features/Library";
import System from "./features/System";
import Settings from "./features/Settings";
import { useApp, useQueue } from "./store";
import { connectWs } from "./api";

export default function App() {
  const { t, i18n } = useTranslation();
  const tab = useApp((s) => s.tab);
  const setTab = useApp((s) => s.setTab);
  const activeJob = useApp((s) => s.activeJob);
  const applyWs = useQueue((s) => s.applyWs);

  useEffect(() => {
    const off = connectWs(applyWs);
    return off;
  }, [applyWs]);

  return (
    <div className="app">
      <header className="topbar">
        <h1>{t("app")}</h1>
        <span className="badge">0.1 · v1.0</span>
        <select
          style={{ marginLeft: "auto" }}
          value={i18n.language}
          onChange={(e) => i18n.changeLanguage(e.target.value)}
          title="idioma / language"
        >
          <option value="es">es-ES</option>
          <option value="en">en-US</option>
        </select>
      </header>

      <nav className="tabs">
        <button className={tab === "upload" ? "active" : ""} onClick={() => setTab("upload")}>
          {t("upload")}
        </button>
        <button className={tab === "queue" ? "active" : ""} onClick={() => setTab("queue")}>
          {t("queue")}
        </button>
        <button
          className={tab === "studio" ? "active" : ""}
          disabled={!activeJob}
          onClick={() => setTab("studio")}
          title={activeJob ? undefined : t("noJob")}
        >
          {t("studio")}
        </button>
        <button className={tab === "models" ? "active" : ""} onClick={() => setTab("models")}>
          {t("models")}
        </button>
        <button className={tab === "library" ? "active" : ""} onClick={() => setTab("library")}>
          {t("library")}
        </button>
        <button className={tab === "system" ? "active" : ""} onClick={() => setTab("system")}>
          {t("system")}
        </button>
        <button className={tab === "settings" ? "active" : ""} onClick={() => setTab("settings")}>
          {t("settings")}
        </button>
      </nav>

      {tab === "upload" && <Upload />}
      {tab === "queue" && <Queue />}
      {tab === "studio" && activeJob && <Studio />}
      {tab === "models" && <Models />}
      {tab === "library" && <Library />}
      {tab === "system" && <System />}
      {tab === "settings" && <Settings />}
    </div>
  );
}