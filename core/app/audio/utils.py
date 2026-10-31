import json
import subprocess
from pathlib import Path

import numpy as np


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, check=True)


def probe(path: Path) -> dict:
    """ffprobe: duración, sample_rate, canales, códec."""
    out = run(
        [
            "ffprobe", "-v", "error",
            "-print_format", "json",
            "-show_format", "-show_streams",
            str(path),
        ]
    )
    data = json.loads(out.stdout)
    stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if stream is None:
        raise ValueError("no audio stream")
    return {
        "duration_s": float(data.get("format", {}).get("duration", 0.0)),
        "sample_rate": int(stream.get("sample_rate", 0)),
        "channels": int(stream.get("channels", 0)),
        "codec": stream.get("codec_name"),
        "tags": data.get("format", {}).get("tags", {}),
        "size": int(data.get("format", {}).get("size", 0)),
    }


def decode_to_mono(path: Path, sr: int = 22050) -> np.ndarray:
    """Decodifica a PCM float32 mono (media real de canales) a sr.

    Se decodifica a estéreo y se promedia en numpy: el downmix de ffmpeg a mono
    usa coeficientes de potencia constante (0.707·L + 0.707·R), que inflaría el
    nivel ~3 dB y falsearía pico/LUFS."""
    raw = _decode_pcm(path, channels=2, sr=sr)
    return raw.reshape(-1, 2).mean(axis=1).astype(np.float32)


def decode_stereo(path: Path, sr: int = 44100) -> np.ndarray:
    """Decodifica a PCM float32 estéreo (shape 2, N) a sr (canal 0 = L)."""
    raw = _decode_pcm(path, channels=2, sr=sr)
    return raw.reshape(-1, 2).T


def _decode_pcm(path: Path, channels: int, sr: int) -> np.ndarray:
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(path),
        "-vn", "-f", "f32le", "-acodec", "pcm_f32le",
        "-ac", str(channels), "-ar", str(sr),
        "-",
    ]
    out = run(cmd)
    return np.frombuffer(out.stdout, dtype=np.float32)


def write_audio(path: Path, data: np.ndarray, sample_rate: int, fmt: str = "wav", bit_depth: int = 24) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "wav":
        subtype = {16: "PCM_16", 24: "PCM_24", 32: "PCM_32"}.get(bit_depth, "PCM_24")
        import soundfile as sf

        sf.write(path, data.T, sample_rate, subtype=subtype)
    elif fmt == "flac":
        import soundfile as sf

        sf.write(path, data.T, sample_rate, format="FLAC")
    elif fmt == "mp3":
        _write_mp3(path, data, sample_rate)
    else:
        raise ValueError(f"unsupported format: {fmt}")


def _write_mp3(path: Path, data: np.ndarray, sample_rate: int) -> None:

    wav = path.with_suffix(".tmp.wav")
    write_audio(wav, data, sample_rate, fmt="wav", bit_depth=16)
    run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(wav),
            "-codec:a", "libmp3lame", "-b:a", "320k",
            str(path),
        ]
    )
    wav.unlink(missing_ok=True)


def compute_peaks(mono_or_stereo: np.ndarray, sr: int, bins_per_sec: int = 50, min_frames: int = 16) -> list[dict]:
    """Peaks min/max por bin temporal para dibujar la onda en el cliente."""
    signal = mono_or_stereo if mono_or_stereo.ndim == 1 else mono_or_stereo.mean(axis=0)
    frame = max(1, sr // bins_per_sec)
    if frame % 2 == 0:
        frame -= 1  # kernel impar
    signal = np.pad(signal, (frame // 2, frame // 2))
    kernel = np.ones(frame) / frame
    rms = np.sqrt(np.convolve(signal**2, kernel, mode="valid"))
    if len(rms) == 0:
        return []
    step = max(1, rms.size // min_frames)
    rms = rms[::step].astype(float)
    peak = float(np.max(np.abs(signal)))
    peak_keys = [{"t": round(i * step / sr, 3), "rms": round(v, 6)} for i, v in enumerate(rms)]
    while len(peak_keys) > 4000:
        peak_keys = peak_keys[::2]
    return {"sr": sr, "peak": round(peak, 6), "peaks": peak_keys}


def folder_name(analysis: dict) -> str:
    """Carpeta de exportación RF-30: '{Título} [{BPM}bpm {Key}]'."""
    title = Path(analysis.get("source", {}).get("filename", "track")).stem
    key = analysis.get("key") or {}
    key_label = f"{key.get('tonic', '')} {key.get('mode', '')}".strip()
    tags = []
    if analysis.get("tempo", {}).get("bpm"):
        tags.append(f"{round(analysis['tempo']['bpm'])}bpm")
    if key_label:
        tags.append(key_label)
    name = title
    if tags:
        name = f"{name} [{', '.join(tags)}]"
    return name


def export_zip(job_dir: Path, out_path: Path, analysis: dict) -> Path:
    """Empaqueta stems + analysis.json en un ZIP (ignora input y el propio zip).
    Los stems van bajo '{Título} [{BPM}bpm {Key}]/' (RF-30)."""
    import zipfile

    analysis_path = job_dir / "analysis.json"
    analysis_path.write_text(json.dumps(analysis, indent=2))

    include: list[Path] = []
    stems_dir = job_dir / "stems"
    if stems_dir.exists():
        include.extend(p for p in stems_dir.rglob("*") if p.is_file())
    if analysis_path.exists():
        include.append(analysis_path)

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(include):
            if f.parent == stems_dir or stems_dir in f.parents:
                arcname = f"{folder_name(analysis)}/{f.name}"
            elif f == analysis_path:
                arcname = "analysis.json"
            else:
                arcname = str(f.relative_to(job_dir))
            zf.write(f, arcname)
    return Path(out_path)