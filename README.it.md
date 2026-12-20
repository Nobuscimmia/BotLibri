<div align="center">

<img src="icon.png" width="96" alt="Icona di BotLibri">

# BotLibri

**Un bot Telegram che tiene in ordine i tuoi canali di manga, fumetti e libri.**
Carichi un file: il bot aggiunge copertina, scheda e voti.

[English](README.md) · **Italiano**

[**⬇ Scarica**](../../releases/latest) · [Configurazione](#configurazione-da-zero) · [Come si usa](#come-si-usa)

![Versione](https://img.shields.io/badge/versione-1.0-26547C)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/python--telegram--bot-20%2B-26A5E4?logo=telegram&logoColor=white)
![Database](https://img.shields.io/badge/database-SQLite-003B57?logo=sqlite&logoColor=white)

<img src="docs/illustrations/card.png" width="420" alt="Illustrazione di una scheda in un canale manga">

<sub><b>Illustrazione, non uno screenshot.</b> Testi e pulsanti sono quelli prodotti dal codice del bot; titolo e dati sono inventati.</sub>

</div>

---

## Che cos'è

Hai un canale Telegram per i manga, uno per i fumetti e uno per i libri. Quando
carichi un file, il bot ricava il titolo dal **nome del file**, lo cerca online e
pubblica una **scheda** con copertina, autore, anno, generi e trama. Il file viene
messo sotto la sua scheda e i lettori possono votare.

I lettori possono anche scrivere al bot per **richiedere** un titolo. Tu decidi con
un pulsante e loro ricevono la risposta.

Il bot gira sul tuo computer o sul tuo server, con un account bot tuo.

## Funzioni

| | |
|---|---|
| 🏷️ **Legge i nomi dei file** | Riconosce volume e capitolo in nomi come `Titolo_Vol.03_Ch.021.cbz`, `Titolo - Volume 3.pdf` o `Titolo_#045.cbr`. |
| 📁 **Undici tipi di file** | CBZ, CBR, CB7, CBT, PDF, EPUB, MOBI, AZW3, DJVU, ZIP e RAR. Gli altri non li tocca. |
| 🔎 **Tre fonti** | Manga da **MyAnimeList** (tramite Jikan), fumetti da **Comic Vine**, libri da **Google Books**. Senza chiave Comic Vine, i fumetti usano Google Books. |
| 🗂️ **Una scheda per volume** | Gli altri file dello stesso volume finiscono sotto la scheda che c'è già. |
| ✏️ **Scelta a mano** | Titolo sbagliato? Rispondi al file con `/cerca` e scegli quello giusto. |
| ⭐ **Voti** | Un voto a testa, da 1 a 5 stelle, con la media sulla scheda. |
| 📨 **Richieste** | Cerchi, scegli e mandi. L'admin approva, rifiuta o segna come disponibile, e il lettore viene avvisato. |
| 🚦 **Paziente** | I caricamenti passano da una coda, e il bot aspetta quando Telegram chiede di rallentare. |

<div align="center">
<img src="docs/illustrations/request.png" width="400" alt="Illustrazione di una richiesta">
<img src="docs/illustrations/admin.png" width="400" alt="Illustrazione della chat dell'admin">
<br><sub><b>Illustrazioni, non screenshot.</b> A sinistra la richiesta di un lettore, a destra quello che vede l'admin.</sub>
</div>

## Scarica e installa

1. Installa **[Python](https://www.python.org/downloads/)** 3.10 o più recente.
   Nella prima pagina dell'installazione spunta **Add python.exe to PATH**.
2. Scarica **`BotLibri-v1.0.zip`** dalla pagina **[Releases](../../releases/latest)**
   ed estrailo in una cartella tutta sua.
3. Doppio clic su **`avvia.bat`**. La prima volta crea `config.py` e lo apre nel
   Blocco note: lo compili con i passi qui sotto.

## Configurazione, da zero

Si fa una volta sola, in circa dieci minuti.

**1. Crea il bot.** In Telegram apri **[@BotFather](https://t.me/BotFather)** e manda
`/newbot`. Scegli un nome, poi un nome utente che finisce con `bot`. BotFather
risponde con il **token**, qualcosa come `123456789:AAE…`. Trattalo come una
password: chi ce l'ha comanda il bot. Se lo perdi di vista, manda `/revoke` a BotFather.

**2. Aggiungilo ai canali.** In ogni canale: *Gestisci canale → Amministratori →
Aggiungi amministratore*, cerca il tuo bot e lascia attivi **Pubblicare**,
**Modificare** ed **Eliminare messaggi**. Il bot copia ogni file sotto la sua scheda
e poi cancella il messaggio originale: gli servono tutti e tre.

**3. Trova gli ID dei canali.** Sono numeri che iniziano con `-100`.

- **Canale privato:** copia il link di un messaggio qualsiasi. Da `https://t.me/c/1234567890/42`
  prendi `1234567890` e mettici davanti `-100`: `-1001234567890`.
- **Canale pubblico:** aprilo su [web.telegram.org/a](https://web.telegram.org/a/) e
  leggi il numero in fondo all'indirizzo, dopo `#`.

**4. Trova il tuo ID.** Te lo dice un bot come [@userinfobot](https://t.me/userinfobot).
Poi apri il tuo nuovo bot e premi **Avvia**, altrimenti non potrà scriverti.

**5. Compila `config.py`.** Scrivi ogni valore fra le **ultime due virgolette** della riga:

```python
TOKEN         = os.getenv("TOKEN",         "123456789:AAE…")
CHANNEL_MANGA = int(os.getenv("CHANNEL_MANGA", "-1001234567890"))
```

| Impostazione | Serve | Che cos'è |
|---|---|---|
| `TOKEN` | sì | il token del bot |
| `CHANNEL_MANGA`, `CHANNEL_COMICS`, `CHANNEL_LIBRI` | almeno uno | gli ID dei canali; lascia `0` per quelli che non hai |
| `ADMIN_ID` | sì | il tuo ID |
| `ADMIN_CHAT_ID` | sì | dove arrivano le richieste: di nuovo il tuo ID, o un gruppo con dentro il bot |
| `COMICVINE_KEY` | no | chiave gratuita di [Comic Vine](https://comicvine.gamespot.com/api/), per risultati migliori con i fumetti |
| `GOOGLE_BOOKS_KEY` | no | se fai molte ricerche al giorno |

Le righe di film e serie puoi saltarle. Salva, chiudi il Blocco note e fai di nuovo
doppio clic su **`avvia.bat`**: la prima volta installa quello che serve, poi il bot parte.

> `config.py` contiene il tuo token. Non darlo a nessuno e non caricarlo: è nel `.gitignore`.

## Come si usa

**In un canale.** Carica un file con un nome chiaro, per esempio
`Il_Titolo_Vol.03_Ch.021.cbz`. Dopo pochi secondi compare la scheda con il file
sotto. Se il titolo è sbagliato, rispondi al file con `/cerca` o `/cerca titolo giusto`.

**Da lettore.** Apri il bot, manda `/book_request`, scegli manga, fumetto o libro,
scrivi il titolo e tocca il risultato giusto.

| Comando | Chi | Che cosa fa |
|---|---|---|
| `/start`, `/help` | tutti | benvenuto ed elenco dei comandi |
| `/book_request` | tutti | richiedi un titolo (`/cancel` per smettere) |
| `/mie_richieste` | tutti | le tue richieste e il loro stato |
| `/stats` | tutti | i totali della libreria |
| `/cerca [titolo]` | nel canale, in risposta a un file | ricerca e collegamento a mano |
| `/admin` | admin | richieste in attesa: toccandone una **la approvi subito** |
| `/cleanup` | admin | cancella le richieste più vecchie di 180 giorni |

Il bot risponde solo finché la sua finestra è aperta. `Ctrl+C` lo ferma.

## Problemi comuni

| | |
|---|---|
| *You must pass the token* / *token … rejected* | In `config.py` il `TOKEN` è vuoto o sbagliato. |
| Il bot ignora i file | Non è amministratore, all'ID manca `-100`, o il tipo di file non è nell'elenco. |
| Il file resta sopra la scheda | Il canale ha la protezione dei contenuti attiva, o il bot non può eliminare messaggi. |
| Nessuna scheda per un file | Nessun risultato per quel nome: rinominalo, o usa `/cerca titolo`. |
| Le richieste non ti arrivano | Premi **Avvia** nel tuo bot e controlla `ADMIN_CHAT_ID`. |
| *Conflict: terminated by other getUpdates* | Il bot è già acceso da un'altra parte. |
| Python non trovato | Reinstallalo spuntando **Add python.exe to PATH**. |

Per rifare da capo le dipendenze, cancella la cartella `.venv` e riapri `avvia.bat`.

## Avviarlo dal sorgente

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config.example.py config.py
python Start.py
```

Su Linux i passi sono gli stessi, con `source .venv/bin/activate` e `cp`. Ogni
impostazione può anche essere una variabile d'ambiente con lo stesso nome.

| File | Che cosa fa |
|---|---|
| `avvia.bat` | prepara tutto e avvia il bot su Windows |
| `Start.py` | avvio e comandi |
| `book_manager.py` | nomi dei file, schede, coda dei caricamenti, voti |
| `book_requests_manager.py` | richieste e `/cerca` |
| `book_api.py` | Jikan, Comic Vine, Google Books |
| `db.py` | database SQLite (`bot.db`, creato al primo avvio) |
| `startcommands.txt` | vecchi appunti: elencano anche comandi di un altro bot per film e serie |

Le impostazioni e le tabelle di film e serie vengono da quel bot e qui non sono usate.

## Note

Condividi solo file che hai il diritto di distribuire: sei responsabile dei
contenuti dei tuoi canali. Il database conserva nome e ID di chi manda richieste,
quindi tienilo privato. BotLibri non è affiliato a Telegram, MyAnimeList, Comic
Vine o Google.

---

<div align="center">
<sub>© 2026 Nobuscimmia. Tutti i diritti riservati.</sub>
</div>
