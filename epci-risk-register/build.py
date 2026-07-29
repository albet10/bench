#!/usr/bin/env python3
"""Costruisce le due uscite del registro a partire dall'unico sorgente `mockup.html`.

  mockup.build.html   corpo per l'Artifact (claude.ai fornisce doctype, head e body)
  risk-register.html  file standalone da aprire con doppio clic dal disco

Solo lo standalone porta `data-rr-app="1"` sull'elemento <html>: è quel flag che
abilita la scrittura del file su se stesso, impossibile dentro l'anteprima.
"""
import json
import pathlib

here = pathlib.Path(__file__).parent
guidance = json.loads((here / "guidance.json").read_text(encoding="utf-8"))
src = (here / "mockup.html").read_text(encoding="utf-8")

if "__GUIDANCE_JSON__" not in src:
    raise SystemExit("segnaposto __GUIDANCE_JSON__ non trovato in mockup.html")

body = src.replace("__GUIDANCE_JSON__", json.dumps(guidance, ensure_ascii=False, separators=(",", ":")))

(here / "mockup.build.html").write_text(body, encoding="utf-8")

standalone = (
    '<!doctype html>\n'
    '<html lang="it" data-rr-app="1">\n'
    '<head>\n'
    '<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
    '<style>*,*::before,*::after{box-sizing:border-box}body{margin:0}</style>\n'
    '</head>\n'
    '<body>\n' + body + '\n</body>\n</html>\n'
)
(here / "risk-register.html").write_text(standalone, encoding="utf-8")

print(f"mockup.build.html  {len(body):>7} byte  (anteprima Artifact)")
print(f"risk-register.html {len(standalone):>7} byte  (standalone, auto-salvante)")
print(f"checklist RBS: {len(guidance)} voci")
