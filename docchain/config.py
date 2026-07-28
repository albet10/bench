"""Configurazione centralizzata di DocChain.

Gestisce: percorso dati (locale o UNC verso server aziendale), porta server,
difficoltà di mining di default e configurazione SMTP (per-progetto, vedi
email_trigger.py). Il file config.json viene creato al primo avvio con i
valori di default e puo' essere modificato a mano o tramite l'API.
"""
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULTS = {
    # Cartella dati: progetti, blockchain, MDL, file caricati.
    # In produzione puntare a un percorso di rete aziendale, es:
    # "\\\\SERVER\\DocChain\\data" (Windows UNC)
    "data_path": os.path.join(BASE_DIR, "data"),
    "port": 5000,
    "host": "0.0.0.0",
    "mining_difficulty": 4,
}


def load_config():
    if not os.path.exists(CONFIG_PATH):
        save_config(DEFAULTS)
        return dict(DEFAULTS)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    merged = dict(DEFAULTS)
    merged.update(cfg)
    return merged


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def data_path():
    return load_config()["data_path"]


def projects_registry_path():
    return os.path.join(data_path(), "projects.json")


def project_dir(project_id):
    return os.path.join(data_path(), "projects", str(project_id))


def project_chain_db(project_id):
    return os.path.join(project_dir(project_id), "chain.db")


def project_mdl_db(project_id):
    return os.path.join(project_dir(project_id), "mdl.db")


def project_uploads_dir(project_id):
    return os.path.join(project_dir(project_id), "uploads")


def project_email_config_path(project_id):
    return os.path.join(project_dir(project_id), "email_config.json")


def ensure_data_dirs():
    os.makedirs(data_path(), exist_ok=True)
    os.makedirs(os.path.join(data_path(), "projects"), exist_ok=True)
