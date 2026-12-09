import ast
import ctypes
import operator
import os
import random
import re
import time
import urllib.parse

# Optional C helper (native/sos.c). Built on the fly if a compiler exists; otherwise pure Python is used.
_LIB = None
def _load_native():
    global _LIB
    base = os.path.dirname(os.path.abspath(__file__))
    so = os.path.join(base, "native", "libsos.so")
    try:
        if not os.path.exists(so):
            os.system('cc -O2 -shared -fPIC -o "%s" "%s" >/dev/null 2>&1' % (so, os.path.join(base, "native", "sos.c")))
        lib = ctypes.CDLL(so)
        lib.sos_cpu.argtypes = lib.sos_mem.argtypes = [ctypes.c_long]
        lib.sos_cpu.restype = lib.sos_mem.restype = ctypes.c_int
        _LIB = lib
    except Exception:
        _LIB = None
_load_native()

from youtube_browser import FEATURED_CHANNELS

HOME_URL = "https://home.sovietos/"                      # built-in browser start page
YT_DIRECTORY_URL = "https://www.youtube.com/?sos_channels=1"
CALC_URL = "https://calc.sovietos/"                      # built-in calculator / graph page (works offline)
SEARCH_URL = "https://html.duckduckgo.com/html/?q="
SITE_ALIASES = {
    "home": HOME_URL, "youtube": YT_DIRECTORY_URL, "yt": YT_DIRECTORY_URL,
    "google": "https://www.google.com/", "duckduckgo": "https://duckduckgo.com/", "ddg": "https://duckduckgo.com/",
    "wikipedia": "https://en.wikipedia.org/", "wiki": "https://en.wikipedia.org/",
    "reddit": "https://old.reddit.com/", "github": "https://github.com/",
    "hn": "https://news.ycombinator.com/", "hackernews": "https://news.ycombinator.com/",
    "neal": "https://neal.fun/", "archive": "https://archive.org/", "bbc": "https://www.bbc.com/",
    "roblox": "https://www.roblox.com/", "minecraft": "https://www.minecraft.net/",
    "calc": CALC_URL, "calculator": CALC_URL, "graph": CALC_URL + "?mode=graph",
}


def resolve_browser_input(text):
    """What the operator typed -> URL. No full URL needed: site names, bare domains or plain words all work."""
    raw = (text or "").strip()
    if not raw:
        return HOME_URL
    if re.fullmatch(r"https?://\S+", raw, re.I):
        return raw
    # 11-char YouTube video ID (but not an ordinary 11-letter word such as "programming")
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", raw) and (re.search(r"[0-9_-]", raw) or re.search(r"[A-Z]", raw[1:])):
        return "https://www.youtube.com/watch?v=" + raw
    if raw.lower() in SITE_ALIASES:
        return SITE_ALIASES[raw.lower()]
    m = re.fullmatch(r"(?:wiki|wikipedia)\s+(.+)", raw, re.I)
    if m:
        return "https://en.wikipedia.org/w/index.php?search=" + urllib.parse.quote_plus(m.group(1).strip())
    if re.fullmatch(r"(?:localhost|(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})(?::\d+)?(?:[/?#]\S*)?", raw):
        return "https://" + raw
    return SEARCH_URL + urllib.parse.quote_plus(raw)


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}

def _safe_calc(expr):
    """Tiny arithmetic evaluator (numbers, + - * / // % **, parentheses). No names, no calls."""
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Pow):
                a, b = ev(n.left), ev(n.right)
                if abs(b) > 64 or abs(a) > 1e6:
                    raise ValueError("слишком большая степень")
                return a ** b
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("недопустимое выражение")
    if len(expr) > 100:
        raise ValueError("слишком длинно")
    res = ev(ast.parse(expr, mode="eval"))
    return round(res, 10) if isinstance(res, float) else res


class FakeOS:
    DIRS = ("/", "/etc", "/home", "/home/operator", "/var", "/var/log")

    FORTUNES = (
        "План пятилетки выполнен за четыре года! ★",
        "Хороший оператор не перезагружает — он ждёт.",
        "Кто рано встаёт, тому БЭСМ даёт процессорное время.",
        "Чай — основа любой вычислительной системы. ☕",
        "Товарищ, твой код одобрен партией.",
        "Нет такой ошибки, которую нельзя списать на ядро.",
    )

    def __init__(self):
        self.boot_time = time.time()
        self.host = "СОВЕТ-1986"
        self.user = "operator"
        self.cwd = "/home/operator"
        self.connected = False
        self.language = "rus"  # Russian is the first-run default; change with lang_set eng/rus.
        self.locked = True
        self.last_activity = time.monotonic()
        try:
            self.idle_timeout = max(60, int(os.environ.get("FAKEOS_IDLE_TIMEOUT", "600")))
        except (TypeError, ValueError):
            self.idle_timeout = 600
        self.horny_mode = False
        self.outfit_state = "standard" # standard or blush (flustered)
        self.er_name = "Floppa"
        self.girl_visible = True    # Pixel-art Floppa caracal is visible by default (use: floppa off)
        now = time.time()
        # Floppa's pet state: stats are derived from these timestamps, so nothing needs a background timer.
        self.pet = {"fed_at": now - 220, "happy_at": now - 120, "energy": 100.0, "energy_at": now,
                    "sleeping": False, "recent_pets": []}
        self.crt = True              # scanlines + vignette over the whole screen
        self.viewer_fx = True        # same effect, but over the VIEWER only
        self.theme = "green"
        self.history = []
        self.fs = {
            "/etc/motd": "ДОБРО ПОЖАЛОВАТЬ В СОВЕТ-OS v1.986\nСИСТЕМА ГОТОВА К РАБОТЕ. ВВЕДИТЕ 'help' ДЛЯ СПИСКА КОМАНД.",
            "/home/operator/readme.txt": "СОВЕТ-OS // ТЕРМИНАЛЬНЫЙ КОМПЛЕКС\nИспользуйте команду 'open <url>' для просмотра видео, Wikipedia и сайтов прямо внутри окна VIEWER.",
            "/home/operator/secrets.log": "[CLASSIFIED] ОБЪЕКТ 1986 // КОД ДОСТУПА: 1986 // СТАТУС: АКТИВЕН",
            "/var/log/kernel.log": "[0.0001] INIT: БЭСМ-1986 ядро загружено\n[0.0412] NETD: Шлюз связи инициализирован\n[0.1088] CRT: Люминофор P31 откалиброван"
        }

    def touch_activity(self):
        """Record real user activity without allowing background polling to reset idle time."""
        self.last_activity = time.monotonic()

    def check_idle(self):
        """Lock an unlocked workstation after the configured idle period."""
        if not self.locked and time.monotonic() - self.last_activity >= self.idle_timeout:
            self.locked = True
            return True
        return False

    def prompt(self):
        status = "ONLINE" if self.connected else "OFFLINE"
        if self.horny_mode:
            return f"[{status} 💕 HORNY] {self.user}@{self.host}:{self.cwd}$"
        return f"[{status}] {self.user}@{self.host}:{self.cwd}$"

    def get_telemetry(self):
        elapsed = int(time.time() - self.boot_time)
        if _LIB:
            ms = int(time.time() * 1000)
            cpu, mem = _LIB.sos_cpu(ms), _LIB.sos_mem(ms)
        else:
            cpu = 14 + (int(time.time() * 1.7) % 24)
            mem = 41 + (int(time.time() * 0.5) % 14)
        return {
            "cpu_load": cpu,
            "mem_load": mem,
            "uptime": elapsed,
            "connected": self.connected,
            "locked": self.locked,
            "language": self.language,
            "pet_sleeping": self.pet["sleeping"],
            "crt": self.crt,
            "viewer_fx": self.viewer_fx,
            "theme": self.theme,
            "girl_visible": self.girl_visible,
            "er_name": self.er_name,
            "host": self.host,
            "user": self.user
        }


    # ------------------------------------------------------------------ Floppa interactions
    FLOPPA_ACTS = {
        "pet": "pet", "stroke": "pet", "pat": "pet", "погладить": "pet", "гладить": "pet",
        "feed": "feed", "покормить": "feed", "кормить": "feed",
        "play": "play", "играть": "play", "поиграть": "play",
        "dance": "dance", "танец": "dance", "танцевать": "dance",
        "sleep": "sleep", "nap": "sleep", "спать": "sleep",
        "wake": "wake", "проснись": "wake", "разбудить": "wake",
        "mood": "mood", "status": "mood", "настроение": "mood",
    }
    FLOPPA_FOODS = {   # name -> (emoji, fullness gained, english, russian)
        "fish": ("🐟", 35, "fish", "рыбу"), "рыба": ("🐟", 35, "fish", "рыбу"), "рыбу": ("🐟", 35, "fish", "рыбу"),
        "milk": ("🥛", 20, "milk", "молоко"), "молоко": ("🥛", 20, "milk", "молоко"),
        "tea": ("☕", 10, "tea", "чай"), "чай": ("☕", 10, "tea", "чай"),
        "sausage": ("🌭", 40, "sausage", "колбасу"), "колбаса": ("🌭", 40, "sausage", "колбасу"), "колбасу": ("🌭", 40, "sausage", "колбасу"),
        "meat": ("🍖", 40, "meat", "мясо"), "мясо": ("🍖", 40, "meat", "мясо"),
    }

    def _l(self, ru, en):
        return en if self.language == "eng" else ru

    @staticmethod
    def _bar(value):
        filled = max(0, min(10, int(round(value / 10.0))))
        return "[" + "#" * filled + "." * (10 - filled) + "]"

    def _pet_stats(self, now=None):
        """Derive (fullness, happiness, energy) 0-100 from timestamps."""
        now = now or time.time()
        p = self.pet
        fullness = max(0.0, 100.0 - (now - p["fed_at"]) / 5.0)         # hungry after ~8 minutes
        happiness = max(0.0, 100.0 - (now - p["happy_at"]) / 6.0)       # lonely after ~10 minutes
        elapsed = now - p["energy_at"]
        energy = min(100.0, p["energy"] + elapsed / 3.0) if p["sleeping"] else max(0.0, p["energy"] - elapsed / 10.0)
        return fullness, happiness, energy

    def _pet_settle(self, now, *, fullness=None, happiness=None, energy=None):
        """Store the current derived stats back as new baselines (after an interaction changed them)."""
        f, h, e = self._pet_stats(now)
        p = self.pet
        f = min(100.0, max(0.0, f if fullness is None else fullness))
        h = min(100.0, max(0.0, h if happiness is None else happiness))
        e = min(100.0, max(0.0, e if energy is None else energy))
        p["fed_at"] = now - (100.0 - f) * 5.0
        p["happy_at"] = now - (100.0 - h) * 6.0
        p["energy"], p["energy_at"] = e, now

    def _floppa_act(self, sub, rest):
        act = self.FLOPPA_ACTS[sub]
        name, tag = self.er_name, "[" + self.er_name.upper() + "] "
        now = time.time()
        p = self.pet

        def reply(text, say=None, **extra):
            out = {"output": tag + text, "action": "floppa_act", "act": act, "say": say or text,
                   "er_name": name, "pet_sleeping": p["sleeping"]}
            out.update(extra)
            return out

        if not self.girl_visible:
            return {"output": self._l("Floppa скрыт. Включите его: floppa on", "Floppa is hidden. Bring Floppa back: floppa on"),
                    "action": None}
        fullness, happiness, energy = self._pet_stats(now)

        if act == "mood":
            if p["sleeping"]:
                mood = self._l("спит 💤", "sleeping 💤")
            elif fullness < 25:
                mood = self._l("голоден 🍖", "hungry 🍖")
            elif energy < 20:
                mood = self._l("устал", "tired")
            elif happiness < 25:
                mood = self._l("скучает", "bored")
            elif happiness > 75:
                mood = self._l("счастлив ♡", "happy ♡")
            else:
                mood = self._l("спокоен", "calm")
            text = self._l(
                f"Настроение: {mood}\n  Сытость:   {self._bar(fullness)} {int(fullness)}%\n"
                f"  Радость:   {self._bar(happiness)} {int(happiness)}%\n  Энергия:   {self._bar(energy)} {int(energy)}%",
                f"Mood: {mood}\n  Fullness:  {self._bar(fullness)} {int(fullness)}%\n"
                f"  Happiness: {self._bar(happiness)} {int(happiness)}%\n  Energy:    {self._bar(energy)} {int(energy)}%")
            say = self._l("Хочу есть! 🍖", "I am hungry! 🍖") if fullness < 25 else (
                self._l("Мяу~ всё хорошо!", "Meow~ all good!") if happiness >= 25 else self._l("Поиграй со мной...", "Play with me..."))
            return reply(text, say if not p["sleeping"] else "Zzz...")

        if act == "wake":
            if not p["sleeping"]:
                return reply(self._l("Floppa и так не спит.", "Floppa is already awake."), say=self._l("Я не сплю!", "I am awake!"))
            self._pet_settle(now)
            p["sleeping"] = False
            return reply(self._l("Floppa просыпается и потягивается.", "Floppa wakes up and stretches."),
                         say=self._l("Мррр... доброе утро! ★", "Mrrr... good morning! ★"), pet_sleeping=False)

        if act == "sleep":
            if p["sleeping"]:
                return reply(self._l("Floppa уже спит. Тссс.", "Floppa is already asleep. Shh."), say="Zzz...")
            self._pet_settle(now)
            p["sleeping"] = True
            p["energy_at"] = now
            return reply(self._l("Floppa сворачивается клубком и засыпает. 💤", "Floppa curls up and falls asleep. 💤"),
                         say="Zzz...", pet_sleeping=True)

        if act == "pet":
            p["recent_pets"] = [t for t in p["recent_pets"] if now - t < 20] + [now]
            self._pet_settle(now, happiness=happiness + 12)
            if p["sleeping"]:
                return reply(self._l("Floppa мурлычет во сне. 💤", "Floppa purrs in his sleep. 💤"), say="Prrr... zzz")
            if len(p["recent_pets"]) >= 5:
                p["recent_pets"] = []
                return reply(self._l("Столько ласки! Floppa в полном восторге и пускается в пляс!", "So much love! Floppa is overjoyed and starts dancing!"),
                             say=self._l("Мррр! Ещё! ♡", "Mrrr! More! ♡"), act="dance")
            line = random.choice([
                ("Floppa громко мурлычет. ♡", "Floppa purrs loudly. ♡", "Мррр~ ♡", "Mrrr~ ♡"),
                ("Floppa жмурится от удовольствия.", "Floppa squints happily.", "Ещё чуть-чуть! (◕ω◕)", "A little more! (◕ω◕)"),
                ("Floppa трётся о вашу руку.", "Floppa rubs against your hand.", "Ты хороший товарищ! ☆", "You are a good comrade! ☆"),
            ])
            return reply(self._l(line[0], line[1]), say=self._l(line[2], line[3]))

        if p["sleeping"]:    # feed / play / dance need him awake
            return reply(self._l("Floppa спит. Разбудите его: floppa wake", "Floppa is asleep. Wake him with: floppa wake"), say="Zzz...", act="mood")

        if act == "feed":
            key = (rest[0].lower() if rest else "fish")
            food = self.FLOPPA_FOODS.get(key)
            if not food:
                return reply(self._l("Floppa не знает такую еду. Попробуйте: fish, milk, tea, sausage, meat.",
                                     "Floppa does not know that food. Try: fish, milk, tea, sausage, meat."),
                             say=self._l("Что это? (・・?)", "What is that? (・・?)"), act="mood")
            emoji, gain, en, ru = food
            if fullness > 90:
                return reply(self._l("Floppa сыт и отворачивается от еды.", "Floppa is full and turns away from the food."),
                             say=self._l("Не хочу... пока. ♫", "Not now... maybe later. ♫"), act="mood")
            self._pet_settle(now, fullness=fullness + gain, happiness=happiness + 4)
            return reply(self._l(f"Floppa с аппетитом ест {ru}. {emoji}", f"Floppa happily eats the {en}. {emoji}"),
                         say=self._l("Ням-ням! Вкусно! ♡", "Nom nom! Delicious! ♡"), emoji=emoji)

        if act == "play":
            if energy < 15:
                return reply(self._l("Floppa слишком устал для игр. Пусть поспит: floppa sleep", "Floppa is too tired to play. Let him rest: floppa sleep"),
                             say=self._l("Я устал... (－ω－)", "I am tired... (－ω－)"), act="mood")
            self._pet_settle(now, happiness=happiness + 18, energy=energy - 12)
            return reply(self._l("Floppa гоняется за клубком по всему экрану! 🧶", "Floppa chases a ball of yarn around the screen! 🧶"),
                         say=self._l("Лови! Лови! 🧶", "Catch it! Catch it! 🧶"))

        if act == "dance":
            if energy < 10:
                return reply(self._l("У Floppa нет сил на танцы.", "Floppa has no energy left to dance."), say="(－ω－)", act="mood")
            self._pet_settle(now, happiness=happiness + 8, energy=energy - 6)
            return reply(self._l("Floppa танцует! ♫", "Floppa dances! ♫"), say=self._l("Танцуем, товарищ! ♫", "Let us dance, comrade! ♫"))
        return reply("?")

    def execute(self, raw_cmd):
        """Run a command and localize its visible response in the selected language."""
        result = self._execute(raw_cmd)
        if self.language == "eng":
            return self._translate_result(result, raw_cmd)
        return result

    def _translate_result(self, result, raw_cmd):
        if not isinstance(result, dict) or not isinstance(result.get("output"), str):
            return result
        if result.get("action") == "floppa_act":      # already produced in the selected language
            return result
        command = (raw_cmd or "").strip().split(" ", 1)[0].lower()
        args = (raw_cmd or "").strip().split()[1:]
        if command == "help":
            result["output"] = (
                "SOVIET-OS AVAILABLE COMMANDS:\n"
                " SYSTEM\n"
                "  sysinfo | ps | uptime | whoami | date | about\n"
                "  history [clear]  - Command history\n"
                "  lock | clear\n"
                " ACCOUNT (saved in this browser)\n"
                "  register <name> <password> | login <name> <password> | logout | account | passwd <old> <new>\n"
                " FILES\n"
                "  ls | pwd | cd <directory> | cat <file> | echo <text>\n"
                " NETWORK & VIEWER\n"
                "  browse [query] - Open the browser; accepts URLs, site names or search words\n"
                "  open <query>   - Same as browse\n"
                "  switch [1|2]   - Switch between the two VIEWER tabs\n"
                "  yt [channel]   - Search YouTube channels and browse their videos\n"
                "  msg            - Open local messenger (last 40 messages; clears on browser close)\n"
                "  msg clear      - Clear messenger history\n"
                "  music          - Open music collections in VIEWER\n"
                "  music kino | music molchat doma | music white night - Open a collection\n"
                "  neal           - Open neal.fun in VIEWER\n"
                "  bookmarks / bm / mb - Show bookmarks\n"
                "  connect | disconnect\n"
                " DISPLAY & LANGUAGE\n"
                "  lang_set eng | lang_set rus - Set interface language (Russian is default)\n"
                "  crt [on|off] | viewerfx [on|off] | theme <green|amber|ice|list>\n"
                "  horny [on|off] - Pink neon mode\n"
                " PIXEL CAT\n"
                "  floppa [on|off|toggle] - Show or hide Big Floppa\n"
                "  floppa chat | floppa ask <question> - Open Floppa AI / ask Gemini\n"
                "  floppa pet | feed [fish|milk|tea|sausage|meat] | play | dance | sleep | wake | mood\n"
                "                 - Look after Floppa (you can also click him to pet him)\n"
                "  floppy / anime / girl - Legacy aliases for floppa\n"
                "  salute | say <text> | setname <name>\n"
                " OTHER\n"
                "  calc [expression] | graph [f(x)] | roll [NdM] | fortune"
            )
        elif command == "connect":
            result["output"] = "[NETD] External network gateway CONNECTED."
        elif command == "disconnect":
            result["output"] = "[NETD] External network gateway DISCONNECTED."
        elif command == "switch":
            if result.get("action") == "switch_tab":
                tab = result.get("tab", 0)
                result["output"] = ("[VIEWER] Switching to tab {}.".format(tab) if tab else "[VIEWER] Switching to the other tab.")
            elif "Использование" in result["output"]:
                result["output"] = "Usage: switch [1|2]"
        elif command in ("msg", "messenger"):
            if result.get("action") == "open_messenger":
                result["output"] = "[MESSENGER] Opened. Keeps up to 40 messages for this browser session."
            elif result.get("action") == "close_messenger":
                result["output"] = "[MESSENGER] Closed. Messages remain until this browser tab is closed."
            elif result.get("action") == "clear_messenger":
                result["output"] = "[MESSENGER] Message history cleared."
        elif command in ("bookmarks", "bm", "mb"):
            result["output"] = "BOOKMARKS:\n  yt           - YouTube channels\n  browse       - Browser home page\n  wikipedia    - Wikipedia search\n  neal         - https://neal.fun"
        elif command in ("floppa", "floppy", "anime", "girl") and args and args[0].lower() in ("chat", "ai", "talk"):
            result["output"] = "[FLOPPA AI] Chat opened. Send Floppa a message."
        elif command in ("floppa", "floppy", "anime", "girl") and args and args[0].lower() == "ask":
            result["output"] = "[FLOPPA AI] Sending your question to Floppa..."
        elif command == "lock":
            result["output"] = "Workstation locked."
        elif command == "history" and args and args[0].lower() in ("clear", "-c", "0"):
            result["output"] = "[KGB-1986] Command history cleared (No Trace Mode)."
        elif command in ("open", "browse"):
            if "Нет связи" in result["output"]:
                result["output"] = "[NETWORK ERROR] Offline. Run 'connect' first."
            elif result.get("action") == "open_url":
                url = result.get("url", "")
                result["output"] = ("[VIEWER] Browser opened. Enter a URL, site name or search words."
                                    if command == "browse" and not args else "[VIEWER] Opening: " + url)
            elif command == "open":
                result["output"] = "Usage: open <address, site name or search words>"
        elif command == "yt":
            if "Нет связи" in result["output"]:
                result["output"] = "[NETWORK ERROR] Offline. Run 'connect' first."
            elif args:
                result["output"] = "[YOUTUBE] Searching channels: " + " ".join(args) + " → VIEWER."
            else:
                result["output"] = "[YOUTUBE] Channel directory opened in VIEWER. Select a channel to see its videos."
        elif command == "music":
            if "Нет связи" in result["output"] or "OFFLINE" in result["output"]:
                result["output"] = "[NETWORK ERROR] Offline. Run 'connect' first."
            else:
                requested_raw = " ".join(args).strip()
                requested = requested_raw.lower()
                group_names = {
                    "kino": "Kino", "кино": "Kino",
                    "molchat doma": "Molchat Doma", "molchat-doma": "Molchat Doma",
                    "molchatdoma": "Molchat Doma", "молчат дома": "Molchat Doma",
                    "white night": "White Night", "white-night": "White Night",
                    "белая ночь": "White Night", "белая": "White Night"
                }
                if requested in group_names:
                    result["output"] = "[MUSIC] Opening collection: " + group_names[requested] + " → VIEWER."
                elif requested_raw:
                    result["output"] = "[MUSIC] Opening music catalog and search: " + requested_raw + " → VIEWER."
                else:
                    result["output"] = "[MUSIC] Music collections opened in VIEWER: Kino, Molchat Doma, White Night."
        elif command == "neal":
            if "Нет связи" in result["output"]:
                result["output"] = "[NETWORK ERROR] Offline. Run 'connect' first."
            else:
                result["output"] = "[BOOKMARK] neal.fun → VIEWER: https://neal.fun/"
        elif command in ("floppa", "floppy", "anime", "girl"):
            state = "VISIBLE" if self.girl_visible else "HIDDEN"
            result["output"] = "[FLOPPA] Pixel-art Big Floppa is " + state + ". Use: floppa on / off / toggle."
        elif command == "theme":
            if args and args[0].lower() in ("green", "amber", "ice"):
                result["output"] = "[DISPLAY] Phosphor theme: " + self.theme + "."
            else:
                result["output"] = "Themes: green, amber, ice (current: {}). Example: theme amber".format(self.theme)
        elif command in ("crt", "viewerfx"):
            enabled = self.crt if command == "crt" else self.viewer_fx
            label = "CRT effect (whole screen)" if command == "crt" else "CRT effect over VIEWER"
            result["output"] = "[DISPLAY] {}: {}.".format(label, "ON" if enabled else "OFF")
        elif command == "date":
            result["output"] = time.strftime("%Y-%m-%d %H:%M:%S (server time)")
        elif command == "uptime":
            result["output"] = "System active: {} sec.".format(int(time.time() - self.boot_time))
        elif command == "about":
            result["output"] = (
                "      ★\n   SOVIET-OS v1.986 // FakeOS\n"
                "   Node: {}   Operator: {}\n"
                "   Theme: {}   CRT: {}   Floppa: {}"
            ).format(self.host, self.user, self.theme, "on" if self.crt else "off",
                     "visible" if self.girl_visible else "hidden")
        elif command == "fortune":
            fortunes = {
                "План пятилетки выполнен за четыре года! ★": "The five-year plan was completed in four years! ★",
                "Хороший оператор не перезагружает — он ждёт.": "A good operator does not reboot — they wait.",
                "Кто рано встаёт, тому БЭСМ даёт процессорное время.": "The early bird gets BESM processor time.",
                "Чай — основа любой вычислительной системы. ☕": "Tea is the foundation of every computing system. ☕",
                "Товарищ, твой код одобрен партией.": "Comrade, your code has been approved by the party.",
                "Нет такой ошибки, которую нельзя списать на ядро.": "There is no bug that cannot be blamed on the kernel.",
            }
            result["output"] = fortunes.get(result["output"], result["output"])
        elif command == "sysinfo":
            t = self.get_telemetry()
            result["output"] = (
                "OS:          SOVIET-OS / FakeOS v1.986\n"
                "Node:        {}\nOperator:    {}\nConnection:  {}\n"
                "CPU:         {}% [BESM-1986 4-CORE]\nMemory:      {}% [640K BASE / 4096K EXTENDED]\n"
                "Uptime:      {} sec."
            ).format(self.host, self.user, "CONNECTED (FakeNet)" if self.connected else "DISCONNECTED",
                     t["cpu_load"], t["mem_load"], t["uptime"])
        elif command not in ("echo", "whoami", "pwd", "ls", "ps", "roll", "calc", "graph", "clear", "register", "login", "logout", "account", "passwd", "cd", "cat", "setname", "salute", "say") and result["output"].startswith("soviet_sh:"):
            result["output"] = "soviet_sh: command not found: {} (type 'help')".format(command)
        return result

    def _execute(self, raw_cmd):
        cmd_str = (raw_cmd or "").strip()
        if not cmd_str:
            return {"output": "", "action": None}
        self.history.append(cmd_str)
        parts = cmd_str.split()
        cmd = parts[0].lower()
        args = parts[1:]

        if cmd == "lang_set":
            if not args:
                current = "English" if self.language == "eng" else "русский"
                usage = "Usage: lang_set eng | lang_set rus" if self.language == "eng" else "Использование: lang_set eng | lang_set rus"
                return {"output": ("Interface language: " + current + ". " + usage) if self.language == "eng" else ("Язык интерфейса: " + current + ". " + usage), "action": None}
            choice = args[0].lower()
            if choice not in ("eng", "rus"):
                return {"output": "Usage: lang_set eng | lang_set rus" if self.language == "eng" else "Использование: lang_set eng | lang_set rus", "action": None}
            self.language = choice
            return {"output": "[LANG] Interface language set to English." if choice == "eng" else "[ЯЗЫК] Язык интерфейса установлен: русский.", "action": "language", "language": self.language}
        elif cmd == "help":
            help_text = (
                "ДОСТУПНЫЕ КОМАНДЫ СОВЕТ-OS:\n"
                " СИСТЕМА\n"
                "  sysinfo | ps | uptime | whoami | date | about\n"
                "  history [clear]  - История команд\n"
                "  lock | clear\n"
                " УЧЁТНАЯ ЗАПИСЬ (хранится в этом браузере)\n"
                "  register <имя> <пароль> | login <имя> <пароль> | logout | account | passwd <старый> <новый>\n"
                " ФАЙЛЫ\n"
                "  ls | pwd | cd <каталог> | cat <файл> | echo <текст>\n"
                " СЕТЬ И VIEWER\n"
                "  lang_set eng | lang_set rus - Изменить язык (по умолчанию русский)\n"
                "  browse           - Браузер: адрес, название сайта или слова для поиска (без https://)\n"
                "  browse <что угодно> - Например: browse wikipedia | browse example.com | browse борщ рецепт\n"
                "  open <текст>     - То же, что browse\n"
                "  switch [1|2]     - Переключить одну из двух вкладок VIEWER\n"
                "  msg              - Открыть локальный мессенджер (40 сообщений; очистка при закрытии браузера)\n"
                "  msg clear        - Очистить историю мессенджера\n"
                "  yt               - Список каналов YouTube → выбери канал → список видео\n"
                "  yt <название>    - Открыть канал или найти его по названию\n"
                "  music            - Открыть музыкальные подборки в VIEWER\n"
                "  music kino | music molchat doma | music white night - Открыть подборку\n"
                "  neal             - Открыть neal.fun в VIEWER\n"
                "  bookmarks        - Список закладок\n"
                "  connect | disconnect\n"
                "  lang_set eng | lang_set rus - Изменить язык (по умолчанию русский)\n"
                " ЭКРАН\n"
                "  crt [on|off]     - ЭЛТ-эффект (линии + виньетка) на всём экране\n"
                "  viewerfx [on|off]- ЭЛТ-эффект только поверх VIEWER\n"
                "  theme <green|amber|ice|list> - Цвет люминофора\n"
                "  horny [on|off]   - Розовый неон, Floppa смущается\n"
                " ПИКСЕЛЬНЫЙ КОТ\n"
                "  floppa [on|off|toggle] - Показать/скрыть пиксельного Floppa\n"
                "  floppa pet | feed [fish|milk|tea|sausage|meat] | play | dance | sleep | wake | mood\n"
                "                   - Забота о Floppa (можно и кликнуть по ней, чтобы погладить)\n"                "  floppy / anime / girl - Старые псевдонимы команды floppa\n"
                "  salute | say <текст> | setname <имя>\n"
                " РАЗНОЕ\n"
                "  calc             - Открыть калькулятор в VIEWER\n"
                "  calc <выражение> - Посчитать прямо в терминале\n"
                "  graph [f(x)]     - Графический режим: graph sin(x); x^2/4 (до 3 функций)\n"
                "  roll [NdM] | fortune"
            )
            return {"output": help_text, "action": None}
        elif cmd == "sysinfo":
            t = self.get_telemetry()
            return {
                "output": (
                    f"ОС:         СОВЕТ-OS / FakeOS v1.986\n"
                    f"Узел:       {self.host}\n"
                    f"Оператор:   {self.user}\n"
                    f"Связь:      {'ПОДКЛЮЧЕНО (FakeNet)' if self.connected else 'ОТКЛЮЧЕНО'}\n"
                    f"ЦП (CPU):   {t['cpu_load']}% [БЭСМ-1986 4-ЯДЕРНЫЙ]\n"
                    f"Память:     {t['mem_load']}% [640K ОСНОВНАЯ / 4096K РАСШ.]\n"
                    f"Аптайм:     {t['uptime']} сек."
                ),
                "action": None
            }
        elif cmd == "ps":
            net_state = "[online]" if self.connected else "[offline]"
            return {
                "output": (
                    "  PID TTY          TIME CMD\n"
                    "    1 tty0     00:00:01 init_1986\n"
                    "   14 tty0     00:00:00 soviet_sh\n"
                    f"   27 tty0     00:00:02 netd_proxy {net_state}\n"
                    "   42 tty0     00:00:01 crt_phosphor_drv"
                ),
                "action": None
            }
        elif cmd == "ls":
            items = set()
            for path in self.fs:
                d, _, name = path.rpartition("/")
                if (d or "/") == self.cwd:
                    items.add(name)
            for d in self.DIRS:
                parent, _, name = d.rpartition("/")
                if d != "/" and (parent or "/") == self.cwd:
                    items.add(name + "/")
            return {"output": "  ".join(sorted(items)) or "(пусто)", "action": None}
        elif cmd == "pwd":
            return {"output": self.cwd, "action": None}
        elif cmd == "cd":
            target = args[0] if args else "/home/operator"
            if target == "..":
                target = self.cwd.rsplit("/", 1)[0] or "/"
            elif not target.startswith("/"):
                target = (self.cwd.rstrip("/") + "/" + target)
            target = target.rstrip("/") or "/"
            if target in self.DIRS:
                self.cwd = target
                return {"output": "", "action": None}
            return {"output": f"cd: {args[0] if args else target}: Нет такого каталога", "action": None}
        elif cmd == "cat":
            if not args:
                return {"output": "Ошибка: укажите имя файла (например: cat readme.txt)", "action": None}
            target = args[0]
            if not target.startswith("/"):
                target = f"{self.cwd}/{target}"
            if target in self.fs:
                return {"output": self.fs[target], "action": None}
            return {"output": f"cat: {args[0]}: Файл не найден", "action": None}
        elif cmd == "whoami":
            return {"output": self.user, "action": None}
        elif cmd == "uptime":
            elapsed = int(time.time() - self.boot_time)
            return {"output": f"Система активна: {elapsed} сек.", "action": None}
        elif cmd == "history":
            if args and args[0].lower() in ["clear", "-c", "0"]:
                self.history = []
                return {"output": "[КГБ-1986] История команд полностью очищена (No Trace Mode).", "action": None}
            lines = [f" {i+1:2d}  {h}" for i, h in enumerate(self.history[-15:])]
            return {"output": "\n".join(lines), "action": None}
        elif cmd == "connect":
            self.connected = True
            return {"output": "[NETD] Внешний шлюз связи ПОДКЛЮЧЕН.", "action": None}
        elif cmd == "disconnect":
            self.connected = False
            return {"output": "[NETD] Внешний шлюз связи ОТКЛЮЧЕН.", "action": None}
        elif cmd == "lock":
            self.locked = True
            return {"output": "Терминал заблокирован.", "action": "lock"}
        elif cmd == "clear":
            return {"output": "", "action": "clear"}
        elif cmd == "switch":
            if not args:
                return {"output": "Переключаю вкладку VIEWER.", "action": "switch_tab", "tab": 0}
            if args[0] not in ("1", "2"):
                return {"output": "Использование: switch [1|2]", "action": None}
            return {"output": "Переключаю вкладку VIEWER: {}.".format(args[0]), "action": "switch_tab", "tab": int(args[0])}
        elif cmd in ("msg", "messenger"):
            sub = args[0].lower() if args else "open"
            if sub in ("clear", "wipe", "reset"):
                return {"output": "История мессенджера очищена.", "action": "clear_messenger"}
            if sub in ("close", "hide"):
                return {"output": "Мессенджер закрыт. История сохранится до закрытия вкладки браузера.", "action": "close_messenger"}
            return {"output": "Локальный мессенджер открыт. Хранится до 40 сообщений в текущем сеансе браузера.", "action": "open_messenger"}
        elif cmd in ("open", "browse"):
            # Keep the entire remainder: search terms may contain spaces.
            remainder = re.sub(r"^\S+\s*", "", cmd_str, count=1).strip()
            if not self.connected:
                return {"output": "[ОШИБКА СЕТИ] Нет связи. Выполните команду 'connect'.", "action": None}
            if not remainder:
                if cmd == "browse":
                    return {"output": "[VIEWER] Браузер открыт. Введите адрес, название сайта или слова для поиска — полный URL не нужен.",
                            "action": "open_url", "url": HOME_URL}
                return {"output": "Использование: open <адрес, сайт или слова для поиска>", "action": None}
            url = resolve_browser_input(remainder)
            return {"output": f"[VIEWER] Открываю: {url}", "action": "open_url", "url": url}
        elif cmd == "horny":
            if args and args[0].lower() in ["off", "0", "false"]:
                self.horny_mode = False
                self.outfit_state = "standard"
            elif args and args[0].lower() in ["on", "1", "true"]:
                self.horny_mode = True
                self.outfit_state = "blush"
            else:
                self.horny_mode = not self.horny_mode
                self.outfit_state = "blush" if self.horny_mode else "standard"
            
            # Helper name requested: helpername=soviet_outfit_modulator
            helper_name = "soviet_outfit_modulator"
            mode_state = "ВКЛЮЧЕН (💕 СТРАСТЬ И НЕОН)" if self.horny_mode else "ВЫКЛЮЧЕН"
            outfit_msg = " [ХЕЛПЕР soviet_outfit_modulator: Floppa смущается и краснеет, розовый неон включён]" if self.horny_mode else " [ХЕЛПЕР soviet_outfit_modulator: стандартная гост-униформа]"
            action_type = "horny_on" if self.horny_mode else "horny_off"
            return {
                "output": f"[КГБ-1986] Режим 'HORNY MODE' {mode_state}.{outfit_msg}",
                "action": action_type,
                "horny": self.horny_mode,
                "outfit": self.outfit_state
            }
        elif cmd == "setname":
            if not args:
                return {"output": f"[ХЕЛПЕР floppa_name_configurator] Текущее имя пиксельного кота: {self.er_name}. Использование: setname <новое_имя>", "action": None}
            new_n = " ".join(args)
            self.er_name = new_n
            return {
                "output": f"[ХЕЛПЕР floppa_name_configurator] Имя пиксельного кота успешно изменено на: {self.er_name} 💕",
                "action": "update_er_name",
                "er_name": self.er_name
            }
        elif cmd == "salute":
            return {
                "output": f"[{self.er_name.upper()}] Служу Советскому Союзу! ★",
                "action": "er_salute",
                "er_name": self.er_name
            }
        elif cmd in ("floppa", "floppy", "anime", "girl"):
            if args and args[0].lower() in self.FLOPPA_ACTS:
                return self._floppa_act(args[0].lower(), args[1:])
            if args and args[0].lower() in ("chat", "ai", "talk"):
                return {"output": "[FLOPPA AI] Чат открыт. Напишите Floppa сообщение." , "action": "open_floppa_chat"}
            if args and args[0].lower() == "ask":
                prompt = re.sub(r"^\S+\s+\S+\s*", "", cmd_str, count=1).strip()
                if not prompt:
                    return {"output": "Использование: floppa ask <вопрос> или floppa chat", "action": "open_floppa_chat"}
                return {"output": "[FLOPPA AI] Отправляю вопрос Floppa...", "action": "floppa_ask", "prompt": prompt[:1200]}
            if args:
                sub = args[0].lower()
                if sub in ["off", "0", "false", "hide"]:
                    self.girl_visible = False
                elif sub in ["on", "1", "true", "show"]:
                    self.girl_visible = True
                elif sub == "toggle":
                    self.girl_visible = not self.girl_visible
            
            state_str = "ВИДИМ" if self.girl_visible else "СКРЫТ"
            return {
                "output": f"[{self.er_name.upper()}] Пиксельный Floppa: {state_str}. (Использование: floppa on / floppa off / floppa toggle; floppy/anime/girl тоже работают)",
                "action": "girl_visibility",
                "girl_visible": self.girl_visible,
                "er_name": self.er_name
            }
        elif cmd == "date":
            return {"output": time.strftime("%Y-%m-%d %H:%M:%S (время сервера)"), "action": None}
        elif cmd == "echo":
            return {"output": " ".join(args), "action": None}
        elif cmd == "about":
            return {"output": (
                "      ★\n"
                "   СОВЕТ-OS v1.986 // FakeOS\n"
                f"   Узел: {self.host}   Оператор: {self.user}\n"
                f"   Тема: {self.theme}   ЭЛТ: {'вкл' if self.crt else 'выкл'}   Floppa: {'виден' if self.girl_visible else 'скрыт'}"
            ), "action": None}
        elif cmd == "calc":
            if not args:
                return {"output": "[ВЫЧИСЛИТЕЛЬ] Калькулятор открыт в VIEWER. Быстро в строке: calc 2+2*(3-1). График: graph sin(x)",
                        "action": "open_url", "url": CALC_URL}
            try:
                return {"output": str(_safe_calc(" ".join(args))), "action": None}
            except Exception as exc:
                return {"output": f"calc: ошибка ({exc})", "action": None}
        elif cmd in ("graph", "plot", "gfx"):
            remainder = re.sub(r"^\S+\s*", "", cmd_str, count=1).strip()
            url = CALC_URL + "?mode=graph"
            if remainder:
                url += "&f=" + urllib.parse.quote(remainder)
            hint = f" y = {remainder}" if remainder else ""
            return {"output": f"[ВЫЧИСЛИТЕЛЬ] Графический режим открыт в VIEWER.{hint}\n"
                              "Несколько функций через ';' (до 3). Мышь: сдвиг, колесо — масштаб.",
                    "action": "open_url", "url": url}
        elif cmd == "roll":
            n, sides = 1, 6
            if args:
                m = re.match(r"^(\d{0,2})d?(\d{1,4})$", args[0].lower())
                if m:
                    n = int(m.group(1) or 1) or 1
                    sides = max(2, int(m.group(2)))
            rolls = [random.randint(1, sides) for _ in range(n)]
            return {"output": f"{n}d{sides}: {' + '.join(map(str, rolls))} = {sum(rolls)}", "action": None}
        elif cmd == "fortune":
            return {"output": random.choice(self.FORTUNES), "action": None}
        elif cmd in ("crt", "viewerfx"):
            attr = "crt" if cmd == "crt" else "viewer_fx"
            arg = args[0].lower() if args else "toggle"
            if arg in ("on", "1", "true"):
                setattr(self, attr, True)
            elif arg in ("off", "0", "false"):
                setattr(self, attr, False)
            else:
                setattr(self, attr, not getattr(self, attr))
            label = "ЭЛТ-эффект (весь экран)" if cmd == "crt" else "ЭЛТ-эффект поверх VIEWER"
            return {"output": f"[ЭКРАН] {label}: {'ВКЛЮЧЁН' if getattr(self, attr) else 'ВЫКЛЮЧЕН'}.", "action": "fx"}
        elif cmd == "theme":
            themes = ("green", "amber", "ice")
            arg = args[0].lower() if args else "list"
            if arg in themes:
                self.theme = arg
                return {"output": f"[ЭКРАН] Люминофор: {arg}.", "action": "fx"}
            return {"output": "Темы: " + ", ".join(themes) + f"  (сейчас: {self.theme}). Пример: theme amber", "action": None}
        elif cmd in ("bookmarks", "bm", "mb"):
            return {"output": "ЗАКЛАДКИ:\n  yt           - Каналы YouTube\n  browse       - Браузер (главная страница)\n  wikipedia    - Поиск Wikipedia\n  neal         - https://neal.fun", "action": None}
        elif cmd == "yt":
            if not self.connected:
                return {"output": "[ОШИБКА СЕТИ] Нет связи. Выполните команду 'connect'.", "action": None}
            query = re.sub(r"^\S+\s*", "", cmd_str, count=1).strip()
            names = " · ".join(c["title"] for c in FEATURED_CHANNELS)
            if not query:
                return {"output": "[YOUTUBE] Каналы: " + names + "\nВыберите канал в VIEWER — откроется список его видео. Другой канал: yt <название>.",
                        "action": "open_url", "url": YT_DIRECTORY_URL}
            low = query.lower()
            matches = [c for c in FEATURED_CHANNELS if low in c["title"].lower()]
            if len(matches) == 1:
                c = matches[0]
                target = ("&channel=" + c["id"]) if c.get("id") else ("&q=" + urllib.parse.quote(c.get("query") or c["title"]))
                return {"output": f"[YOUTUBE] {c['title']} → VIEWER.",
                        "action": "open_url", "url": YT_DIRECTORY_URL + target}
            return {"output": f"[YOUTUBE] Поиск каналов «{query}» → VIEWER.",
                    "action": "open_url", "url": YT_DIRECTORY_URL + "&q=" + urllib.parse.quote(query)}
        elif cmd == "music":
            if not self.connected:
                return {"output": "[ОШИБКА СЕТИ] Нет связи. Выполните команду 'connect'.", "action": None}
            group_aliases = {
                "kino": "kino", "кино": "kino",
                "molchat doma": "molchat-doma", "molchat-doma": "molchat-doma",
                "molchatdoma": "molchat-doma", "молчат дома": "molchat-doma",
                "white night": "white-night", "white-night": "white-night",
                "белая ночь": "white-night", "белая": "white-night"
            }
            requested = " ".join(args).strip().lower()
            group_id = group_aliases.get(requested, "")
            music_url = YT_DIRECTORY_URL + "&tab=playlists"
            if group_id:
                music_url += "&group=" + urllib.parse.quote(group_id)
                label = {"kino": "КИНО", "molchat-doma": "MOLCHAT DOMA", "white-night": "WHITE NIGHT / БЕЛАЯ НОЧЬ"}[group_id]
                output = "[MUSIC] Открываю подборку: " + label + " → VIEWER."
            elif requested:
                output = "[MUSIC] Открываю музыкальный каталог и поиск: " + " ".join(args) + " → VIEWER."
                music_url += "&q=" + urllib.parse.quote(" ".join(args))
            else:
                output = "[MUSIC] Музыкальные подборки открыты в VIEWER: Kino, Molchat Doma, White Night."
            return {"output": output, "action": "open_url", "url": music_url}
        elif cmd == "neal":
            if not self.connected:
                return {"output": "[ОШИБКА СЕТИ] Нет связи. Выполните команду 'connect'.", "action": None}
            return {"output": "[ЗАКЛАДКА] neal.fun → VIEWER: https://neal.fun/", "action": "open_url", "url": "https://neal.fun/"}
        elif cmd == "say":
            if not args:
                return {"output": "Использование: say <текст>", "action": None}
            if not self.girl_visible:
                return {"output": "Floppa скрыт. Включите его: floppa on", "action": None}
            text = " ".join(args)[:120]
            return {"output": f"[{self.er_name.upper()}] {text}", "action": "er_say", "text": text}
        else:
            return {"output": f"soviet_sh: команда не найдена: {cmd} (введите 'help')", "action": None}
