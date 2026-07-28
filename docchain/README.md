# DocChain — MVP

Webapp blockchain per registrazione e tracciamento di documenti tecnici in
progetti EPCI/industriali. Ogni progetto ha una blockchain e una Master
Document List (MDL) isolate.

## Avvio rapido

```bash
cd docchain
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate.bat
pip install -r requirements.txt
python server.py
```

Apri `http://localhost:5000` — seleziona o crea un progetto, poi inizia a
registrare documenti.

Su Windows: doppio clic su `run.bat` (crea l'ambiente virtuale al primo
avvio). Per installarlo come servizio Windows (avvio automatico, gira
senza login utente) vedi `install_service.bat` (richiede
[NSSM](https://nssm.cc/download)).

## Struttura

```
docchain/
├── server.py            server Flask multi-progetto + API REST
├── config.py             configurazione centralizzata (percorso dati, porta, difficoltà mining)
├── blockchain.py          motore blockchain (SHA-256, Proof-of-Work, timestamp RFC 3161)
├── mdl_manager.py          Master Document List (CRUD, import Excel)
├── email_trigger.py        notifiche email SMTP Outlook 365 post-mining
├── templates/
│   ├── select.html         schermata selezione/creazione progetto
│   └── app.html             app principale (6 tab) per un progetto
├── static/
│   ├── style.css            tema RAL 9001 + gold
│   └── app.js                logica frontend (fetch verso l'API)
├── data/
│   ├── projects.json         registro progetti
│   └── projects/<id>/
│       ├── chain.db           blockchain del progetto
│       ├── mdl.db               MDL del progetto
│       ├── email_config.json    configurazione SMTP del progetto
│       └── uploads/              file fisici caricati
├── run.bat                  launcher Windows (doppio clic)
└── install_service.bat        installazione come servizio Windows (NSSM)
```

## Percorso dati su server aziendale

Per puntare i dati (blockchain, MDL, file caricati) a una cartella di rete
aziendale invece che alla cartella locale `data/`, modifica `data_path` in
`config.json` (creato al primo avvio), ad esempio:

```json
{ "data_path": "\\\\SERVER\\DocChain\\data" }
```

oppure invia `POST /api/config` con `{"data_path": "..."}`.

## API principali (per progetto)

| Metodo | Endpoint                          | Descrizione                          |
|--------|------------------------------------|---------------------------------------|
| GET    | `/api/projects`                    | elenco progetti + statistiche         |
| POST   | `/api/projects`                    | crea nuovo progetto                   |
| GET    | `/api/<id>/chain`                  | tutti i blocchi                        |
| GET    | `/api/<id>/chain/verify`            | verifica integrità della catena        |
| POST   | `/api/<id>/register`                | registra un documento (upload + mining)|
| POST   | `/api/<id>/compare`                  | verifica un file contro la blockchain   |
| GET    | `/api/<id>/files/<block_index>`      | scarica il file di un blocco            |
| GET/POST/PUT/DELETE | `/api/<id>/mdl[/…]`     | CRUD Master Document List               |
| POST   | `/api/<id>/mdl/import`                | import da Excel (colonne auto-riconosciute) |
| GET    | `/api/<id>/mdl/export.csv`            | export CSV                              |
| GET/POST | `/api/<id>/email/config`             | configurazione SMTP di progetto        |
| POST   | `/api/<id>/email/test`                | invia email di test                     |

## Note

- **Timestamp RFC 3161**: richiesto a FreeTSA.org ad ogni registrazione.
  Se il servizio non è raggiungibile (rete assente), il blocco viene
  comunque registrato e marcato come "timestamp locale" — la
  registrazione non è mai bloccata dalla TSA esterna.
- **Immutabilità**: un documento già registrato sulla blockchain non può
  essere eliminato dalla MDL (solo i campi descrittivi restano modificabili).
- **Nessun login in questa release** (MVP): tracciabilità garantita dal
  campo "Autore" obbligatorio ad ogni registrazione. Lo schema dati è
  già predisposto per l'introduzione di utenti/ruoli in Release 2.
