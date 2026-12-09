# СОВЕТ-OS (SovietOS) v27

Retro Soviet terminal workstation with an animated pixel-art Floppa caracal mascot.
Default access code: `1986`. Most of the app uses the Python standard library. The YouTube directory uses `yt-dlp` for channel and video metadata; install it with `pip install -r requirements.txt`.

## Run locally (Windows)

Double-click `START_WINDOWS.bat`. It installs `requirements.txt` (including yt-dlp) and starts the app.

Manual setup: `python -m pip install -r requirements.txt`, then `python main.py` → http://localhost:8080.

## Deploy: GitHub → Render.com

1. Create a GitHub repo and push this folder (keep `main.py` and `render.yaml` at the repo root).
2. On Render: **New → Blueprint**, pick the repo (or **New → Web Service**: runtime Python,
   build `pip install -r requirements.txt`, start `python3 main.py`, health check path `/healthz`).
3. Open the `*.onrender.com` URL. Render provides `PORT` automatically — the server reads it.

Set `FAKEOS_LOCK_PASSWORD` to replace the default startup/lock password.

## Viewer / browser

- Start each session offline. Enter `connect` in the terminal before using internet features.
- `browse` opens the built-in start page: a search box plus quick tiles. You never need a full URL:
  site names (`wikipedia`, `github`, `reddit`, `hn`), bare domains (`example.com`), `wiki <topic>`
  and plain words (searched with DuckDuckGo; the start page also offers Bing and Wikipedia) all work.
  `browse <anything>` / `open <anything>` in the terminal and the Viewer address bar use the same rules
  (`resolve_browser_input()` in `FakeOs.py`, mirrored in `static/app.js`).
- Viewer includes two internal tabs (switch with `switch`, `switch 1` or `switch 2`), plus back, forward and reload controls. The built-in proxy supports
  normal links, relative assets, many fetch/XHR requests, redirects and a session-scoped upstream
  cookie jar. `disconnect` blocks further proxied browsing and clears the active Viewer page.
- Some sites may still fail because of bot checks, WebSockets, complex authentication, or site-specific
  browser protections. Private/local network addresses are blocked by the proxy.

## YouTube

- Type `yt` to see the star creators in VIEWER (currently just Abylit; edit `FEATURED_CHANNELS` in
  `youtube_browser.py` to change them — an entry is `{"title", "id"}` for a known channel ID, or `{"title", "query"}`
  to open a channel search). Click a channel to get its video list with upload dates and view counts, then click a
  video to play it inside VIEWER. `yt <name>` opens a listed channel directly or searches for any other
  channel by name; the search box on the page does the same.
- YouTube watch / youtu.be / shorts / playlists and Vimeo/direct video links are also supported.
- Channel lookup uses the maintained `yt-dlp` channel-filter extractor first, then groups ordinary video-search hits by channel ID if YouTube ignores the channel filter. It then tries the configured YouTube Data API / Invidious / YouTube page fallbacks. Video lookup uses `yt-dlp`, the configured Data API, Invidious, YouTube page data and RSS as fallbacks. YouTube can still rate-limit automated requests.
- YouTube playback tries public Invidious/community frontends first (usually without the YouTube ad player), then offers the official YouTube embed as a clearly labelled fallback (`YOUTUBE (ADS POSSIBLE)` / `YOUTUBE DIRECT`). A public frontend can be down or block playback, so an ad-free result cannot be guaranteed.
- Optional: set `YOUTUBE_API_KEY` on Render to use the official YouTube Data API as an additional metadata source. Keep it private; do not put it in `static/` files. If lookup fails, open Render → Logs and search for `[YT]`; the server now reports missing `yt-dlp` and extractor/network errors there.

## Commands

Type `help` in the terminal. `lang_set eng` switches the workstation and built-in YouTube directory to English; `lang_set rus` switches them to Russian. Russian is the first-run default, and the browser remembers your selection. Commands include:

`sysinfo ps uptime whoami date about history lock clear` · `ls pwd cd cat echo` ·
`browse [anything]` `open <anything>` `switch [1|2]` `yt [name]` `msg` `msg clear` `music` `music kino` `music molchat doma` `music white night` `neal` `bookmarks` `connect` `disconnect` ·
`lang_set eng|rus` (русский по умолчанию; выбор сохраняется в этом браузере) · `crt [on|off]` `viewerfx [on|off]` `theme green|amber|ice` `horny` `floppa [on|off|toggle]` ·
`calc` `calc <expr>` `graph [f(x)]` `roll 2d6` `fortune` ·
`register` `login` `logout` `account` `passwd` (browser-saved accounts). `switch` toggles between two Viewer tabs or selects one with `switch 1` / `switch 2`. `msg` opens the local messenger; it can send direct messages between accounts saved in the same browser, keeps only the newest 40 messages, stores them only for the current browser tab session, and clears when that tab is closed or reloaded. `msg clear` clears the chat immediately.

## Calculator and graph mode

Both open in VIEWER through commands and work offline (no `connect` needed):

- `calc` opens the calculator (keypad, keyboard input, history, DEG/RAD). `calc 2+2*(3-1)` still answers inline in the terminal.
- `graph` opens graph mode. `graph sin(x)` or `graph sin(x); x^2/4; tan(x)` plots up to 3 functions of `x`
  (drag to pan, mouse wheel or ＋/－ to zoom, hover to read values, СБРОС to reset). The two modes are tabs on the same page.
- Supported: `+ - * / % ^ !`, parentheses, implicit multiplication (`2x`, `3pi`), `pi`, `e`, `ans`,
  `sin cos tan asin acos atan sinh cosh tanh sqrt cbrt abs ln log exp floor ceil round sign`.
  The page has its own parser (no `eval`); see `calc_page.py`.

## Accounts (name + password, saved in your browser)

`register <name> <password>` creates an account and logs you in; `login`, `logout`, `account` and `passwd <old> <new>` do the rest.
While logged in, your screen settings (`theme`, `crt`, `viewerfx`, `floppa` (legacy `floppy`), `setname`, `horny`) are saved automatically and
restored after the next unlock or `login`. Names are 3–20 characters (case-insensitive), passwords 6–64.

Everything is stored in this browser's `localStorage` (`static/app.js`): nothing is sent to or kept on the server, so it works on
Render's free plan and survives restarts and redeploys. Passwords are kept only as salted PBKDF2-SHA256 hashes and are masked in the
terminal. The trade-offs: accounts do not follow you to another browser or device, clearing the site's data deletes them, and the
password only keeps other people on the same browser from loading your settings (it is not real security). WebCrypto needs HTTPS or localhost.

## Floppa AI (optional Gemini API)

**Looking after Floppa** (a he: Gosha the caracal, better known as Big Floppa / Большой Шлёпа): `floppa pet` (he purrs; five quick pets make him dance), `floppa feed [fish|milk|tea|sausage|meat]`, `floppa play` (he chases yarn around the screen), `floppa dance`, `floppa sleep` / `floppa wake` and `floppa mood` (fullness, happiness and energy bars that change with time: he gets hungry after a few minutes). Russian aliases work too (`floppa погладить`, `покормить`, ...). You can also click Floppa to pet him anywhere that is not a button, a link or a loaded page (a loaded page in VIEWER keeps its clicks, so use `floppa pet` there). While he sleeps he only purrs when petted; feeding and playing wait until `floppa wake`.

Use `floppa chat` to open the chat window or `floppa ask <question>` from the terminal. The integration uses Google's Gemini Interactions REST API from the Python server; the API key is never sent to the browser. The default model is `gemini-3.8-flash`.

To enable it on Render, open your service → **Environment** and add:

- `GEMINI_API_KEY` — your key from Google AI Studio (keep it secret; do not put it in `static/`, HTML, JavaScript, GitHub, or this ZIP).
- `GEMINI_MODEL` — optional; defaults to `gemini-3.8-flash`.

Save the environment settings and redeploy/restart the service. Without an API key the rest of FakeOS still works; Floppa's chat window explains that Gemini is not configured. Requests are limited to 12 per session per minute and send at most the last 10 short messages.

The integration follows Google's [Gemini API Interactions REST documentation](https://ai.google.dev/gemini-api/docs/get-started).

## Google sign-in (optional)

Google sign-in uses Google's OAuth page in the normal browser window; it is deliberately not proxied or embedded. This prevents Google passwords and authentication cookies from passing through the FakeOS Viewer and avoids embedded reCAPTCHA invalid-domain errors. The connected profile is stored in the running FakeOS server process for that session. A reCAPTCHA site key is not an OAuth Client ID.

Create an OAuth 2.0 Web application in Google Cloud Console and configure these server environment variables:

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET` (server-side only; never put this in HTML or JavaScript)
- `GOOGLE_REDIRECT_URI` = `https://YOUR-DOMAIN/__sos/oauth/google/callback`

Add the exact redirect URI to the OAuth client in Google Cloud. For local testing, use the matching `http://localhost:8080/__sos/oauth/google/callback` URI and register the local origin as an authorized JavaScript origin if the console requests one. The app requests only `openid email profile`. This signs the Google identity into FakeOS; it does not embed Gmail/Drive or share browser cookies with the proxy.


## Verify / test

From the project folder run `python -m unittest discover -s tests -v`. The included tests check YouTube channel parsing, channel fallback grouping, date/view metadata, the generated Viewer page, and the HTTP routes/session restrictions. These are offline tests; live YouTube results still depend on YouTube and public-source availability.


## Music playlists, Floppa and Viewer themes

- Type `music` in the terminal to open the **Playlists / Music** view directly in VIEWER. Use `music kino`, `music molchat doma`, or `music white night` to open a specific collection. The command requires `connect`.
- The YouTube directory has a **Channels** view and a **Playlists / Music** view. Starter groups search for **КИНО**, **Molchat Doma**, and **White Night / Белая ночь**.
- The music chooser uses theme-aware poster cards for the three starter collections, with responsive layouts and matching personal-playlist cards.
- Create personal groups and save tracks to them; personal lists are stored in the browser's local storage.
- Music searches return metadata only; FakeOS does not download the audio/video files.
- Captions are off by default (`cc_load_policy=0`) and yt-dlp skips auto-translated subtitle extraction. The player interface follows `lang_set eng|rus`. YouTube may still choose a dubbed audio track according to its own account/player settings; FakeOS does not display a translation warning or control YouTube's audio-track selection.
- The old mascot is replaced with a pixel-art **Big Floppa caracal**, visible by default. Use `floppa on`, `floppa off`, or `floppa toggle`; `floppy`, `anime`, and `girl` remain compatibility aliases. The standard `cat <filename>` terminal command is preserved.
- `green`, `amber`, `ice`, and pink mode changes are sent into FakeOS-built Viewer pages so their chrome follows the selected theme. External websites may retain their own styling.


## Wikipedia and bookmarks

`wikipedia` opens the Wikipedia reader; `wiki <search terms>` and the search form use the MediaWiki API. Article navigation remains inside VIEWER. `bookmarks`, `bm`, and `mb` are aliases for the bookmark list.
