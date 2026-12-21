# Protocollo Bluetooth del registratore Pocket

Ricostruito dal log Bluetooth dell'iPhone del 21/12/2026 (firmware 1.8.9, build 26.11.2+97).
Ricostruito da **un solo** log: alcuni punti vanno confermati con altre prove (vedi in fondo).

## Collegamento

- Bluetooth Low Energy (BLE). Il dispositivo si chiama `PKT01_GREY_…` (le ultime cifre sono la fine del MAC).
- Servizio proprietario con UUID 128 bit `78563412-9988-7766-5544-3322a0201100`
  (nei byte grezzi: `00 11 20 a0 22 33 44 55 66 77 88 99 12 34 56 78`). Le caratteristiche ricavate dal log sono:

| Caratteristica | Handle | Direzione | Uso |
|---|---|---|---|
| `…a2…` | 0x0025 | app → Pocket (Write) | comandi testuali |
| `…a3…` | 0x002a | Pocket → app (Notify) | risposte testuali |
| `…a1…` | 0x0027 | Pocket → app (Notify) | dati audio grezzi, pacchetti da 244 byte |

- MTU negoziato: 247, quindi 244 byte utili per ogni notifica.
- Le notifiche vanno attivate scrivendo `01 00` sui descrittori CCCD (handle 0x0028 e 0x002b).

## Formato dei messaggi

Testo ASCII, campi separati da `&`.
I comandi iniziano con `APP&`, le risposte con `MCU&`.

### Sessione e informazioni

| Comando | Risposta (esempio) | Significato |
|---|---|---|
| `APP&SK&<chiave>` | `MCU&SK&OK` | autenticazione con una chiave di 16 caratteri. **È un dato riservato e non va pubblicato.** |
| `APP&BAT` | `MCU&BAT&69` | batteria in % |
| `APP&SPACE` | `MCU&SPA&059227&059634` | spazio (libero e totale? unità da verificare) |
| `APP&MAC` | `MCU&MAC&f44c…` | indirizzo MAC |
| `APP&FW` / `APP&BUILD` / `APP&VER` | `MCU&FW&1.8.9` … | versioni del firmware |
| `APP&T&YYYYMMDDhhmmss` | `MCU&T&OK` | imposta l'orologio (l'app manda l'ora UTC) |
| `APP&GET&USB` | `MCU&USB&0` | stato USB |
| `APP&REC&SECEN` | `MCU&REC&CON` | stato o impostazione della registrazione (da capire) |

### Elenco delle registrazioni

`APP&LIST&YYYY-MM-DD` → una riga per ogni file, poi il totale:
```
MCU&F&2026-12-21&20261221052813&27     ← data, nome file, durata in secondi
MCU&F&2026-12-21&20261221071614&8
MCU&LIST&002
```
L'app interroga un giorno alla volta, dalla settimana prima a due giorni dopo.
Alcuni nomi hanno il prefisso `PH` (`PH261215102447`): forse registrazioni di telefonate, da verificare.

### Stato di sincronizzazione

- `APP&SYNC&YYYY-MM-DD` → `MCU&SYNC&<data>&<file>&P&0` (P = da scaricare, S = già scaricato), poi `MCU&SYNC&END&n`.
- `APP&SYNC&<data>&<file>&1` → segna il file come sincronizzato (`PENDING`, poi `OK`).
  **Il nostro software non deve inviarlo**, per non interferire con l'app ufficiale.

### Download di un file via BLE

```
APP&U&2026-12-21&20261221071614   →  MCU&U&32588        (dimensione in byte)
                                    poi notifiche su a1 da 244 byte, contenuto grezzo del file
```
- Il contenuto è **MP3 non cifrato**: MPEG‑2 Layer III, 16 kHz, mono, 32 kbit/s, quindi circa 4 KB al secondo di registrazione.
- Basta concatenare le notifiche fino a raggiungere la dimensione annunciata. Verificato: i file da 8 s e da 27 s
  ricostruiti dal log si riproducono correttamente.
- Velocità osservata: circa 55 KB/s, cioè circa 4–5 minuti per un'ora di registrazione.
- `MCU&OFF` sembra interrompere o mettere in pausa il trasferimento. Va capito se bisogna riprendere con un offset.

### Wi‑Fi (trasferimento veloce, non ancora analizzato)

- `APP&WIFIO` attiva il Wi‑Fi del Pocket.
- `APP&WIFI` → `MCU&WIFI&<SSID>&<password>`: il Pocket crea un **proprio hotspot**. La password coincide con i primi 8 caratteri della chiave SK.
- `APP&WIFIS` dà lo stato (`0&0`, `0&2`, `0&1`), `APP&WPING` è un keep-alive, `APP&WIFIC` chiude il Wi‑Fi.
- `APP&U&WIFI` → `MCU&U&WIFI`, poi `MCU&U&<dimensione>`: il file passa via Wi‑Fi con un protocollo **non visibile** in questo log (serve una cattura del traffico Wi‑Fi).
- `APP&SHUT` → `MCU&SHUT`: significato da chiarire.

## Da verificare

1. **La chiave SK è fissa?** Va confrontata con un secondo log fatto un altro giorno. Se cambia, bisogna capire da dove viene (account cloud? accoppiamento?).
2. Se il download via BLE funziona anche senza aver fatto prima `APP&SYNC`.
3. Come riprendere un download interrotto da `MCU&OFF`.
4. Il protocollo del trasferimento via Wi‑Fi (facoltativo: il BLE basta).
