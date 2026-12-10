# Risk & Opportunity Register EPCI

Webapp per compilare il Risk & Opportunity Register di un progetto EPCI, derivata dal
template *B&W Project Management Risk and Opportunity Register* (rev. Sisecam, 12.07.2022).

**Stato: mockup navigabile.** L'app definitiva parte dopo l'approvazione del mockup.

## File

| File | Cosa contiene |
|---|---|
| `mockup.html` | Sorgente unico, con i segnaposto `__GUIDANCE_JSON__` e `__RBS_PROFILES_JSON__` |
| `guidance.json` | Le 242 voci della *Guidance List* estratte dal workbook |
| `rbs-profiles.json` | I profili RBS per tipologia di commessa |
| `build.py` | Inietta i dati e produce le due uscite qui sotto |
| `mockup.build.html` | Corpo per l'Artifact di anteprima |
| `risk-register.html` | **File standalone auto-salvante**, da aprire dal disco |

Per rigenerare le build: `python3 build.py`

## Tipografia — due voci, non una

Il registro parla con due famiglie, e la divisione porta significato invece che
decorazione:

- **Sans** per la voce dell'applicazione: titoli, spiegazioni, etichette dei campi,
  nomi di colonna, navigazione, pulsanti, didascalie dei numeri.
- **Mono** per il contenuto del registro: ciò che scrivi nei campi, gli ID, le date,
  gli importi, i punteggi, i valori calcolati.

Da qui discende un dettaglio meno ovvio: le descrizioni della Guida RBS sono in
sans perché *spiegano*, mentre la descrizione che scrivi tu su un rischio è in mono
perché *è il registro*. Due testi simili, ruoli diversi, e si distinguono a colpo
d'occhio.

I glifi geometrici di stato (`○ ◑ ●`) restano sempre in mono: nel sans di sistema
non esistono e ripiegherebbero su un carattere diverso.

## Struttura RBS per tipologia di commessa

La struttura attiva è sempre **le 242 voci del template** più le voci specifiche del
profilo scelto. Ogni voce porta la sua provenienza — `template` o `profilo` — così la
tracciabilità al file sorgente non si perde.

| Profilo | Voci aggiunte | Ancoraggio |
|---|---|---|
| EPCI generale | 0 | solo template |
| Termovalorizzazione e trattamento fumi | 14 | D.Lgs. 152/06, BAT/BREF, QAL2-QAL3 |
| Caldaie a vapore e recupero termico | 11 | PED 2014/68/UE, WPS/WPQR, ITP, PWHT |
| Oil & Gas e petrolchimico | 11 | ATEX 2014/34/UE, HAZOP, IEC 61511, PMI |
| Revamping su impianto in esercizio | 11 | D.Lgs. 81/08, DUVRI, tie-in, bonifiche |
| Montaggio in sito estero | 12 | local content, certificazioni locali, dogane |
| Opere civili e infrastrutture | 10 | geotecnica, titolo edilizio, collaudo statico |

Il profilo è un dato di progetto: viaggia nel file salvato insieme al registro.

La ricerca lavora su **tutta la struttura**, non sul paragrafo aperto: digitare
azzera la selezione del paragrafo e i conteggi del menu di sinistra mostrano dove
sono finiti i risultati. Se un termine non esiste nella struttura in uso ma compare
in un altro profilo, lo stato vuoto lo dice e offre il passaggio, invece di lasciar
concludere che la voce non esista.

## Inserimento di un rischio

Il pannello segue le cinque fasi del template, ma ora dichiara dove sei e cosa manca:

- ogni fase mostra la **domanda a cui risponde** e le colonne del template che compila;
- il rail segna le fasi completate con una spunta, così lo stato di avanzamento si legge;
- l'**esito calcolato** (RO Rank, banda, contingency, fattore di probabilità) resta
  sempre a vista, anche nelle fasi che non lo producono: è il motivo per cui si
  compila il registro;
- in fondo c'è l'elenco di **cosa manca**, con un collegamento diretto alla fase
  incompleta, e il salvataggio resta sempre possibile perché un registro si compila
  anche a più riprese.

## Persistenza — il file si aggiorna da solo

Il registro vive dentro il file HTML, in un blocco
`<script type="application/json" id="register-data">`. Salvando, quel blocco viene
riscritto e il resto del file resta identico: il `.html` **è** il registro, non un
visualizzatore che legge dati da un'altra parte.

Tre livelli, dal più automatico al più manuale:

1. **`localStorage` a ogni modifica.** Rete di sicurezza immediata: se chiudi la
   scheda per sbaglio, alla riapertura il file propone di ripristinare la versione
   più recente. Non richiede nessuna azione.
2. **File collegato** (Chrome, Edge, Opera). Con *Collega a file nuovo…* o *Collega a file
   esistente…* si concede una volta il permesso di scrittura; da lì in poi ogni modifica
   viene scritta nel `.html` sul disco dopo 800 ms di inattività. Questo è il
   comportamento "aggiornato man mano".
3. **Salva copia.** Fallback per Firefox e Safari, che non espongono la File System
   Access API: scarica una copia aggiornata del file da sovrascrivere a mano.

### Vincoli tecnici verificati, non presunti

- `file://` **è** un contesto sicuro in Chromium: `showSaveFilePicker` e
  `showOpenFilePicker` sono disponibili e funzionanti anche con la pagina aperta da
  disco. La scrittura in-place è quindi reale, non simulata.
- `fetch(location.href)` è invece **bloccato** su `file://`. Il file non può
  rileggere il proprio sorgente, quindi la copia intatta viene catturata da
  `document.documentElement.outerHTML` all'avvio dello script, prima che il
  rendering tocchi il DOM.
- Salvataggi ripetuti **non fanno crescere il file**: il blocco dati viene
  sostituito, non accodato. Misurato su due generazioni successive, la differenza
  corrisponde al solo record aggiunto (+186 byte).
- Il permesso di scrittura non sopravvive alla chiusura del browser: alla
  riapertura serve un clic su *Collega a file esistente…*. I dati però sono già nel file,
  quindi non si perde nulla.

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
