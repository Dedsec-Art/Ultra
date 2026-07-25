# Ultra — User Guide

**English** · [Deutsch](ANLEITUNG.md)

A quick reference for using Ultra.

> **Startup note:** Immediately after you double-click the launcher, a small
> “Ultra” startup window appears. The main window then opens in the source
> view while the remaining sections finish loading invisibly in the
> background. Ultra remembers the window size and position when you close it.

## Starting Ultra

- **First run: `Ultra setup.bat`** — accepts only Python 3.10–3.14, creates
  the isolated `.venv` environment, and installs only the exactly pinned,
  SHA-256-verified packages from `ripper_py\requirements.lock`.
- **`Ultra starten.bat`** — starts Ultra normally, without a black console
  window.
- **`Ultra DEBUG.bat`** — starts Ultra with a black console window that
  displays error messages. Use this version if something is not working.

Ultra automatically enforces exactly **one instance per Windows user**, even
across local and RDP sessions. A second launch is safely rejected so that it
cannot mistake an active rip for a crashed one.

## The new interface (Ultra design)

The **sidebar** on the left contains **Quelle** (Source), **Titel** (Titles),
**Aktiver Rip** (Active rip), **Warteschlange** (Queue), **Verlauf** (History),
and **Einstellungen** (Settings). At the bottom is the drive card with its
spinning disc. The header at the top right contains **⏹ Stopp** (Stop), which
can cancel a scan or rip at any time; the **light/dark button**, which switches
themes immediately and remembers your choice; and the **Werkzeuge** (Tools)
button with all tools for **Datei · Disc · Tools · VLC**. This menu contains
the specialist functions that were previously in the menu bar.

All primary actions use a shared design system with a visible keyboard-focus
indicator, semantic status colors, and standard controls that are at least
40 px high. Press **Alt+1 through Alt+6** to switch directly between sections.
The settings offer **System/Light/Dark**, interface scaling from 90–150%, and
**Reduce Motion**.

### Changing the interface language

Open **Settings → Appearance → Language** and select **English** or **German**.
After you select **Save**, all visible sections update immediately, and Ultra
remembers the choice for the next launch. This setting never changes media
names, metadata, language codes, or episode-order detection.

## Typical workflow

1. **Insert a disc** — the drive appears in the drive card at the bottom of
   the sidebar and is usually detected automatically.
2. Under **Quelle** (Source), choose the **mode**: **Film** (Movie),
   **Serie** (TV series), or **Anime**.
3. Click **🔍 Titel einlesen** (Read titles) at the top right. Ultra reads the
   disc, automatically fills in its name, season, and disc number, and then
   switches to **Titel-Auswahl** (Title selection).
4. In TV-series and anime modes, **episode titles** are loaded automatically:
   - **TV series:** from TMDB, using German titles.
   - **Anime:** from AniList. If AniList finds nothing—for example, because of
     a typo in the disc name—Ultra automatically continues the search through
     MyAnimeList. If there are multiple results, a selection appears; choose
     the correct season (for example, “Tokyo Ghoul √A” = season 2).
5. **Select tracks:** under *Audiospuren* (Audio tracks) and *Untertitel*
   (Subtitles) in **Titel-Auswahl** (Title selection), select the tracks you
   want. Ultra remembers the selection for all subsequent episodes **and**
   for the next launch.
6. Choose **▶ Rip starten** (Start rip) for one episode from the bar at the
   bottom, or **⏩ Auto** for the entire disc as described below. During the
   rip, **Aktiver Rip** (Active rip) displays progress, speed, and the log.

## Fields under “Quelle” (Source)

- **Name** — the TV-series or movie name. Ultra suggests it from the disc
  name, but you can overwrite it.
- **Jahr** (Year) — optional; helps TMDB with the search.
- **Staffel / Episode / Disc** (Season / Episode / Disc) — detected from the
  disc name, for example “Season 2 Disc 1”, “S2 P1”, or “2-1”. Adjust these
  manually if necessary.
- **🔍 TMDB-Suche / AniList** (TMDB search / AniList) — manual search in case
  the automatic result is not correct.
- **↺ vom Disc-Namen** (From disc name) — fills in the name and year again
  from the disc name.
- **EP-Titel** (Episode title) — the title of the current episode, set
  automatically.
- **Ausgabeordner / Profil** (Output folder / Profile) — the destination
  folder and quick profiles, such as “Serie klein (NVENC)”. A preview of the
  completed file path appears underneath.

## Title list and “Alle Titel anzeigen”

By default, Ultra displays only the **actual episodes**. It automatically
filters out extras, bonus material, and “Play All” playlists.

Select **Alle Titel anzeigen** (Show all titles) if you really want to see
*every* playlist—for example, to rip an extra or select an episode manually.

## Details card: what is saved?

In **Titel-Auswahl** (Title selection), below Audio and Subtitles, the
**Details – wird in die MKV gespeichert** (Details — saved in the MKV) card
shows every property obtained from TMDB or AniList: title, year, genre,
description, director, actors, rating, studio, country, original title,
episode title, cover art, total bitrate, and the Windows details file (.xmp).

- **✕** before a field means that it will **not** be saved during the rip.
  Ultra remembers this choice permanently. **Alle wiederherstellen** (Restore
  all) restores every field.
- At the bottom are the **technical provenance fields** that MakeMKV or
  mkvmerge would otherwise write automatically: **writing/muxing application,
  encoding date, track names,** and **track statistics**. You can also remove
  these with **✕**. The writing application is scrubbed from the header in a
  length-preserving operation, leaving the file 100% valid and its streams
  byte-identical.
- **🔒 1:1 guarantee:** The selected video, audio, and subtitle streams remain
  **byte-identical to their source streams** and are never re-encoded in the
  1:1 workflow. All details exist only in the container header (mkvpropedit)
  or the adjacent .xmp file—nothing in the streams is changed. The card warns
  you if **Automatisch komprimieren** (Compress automatically) or
  **Lautstärke angleichen** (Normalize volume) is enabled, because either
  option would change the content.
- **Windows:** File Explorer does not have its own MKV property reader. The
  details are stored in Matroska tags, which Jellyfin, VLC, and MediaInfo can
  all display, and in the adjacent .xmp file. To obtain the complete Details
  tab in File Explorer, install the free **Icaros** property handler.

## ▶ Ripping a single title

Rips the currently selected title with the selected tracks. Output follows
the Jellyfin naming scheme, for example:

```text
<Ausgabe>\<Name>\Staffel 02\S02E01 - Episodentitel.mkv
```

If **all** tracks are selected, the file is quickly renamed with all selected
streams preserved byte-for-byte. If you deselect tracks, the file is remuxed
without re-encoding the retained streams.

### Backups and existing destinations

- Ultra never overwrites a file that appears at the destination only after a
  job has started. You must explicitly confirm an existing destination, and
  it must remain unchanged until the commit.
- After a confirmed overwrite, the previous file is retained as
  `ultra-original-*` or, for transcoding or normalization, as
  `source-preserved-*`. Delete it manually only after performing your own
  playback or hash verification.
- When a complete rip is split losslessly, the
  `*_GESAMT-Sicherheitskopie-*.mkv` file remains in place even after all
  episodes have been created successfully. This deliberately requires
  additional storage space.
- If a crash leaves a recovery journal open, Ultra will not start another rip
  until the recovery dialog has unambiguously resolved the files. An existing
  but corrupted journal file also blocks operation fail-closed; a new job
  never silently overwrites it.

## ⏩ Auto mode (all episodes)

Automatically rips **every episode from the currently selected episode
onward**, one after another and without prompting. The selected tracks apply
to all episodes.

**Multiple discs:** When the final episode on a disc is complete, Ultra
**automatically ejects the disc** and asks for the next one. Insert the new
disc, click **Weiter (nächste Disc)** (Continue [next disc]), and Ultra rescans
it and automatically continues ripping. All settings remain unchanged. Click
**Fertig** (Done) to end the automatic run.

## ⏹ Stopp (Stop)

Stops **immediately and completely**: the active rip is aborted, and no
scheduled subsequent episodes or discs are started.

## 📦 Extras

Rips the currently selected title as **bonus material** into an Extras
subfolder:

```text
<Ausgabe>\<Name>\Extras\<Extra-Name>.mkv
```

Procedure: select the title, enabling **Alle Titel anzeigen** (Show all titles)
if necessary → click **Extras** → enter a name, such as “Behind the Scenes”.
There is no episode number; Jellyfin recognizes the folder as bonus material.

## ⚙ Einstellungen (Settings)

This is a dedicated section in the sidebar. It contains **everything**: paths
to MakeMKV and MKVToolNix, the TMDB API key, the output format, episodes per
disc, and switches for Ultra's tools: **GPU-Encoding** (GPU encoding, including
hevc_nvenc), **Jellyfin-Sofortscan** (Immediate Jellyfin scan),
**Untertitel-Download** (Subtitle download), **Watch-Folder**,
**Reihenfolge/Kapitel-Split** (Order/chapter split), and **Profile**.
**Erscheinungsbild** (Appearance) contains System/Light/Dark, UI scaling, and
reduced motion. Save using the button at the top right of the header. Ultra
reports a write failure explicitly; it displays “saved” only after reading
the INI back and verifying it exactly.

The Watch Folder no longer waits only for an unchanged file size. It also
checks nanosecond timestamps and file identity, and, for BDMV trees, the file
count and tree fingerprint. Its atomic
`stable/retry → queued → completed/failed` state prevents duplicate processing
after a restart. Each queue reservation contains a PID and process-start
token: only an owner that can be proven to have exited is automatically
released as `retry`; ambiguous states remain safely locked. Direct BDMV
folders are detected and reported once, but are not ripped automatically
without a secure Windows mount or menu identity.

## DVDs and episode order

DVDs now have their own order votes as well. Ultra reads the disc's table of
contents—the IFO files—and derives the **title order in the disc menu**, the
**physical positions** of the episodes on the disc, and, where present, the
**Play All chain**, which is the DVD equivalent of a Blu-ray Play All
playlist. These signals are supplemented by **runtime matching** against
TMDB or AniList and by **TheDiscDb**, using episode runtimes for DVDs.
Only when ALL of these signals remain silent—for example, when every episode
has exactly the same runtime—does Ultra honestly continue to report
**“unsicher” (uncertain)**. In that case, briefly inspect the first episode
with **🖼 Vorschau** (Preview). If the order is wrong, move the episodes with
**▲▼**; Ultra permanently remembers the result for that disc.

Technically coupled votes are not counted more than once. For example,
Play All, marks, and chapters form one evidence family; menu, Java, and
Warner menu form another. **“Bestätigt” (confirmed)** requires at least two
independent families and the same robust order even when each complete family
is removed in turn as a test. A mere Borda indication from an uncertain
partial run does not count. Agreement based only on numeric sources remains,
at most, **“wahrscheinlich” (probable)**.

## After an automatic rip: the order verifies itself

If the order was only **“wahrscheinlich” (probable)**, Ultra checks it
automatically after the disc, in stages ordered by cost:

1. **Preview chain (offline, without AI):** Anime episodes almost always end
   with a preview of the next episode. Ultra compares a visual fingerprint of
   the end of each episode against the main portion of every other episode.
   If the episodes form a chain in exactly the ripped order, that order is
   proven and remembered. The setting **Vorschau-Kette nach dem Auto-Rip**
   (Preview chain after automatic rip) is enabled by default. To test a
   completed season manually, choose
   **⋯ → 🔗 Reihenfolge per Vorschau-Kette prüfen (offline)**
   (Check order using preview chain [offline]).
2. **Single-anchor check:** Only the FIRST episode on the disc is identified
   by content. With a Gemini key, this uses tvidentify—one request instead of
   one for every episode. Without a key, it compares **subtitle timing**
   against OpenSubtitles; this requires subliminal but no AI. If the anchor
   matches, the entire disc order is considered confirmed.
3. Only for **“unsicher” (uncertain)** results or a contradiction does Ultra
   perform the existing full content check of every episode
   (**tvidentify · Gemini**).

## If something is not working

- **Disc is not detected:** Wait briefly and click **Scannen** (Scan) again;
  make sure only one Ultra window is running.
- **Wrong anime or TV series found:** Correct the name in the field and search
  again.
- **Check episode order:** Enable **Alle Titel anzeigen** (Show all titles)
  and compare the runtimes.
- **More detailed troubleshooting:** Start Ultra through `Ultra DEBUG.bat`.
  The `debug_scan.txt` file also contains the raw data from the most recent
  scan.

## Note: “Gesamtbitrate 0” in Windows File Explorer

For MKV files, the Windows File Explorer Details tab often displays
*Gesamtbitrate* (Total bitrate) as “0”. This is a Windows/MKV limitation. The
individual video and audio values are stored correctly, and Jellyfin, VLC,
and MediaInfo display all of them correctly. This has no effect on playback
or quality.
