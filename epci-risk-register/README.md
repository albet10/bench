# Risk & Opportunity Register EPCI

Webapp per compilare il Risk & Opportunity Register di un progetto EPCI, derivata dal
template *B&W Project Management Risk and Opportunity Register* (rev. Sisecam, 12.07.2022).

**Stato: mockup navigabile.** L'app definitiva parte dopo l'approvazione del mockup.

## File

| File | Cosa contiene |
|---|---|
| `mockup.html` | Sorgente del mockup, con `__GUIDANCE_JSON__` come segnaposto dei dati checklist |
| `guidance.json` | Le 242 voci della *Guidance List* estratte dal workbook |
| `mockup.build.html` | Build pubblicabile: `mockup.html` con la checklist iniettata |
| `build.py` | Inietta `guidance.json` in `mockup.html` e produce la build |

Per rigenerare la build: `python3 build.py`

## Regole estratte dal workbook

Tutti i calcoli del mockup replicano le formule del file sorgente, non sono approssimazioni.

**Project Ranking** (`Risks!D10`) dal valore di commessa:
`> 80M → 1 · > 20M → 2 · > 5M → 3 · > 500K → 4`

**Scala di impatto costo** (`Sheet2`), dipende dal ranking:

| Ranking | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| 1 | < 100K | 100K–500K | 500K–2M | 2M–10M | > 10M |
| 2 | < 50K | 50K–200K | 200K–1M | 1M–5M | > 5M |
| 3 | < 20K | 20K–100K | 100K–200K | 200K–1M | > 1M |
| 4 | < 10K | 10K–50K | 50K–100K | 100K–500K | > 500K |

**Scale fisse**: schedule `< 2gg / 2-6gg / 1-2sett / 2-4sett / > 1 mese`,
probabilità `< 10% / 10-30% / 30-50% / 50-70% / > 70%`.

**RO Rank** (`Sheet2!T13:Y18`) — non si digita, si legge dalla matrice incrociando
la probabilità con il **maggiore** fra impatto schedule e impatto costo:

| Prob \ Impatto | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| 5 | 6 | 12 | 16 | 22 | 25 |
| 4 | 5 | 11 | 15 | 21 | 24 |
| 3 | 3 | 9 | 13 | 19 | 23 |
| 2 | 2 | 8 | 11 | 18 | 20 |
| 1 | 1 | 3 | 7 | 13 | 16 |

**Calculated Contingency** (`Risks!R`): `Managed Impact × fattore probabilità − Included as Direct Cost`,
con fattore = punto alto della fascia (`Sheet2!N13:N17`): `5 → 100% · 4 → 70% · 3 → 50% · 2 → 30% · 1 → 10%`.

**Strategie** — rischi: Avoidance, Reduction, Retain, Transfer.
Opportunità: Accept, Enhance, Share, Exploit.

## Note sulla fedeltà al sorgente

- Nel file Sisecam la colonna `H — Managed Schedule Impact` contiene date anziché
  durate, mentre `S — Trigger Date` è vuota. Nel mockup quelle date sono mappate su
  **Trigger Date**, e `H` resta un campo libero per la durata (es. "3 settimane").
- La matrice RO Rank attiva nel workbook (`T13:Y18`) differisce di 1–2 punti dai
  blocchi di riferimento per ranking presenti più in basso in `Sheet2`. Il mockup usa
  la matrice **attiva**, cioè quella che ha effettivamente prodotto i punteggi del file.
- Le colonne `DP`/`DQ` sono di servizio: `DQ` è il fattore di probabilità usato da `R`,
  `DP` non è referenziata da nessuna formula ed è stata ignorata.
