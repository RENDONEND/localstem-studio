#!/usr/bin/env python3
import json
import urllib.request

url = "http://127.0.0.1:8000/healthz"
try:
    with urllib.request.urlopen(url, timeout=3) as resp:
        body = json.loads(resp.read())
        if resp.status != 200 or body.get("status") != "ok":
            raise SystemExit(1)
except Exception:
    raise SystemExit(1)