def test_model_semantics(center):
    rows = {r["id"]: r for r in center.list()}
    for m in rows.values():
        # downloadable true → can be downloaded via Centro
        if m["downloadable"]:
            assert not m["managed"]
        # managed true → gestionado por motor
        if m["managed"]:
            assert not m["downloadable"]
