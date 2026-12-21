# PT4toH2note

Turn the **iPoker tournament hands stored in PokerTracker 4** back into the
**original iPoker XML hand-history format**, so they can be imported into **Hand2Note**.

![PT4toH2note in English](docs/screenshot.png)

The iPoker client writes its hand histories as XML files. PokerTracker 4 (PT4) imports
them, but it stores them, and exports them, in its own text format. Hand2Note does not
accept that format. If the original XML files are gone, PT4 holds the only copy.
PT4toH2note rebuilds the client XML from what PT4 has: either its PostgreSQL database
(read-only) or its text exports.

The output has been checked hand by hand against original client files: **748 of 748
reference hands come out identical** (see [Verification](#verification)).

---

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Using the app](#using-the-app)
- [How it works](#how-it-works)
- [Input format: PT4 iPoker text](#input-format-pt4-ipoker-text)
- [Output format: iPoker XML](#output-format-ipoker-xml)
- [Reading the PT4 database](#reading-the-pt4-database)
- [Verification](#verification)
- [Languages](#languages)
- [Building the .exe](#building-the-exe)
- [Notes for AI agents and contributors](#notes-for-ai-agents-and-contributors)
- [Limitations](#limitations)
- [License](#license)

---

## Features

- **Two sources:**
  - The PT4 database. It is opened **read-only**, and the connection details come from PT4's own configuration.
  - A folder of PT4 text exports (hand files plus tournament summaries).
- **Date filter:** all hands, after a date, before a date, or between two dates (inclusive).
  A tournament is always converted **whole** if any of its hands is in the range.
- **Output:** one XML file per tournament entry, with re-entries as separate files.
  The hero's finishing place and prize come from PT4's tournament summaries.
- **Desktop app:**
  - Dark theme, calendar picker and date shortcuts.
  - Progress bar and a Cancel button.
  - A console for information, warnings and errors.
  - **English and Spanish**, switched live with the two flags in the top-right corner. The language choice is remembered.
- **Command line** for scripting (export folders only).
- **Windows build:** a single `PT4toH2note.exe`, so Python is not needed.

## Quick start

### Option A: the executable

1. Download `PT4toH2note.exe` from the [latest release](../../releases/latest).
2. Double-click it. It is not code-signed, so Windows SmartScreen may ask you to confirm.
3. PT4 must be installed on the same PC, with its PostgreSQL service running. Alternatively, use a folder of PT4 exports.

### Option B: from source (Python 3.11, Windows)

```powershell
python -m pip install -r requirements.txt
pythonw PT4toH2note.pyw          # or: python conversor_gui.py
```

### Option C: command line (export folders only)

```powershell
python pt4_to_ipoker.py [FOLDER_OR_FILE ...] [--salida OUTPUT_DIR] [--desde YYYY-MM-DD] [--hasta YYYY-MM-DD]
```

| Option | Meaning |
|---|---|
| no paths | Reads every `.txt` file in `Ipoker procesado por PT4`, relative to the current folder. |
| `--salida` | Output folder (`salida` = output). The default is `Convertidas para H2N`. |
| `--desde`, `--hasta` | From and to dates, both inclusive. |

CLI messages are in Spanish. The database source is only available in the app.

## Using the app

1. **Hand source**
   - **PT4 database:** choose one of the databases PT4 has configured.
     - **Test connection** shows how many iPoker tournament hands it holds and their date range.
     - **Connection details** lets you edit the server, port, user and password.
   - **Export folder:** a folder containing PT4's text exports:
     - hand files (`*.txt`);
     - tournament summaries (`T#<code>[-E<n>] - Summary.txt`).
2. **Dates:** pick a mode (All / After / Before / Between), type dd/mm/yyyy or use the calendar.
   The quick chips (Today, Last 7 days, This month…) fill in a range. **Count hands** previews the selection when the source is the database.
3. **Output folder:** files for tournaments that are converted again are replaced. Nothing else in the folder is touched.
4. **Convert,** then import the output folder into Hand2Note.

Settings are saved in `%APPDATA%\ConversorPT4iPoker\ajustes.json`.
**The password is never saved:** it is read from PT4's config or typed in each time.

## How it works

### Files

| File | Role |
|---|---|
| `pt4_to_ipoker.py` | Core engine and CLI:<br>• parser from PT4 text to `Hand` objects (`parse_text`)<br>• XML writer (`build_game_xml`, `write_sessions`)<br>• streaming pipeline (`convertir`)<br>• number and encoding helpers |
| `pt4_db.py` | Read-only access to PT4's PostgreSQL database:<br>• reads `PokerTracker.cfg`<br>• `conectar`, `info`, `contar`, `resumenes`, `manos` (streamed)<br>• friendly connection errors |
| `conversor_gui.py` | Tkinter app (`App`): layout, calendar, flags, worker thread, message queue, settings |
| `textos.py` | All user-visible strings in Spanish and English, plus the `Tx` translatable-text object |
| `PT4toH2note.pyw` | Double-click launcher with no console window |
| `build.py` | PyInstaller build of `dist/PT4toH2note.exe` |

### Data flow

```
PT4 database: tourney_hand_histories.history ──┐
                                               ├─► hand text blocks ─► convertir()
PT4 export *.txt (hand files) ─────────────────┘
        phase 1: bucket each hand by tournament code into temp files (streaming; ~1M hands is fine)
        phase 2: for each tournament:
                 parse_text → drop duplicate gamecodes → date filter (whole tournament)
                 → write_sessions → one XML per entry

tournament summaries (DB tourney_summary + tourney_results, or "T#… - Summary.txt")
        → write_sessions: hero place and prize, start/end time
```

**Key fact:** PT4 stores each hand in `tourney_hand_histories.history` as exactly the
same text as its export file. One parser therefore serves both sources, and both produce
byte-identical output.

### Threading in the app

The conversion, the connection test and the hand count run in worker threads. Worker
threads never touch Tk. They put tuples on `App.q`, and the Tk thread reads them in
`procesar_cola()` every 80 ms:

| Tuple | Meaning |
|---|---|
| `('log', text, level)` | A console line |
| `('prog', phase, done, total)` | Progress update |
| `('conexion', …)` | Result of Test connection |
| `('conteo', …)` | Result of Count hands |
| `('fin', result)` | The job finished |

Cancelling sets a `threading.Event`. The engine checks it and raises `Cancelado`, and the
temp folder is always removed.

## Input format: PT4 iPoker text

The examples below are synthetic and show only the shape of the format. Hands in a file
are separated by blank lines.

**Current exports (client 24+):**

```
GAME #7000000001 Version:26.1.1.22 Uncalled:Y Texas Hold'em NL  Tournament 2026-07-23 20:15:02/GMT
Table Info: Size: 6, Blinds: 100.00/200.00, Ante: 20.00
Table €10 Sample KO, 1100000001, 1000000001 (Tournament: €10 Sample KO Buy-In: €4.50 + €4.50 + €1.00)
Seat 1: Hero (€20,000.00 in chips)  DEALER
Seat 3: PlayerA (€19,500.00 in chips)
Seat 5: PlayerB (€21,250.00 in chips) (REBUY)
PlayerA: Post Ante €20.00
PlayerB: Post Ante €20.00
Hero: Post Ante €20.00
PlayerA: Post SB €100.00
PlayerB: Post BB €200.00
*** HOLE CARDS ***
Dealt to Hero [S6 C6]
Hero: Raise (NF) €500.00
PlayerA: Allin €19,380.00
PlayerB: Fold
Hero: Call €18,980.00
*** FLOP *** [CQ C9 H9]
*** TURN *** [H5]
*** RIVER *** [S3]
*** SUMMARY ***
Total pot €39,220.00 Rake €0.00
PlayerA: Shows [DQ HK] Two Pair, Queens and Nines
Hero: Mucks [S6 C6] Two Pair, Nines and Sixes
PlayerA: wins €39,220.00
```

What the parser relies on:

- **Header:** `GAME #<gamecode> Version:<client version> … <game type>  Tournament <YYYY-MM-DD HH:MM:SS>/GMT`.
  - The `/GMT` label is false (see [Times](#times)).
  - Game types: `Texas Hold'em NL|PL`, `Texas Hold'em`, `Omaha PL`, `Omaha Hi-Lo`, `Omaha`.
- **Table line:** `Table <tournament name>, <table id>, <tournament code>[-E<entry>] (Tournament: <name> Buy-In: <part> + <part> + <part>)`.
  - `<tournament name>, <table id>` becomes the XML `tablename`.
  - `-E2`, `-E3`… mark re-entries.
- **Seats:** `Seat N: <name> (€<chips> in chips)`, optionally followed by `(REBUY)`, `(ADDON)` and `DEALER`.
- **Actions:**
  - `Post Ante`, `Post SB`, `Post BB` (these may end in ` Allin`)
  - `Fold`, `Check`, `Call €x`, `Bet €x`
  - `Raise (NF) €x`, where x is the **raise-to** amount
  - `Allin €x`, where x is the **incremental** amount
- **Cards:** suit letter then rank (`S6`, `CQ`, `H10`). `*** TURN ***` and `*** RIVER ***` show only the new card.
- **Summary:** `<name>: wins €x` adds up to the player's `win`. `Shows` and `Mucks` reveal hole cards.
- **Old exports (client v22):**
  - A `Table Size N` line replaces `Table Info`, and there are no blinds. They are derived from the posts.
  - Files may be **cp1252** instead of UTF-8 (`read_text` tries UTF-8 first).
- **Numbers:** PT4 mixes formats, such as `19,150.00`, `9,00`, `20.000.00` (a PT4 bug) and `1,500`.
  `usnum()` applies one rule: a separator followed by exactly two final digits is the decimal point, and every other separator is a thousands separator.
- **Tournament summaries:** files named `T#<code>[-E<n>] - Summary.txt`, with lines such as:
  - `Started: YYYY/MM/DD HH:MM:SS`
  - `Finished: …`
  - `Place: <n>, Player: <name>, Won: €x,`

## Output format: iPoker XML

One file per tournament entry, named `<sessioncode>.xml`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<session sessioncode="1000000001">
 <general>
  <client_version>26.1.1.22</client_version>
  <mode>real</mode>
  <gametype>Holdem NL</gametype>
  <tablename>€10 Sample KO, 1100000001</tablename>
  <tournamentcurrency>EUR</tournamentcurrency>
  <duration>00:55:40</duration>
  <gamecount>59</gamecount>
  <startdate>2026-07-23 20:15:02</startdate>
  <currency>EUR</currency>
  <nickname>Hero</nickname>
  <bets>65.850,00</bets>
  <wins>34.625,00</wins>
  <chipsin>20.000,00</chipsin>
  <chipsout>0,00</chipsout>
  <statuspoints>SPs0,00</statuspoints>
  <awardpoints>SPs0,00</awardpoints>
  <ipoints>SPs0,00</ipoints>
  <tablesize>6</tablesize>
  <tournamentcode>1000000001</tournamentcode>
  <tournamentname>€10 Sample KO</tournamentname>
  <place>81</place>
  <buyin>€4,50 + €4,50 + €1,00</buyin>
  <totalbuyin>€10,00</totalbuyin>
  <win>€0,00</win>
 </general>
 <game gamecode="7000000001">
  <general>
   <startdate>2026-07-23 20:15:02</startdate>
   <smallblind>100,00</smallblind>
   <bigblind>200,00</bigblind>
   <ante>20,00</ante>
   <players>
    <player addon="0" bet="20,00" chips="20.000,00" dealer="1" name="Hero" rebuy="0" reg_code="1000000001" seat="1" win="0,00"/>
    …
   </players>
  </general>
  <round no="0">            <!-- antes and blinds -->
   <action no="1" player="PlayerA" sum="20,00" type="15"/>
   …
  </round>
  <round no="1">            <!-- preflop: Pocket cards for every player first -->
   <cards player="Hero" type="Pocket">S6 C6</cards>
   <cards player="PlayerA" type="Pocket">DQ HK</cards>
   <cards player="PlayerB" type="Pocket">X X</cards>
   <action no="6" player="Hero" sum="500,00" type="23"/>
   <action no="7" player="PlayerA" sum="19.380,00" type="7"/>
   <action no="8" player="PlayerB" sum="0,00" type="0"/>
   <action no="9" player="Hero" sum="18.980,00" type="3"/>
  </round>
  <round no="2">            <!-- flop: the street's actions FIRST, then its board cards -->
   <cards type="Flop">CQ C9 H9</cards>
  </round>
  …
 </game>
 …
</session>
```

### Rules

These rules were confirmed against original client files. Keep them when you change the writer.

1. **Sessions**
   - `sessioncode` is the tournament code, or the code plus a two-digit entry number for re-entries (`100000000102`).
   - Games are sorted by date, then gamecode.
   - Duplicate gamecodes, which come from repeated PT4 imports, are dropped.
<a id="times"></a>
2. **Times are copied verbatim.**
   - PT4 writes `/GMT`, but iPoker is not in PT4's time-zone table, so its `Default=GMT` is applied to the client's local time.
   - The export time therefore already equals the time the client wrote. **Do not convert it.** Converting added 1–2 hours in an earlier version.
3. **Numbers use the European format:** `1.234.567,50`.
   - `buyin`, `totalbuyin` and `win` carry the currency symbol in front (`€4,50`).
   - The currency is EUR unless the hand only shows `$`.
4. **Rounds:**
   - `0`: antes, then blinds, in PT4 order.
   - `1`: preflop. It starts with a `Pocket` cards line for every player: the hero's real cards, cards shown at showdown, otherwise `X X`.
   - `2`, `3`, `4`: flop, turn, river.
   - A round with neither actions nor board cards is omitted. Round 1 is always written.
5. **Inside a round, all `<action>` elements come first, then the board `<cards>`.**
6. **Action types:**

   | type | action | `sum` |
   |---|---|---|
   | 0 | fold | 0 |
   | 1 | small blind | amount |
   | 2 | big blind | amount |
   | 3 | call | amount |
   | 4 | check | 0 |
   | 5 | bet | amount |
   | 7 | all-in | **incremental** amount |
   | 15 | ante | amount |
   | 23 | raise | **raise-to** amount |

   - `no` counts up continuously through the whole hand.
   - PT4 uses `Allin` for all-in calls and incomplete all-in raises. It exports full all-in raises as `Raise (NF)`, which become type 23.
   - The client writes every `Allin` as **type 7** with the incremental amount.
7. **`player@bet`** is the total the player put into the hand: blinds, antes, calls, bets, all-ins and raise increments.
   **Exception:** the player's ante is **not** counted when their last action in the hand is a preflop `Raise (NF)`.
8. **Other `player` attributes:**
   - `win` is the sum of that player's `wins` lines.
   - `reg_code` is the `sessioncode` for the hero and empty for everyone else.
   - `dealer` is 1 for the player marked `DEALER`.
9. **Session header:**
   - `bets` and `wins` are the hero's totals over the entry.
   - `chipsin` is the hero's first stack.
   - `place` and `win` come from the tournament summary. Entries are matched to summaries in chronological order, or else by the closest start time within 6 hours.
   - `duration` is the summary's finish minus start, or else first hand to last hand.
   - Points and `chipsout` are fixed values.
10. **File encoding:**
    - UTF-8 **without BOM** with **CRLF** line endings. The engine relies on Windows text mode for CRLF; on another OS, open the file with `newline='\r\n'`.
    - Names are XML-escaped.
    - Hand2Note is strict about all of this.

**Known differences from the original client files.** These can't be reproduced and are
harmless:
- The client writes one file per table session. Its `sessioncode` and points values were never stored by PT4.
- PT4toH2note writes one file per tournament entry, keyed by the tournament code.

## Reading the PT4 database

- **Configuration:** `%LOCALAPPDATA%\PokerTracker 4\Config\PokerTracker.cfg` (or `%APPDATA%\…`), section `[Database]`.
  - Per database: `DB<n>.Name`, `DB<n>.Postgres.Database`, `.Server`, `.Port`, `.User` and `.Password`.
  - `Default.Postgres.*` supplies missing values.
- **Read-only, twice over:**
  - the connection option `-c default_transaction_read_only=on`;
  - `set_session(readonly=True)`.

  The application name is `Conversor PT4 a iPoker (solo lectura)`.
- **Tables used:**

  | Table | Columns used |
  |---|---|
  | `lookup_sites` | `site_name = 'iPoker'` gives `id_site` |
  | `tourney_hand_summary` | `id_hand`, `id_site`, `id_tourney`, `date_played` |
  | `tourney_hand_histories` | `id_hand`, `history` (same text as the export) |
  | `tourney_summary` | `id_tourney`, `tourney_no` (`'123456789'` or `'123456789-E2'`), `date_start`, `date_end` |
  | `tourney_results` | `id_tourney`, `id_player`, `val_finish`, `amt_won` |
  | `player` | `id_player`, `player_name` |

- **Selection:** a CTE picks every tournament code (the `tourney_no` before `-E`) that has at least one hand in `[from, to)`, together with **all** its entries.
  It is shared by `contar` (count), `resumenes` (summaries) and `manos` (hands).
- **Streaming:** hands are read through a server-side named cursor (`itersize` 2000). This needs a transaction, so autocommit stays off.
- **Errors:**
  - A Spanish-locale PostgreSQL server sends error text in cp1252, and psycopg2 raises `UnicodeDecodeError` on it. `_explicar()` decodes the raw bytes itself.
  - It maps the error to a translatable `ErrorConexion`: wrong password, database does not exist, no server, or no iPoker site.

## Verification

There is no automated test suite in this repository because the reference data is private
hand histories. The validation method is the important part:

1. **Ground truth** is the raw XML files written by the iPoker client, for hands that PT4 also holds.
2. Find the same gamecodes in a PT4 export or the database, and convert them with this tool into a separate folder.
3. Compare each `<game>` element with the original, attribute by attribute, including the order of elements.

**Status:**
- 748 of 748 reference hands are identical. They come from 13 raw files from July 2026.
- Converting from the database and from the export folder gives byte-identical output.

**Lesson learned:** the first version was checked against PT4's own labels instead of raw
client files, and it shipped four bugs: time, board card order, all-in type and ante in
`bet`. Always validate against raw client XML.

## Languages

`textos.py` holds every user-visible string, including warnings from the engine and the
database layer:

- **Lookup:** `TEXTOS['es' | 'en'][key]`. A key missing in English falls back to Spanish.
- **`Tx(key, **data)`:** a lazy, translatable text. `str(tx)` renders it in the active language.
  - A `(singular, plural)` tuple is chosen by `data['n']`.
  - `int` values get the language's thousands separator (`1.769` / `1,769`), and dates are shown as `dd/mm/yyyy`.
  - Pass `str` for values that must stay as they are, such as ports and paths.
- **`Unir(*parts)`:** joins several `Tx` or `str` parts.
- **In the app:** every widget text is set through `App.T(widget, value)`, which records it.
  - The console stores `(time, level, value)` lines.
  - `App.cambiar_idioma()` re-renders every recorded text and the whole console.
- **The first run** uses the Windows UI language (Spanish, otherwise English). After that, the choice is saved in the settings.

To add a language:
1. Add its code to `IDIOMAS` and add a dictionary to `TEXTOS`.
2. Add entries to `MESES` and `DIAS`.
3. Add a flag drawing to `dibujar_bandera()` in `conversor_gui.py`.

## Building the .exe

```powershell
python -m pip install -r requirements.txt pyinstaller
python build.py                     # -> dist\PT4toH2note.exe
```

- It builds a single file with no console.
- The icon is drawn by `dibujar_icono()`.
- In the frozen app, `BASE` (the default input and output folders) is the folder of the `.exe`.

## Notes for AI agents and contributors

**Identifiers and comments are in Spanish.** Glossary:

| Spanish | English | Spanish | English |
|---|---|---|---|
| mano / manos | hand / hands | torneo | tournament |
| entrada | tournament entry (re-entry) | resumen | tournament summary |
| carpeta | folder | salida | output |
| desde / hasta | from / to (`hasta` is **exclusive** internally) | base (de datos) | database |
| conectar / contar / convertir | connect / count / convert | ajustes | settings |
| textos / idioma | strings / language | consola / aviso | console / warning |
| fuente | source | héroe | hero (the account owner) |
| ciega / apuesta / subida | blind / bet / raise | crudo | raw client XML (ground truth) |
| cancelar / Cancelado | cancel / "cancelled" exception | rango | date range |

**Invariants: do not break these.**
- Never write to the PT4 database. Keep both read-only guards.
- Never shift times.
- Any change to `build_game_xml` or `write_sessions` must keep the reference hands identical. Re-run the [verification](#verification).
- Every user-visible string goes through `textos.py`, in both languages.
- Worker threads only put messages on `App.q`. Only the Tk thread renders text.
- The date filter is applied per **whole tournament**, never per hand.

**Gotchas**
- `hasta` is exclusive inside the engine and the database queries. The app and the CLI add one day to the user's inclusive "to" date.
- Old v22 exports have no blinds line and may be cp1252.
- PT4 numbers come in mixed formats. Always use `usnum()`.
- psycopg2 is imported lazily inside `pt4_db`, so the app starts even without it and shows a clear error.
- The app calls `SetProcessDpiAwareness(1)` and scales every pixel size with `App.px()`.

**Where to change what**

| Change | Where |
|---|---|
| New PT4 line shape | Regexes at the top of `pt4_to_ipoker.py` and `parse_text`. Unrecognised lines are counted and reported as warnings. |
| XML output details | `build_game_xml` (hands), `write_sessions` (session header, summary matching) |
| Database selection | `_SEL` CTE in `pt4_db.py` |
| User interface | `App._construir` and its `_tarjeta_*` helpers in `conversor_gui.py` |
| Texts | `textos.py` |

## Limitations

- Windows only: PT4 config paths, CRLF output and the DPI handling.
- iPoker **tournament** hands only. Cash-game hands are skipped and counted in a warning.
- Hold'em and Omaha game types as listed above.
- The CLI reads export folders only, and its own messages are in Spanish.

## License

[MIT](LICENSE): you may use, copy, modify and redistribute this code, including
in your own projects, as long as you keep the copyright and license notice.

---

*Not affiliated with PokerTracker, Hand2Note or the iPoker network. Use it with your own
hand histories.*
