#!/usr/bin/env python3
"""
Inbox Processor — Archiviazione Tecnica Giornaliera

Ogni sera alle 21:00:
1. Scansiona INBOX su Google Drive
2. Classifica ogni file con Claude API (con fallback rule-based)
3. Genera nome canonico TIPO_Identificativo_Titolo_Anno_v01.ext
4. Copia nella cartella Drive di destinazione
5. Crea voce nel Catalogo Documenti Notion
6. Chiama clearInbox per svuotare INBOX → THRASHED
7. Invia report dettagliato via Gmail
"""

import base64
import io
import json
import os
import re
import sys
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

# ── Cartelle Drive ────────────────────────────────────────────────────────────
INBOX_FOLDER_ID = "1Mx0nU0LGxMVXCFDFODDfFyj5FPt4fqXG"

DRIVE_FOLDERS = {
    "ART":  "1AhUzT5h17ci7T7pK3DVAqBZHxy-ePg6e",
    "DS":   "1DWD80kKG18WteljvLa10KOWlRn6t-OWg",
    "DIS":  "1MOAs8WDhYSnhFgAbmT1TAamk4EEPe53r",
    "SOP":  "1lUe_Jq8qlGeSHchl40UnVQSLHYJ3O-8H",
    "STD":  "121M50aK7nGhr9x_BsdbTo7uWCCd3OP5j",
    "TPL":  "1IzzTrZ_oAbed877FOeJcyJ3cEY_iu03T",
    "MAN":  "1AhUzT5h17ci7T7pK3DVAqBZHxy-ePg6e",   # MAN → ART folder (no folder dedicato)
    "SPEC": "1AhUzT5h17ci7T7pK3DVAqBZHxy-ePg6e",   # SPEC → ART folder
}

TIPO_TO_NOTION = {
    "ART":  "Articolo",
    "DS":   "Datasheet",
    "DIS":  "Disegno/CAD",
    "MAN":  "Manuale",
    "SOP":  "SOP/Procedura",
    "SPEC": "Specifica",
    "STD":  "Norma/Standard",
    "TPL":  "Articolo",
}

NOTION_DATABASE_ID = "2b9e1a41786443bfa720ac0e370ce5a1"
NOTION_VERSION     = "2022-06-28"

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/gmail.send",
]

READABLE_MIME_TYPES = {
    "application/pdf",
    "application/vnd.google-apps.document",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
}


# ── Google Auth ───────────────────────────────────────────────────────────────

def get_google_credentials() -> Credentials:
    raw = os.environ["GOOGLE_TOKEN_JSON"]
    try:
        token_data = json.loads(base64.b64decode(raw).decode())
    except Exception:
        token_data = json.loads(raw)

    creds = Credentials(
        token=token_data.get("token"),
        refresh_token=token_data.get("refresh_token"),
        token_uri=token_data.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=token_data.get("client_id"),
        client_secret=token_data.get("client_secret"),
        scopes=GOOGLE_SCOPES,
    )
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


# ── Drive ─────────────────────────────────────────────────────────────────────

def list_inbox_files(drive) -> list:
    result = drive.files().list(
        q=f"'{INBOX_FOLDER_ID}' in parents and trashed = false",
        fields="files(id, name, mimeType, size, createdTime)",
        pageSize=100,
    ).execute()
    return result.get("files", [])


def read_file_content(drive, file_id: str, mime_type: str) -> str:
    try:
        if mime_type == "application/vnd.google-apps.document":
            content = drive.files().export(
                fileId=file_id, mimeType="text/plain"
            ).execute()
            return content.decode("utf-8")[:3000]
        if mime_type in READABLE_MIME_TYPES:
            buf = io.BytesIO()
            dl  = MediaIoBaseDownload(buf, drive.files().get_media(fileId=file_id))
            done = False
            while not done:
                _, done = dl.next_chunk()
            return buf.getvalue().decode("utf-8", errors="ignore")[:3000]
    except Exception:
        pass
    return ""


def copy_to_folder(drive, file_id: str, name: str, folder_id: str) -> str:
    resp = drive.files().copy(
        fileId=file_id,
        body={"name": name, "parents": [folder_id]},
    ).execute()
    return resp["id"]


# ── Classificazione ───────────────────────────────────────────────────────────

def classify_file(filename: str, mime_type: str, content: str) -> dict:
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        return _classify_by_name(filename)

    prompt = f"""Sei un archivista tecnico industriale. Classifica questo documento.

File: {filename}
MimeType: {mime_type}
Contenuto (anteprima):
---
{content[:2500] if content else "(non disponibile — immagine o formato binario)"}
---

Tipi disponibili:
- ART  Articolo / Nota tecnica / Riferimento web
- DS   Datasheet componente o apparecchiatura
- DIS  Disegno / Schema / P&ID / CAD
- MAN  Manuale d'uso o installazione
- SOP  Procedura operativa standard
- SPEC Specifica tecnica o di capitolato
- STD  Norma / Standard (ISO, ANSI, EN…)
- TPL  Template / Modello documento

Domini (multi-select): Elettronica, Meccanica, Sicurezza, Software, Qualità, Idraulica, Termotecnica

Rispondi SOLO con JSON:
{{
  "tipo": "ART",
  "identificativo": "Generic",
  "titolo_breve": "DescrizioneBreve",
  "anno": {datetime.now().year},
  "dominio": [],
  "nota": "Descrizione breve in italiano (max 120 car.)"
}}

Regole:
- identificativo: sigla cliente/progetto (es. ATS, CIMME, ISO9001) oppure Generic
- titolo_breve: PascalCase senza spazi, max 4 parole, in inglese
- anno: usa {datetime.now().year} se non desumibile"""

    try:
        import anthropic
        client  = anthropic.Anthropic(api_key=api_key)
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = message.content[0].text.strip()
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())
    except Exception as e:
        print(f"  [warn] Claude API fallita ({e}), uso classificazione da filename")
        return _classify_by_name(filename)


def _classify_by_name(filename: str) -> dict:
    name = filename.lower()
    if any(x in name for x in ["sop", "procedura", "procedure"]):
        tipo = "SOP"
    elif any(x in name for x in ["datasheet", "_ds_", "ds_"]):
        tipo = "DS"
    elif any(x in name for x in ["manuale", "manual", "man_", "_man_"]):
        tipo = "MAN"
    elif any(x in name for x in ["norma", "standard", "iso", "ansi", "en_"]):
        tipo = "STD"
    elif any(x in name for x in ["disegno", "drawing", "cad", "dwg", "dxf", "pid", "dis_"]):
        tipo = "DIS"
    elif any(x in name for x in ["spec", "specifica", "capitolato"]):
        tipo = "SPEC"
    elif any(x in name for x in ["template", "tpl_", "_tpl", "modello"]):
        tipo = "TPL"
    else:
        tipo = "ART"

    m    = re.search(r"(20\d{2})", filename)
    anno = int(m.group(1)) if m else datetime.now().year
    titolo = re.sub(r"[._\-\s]+", "", filename.rsplit(".", 1)[0])[:40]

    return {
        "tipo": tipo,
        "identificativo": "Generic",
        "titolo_breve": titolo,
        "anno": anno,
        "dominio": [],
        "nota": f"Classificazione automatica da filename: {filename}",
    }


def canonical_name(tipo: str, identificativo: str, titolo: str, anno: int, ext: str) -> str:
    return f"{tipo}_{identificativo}_{titolo}_{anno}_v01{ext}"


# ── Notion ────────────────────────────────────────────────────────────────────

def create_notion_entry(titolo: str, tipo: str, anno: int,
                        dominio: list, gdrive_link: str, nota: str) -> str:
    token = os.environ.get("NOTION_TOKEN", "")
    if not token:
        return "SKIPPED (NOTION_TOKEN non configurato)"

    payload = {
        "parent": {"database_id": NOTION_DATABASE_ID},
        "properties": {
            "Titolo":     {"title": [{"text": {"content": titolo}}]},
            "Tipo":       {"select": {"name": TIPO_TO_NOTION.get(tipo, "Articolo")}},
            "Stato":      {"select": {"name": "Corrente"}},
            "Anno":       {"number": anno},
            "Versione":   {"rich_text": [{"text": {"content": "v01"}}]},
            "Link GDrive": {"url": gdrive_link},
            "Note":       {"rich_text": [{"text": {"content": nota[:500]}}]},
        },
    }
    if dominio:
        payload["properties"]["Dominio"] = {
            "multi_select": [{"name": d} for d in dominio]
        }

    try:
        resp = requests.post(
            "https://api.notion.com/v1/pages",
            headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": NOTION_VERSION,
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        page_id = resp.json().get("id", "")[:8]
        return f"OK (id: {page_id}…)"
    except Exception as e:
        return f"ERRORE: {e}"


# ── clearInbox ────────────────────────────────────────────────────────────────

def clear_inbox() -> str:
    url   = os.environ.get("CLEAR_INBOX_URL", "")
    token = os.environ.get("CLEAR_INBOX_TOKEN", "")
    if not url or not token:
        return "SKIPPED (variabili CLEAR_INBOX_URL / CLEAR_INBOX_TOKEN non configurate)"
    try:
        resp = requests.get(f"{url}?token={token}", timeout=30)
        return f"OK — HTTP {resp.status_code}"
    except Exception as e:
        return f"ERRORE: {e}"


# ── Report ────────────────────────────────────────────────────────────────────

def build_report(results: list, dry_run: bool,
                 clear_result: str, ts: str) -> tuple[str, str]:
    n_total = len(results)
    n_ok    = sum(1 for r in results if r["stato"] == "OK")
    n_err   = n_total - n_ok
    mode    = "DRY-RUN ⚠️" if dry_run else "PRODUZIONE"

    # ── Testo plain ──
    lines = [
        "ARCHIVIO TECNICO — Report Elaborazione INBOX",
        f"Data: {ts}    Modalità: {mode}",
        "=" * 56, "",
        "RIEPILOGO",
        f"  File trovati in INBOX   : {n_total}",
        f"  Archiviati con successo : {n_ok}",
        f"  Errori                  : {n_err}",
        "", "DETTAGLIO FILE", "-" * 56,
    ]
    if not results:
        lines.append("  (nessun file trovato in INBOX — INBOX già vuota)")
    else:
        for i, r in enumerate(results, 1):
            lines += [
                "",
                f"{i}. {r['filename_originale']}",
                f"   → Tipo          : {r.get('tipo', '—')}",
                f"   → Nome canonico : {r.get('canonical', '—')}",
                f"   → Drive         : {r.get('drive_result', '—')}",
                f"   → Notion        : {r.get('notion_result', '—')}",
                f"   → Stato         : {r['stato']}",
            ]
            if r.get("errore"):
                lines.append(f"   ⚠ Errore: {r['errore']}")
    lines += [
        "", "-" * 56,
        f"clearInbox : {clear_result}", "",
        f"Generato automaticamente · Claude Code · {ts}",
    ]
    plain = "\n".join(lines)

    # ── HTML ──
    mode_color = "#e67e22" if dry_run else "#27ae60"

    if not results:
        tbody = """<tr><td colspan="5"
            style="padding:24px;text-align:center;color:#888;font-style:italic">
            ✅ INBOX vuota — nessun file da elaborare
            </td></tr>"""
    else:
        tbody = ""
        for i, r in enumerate(results, 1):
            bg     = "#f9f9f9" if i % 2 else "#ffffff"
            ok     = r["stato"] == "OK"
            s_col  = "#27ae60" if ok else "#e74c3c"
            s_icon = "✅" if ok else "❌"
            tbody += f"""
            <tr style="background:{bg}">
              <td style="padding:10px;color:#777;font-size:13px">{i}</td>
              <td style="padding:10px;font-size:13px;font-weight:500">{r['filename_originale']}</td>
              <td style="padding:10px">
                <code style="background:#f0f0f0;padding:2px 6px;border-radius:4px;font-size:11px">
                  {r.get('canonical','—')}
                </code>
              </td>
              <td style="padding:10px;font-size:12px;color:#555;line-height:1.6">
                Drive: {r.get('drive_result','—')}<br>
                Notion: {r.get('notion_result','—')}
              </td>
              <td style="padding:10px;font-weight:600;color:{s_col}">{s_icon} {r['stato']}</td>
            </tr>"""

    cl_color = "#27ae60" if clear_result.startswith("OK") else "#e67e22"

    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"></head>
<body style="font-family:Arial,sans-serif;max-width:880px;margin:0 auto;padding:20px;color:#333">

<div style="background:linear-gradient(135deg,#1a3c5e,#2471a3);
            padding:24px 28px;border-radius:12px;margin-bottom:24px">
  <h1 style="margin:0;color:white;font-size:20px">📚 Archivio Tecnico — Report INBOX</h1>
  <p style="margin:6px 0 0;color:#aed6f1;font-size:14px">
    {ts} &nbsp;·&nbsp;
    <strong style="color:{mode_color};background:white;
                   padding:2px 8px;border-radius:10px;font-size:12px">{mode}</strong>
  </p>
</div>

<div style="display:flex;gap:16px;margin-bottom:24px">
  <div style="flex:1;background:#eaf4fb;border-radius:8px;padding:16px;text-align:center">
    <div style="font-size:32px;font-weight:700;color:#2471a3">{n_total}</div>
    <div style="font-size:12px;color:#666;margin-top:4px">File trovati</div>
  </div>
  <div style="flex:1;background:#eafaf1;border-radius:8px;padding:16px;text-align:center">
    <div style="font-size:32px;font-weight:700;color:#27ae60">{n_ok}</div>
    <div style="font-size:12px;color:#666;margin-top:4px">Archiviati</div>
  </div>
  <div style="flex:1;background:{'#fdedec' if n_err else '#eafaf1'};
              border-radius:8px;padding:16px;text-align:center">
    <div style="font-size:32px;font-weight:700;
                color:{'#e74c3c' if n_err else '#27ae60'}">{n_err}</div>
    <div style="font-size:12px;color:#666;margin-top:4px">Errori</div>
  </div>
</div>

<h2 style="color:#1a3c5e;font-size:16px;margin-bottom:8px">Dettaglio file elaborati</h2>
<table style="width:100%;border-collapse:collapse;font-size:13px;
              border:1px solid #ddd;border-radius:8px;overflow:hidden">
  <thead>
    <tr style="background:#1a3c5e;color:white">
      <th style="padding:10px;text-align:left;width:28px">#</th>
      <th style="padding:10px;text-align:left">File originale</th>
      <th style="padding:10px;text-align:left">Nome canonico</th>
      <th style="padding:10px;text-align:left">Drive / Notion</th>
      <th style="padding:10px;text-align:left">Esito</th>
    </tr>
  </thead>
  <tbody>{tbody}</tbody>
</table>

<div style="margin-top:20px;padding:12px 16px;background:#f8f9fa;
            border-radius:8px;border-left:4px solid {cl_color}">
  <strong>clearInbox:</strong> {clear_result}
</div>

<hr style="border:none;border-top:1px solid #eee;margin:28px 0">
<p style="color:#bbb;font-size:11px;text-align:center">
  Report automatico giornaliero (ore 21:00) · Archivio Tecnico · Claude Code 🤖
</p>
</body></html>"""

    return html, plain


# ── Email ─────────────────────────────────────────────────────────────────────

def send_email(gmail, to: str, subject: str, html: str, plain: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = "me"
    msg["To"]      = to
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(html,  "html",  "utf-8"))
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    gmail.users().messages().send(userId="me", body={"raw": raw}).execute()


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    dry_run   = os.environ.get("DRY_RUN", "false").lower() == "true"
    recipient = os.environ.get("RECIPIENT_EMAIL", "a.tummillo@gmail.com")
    ts        = datetime.now().strftime("%Y-%m-%d %H:%M")

    print(f"[inbox-processor] Avvio · {ts} · dry_run={dry_run}")

    creds = get_google_credentials()
    drive = build("drive", "v3", credentials=creds)
    gmail = build("gmail", "v1", credentials=creds)

    files = list_inbox_files(drive)
    print(f"[inbox-processor] File in INBOX: {len(files)}")

    results = []

    for f in files:
        fid      = f["id"]
        fname    = f["name"]
        mime     = f["mimeType"]
        ext      = ("." + fname.rsplit(".", 1)[1]) if "." in fname else ""
        print(f"[inbox-processor] → {fname}")

        rec = {"filename_originale": fname, "stato": "OK", "errore": None}
        try:
            content = read_file_content(drive, fid, mime) if not dry_run else ""
            cl      = classify_file(fname, mime, content)

            tipo  = cl["tipo"]
            cname = canonical_name(cl["tipo"], cl["identificativo"],
                                   cl["titolo_breve"], cl["anno"], ext)
            rec["tipo"]     = tipo
            rec["canonical"] = cname
            print(f"  {tipo} → {cname}")

            if not dry_run:
                folder   = DRIVE_FOLDERS.get(tipo, DRIVE_FOLDERS["ART"])
                new_id   = copy_to_folder(drive, fid, cname, folder)
                gdlink   = f"https://drive.google.com/file/d/{new_id}/view?usp=drivesdk"
                rec["drive_result"]  = f"✅ /{tipo}"
                rec["notion_result"] = create_notion_entry(
                    titolo=cname.rsplit(".", 1)[0], tipo=tipo,
                    anno=cl["anno"], dominio=cl.get("dominio", []),
                    gdrive_link=gdlink, nota=cl.get("nota", ""),
                )
            else:
                rec["drive_result"]  = "⏭ SKIPPED (dry-run)"
                rec["notion_result"] = "⏭ SKIPPED (dry-run)"

        except Exception as e:
            rec["stato"]          = "ERRORE"
            rec["errore"]         = str(e)
            rec.setdefault("drive_result",  "—")
            rec.setdefault("notion_result", "—")
            print(f"  ❌ {e}", file=sys.stderr)

        results.append(rec)

    # clearInbox solo se produzione, tutti OK e c'erano file
    if dry_run:
        cl_result = "SKIPPED (dry-run)"
    elif not results:
        cl_result = "SKIPPED (INBOX già vuota)"
    elif all(r["stato"] == "OK" for r in results):
        cl_result = clear_inbox()
    else:
        cl_result = "SKIPPED (errori presenti — revisione manuale necessaria)"

    print(f"[inbox-processor] clearInbox: {cl_result}")

    n_ok  = sum(1 for r in results if r["stato"] == "OK")
    n_err = len(results) - n_ok
    subj  = (
        f"📚 Archivio Tecnico [DRY-RUN] — {ts}"
        if dry_run
        else f"📚 Archivio Tecnico — {ts} — {len(results)} file · {n_ok} OK · {n_err} errori"
    )

    html, plain = build_report(results, dry_run, cl_result, ts)

    try:
        send_email(gmail, recipient, subj, html, plain)
        print(f"[inbox-processor] ✅ Report inviato a {recipient}")
    except Exception as e:
        print(f"[inbox-processor] ❌ Invio email fallito: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
