import pytest
from conftest import FIXTURES

from app.analysis.runner import analyze_file

BPM_CASES = [60, 90, 120, 128, 140, 174]
KEY_CASES = [
    ("A", "minor", "8A", "A"),
    ("A", "major", "11B", "A"),
    ("C", "minor", "5A", "C"),
    ("C", "major", "8B", "C"),
    ("E", "minor", "9A", "E"),
    ("E", "major", "12B", "E"),
    ("G", "minor", "6A", "G"),
    ("G", "major", "9B", "G"),
]


@pytest.mark.parametrize("bpm", BPM_CASES)
def test_bpm_click_track(bpm):
    a = analyze_file(FIXTURES / f"click_{bpm}.wav")
    est = a["tempo"]["bpm"]
    alts = [bpm / 2, bpm, bpm * 2]
    assert any(abs(est - alt) <= 1.0 for alt in alts), f"BPM {bpm} -> {est}"


@pytest.mark.parametrize("tonic,mode,camelot,expect", KEY_CASES)
def test_key_camelot(tonic, mode, camelot, expect):
    a = analyze_file(FIXTURES / f"{tonic}{'min' if mode=='minor' else 'maj'}.wav")
    key = a["key"]
    assert key["tonic"] == expect, f"{tonic}{mode} -> {key['tonic']}"
    assert key["mode"] == mode
    assert key["camelot"] == camelot, f"{tonic}{mode} -> {key['camelot']}"


def test_analysis_contract():
    a = analyze_file(FIXTURES / "click_120.wav")
    assert a["schema_version"] == 2
    assert a["tempo"]["beats_s"]
    assert a["source"]["duration_s"] > 0
    assert a["loudness"]["lufs"] is not None
    assert a["loudness"]["peak_db"] is not None
    # análisis v2 presente
    assert a["time_signature"] in (None, "3/4", "4/4")
    assert a["chords"] is None or isinstance(a["chords"], list)
    assert a["sections"] is None or isinstance(a["sections"], list)
    assert isinstance(a["mood"], list)