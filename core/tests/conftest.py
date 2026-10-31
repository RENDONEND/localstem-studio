import os
import subprocess
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="lss_test_"))
os.environ.setdefault("LS_DATA_DIR", str(_TMP))
os.environ.setdefault("LS_MODELS_DIR", str(_TMP))
os.environ.setdefault("LS_WORK_DIR", str(_TMP))

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(os.environ.get("LS_FIXTURES", "/tmp/fixtures"))
GEN = ROOT / "scripts" / "gen_test_audio.py"

sys.path.insert(0, str(ROOT / "core"))


def ensure_fixtures() -> None:
    if not (FIXTURES / "click_120.wav").exists():
        subprocess.run([sys.executable, str(GEN), "--all", "--dir", str(FIXTURES)], check=True)


ensure_fixtures()