"""Gestione Master Document List (MDL) — un database SQLite per progetto.

Campi documento: codice, revisione, categoria, descrizione, trasmittal,
data prevista, data effettiva, stato (IFR/IFA/IFC/NCR/Pass), note,
responsabile, destinatari. Un documento e' "on_chain" quando e' stato
registrato sulla blockchain (blockchain.py) — a quel punto non e' piu'
eliminabile dalla MDL, solo modificabile nei campi non crittografici.

API pubblica:
    init_mdl(db_path)
    get_all_docs(db_path, filters=None)
    get_doc(db_path, doc_id)
    add_doc(db_path, data)
    update_doc(db_path, doc_id, data)
    delete_doc(db_path, doc_id) -> bool
    mark_on_chain(db_path, doc_id, block_index)
    import_from_excel(db_path, file_path)
    export_csv(db_path) -> str
"""
import csv
import io
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone

import openpyxl

STATI_VALIDI = ["IFR", "IFA", "IFC", "NCR", "Pass"]

# Sinonimi colonna -> campo interno, usati per il riconoscimento automatico
# delle colonne durante l'import da Excel (case/accent-insensitive).
COLUMN_SYNONYMS = {
    "code": ["codice", "code", "doc code", "document code", "codice documento"],
    "revision": ["revisione", "revision", "rev", "rev."],
    "category": ["categoria", "category", "cat"],
    "description": ["descrizione", "description", "desc", "titolo", "title"],
    "trasmittal": ["trasmittal", "transmittal"],
    "date_planned": ["data prevista", "planned", "planned date", "data pianificata"],
    "date_actual": ["data effettiva", "actual", "actual date", "data emissione"],
    "status": ["stato", "status"],
    "note": ["note", "comments", "commenti", "notes"],
    "responsabile": ["responsabile", "owner", "responsible"],
    "destinatari": ["destinatari", "recipients", "distribuzione", "distribution"],
}


def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_mdl(db_path):
    conn = _connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            code          TEXT NOT NULL,
            revision      TEXT DEFAULT '',
            category      TEXT DEFAULT 'ADM',
            description   TEXT NOT NULL,
            trasmittal    TEXT DEFAULT '',
            date_planned  TEXT DEFAULT '',
            date_actual   TEXT DEFAULT '',
            status        TEXT DEFAULT 'IFR',
            note          TEXT DEFAULT '',
            responsabile  TEXT DEFAULT '',
            destinatari   TEXT DEFAULT '',
            on_chain      INTEGER NOT NULL DEFAULT 0,
            block_index   INTEGER,
            created_at    TEXT NOT NULL,
            updated_at    TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def _row_to_doc(row):
    return {
        "id": row["id"], "code": row["code"], "revision": row["revision"],
        "category": row["category"], "description": row["description"],
        "trasmittal": row["trasmittal"], "date_planned": row["date_planned"],
        "date_actual": row["date_actual"], "status": row["status"], "note": row["note"],
        "responsabile": row["responsabile"], "destinatari": row["destinatari"],
        "on_chain": bool(row["on_chain"]), "block_index": row["block_index"],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


def get_all_docs(db_path, filters=None):
    filters = filters or {}
    conn = _connect(db_path)
    clauses, params = [], []
    if filters.get("status"):
        clauses.append("status = ?"); params.append(filters["status"])
    if filters.get("category"):
        clauses.append("category = ?"); params.append(filters["category"])
    if filters.get("on_chain") in (True, False):
        clauses.append("on_chain = ?"); params.append(1 if filters["on_chain"] else 0)
    if filters.get("q"):
        clauses.append("(code LIKE ? OR description LIKE ? OR note LIKE ? OR responsabile LIKE ?)")
        like = f"%{filters['q']}%"
        params += [like, like, like, like]
    sql = "SELECT * FROM documents"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id ASC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [_row_to_doc(r) for r in rows]


def get_doc(db_path, doc_id):
    conn = _connect(db_path)
    row = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    conn.close()
    return _row_to_doc(row) if row else None


def add_doc(db_path, data):
    if not data.get("code") or not data.get("description"):
        raise ValueError("Codice e descrizione sono obbligatori.")
    now = datetime.now(timezone.utc).isoformat()
    conn = _connect(db_path)
    cur = conn.execute("""
        INSERT INTO documents (code, revision, category, description, trasmittal,
            date_planned, date_actual, status, note, responsabile, destinatari,
            on_chain, block_index, created_at, updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,0,NULL,?,?)
    """, (data.get("code", ""), data.get("revision", ""), data.get("category", "ADM"),
          data.get("description", ""), data.get("trasmittal", ""),
          data.get("date_planned", ""), data.get("date_actual", ""),
          data.get("status", "IFR"), data.get("note", ""), data.get("responsabile", ""),
          data.get("destinatari", ""), now, now))
    conn.commit()
    doc_id = cur.lastrowid
    conn.close()
    return get_doc(db_path, doc_id)


def update_doc(db_path, doc_id, data):
    existing = get_doc(db_path, doc_id)
    if not existing:
        return None
    now = datetime.now(timezone.utc).isoformat()
    fields = ["code", "revision", "category", "description", "trasmittal",
              "date_planned", "date_actual", "status", "note", "responsabile", "destinatari"]
    merged = {f: data.get(f, existing[f]) for f in fields}
    conn = _connect(db_path)
    conn.execute(f"""
        UPDATE documents SET {', '.join(f + '=?' for f in fields)}, updated_at=?
        WHERE id=?
    """, [merged[f] for f in fields] + [now, doc_id])
    conn.commit()
    conn.close()
    return get_doc(db_path, doc_id)


def delete_doc(db_path, doc_id):
    """Elimina un documento dalla MDL. Rifiutato se gia' registrato sulla
    blockchain (la blockchain e' immutabile: l'elenco che la referenzia
    non puo' 'dimenticare' un documento gia' certificato)."""
    doc = get_doc(db_path, doc_id)
    if not doc:
        return False
    if doc["on_chain"]:
        raise ValueError("Documento gia' registrato sulla blockchain: non puo' essere eliminato.")
    conn = _connect(db_path)
    conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    conn.commit()
    conn.close()
    return True


def mark_on_chain(db_path, doc_id, block_index):
    conn = _connect(db_path)
    conn.execute(
        "UPDATE documents SET on_chain=1, block_index=?, updated_at=? WHERE id=?",
        (block_index, datetime.now(timezone.utc).isoformat(), doc_id),
    )
    conn.commit()
    conn.close()
    return get_doc(db_path, doc_id)


def _normalize(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _detect_columns(header_row):
    """Ritorna un dict {campo_interno: indice_colonna} in base ai sinonimi."""
    normalized_headers = [_normalize(h) if h else "" for h in header_row]
    mapping = {}
    for field, synonyms in COLUMN_SYNONYMS.items():
        norm_syns = [_normalize(s) for s in synonyms]
        for idx, h in enumerate(normalized_headers):
            if h in norm_syns:
                mapping[field] = idx
                break
    return mapping


def import_from_excel(db_path, file_path):
    """Importa documenti da un file .xlsx. Riconosce automaticamente le
    colonne tramite COLUMN_SYNONYMS, in qualsiasi ordine. I documenti gia'
    presenti (stesso codice + revisione) vengono aggiornati, i nuovi
    aggiunti, quelli senza descrizione vengono ignorati.

    Ritorna {"added": n, "updated": n, "skipped": n, "errors": [...]}
    """
    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return {"added": 0, "updated": 0, "skipped": 0, "errors": ["File vuoto"]}

    header = rows[0]
    mapping = _detect_columns(header)
    if "description" not in mapping:
        return {"added": 0, "updated": 0, "skipped": len(rows) - 1,
                 "errors": ["Colonna 'Descrizione' non trovata nell'intestazione."]}

    init_mdl(db_path)
    existing = {(d["code"], d["revision"]): d for d in get_all_docs(db_path)}

    added = updated = skipped = 0
    errors = []
    for r_idx, row in enumerate(rows[1:], start=2):
        def col(field, default=""):
            i = mapping.get(field)
            if i is None or i >= len(row) or row[i] is None:
                return default
            val = row[i]
            if hasattr(val, "strftime"):
                return val.strftime("%d/%m/%Y")
            return str(val).strip()

        description = col("description")
        if not description:
            skipped += 1
            continue

        code = col("code") or f"AUTO-{r_idx:04d}"
        revision = col("revision")
        data = {
            "code": code, "revision": revision, "category": col("category", "ADM") or "ADM",
            "description": description, "trasmittal": col("trasmittal"),
            "date_planned": col("date_planned"), "date_actual": col("date_actual"),
            "status": col("status", "IFR") or "IFR", "note": col("note"),
            "responsabile": col("responsabile"), "destinatari": col("destinatari"),
        }
        try:
            key = (code, revision)
            if key in existing:
                update_doc(db_path, existing[key]["id"], data)
                updated += 1
            else:
                add_doc(db_path, data)
                added += 1
        except Exception as e:
            errors.append(f"Riga {r_idx}: {e}")
            skipped += 1

    return {"added": added, "updated": updated, "skipped": skipped, "errors": errors}


def export_csv(db_path):
    docs = get_all_docs(db_path)
    buf = io.StringIO()
    fieldnames = ["code", "revision", "category", "description", "trasmittal",
                  "date_planned", "date_actual", "status", "note", "responsabile",
                  "destinatari", "on_chain", "block_index"]
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for d in docs:
        writer.writerow(d)
    return buf.getvalue()
