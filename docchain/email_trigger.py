"""Notifiche email post-mining per DocChain (SMTP Outlook 365).

Ogni progetto ha una propria configurazione email (email_config.json nella
cartella del progetto): mittente, password per app, mailing list, e flag
di abilitazione. La password non viene mai salvata in chiaro su disco
(base64 — vedi nota MVP nella roadmap: "password non in chiaro").

API pubblica:
    load_config(config_path) -> dict
    save_config(config_path, cfg) -> dict
    on_block_mined(block, config_path) -> dict
    send_notification(block, cfg) -> dict
    send_test_email(config_path) -> dict
"""
import base64
import json
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

DEFAULT_CONFIG = {
    "enabled": False,
    "username": "",
    "password_b64": "",
    "from_name": "DocChain — Registro Tecnico",
    "project_name": "",
    "mailing_list": [],
    "smtp_server": "smtp.office365.com",
    "smtp_port": 587,
}


def load_config(config_path):
    if not os.path.exists(config_path):
        return dict(DEFAULT_CONFIG)
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    merged = dict(DEFAULT_CONFIG)
    merged.update(cfg)
    return merged


def save_config(config_path, cfg):
    """Salva la configurazione. Il campo 'password' in chiaro (se presente
    nell'input, es. dal form web) viene convertito in password_b64 e non
    persistito in chiaro. Se 'password' e' vuota, la password gia' salvata
    viene mantenuta invariata."""
    existing = load_config(config_path)
    merged = dict(existing)
    for key in ("enabled", "username", "from_name", "project_name",
                "mailing_list", "smtp_server", "smtp_port"):
        if key in cfg:
            merged[key] = cfg[key]
    if cfg.get("password"):
        merged["password_b64"] = base64.b64encode(cfg["password"].encode("utf-8")).decode("ascii")

    os.makedirs(os.path.dirname(config_path), exist_ok=True)
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
    return merged


def _decoded_password(cfg):
    if not cfg.get("password_b64"):
        return ""
    return base64.b64decode(cfg["password_b64"]).decode("utf-8")


def _public_config(cfg):
    """Versione della config sicura da esporre via API (mai la password)."""
    return {k: v for k, v in cfg.items() if k != "password_b64"}


EMAIL_TEMPLATE = """
<div style="font-family:'Segoe UI',sans-serif;max-width:520px;margin:0 auto;border:1px solid #EEEAE0;border-radius:12px;overflow:hidden">
  <div style="background:#B07D20;color:#fff;padding:16px 20px">
    <div style="font-size:16px;font-weight:600">DocChain — Registro tecnico immutabile</div>
    <div style="font-size:12px;opacity:.9">{project_name}</div>
  </div>
  <div style="padding:20px;background:#FFFFFF;color:#1C1A17;font-size:13px;line-height:1.7">
    <p>Un nuovo documento e' stato registrato sulla blockchain di progetto.</p>
    <table style="width:100%;border-collapse:collapse;margin-top:10px">
      <tr><td style="padding:6px 0;color:#6B6456;width:160px">Documento</td><td><strong>{doc_code}</strong> Rev.{revision}</td></tr>
      <tr><td style="padding:6px 0;color:#6B6456">Descrizione</td><td>{doc_name}</td></tr>
      <tr><td style="padding:6px 0;color:#6B6456">Stato</td><td>{status}</td></tr>
      <tr><td style="padding:6px 0;color:#6B6456">Registrato da</td><td>{author}</td></tr>
      <tr><td style="padding:6px 0;color:#6B6456">Blocco</td><td>#{block_index}</td></tr>
      <tr><td style="padding:6px 0;color:#6B6456">Timestamp TSA</td><td>{tsa_line}</td></tr>
      <tr><td style="padding:6px 0;color:#6B6456;vertical-align:top">Hash documento</td><td style="font-family:monospace;font-size:11px;word-break:break-all">{doc_hash}</td></tr>
      <tr><td style="padding:6px 0;color:#6B6456;vertical-align:top">Hash blocco</td><td style="font-family:monospace;font-size:11px;word-break:break-all">{block_hash}</td></tr>
    </table>
  </div>
  <div style="padding:12px 20px;background:#F9F7F3;color:#9B9082;font-size:11px">
    Email automatica generata da DocChain — non rispondere a questo messaggio.
  </div>
</div>
"""


def build_email_html(block, cfg):
    tsa_line = "RFC 3161 · FreeTSA.org (eIDAS)" if block.get("ts_verified") else "Timestamp locale (TSA non disponibile)"
    return EMAIL_TEMPLATE.format(
        project_name=cfg.get("project_name") or "",
        doc_code=block.get("doc_code", ""),
        revision=block.get("revision", "") or "0",
        doc_name=block.get("doc_name", ""),
        status=block.get("status", ""),
        author=block.get("author", ""),
        block_index=block.get("block_index", ""),
        tsa_line=tsa_line,
        doc_hash=block.get("doc_hash", ""),
        block_hash=block.get("block_hash", ""),
    )


def send_notification(block, cfg):
    """Invia l'email di notifica a tutta la mailing list di progetto.
    Ritorna {"sent": bool, "count": n, "error": str|None}."""
    if not cfg.get("enabled"):
        return {"sent": False, "count": 0, "error": "Notifiche disabilitate per questo progetto."}
    recipients = cfg.get("mailing_list") or []
    if not recipients:
        return {"sent": False, "count": 0, "error": "Nessun destinatario configurato."}
    if not cfg.get("username"):
        return {"sent": False, "count": 0, "error": "Nessun mittente SMTP configurato."}

    password = _decoded_password(cfg)
    subject = f"[DocChain] Blocco #{block.get('block_index')} — {block.get('doc_code')} ({block.get('status')})"
    html = build_email_html(block, cfg)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{cfg.get('from_name', 'DocChain')} <{cfg['username']}>"
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(html, "html"))

    try:
        with smtplib.SMTP(cfg.get("smtp_server", "smtp.office365.com"),
                           int(cfg.get("smtp_port", 587)), timeout=15) as server:
            server.starttls()
            server.login(cfg["username"], password)
            server.sendmail(cfg["username"], recipients, msg.as_string())
        return {"sent": True, "count": len(recipients), "error": None}
    except Exception as e:
        return {"sent": False, "count": 0, "error": str(e)}


def on_block_mined(block, config_path):
    """Trigger da chiamare subito dopo la registrazione di un blocco
    (blockchain.add_block(..., on_mined=lambda b: on_block_mined(b, path))).
    Non solleva mai eccezioni: un errore email non deve mai bloccare la
    registrazione del documento sulla chain."""
    try:
        cfg = load_config(config_path)
        return send_notification(block, cfg)
    except Exception as e:
        return {"sent": False, "count": 0, "error": str(e)}


def send_test_email(config_path):
    cfg = load_config(config_path)
    test_block = {
        "block_index": 0, "doc_code": "TEST-0000", "revision": "0",
        "doc_name": "Email di test DocChain", "status": "IFC",
        "author": cfg.get("from_name", "DocChain"), "ts_verified": True,
        "doc_hash": "0" * 64, "block_hash": "0" * 64,
    }
    return send_notification(test_block, cfg)
