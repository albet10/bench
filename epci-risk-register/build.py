#!/usr/bin/env python3
"""Inietta la checklist RBS in mockup.html e produce mockup.build.html."""
import json
import pathlib

here = pathlib.Path(__file__).parent
guidance = json.loads((here / "guidance.json").read_text(encoding="utf-8"))
src = (here / "mockup.html").read_text(encoding="utf-8")

if "__GUIDANCE_JSON__" not in src:
    raise SystemExit("segnaposto __GUIDANCE_JSON__ non trovato in mockup.html")

out = src.replace("__GUIDANCE_JSON__", json.dumps(guidance, ensure_ascii=False, separators=(",", ":")))
(here / "mockup.build.html").write_text(out, encoding="utf-8")
print(f"mockup.build.html scritto — {len(guidance)} voci di checklist, {len(out)} byte")
