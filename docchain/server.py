"""DocChain — server Flask multi-progetto.

Ogni progetto ha una blockchain (chain.db) e una MDL (mdl.db) isolate in
una propria cartella sotto data_path/projects/<project_id>/. Il server
espone:
  - schermata di selezione/creazione progetto ("/")
  - app principale a 6 tab per un progetto ("/project/<id>")
  - API REST per-progetto sotto /api/<project_id>/...

Avvio: python server.py  (oppure run.bat su Windows)
"""
import json
import os
import re
import unicodedata
from datetime import datetime, timezone

from flask import Flask, jsonify, request, render_template, send_file, abort, Response

import blockchain as bc
import mdl_manager as mm
import email_trigger as et
import config as cfg

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024  # 1GB, i documenti tecnici possono essere grandi


# ─────────────────────────────────────────────────────────────────────────────
# Log operazioni (Area 10: "Log degli accessi e delle operazioni")
# ─────────────────────────────────────────────────────────────────────────────
def log_operation(project_id, action, actor, details=""):
    cfg.ensure_data_dirs()
    path = os.path.join(cfg.data_path(), "operations.log")
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "project": project_id,
        "action": action,
        "actor": actor or "",
        "details": details,
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ─────────────────────────────────────────────────────────────────────────────
# Registro progetti
# ─────────────────────────────────────────────────────────────────────────────
def _slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s or "progetto"


def load_projects():
    cfg.ensure_data_dirs()
    path = cfg.projects_registry_path()
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump([], f)
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_projects(projects):
    with open(cfg.projects_registry_path(), "w", encoding="utf-8") as f:
        json.dump(projects, f, indent=2, ensure_ascii=False)


def get_project(project_id):
    for p in load_projects():
        if p["id"] == project_id:
            return p
    return None


def create_project(name, commessa="", client="", start_date=""):
    projects = load_projects()
    base = _slugify(commessa or name)
    candidate = base
    i = 1
    existing_ids = {p["id"] for p in projects}
    while candidate in existing_ids:
        i += 1
        candidate = f"{base}-{i}"

    project = {
        "id": candidate,
        "name": name,
        "commessa": commessa,
        "client": client,
        "start_date": start_date,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    projects.append(project)
    save_projects(projects)

    os.makedirs(cfg.project_uploads_dir(candidate), exist_ok=True)
    bc.init_db(cfg.project_chain_db(candidate))
    mm.init_mdl(cfg.project_mdl_db(candidate))
    log_operation(candidate, "project_created", "sistema", f"{name} ({commessa})")
    return project


def require_project(project_id):
    project = get_project(project_id)
    if not project:
        abort(404, description=f"Progetto '{project_id}' non trovato.")
    return project


def project_stats(project_id):
    blocks = bc.get_all_blocks(cfg.project_chain_db(project_id))
    real_blocks = [b for b in blocks if b["block_index"] > 0]  # esclude il genesi
    docs = mm.get_all_docs(cfg.project_mdl_db(project_id))
    return {
        "documents_total": len(docs),
        "on_chain": sum(1 for d in docs if d["on_chain"]),
        "not_registered": sum(1 for d in docs if not d["on_chain"]),
        "blocks_total": len(real_blocks),
        "tsa_verified": sum(1 for b in real_blocks if b["ts_verified"]),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Pagine
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("select.html")


@app.route("/project/<project_id>")
def project_app(project_id):
    project = require_project(project_id)
    return render_template("app.html", project=project)


# ─────────────────────────────────────────────────────────────────────────────
# API — progetti
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/projects", methods=["GET"])
def api_list_projects():
    projects = load_projects()
    for p in projects:
        p["stats"] = project_stats(p["id"])
    return jsonify(projects)


@app.route("/api/projects", methods=["POST"])
def api_create_project():
    data = request.get_json(force=True, silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"success": False, "error": "Il nome del progetto è obbligatorio."}), 400
    project = create_project(
        name=name,
        commessa=(data.get("commessa") or "").strip(),
        client=(data.get("client") or "").strip(),
        start_date=(data.get("start_date") or "").strip(),
    )
    return jsonify({"success": True, "project": project})


@app.route("/api/projects/<project_id>", methods=["GET"])
def api_get_project(project_id):
    project = require_project(project_id)
    result = dict(project)
    result["stats"] = project_stats(project_id)
    return jsonify(result)


# ─────────────────────────────────────────────────────────────────────────────
# API — blockchain
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/<project_id>/chain", methods=["GET"])
def api_chain(project_id):
    require_project(project_id)
    blocks = bc.get_all_blocks(cfg.project_chain_db(project_id))
    return jsonify({"blocks": blocks})


@app.route("/api/<project_id>/chain/verify", methods=["GET"])
def api_chain_verify(project_id):
    require_project(project_id)
    result = bc.verify_chain(cfg.project_chain_db(project_id))
    return jsonify(result)


@app.route("/api/<project_id>/register", methods=["POST"])
def api_register(project_id):
    require_project(project_id)
    f = request.files.get("file")
    form = request.form
    author = (form.get("author") or "").strip()
    if not author:
        return jsonify({"success": False, "error": "Il campo autore è obbligatorio (tracciabilità)."}), 400
    if not form.get("code"):
        return jsonify({"success": False, "error": "Il codice documento è obbligatorio."}), 400

    file_name, file_rel_path, doc_hash = "", "", form.get("client_hash") or ""
    if f and f.filename:
        file_name = f.filename
        uploads_dir = cfg.project_uploads_dir(project_id)
        os.makedirs(uploads_dir, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", file_name)
        stored_name = f"{int(datetime.now().timestamp())}_{safe_name}"
        full_path = os.path.join(uploads_dir, stored_name)
        f.save(full_path)
        file_rel_path = stored_name
        doc_hash = bc.sha256_file(full_path)  # hash server-side definitivo

    if not doc_hash:
        return jsonify({"success": False, "error": "Nessun file caricato e nessun hash fornito."}), 400

    difficulty = int(form.get("difficulty") or cfg.load_config()["mining_difficulty"])
    doc = {
        "code": form.get("code", ""), "name": form.get("name", ""),
        "revision": form.get("revision", ""), "category": form.get("category", ""),
        "status": form.get("status", ""), "author": author, "note": form.get("note", ""),
        "file_name": file_name, "file_path": file_rel_path, "doc_hash": doc_hash,
    }

    config_path = cfg.project_email_config_path(project_id)

    def on_mined(block):
        et.on_block_mined(block, config_path)

    block = bc.add_block(cfg.project_chain_db(project_id), doc, difficulty=difficulty, on_mined=on_mined)

    doc_id = form.get("doc_id")
    if doc_id:
        try:
            mm.update_doc(cfg.project_mdl_db(project_id), int(doc_id), {
                "revision": doc["revision"], "category": doc["category"],
                "status": doc["status"], "note": doc["note"],
            })
            mm.mark_on_chain(cfg.project_mdl_db(project_id), int(doc_id), block["block_index"])
        except Exception:
            pass

    log_operation(project_id, "block_mined", author, f"{doc['code']} rev.{doc['revision']} -> blocco #{block['block_index']}")
    return jsonify({"success": True, "block": block})


@app.route("/api/<project_id>/compare", methods=["POST"])
def api_compare(project_id):
    require_project(project_id)
    f = request.files.get("file")
    if not f:
        return jsonify({"found": False, "error": "Nessun file inviato."}), 400
    import hashlib
    doc_hash = hashlib.sha256(f.read()).hexdigest()
    matches = bc.find_block_by_hash(cfg.project_chain_db(project_id), doc_hash)
    return jsonify({"found": bool(matches), "hash": doc_hash, "matches": matches})


@app.route("/api/<project_id>/files/<int:block_index>", methods=["GET"])
def api_download_file(project_id, block_index):
    require_project(project_id)
    block = bc.get_block(cfg.project_chain_db(project_id), block_index)
    if not block or not block["file_path"]:
        abort(404, description="Nessun file associato a questo blocco.")
    full_path = os.path.join(cfg.project_uploads_dir(project_id), block["file_path"])
    if not os.path.exists(full_path):
        abort(404, description="File non trovato sul disco.")
    return send_file(full_path, as_attachment=True, download_name=block["file_name"] or os.path.basename(full_path))


# ─────────────────────────────────────────────────────────────────────────────
# API — MDL
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/<project_id>/mdl", methods=["GET"])
def api_mdl_list(project_id):
    require_project(project_id)
    filters = {
        "status": request.args.get("status") or None,
        "category": request.args.get("category") or None,
        "q": request.args.get("q") or None,
    }
    if request.args.get("on_chain") in ("si", "true", "1"):
        filters["on_chain"] = True
    elif request.args.get("on_chain") in ("no", "false", "0"):
        filters["on_chain"] = False
    docs = mm.get_all_docs(cfg.project_mdl_db(project_id), filters)
    return jsonify(docs)


@app.route("/api/<project_id>/mdl", methods=["POST"])
def api_mdl_add(project_id):
    require_project(project_id)
    data = request.get_json(force=True, silent=True) or {}
    try:
        doc = mm.add_doc(cfg.project_mdl_db(project_id), data)
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    log_operation(project_id, "mdl_add", data.get("responsabile", ""), doc["code"])
    return jsonify({"success": True, "doc": doc})


@app.route("/api/<project_id>/mdl/<int:doc_id>", methods=["PUT"])
def api_mdl_update(project_id, doc_id):
    require_project(project_id)
    data = request.get_json(force=True, silent=True) or {}
    doc = mm.update_doc(cfg.project_mdl_db(project_id), doc_id, data)
    if not doc:
        return jsonify({"success": False, "error": "Documento non trovato."}), 404
    log_operation(project_id, "mdl_update", data.get("responsabile", ""), doc["code"])
    return jsonify({"success": True, "doc": doc})


@app.route("/api/<project_id>/mdl/<int:doc_id>", methods=["DELETE"])
def api_mdl_delete(project_id, doc_id):
    require_project(project_id)
    try:
        ok = mm.delete_doc(cfg.project_mdl_db(project_id), doc_id)
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 409
    if not ok:
        return jsonify({"success": False, "error": "Documento non trovato."}), 404
    log_operation(project_id, "mdl_delete", "", str(doc_id))
    return jsonify({"success": True})


@app.route("/api/<project_id>/mdl/import", methods=["POST"])
def api_mdl_import(project_id):
    require_project(project_id)
    f = request.files.get("file")
    if not f:
        return jsonify({"success": False, "error": "Nessun file inviato."}), 400
    tmp_path = os.path.join(cfg.project_uploads_dir(project_id), "_import_tmp.xlsx")
    os.makedirs(cfg.project_uploads_dir(project_id), exist_ok=True)
    f.save(tmp_path)
    try:
        result = mm.import_from_excel(cfg.project_mdl_db(project_id), tmp_path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    log_operation(project_id, "mdl_import", "", f"{result['added']} aggiunti, {result['updated']} aggiornati")
    return jsonify({"success": True, **result})


@app.route("/api/<project_id>/mdl/export.csv", methods=["GET"])
def api_mdl_export_csv(project_id):
    require_project(project_id)
    csv_text = mm.export_csv(cfg.project_mdl_db(project_id))
    return Response(
        csv_text, mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=MDL_{project_id}.csv"},
    )


# ─────────────────────────────────────────────────────────────────────────────
# API — Email
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/<project_id>/email/config", methods=["GET"])
def api_email_get_config(project_id):
    require_project(project_id)
    raw = et.load_config(cfg.project_email_config_path(project_id))
    return jsonify(et._public_config(raw))


@app.route("/api/<project_id>/email/config", methods=["POST"])
def api_email_save_config(project_id):
    require_project(project_id)
    data = request.get_json(force=True, silent=True) or {}
    saved = et.save_config(cfg.project_email_config_path(project_id), data)
    log_operation(project_id, "email_config_saved", "", f"enabled={saved['enabled']}")
    return jsonify({"success": True, "config": et._public_config(saved)})


@app.route("/api/<project_id>/email/test", methods=["POST"])
def api_email_test(project_id):
    require_project(project_id)
    result = et.send_test_email(cfg.project_email_config_path(project_id))
    log_operation(project_id, "email_test", "", json.dumps(result, ensure_ascii=False))
    return jsonify(result)


# ─────────────────────────────────────────────────────────────────────────────
# API — configurazione globale server
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/config", methods=["GET"])
def api_get_config():
    return jsonify(cfg.load_config())


@app.route("/api/config", methods=["POST"])
def api_save_config():
    data = request.get_json(force=True, silent=True) or {}
    current = cfg.load_config()
    for key in ("data_path", "mining_difficulty", "port", "host"):
        if key in data:
            current[key] = data[key]
    cfg.save_config(current)
    return jsonify({"success": True, "config": current})


# ─────────────────────────────────────────────────────────────────────────────
# Avvio
# ─────────────────────────────────────────────────────────────────────────────
def startup_checks():
    """Verifica integrità di tutte le chain ad ogni avvio (Area 10 MVP)."""
    cfg.ensure_data_dirs()
    projects = load_projects()
    for p in projects:
        db_path = cfg.project_chain_db(p["id"])
        if os.path.exists(db_path):
            result = bc.verify_chain(db_path)
            status = "OK" if result["valid"] else "CORROTTA"
            print(f"[DocChain] Verifica chain progetto '{p['id']}': {status} "
                  f"({result['checked']} blocchi, {len(result['errors'])} errori)")


if __name__ == "__main__":
    startup_checks()
    settings = cfg.load_config()
    app.run(host=settings["host"], port=settings["port"], debug=False)
