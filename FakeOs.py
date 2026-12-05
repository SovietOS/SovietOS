import ctypes
import os
import time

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

class FakeOS:
    def __init__(self):
        self.boot_time = time.time()
        self.host = "СОВЕТ-1986"
        self.user = "operator"
        self.cwd = "/home/operator"
        self.connected = True
        self.locked = True
        self.horny_mode = False
        self.outfit_state = "standard" # standard or blush (flustered)
        self.er_name = "Эр-чан"
        self.girl_visible = True
        self.history = []
        self.fs = {
            "/etc/motd": "ДОБРО ПОЖАЛОВАТЬ В СОВЕТ-OS v1.986\nСИСТЕМА ГОТОВА К РАБОТЕ. ВВЕДИТЕ 'help' ДЛЯ СПИСКА КОМАНД.",
            "/home/operator/readme.txt": "СОВЕТ-OS // ТЕРМИНАЛЬНЫЙ КОМПЛЕКС\nИспользуйте команду 'open <url>' для просмотра видео, Wikipedia и сайтов прямо внутри окна VIEWER.",
            "/home/operator/secrets.log": "[CLASSIFIED] ОБЪЕКТ 1986 // КОД ДОСТУПА: 1986 // СТАТУС: АКТИВЕН",
            "/var/log/kernel.log": "[0.0001] INIT: БЭСМ-1986 ядро загружено\n[0.0412] NETD: Шлюз связи инициализирован\n[0.1088] CRT: Люминофор P31 откалиброван"
        }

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
            "host": self.host,
            "user": self.user
        }

    def execute(self, raw_cmd):
        cmd_str = (raw_cmd or "").strip()
        if not cmd_str:
            return {"output": "", "action": None}
        self.history.append(cmd_str)
        parts = cmd_str.split()
        cmd = parts[0].lower()
        args = parts[1:]

        if cmd == "help":
            help_text = (
                "ДОСТУПНЫЕ КОМАНДЫ СОВЕТ-OS:\n"
                "  sysinfo          - Телеметрия ЦП, памяти и системы\n"
                "  ps               - Активные процессы ядра\n"
                "  ls               - Список файлов в текущем каталоге\n"
                "  cat <файл>       - Прочитать содержимое файла\n"
                "  open <url>       - Открыть видео, Wikipedia или сайт ВНУТРИ окна VIEWER\n"
                "  connect          - Подключить внешний шлюз связи\n"
                "  disconnect       - Отключить внешний шлюз связи\n"
                "  whoami           - Текущий оператор\n"
                "  uptime           - Время непрерывной работы\n"
                "  history          - История команд\n"
                "  lock             - Заблокировать терминал\n"
                "  horny            - Включить/выключить 'HORNY MODE' (розовый неон, Эр-чан смущается)\n"
                "  anime [on|off]   - Показать/скрыть аниме-помощницу (ER-chan)\n"
                "  salute           - Эр-чан отдаёт честь\n"
                "  setname <имя>    - Настроить имя аниме-помощницы (helpername=er_name_configurator)\n"
                "  clear            - Очистить экран терминала"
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
            items = []
            for path in sorted(self.fs.keys()):
                if path.startswith(self.cwd):
                    items.append(path.split("/")[-1])
            items.extend(["/etc/motd", "/var/log/kernel.log"])
            return {"output": "  ".join(items), "action": None}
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
        elif cmd == "open":
            if not args:
                return {"output": "Ошибка: укажите URL (например: open https://www.youtube.com/watch?v=dQw4w9WgXcQ)", "action": None}
            if not self.connected:
                return {"output": "[ОШИБКА СЕТИ] Нет связи. Выполните команду 'connect'.", "action": None}
            url = args[0]
            if not url.startswith("http://") and not url.startswith("https://"):
                url = "https://" + url
            return {"output": f"[VIEWER] Внутренний поток запущен: {url}", "action": "open_url", "url": url}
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
            outfit_msg = " [ХЕЛПЕР soviet_outfit_modulator: Эр-чан смущена и краснеет, розовый неон включён]" if self.horny_mode else " [ХЕЛПЕР soviet_outfit_modulator: стандартная гост-униформа]"
            action_type = "horny_on" if self.horny_mode else "horny_off"
            return {
                "output": f"[КГБ-1986] Режим 'HORNY MODE' {mode_state}.{outfit_msg}",
                "action": action_type,
                "horny": self.horny_mode,
                "outfit": self.outfit_state
            }
        elif cmd == "setname":
            if not args:
                return {"output": f"[ХЕЛПЕР er_name_configurator] Текущее имя аниме-помощницы: {self.er_name}. Использование: setname <новое_имя>", "action": None}
            new_n = " ".join(args)
            self.er_name = new_n
            return {
                "output": f"[ХЕЛПЕР er_name_configurator] Имя аниме-помощницы успешно изменено на: {self.er_name} 💕",
                "action": "update_er_name",
                "er_name": self.er_name
            }
        elif cmd == "salute":
            return {
                "output": f"[{self.er_name.upper()}] Служу Советскому Союзу! ★",
                "action": "er_salute",
                "er_name": self.er_name
            }
        elif cmd == "anime" or cmd == "girl":
            if args:
                sub = args[0].lower()
                if sub in ["off", "0", "false", "hide"]:
                    self.girl_visible = False
                elif sub in ["on", "1", "true", "show"]:
                    self.girl_visible = True
                elif sub == "toggle":
                    self.girl_visible = not self.girl_visible
            
            state_str = "ВИДИМА" if self.girl_visible else "СКРЫТА"
            return {
                "output": f"[{self.er_name.upper()}] Аниме-помощница [40x48 Bit Sprite]: {state_str}. (Использование: girl on / girl off / girl toggle)",
                "action": "girl_visibility",
                "girl_visible": self.girl_visible,
                "er_name": self.er_name
            }
        else:
            return {"output": f"soviet_sh: команда не найдена: {cmd} (введите 'help')", "action": None}
