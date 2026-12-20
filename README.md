<div align="center">

<img src="icon.png" width="96" alt="BotLibri icon">

# BotLibri

**A Telegram bot that keeps your manga, comics and book channels tidy.**
Upload a file: the bot adds cover, details and votes.

**English** · [Italiano](README.it.md)

[**⬇ Download**](../../releases/latest) · [Set up](#set-up-from-zero) · [How to use it](#how-to-use-it)

![Version](https://img.shields.io/badge/version-1.0-26547C)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/python--telegram--bot-20%2B-26A5E4?logo=telegram&logoColor=white)
![Database](https://img.shields.io/badge/database-SQLite-003B57?logo=sqlite&logoColor=white)

<img src="docs/illustrations/card.png" width="420" alt="Illustration of a card in a manga channel">

<sub><b>Illustration, not a screenshot.</b> Texts and buttons are the ones produced by the bot's code; title and data are made up.</sub>

</div>

---

## What it is

You have a Telegram channel for manga, one for comics and one for books. When you
upload a file, the bot works out the title from the **file name**, looks it up
online and posts a **card** with cover, author, year, genres and plot. The file is
then placed under its card, and readers can vote.

Readers can also write to the bot to **request** a title. You decide with a button,
and they get the answer.

The bot runs on your own computer or server, with your own bot account. It speaks Italian.

## Features

| | |
|---|---|
| 🏷️ **Reads file names** | Recognises volume and chapter in names such as `Title_Vol.03_Ch.021.cbz`, `Title - Volume 3.pdf` or `Title_#045.cbr`. |
| 📁 **Eleven file types** | CBZ, CBR, CB7, CBT, PDF, EPUB, MOBI, AZW3, DJVU, ZIP and RAR. Anything else is left alone. |
| 🔎 **Three sources** | Manga from **MyAnimeList** (via Jikan), comics from **Comic Vine**, books from **Google Books**. Without a Comic Vine key, comics use Google Books. |
| 🗂️ **One card per volume** | Further files of the same volume go under the card that is already there. |
| ✏️ **Manual choice** | Wrong match? Reply to the file with `/cerca` and pick the right title. |
| ⭐ **Votes** | One vote each, from 1 to 5 stars, with the average on the card. |
| 📨 **Requests** | Search, choose and send. The admin approves, rejects or marks as available, and the reader is told. |
| 🚦 **Patient** | Uploads go through a queue, and the bot waits when Telegram asks to slow down. |

<div align="center">
<img src="docs/illustrations/request.png" width="400" alt="Illustration of a request">
<img src="docs/illustrations/admin.png" width="400" alt="Illustration of the admin chat">
<br><sub><b>Illustrations, not screenshots.</b> Left: a reader's request. Right: what the admin sees.</sub>
</div>

## Download & install

1. Install **[Python](https://www.python.org/downloads/)** 3.10 or newer. On the
   first page of the installer tick **Add python.exe to PATH**.
2. Download **`BotLibri-v1.0.zip`** from the **[Releases](../../releases/latest)**
   page and extract it to a folder of its own.
3. Double-click **`avvia.bat`**. The first time it creates `config.py` and opens it
   in Notepad: you fill it in with the steps below.

## Set up, from zero

You do this once, in about ten minutes.

**1. Create the bot.** In Telegram open **[@BotFather](https://t.me/BotFather)** and
send `/newbot`. Choose a name, then a username ending in `bot`. BotFather replies
with the **token**, something like `123456789:AAE…`. Treat it like a password:
whoever has it controls the bot. If it gets out, send `/revoke` to BotFather.

**2. Add it to your channels.** In each channel: *Manage channel → Administrators →
Add administrator*, search for your bot and leave on **Post messages**, **Edit
messages** and **Delete messages**. The bot copies each file under its card and
then deletes the original message, so it needs all three.

**3. Find the channel IDs.** They are numbers that start with `-100`.

- **Private channel:** copy the link of any message. From `https://t.me/c/1234567890/42`
  take `1234567890` and put `-100` in front: `-1001234567890`.
- **Public channel:** open it on [web.telegram.org/a](https://web.telegram.org/a/) and
  read the number at the end of the address, after `#`.

**4. Find your own ID.** A bot such as [@userinfobot](https://t.me/userinfobot) tells
you. Then open your new bot and press **Start**, or it will not be able to write to you.

**5. Fill in `config.py`.** Write each value between the **last two quotes** of its line:

```python
TOKEN         = os.getenv("TOKEN",         "123456789:AAE…")
CHANNEL_MANGA = int(os.getenv("CHANNEL_MANGA", "-1001234567890"))
```

| Setting | Needed | What it is |
|---|---|---|
| `TOKEN` | yes | the bot token |
| `CHANNEL_MANGA`, `CHANNEL_COMICS`, `CHANNEL_LIBRI` | at least one | the channel IDs; leave `0` for those you do not have |
| `ADMIN_ID` | yes | your ID |
| `ADMIN_CHAT_ID` | yes | where requests arrive: your ID again, or a group with the bot in it |
| `COMICVINE_KEY` | no | free key from [Comic Vine](https://comicvine.gamespot.com/api/), for better results with comics |
| `GOOGLE_BOOKS_KEY` | no | for many searches a day |

You can skip the film and TV lines. Save, close Notepad and double-click
**`avvia.bat`** again: the first time it installs what it needs, then the bot starts.

> `config.py` holds your token. Do not share it and do not upload it: it is in `.gitignore`.

## How to use it

**In a channel.** Upload a file with a clear name, for example
`The_Title_Vol.03_Ch.021.cbz`. After a few seconds the card appears with the file
below it. If the match is wrong, reply to the file with `/cerca` or `/cerca right title`.

**As a reader.** Open the bot, send `/book_request`, choose manga, comic or book,
type the title and tap the right result.

| Command | Who | What it does |
|---|---|---|
| `/start`, `/help` | everyone | welcome and command list |
| `/book_request` | everyone | request a title (`/cancel` to stop) |
| `/mie_richieste` | everyone | your requests and their status |
| `/stats` | everyone | totals of the library |
| `/cerca [title]` | channel, replying to a file | search and link by hand |
| `/admin` | admin | pending requests: tapping one **approves it at once** |
| `/cleanup` | admin | deletes requests older than 180 days |

The bot answers only while its window is open. `Ctrl+C` stops it.

## Common problems

| | |
|---|---|
| *You must pass the token* / *token … rejected* | `TOKEN` is empty or wrong in `config.py`. |
| The bot ignores uploads | It is not an administrator, the ID lacks `-100`, or the file type is not in the list. |
| File stays above the card | The channel has *Restrict saving content* on, or the bot cannot delete messages. |
| No card for a file | No result for that name: rename it, or use `/cerca title`. |
| Requests do not reach you | Press **Start** in your bot and check `ADMIN_CHAT_ID`. |
| *Conflict: terminated by other getUpdates* | The bot is already running somewhere else. |
| Python not found | Reinstall Python with **Add python.exe to PATH** ticked. |

To start over with dependencies, delete the `.venv` folder and open `avvia.bat` again.

## Running from source

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config.example.py config.py
python Start.py
```

On Linux the steps are the same, with `source .venv/bin/activate` and `cp`. Every
setting can also be an environment variable with the same name.

| File | What it does |
|---|---|
| `avvia.bat` | prepares everything and starts the bot on Windows |
| `Start.py` | entry point and commands |
| `book_manager.py` | file names, cards, upload queue, votes |
| `book_requests_manager.py` | requests and `/cerca` |
| `book_api.py` | Jikan, Comic Vine, Google Books |
| `db.py` | SQLite database (`bot.db`, created at the first start) |
| `startcommands.txt` | older notes: they also list commands of a separate film and series bot |

The film and TV settings and tables come from that bot and are not used here.

## Notes

Share only files you have the right to distribute: you are responsible for the
content of your channels. The database stores the name and ID of people who send
requests, so keep it private. BotLibri is not affiliated with Telegram,
MyAnimeList, Comic Vine or Google.

---

<div align="center">
<sub>© 2026 Nobuscimmia. All rights reserved.</sub>
</div>
