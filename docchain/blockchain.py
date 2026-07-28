"""Motore blockchain di DocChain.

Ogni progetto ha una blockchain isolata (un file SQLite dedicato). Ogni
blocco rappresenta la registrazione di un documento tecnico: contiene
l'hash del file, i metadati del documento, l'hash del blocco precedente,
il nonce di Proof-of-Work e (best-effort) un timestamp RFC 3161 ottenuto
da una Time-Stamping Authority esterna (FreeTSA.org).

API pubblica:
    init_db(db_path)
    sha256_file(path) -> str
    sha256_str(s) -> str
    mine_block(index, doc, previous_hash, difficulty) -> (nonce, block_hash)
    get_rfc3161_timestamp(digest_bytes) -> dict
    add_block(db_path, doc, difficulty=4, on_mined=None) -> dict
    get_all_blocks(db_path) -> list[dict]
    get_block(db_path, index) -> dict | None
    verify_chain(db_path) -> dict
"""
import base64
import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone

GENESIS_DOC_HASH = hashlib.sha256(b"DocChain Genesis Block").hexdigest()
GENESIS_PREV_HASH = "0" * 64

TSA_URL = "http://freetsa.org/tsr"


def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path):
    """Crea lo schema e il blocco genesi se il DB non esiste ancora."""
    conn = _connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS blocks (
            block_index   INTEGER PRIMARY KEY,
            doc_code      TEXT,
            doc_name      TEXT,
            revision      TEXT,
            category      TEXT,
            status        TEXT,
            author        TEXT,
            note          TEXT,
            file_name     TEXT,
            file_path     TEXT,
            doc_hash      TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            block_hash    TEXT NOT NULL,
            nonce         INTEGER NOT NULL,
            difficulty    INTEGER NOT NULL,
            created_at    TEXT NOT NULL,
            ts_verified   INTEGER NOT NULL DEFAULT 0,
            ts_time       TEXT,
            ts_token_b64  TEXT,
            ts_error      TEXT
        )
    """)
    conn.commit()
    cur = conn.execute("SELECT COUNT(*) AS c FROM blocks")
    count = cur.fetchone()["c"]
    if count == 0:
        created_at = datetime.now(timezone.utc).isoformat()
        genesis = {
            "code": "GENESIS", "name": "DocChain Genesis Block", "revision": "-",
            "category": "-", "status": "-", "author": "Sistema DocChain", "note": "",
            "file_name": "", "file_path": "", "doc_hash": GENESIS_DOC_HASH,
            "_created_at": created_at,
        }
        nonce, block_hash = mine_block(0, genesis, GENESIS_PREV_HASH, difficulty=1)
        conn.execute("""
            INSERT INTO blocks (block_index, doc_code, doc_name, revision, category,
                status, author, note, file_name, file_path, doc_hash, previous_hash,
                block_hash, nonce, difficulty, created_at, ts_verified, ts_time,
                ts_token_b64, ts_error)
            VALUES (0,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,0,NULL,NULL,NULL)
        """, (genesis["code"], genesis["name"], genesis["revision"], genesis["category"],
              genesis["status"], genesis["author"], genesis["note"], genesis["file_name"],
              genesis["file_path"], GENESIS_DOC_HASH, GENESIS_PREV_HASH, block_hash, nonce,
              created_at))
        conn.commit()
    conn.close()


def sha256_file(path, chunk_size=1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_str(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _block_payload(index, doc, previous_hash, created_at, nonce):
    payload = {
        "index": index,
        "doc_code": doc.get("code", ""),
        "doc_name": doc.get("name", ""),
        "revision": doc.get("revision", ""),
        "doc_hash": doc.get("doc_hash") or sha256_str(doc.get("code", "") + doc.get("name", "")),
        "previous_hash": previous_hash,
        "created_at": created_at,
        "nonce": nonce,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def mine_block(index, doc, previous_hash, difficulty=4):
    """Proof-of-Work: cerca un nonce tale che l'hash del blocco inizi con
    `difficulty` zeri esadecimali. Ritorna (nonce, block_hash)."""
    created_at = doc.get("_created_at") or datetime.now(timezone.utc).isoformat()
    target = "0" * difficulty
    nonce = 0
    while True:
        candidate = _block_payload(index, doc, previous_hash, created_at, nonce)
        block_hash = hashlib.sha256(candidate.encode("utf-8")).hexdigest()
        if block_hash.startswith(target):
            return nonce, block_hash
        nonce += 1


def get_rfc3161_timestamp(digest_bytes, timeout=8):
    """Richiede un timestamp RFC 3161 a FreeTSA.org (best-effort, eIDAS).

    Ritorna sempre un dict con almeno {"verified": bool}. In caso di
    irraggiungibilita' della TSA (rete assente, servizio down) la
    registrazione del documento NON viene bloccata: si prosegue con
    ts_verified=False e l'errore viene salvato per diagnosi.
    """
    try:
        import rfc3161ng
        timestamper = rfc3161ng.RemoteTimestamper(TSA_URL, hashname="sha256", timeout=timeout)
        token = timestamper.timestamp(digest=digest_bytes)
        tst_time = None
        try:
            tst_time = rfc3161ng.get_timestamp(token).isoformat()
        except Exception:
            pass
        return {
            "verified": True,
            "time": tst_time,
            "token_b64": base64.b64encode(token).decode("ascii"),
            "error": None,
        }
    except Exception as e:
        return {"verified": False, "time": None, "token_b64": None, "error": str(e)}


def add_block(db_path, doc, difficulty=4, on_mined=None):
    """Registra un nuovo documento come blocco della chain.

    `doc` deve contenere almeno: code, name (descrizione), author.
    Campi opzionali: revision, category, status, note, file_name, file_path,
    doc_hash (se gia' calcolato lato client, altrimenti va calcolato dal
    chiamante da file_path prima di invocare questa funzione).

    Ritorna il blocco creato come dict. Se `on_mined` e' fornito viene
    chiamato con il blocco appena creato (usato per il trigger email).
    """
    conn = _connect(db_path)
    cur = conn.execute("SELECT block_index, block_hash FROM blocks ORDER BY block_index DESC LIMIT 1")
    last = cur.fetchone()
    index = (last["block_index"] + 1) if last else 0
    previous_hash = last["block_hash"] if last else GENESIS_PREV_HASH

    created_at = datetime.now(timezone.utc).isoformat()
    doc = dict(doc)
    doc["_created_at"] = created_at

    nonce, block_hash = mine_block(index, doc, previous_hash, difficulty)

    doc_hash = doc.get("doc_hash") or sha256_str(doc.get("code", "") + doc.get("name", ""))
    ts = get_rfc3161_timestamp(bytes.fromhex(doc_hash))

    conn.execute("""
        INSERT INTO blocks (block_index, doc_code, doc_name, revision, category,
            status, author, note, file_name, file_path, doc_hash, previous_hash,
            block_hash, nonce, difficulty, created_at, ts_verified, ts_time,
            ts_token_b64, ts_error)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (index, doc.get("code", ""), doc.get("name", ""), doc.get("revision", ""),
          doc.get("category", ""), doc.get("status", ""), doc.get("author", ""),
          doc.get("note", ""), doc.get("file_name", ""), doc.get("file_path", ""),
          doc_hash, previous_hash, block_hash, nonce, difficulty, created_at,
          1 if ts["verified"] else 0, ts["time"], ts["token_b64"], ts["error"]))
    conn.commit()
    block = _row_to_block(conn.execute(
        "SELECT * FROM blocks WHERE block_index=?", (index,)).fetchone())
    conn.close()

    if on_mined:
        try:
            on_mined(block)
        except Exception:
            pass
    return block


def _row_to_block(row):
    return {
        "block_index": row["block_index"],
        "doc_code": row["doc_code"],
        "doc_name": row["doc_name"],
        "revision": row["revision"],
        "category": row["category"],
        "status": row["status"],
        "author": row["author"],
        "note": row["note"],
        "file_name": row["file_name"],
        "file_path": row["file_path"],
        "doc_hash": row["doc_hash"],
        "previous_hash": row["previous_hash"],
        "block_hash": row["block_hash"],
        "nonce": row["nonce"],
        "difficulty": row["difficulty"],
        "created_at": row["created_at"],
        "ts_verified": bool(row["ts_verified"]),
        "ts_time": row["ts_time"],
        "ts_token_b64": row["ts_token_b64"],
        "ts_error": row["ts_error"],
    }


def get_all_blocks(db_path):
    conn = _connect(db_path)
    rows = conn.execute("SELECT * FROM blocks ORDER BY block_index ASC").fetchall()
    conn.close()
    return [_row_to_block(r) for r in rows]


def get_block(db_path, index):
    conn = _connect(db_path)
    row = conn.execute("SELECT * FROM blocks WHERE block_index=?", (index,)).fetchone()
    conn.close()
    return _row_to_block(row) if row else None


def find_block_by_hash(db_path, doc_hash):
    conn = _connect(db_path)
    rows = conn.execute("SELECT * FROM blocks WHERE doc_hash=? ORDER BY block_index DESC", (doc_hash,)).fetchall()
    conn.close()
    return [_row_to_block(r) for r in rows]


def verify_chain(db_path):
    """Ricalcola gli hash di tutti i blocchi e verifica la continuita' della
    catena. Ritorna {"valid": bool, "checked": n, "errors": [...]}"""
    blocks = get_all_blocks(db_path)
    errors = []
    prev_hash = GENESIS_PREV_HASH
    for b in blocks:
        doc = {
            "code": b["doc_code"], "name": b["doc_name"], "revision": b["revision"],
            "doc_hash": b["doc_hash"], "_created_at": b["created_at"],
        }
        expected = _block_payload(b["block_index"], doc, prev_hash, b["created_at"], b["nonce"])
        recomputed_hash = hashlib.sha256(expected.encode("utf-8")).hexdigest()

        if b["previous_hash"] != prev_hash:
            errors.append({
                "block_index": b["block_index"],
                "reason": "previous_hash non corrisponde al blocco precedente",
            })
        if recomputed_hash != b["block_hash"]:
            errors.append({
                "block_index": b["block_index"],
                "reason": "block_hash non corrisponde ai dati memorizzati (possibile manomissione)",
            })
        if not b["block_hash"].startswith("0" * b["difficulty"]):
            errors.append({
                "block_index": b["block_index"],
                "reason": "Proof-of-Work non valido per la difficolta' dichiarata",
            })
        prev_hash = b["block_hash"]

    return {"valid": len(errors) == 0, "checked": len(blocks), "errors": errors}
