import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api";

export default function Settings() {
  const { t } = useTranslation();
  const [allow, setAllow] = useState(true);
  const [maxUp, setMaxUp] = useState(2048);
  const [preset, setPreset] = useState("dsp");
  const [device, setDevice] = useState("cpu");
  const [presets, setPresets] = useState<{name:string;spec:any}[]>([]);
  const [name, setName] = useState("");
  const [spec, setSpec] = useState("{}");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    api.settings().then(s => { setAllow(s.allowDownloads); setMaxUp(s.maxUploadMb); setPreset(s.defaultPreset); setDevice(s.device); }).catch(()=>{});
    api.listUserPresets().then(p => setPresets(p)).catch(()=>{});
  }, []);

  const save = async () => {
    await api.saveSettings({allowDownloads: allow, maxUploadMb: maxUp, defaultPreset: preset, device});
    setMsg(t("saved"));
    setTimeout(()=>setMsg(""),2000);
  };

  const addPreset = async () => {
    try {
      const specObj = JSON.parse(spec);
      await api.saveUserPreset({name, spec: specObj});
      setMsg(t("saved"));
      const p = await api.listUserPresets();
      setPresets(p);
    } catch(e:any) { setMsg(e.message); }
  };

  const delPreset = async (n:string) => {
    await api.deleteUserPreset(n);
    setPresets(presets.filter(p=>p.name!==n));
  };

  return (
    <div style={{display:"grid", gap:16}}>
      <div className="card">
        <h3>{t("settings")}</h3>
        <label>{t("allowDownloads")}<input type="checkbox" checked={allow} onChange={e=>setAllow(e.target.checked)} /></label>
        <label>{t("maxUploadMb")}<input type="number" value={maxUp} onChange={e=>setMaxUp(Number(e.target.value))} /></label>
        <label>{t("defaultPreset")}<input value={preset} onChange={e=>setPreset(e.target.value)} /></label>
        <label>{t("device")}<input value={device} onChange={e=>setDevice(e.target.value)} /></label>
        <button className="btn" onClick={save}>{t("saveSettings")}</button>
        {msg && <div className="muted">{msg}</div>}
      </div>
      <div className="card">
        <h3>{t("userPresets")}</h3>
        <input placeholder="name" value={name} onChange={e=>setName(e.target.value)} />
        <textarea placeholder="spec JSON" value={spec} onChange={e=>setSpec(e.target.value)} />
        <button className="btn secondary" onClick={addPreset}>Guardar preset</button>
        <ul>
          {presets.map(p=>(
            <li key={p.name}>{p.name} <button className="btn danger" onClick={()=>delPreset(p.name)}>X</button></li>
          ))}
        </ul>
      </div>
    </div>
  );
}
