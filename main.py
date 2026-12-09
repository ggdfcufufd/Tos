#!/usr/bin/env python3
"""TOS: учебная терминальная ОС с рабочим столом.

Режим запуска (терминал или рабочий стол) и другие параметры
меняются командой `settings` и сохраняются в ~/.tos/config.json.
"""
import curses
import datetime
import importlib.util
import json
import locale
import os
import shlex
import shutil
import subprocess
import sys
import textwrap
import webbrowser
from pathlib import Path

HOME_DIR = Path(os.environ.get("TOS_HOME", str(Path.home() / ".tos")))
CONFIG_FILE = HOME_DIR / "config.json"
DEFAULTS = {
    "user": "user",
    "boot_mode": "terminal",   # "terminal" или "desktop"
    "theme": "green",          # green / amber / white
    "autostart": True,
    "steam_user": "",
    "desktop_variant": "builtin",  # "builtin" или "file"
    "desktop_file": "",            # пусто = ~/.tos/desktop.tosl
}
THEMES = {"green": curses.COLOR_GREEN, "amber": curses.COLOR_YELLOW, "white": curses.COLOR_WHITE}
ACCENT = 0  # цветовой атрибут текущей темы, задаётся в init_ui()

HELP = """Команды:
  help            список команд
  pwd             текущая папка
  ls [путь]       список файлов
  cd <путь>       сменить папку
  cat <файл>      показать файл
  echo <текст>    вывести текст
  date            дата и время
  clear           очистить экран
  settings        открыть настройки
  desktop         перейти на рабочий стол
  reboot          перезагрузка
  poweroff        выключение (также exit)"""


# ---------- конфиг ----------

def load_config():
    HOME_DIR.mkdir(parents=True, exist_ok=True)
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    HOME_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------- общие функции curses ----------

def init_ui(scr, cfg):
    global ACCENT
    if curses.has_colors():
        curses.start_color()
        try:
            curses.use_default_colors()
            bg = -1
        except curses.error:
            bg = curses.COLOR_BLACK
        curses.init_pair(1, THEMES.get(cfg["theme"], curses.COLOR_GREEN), bg)
        ACCENT = curses.color_pair(1)
    curses.curs_set(0)
    scr.keypad(True)


def put(scr, y, x, text, attr=0):
    h, w = scr.getmaxyx()
    if 0 <= y < h and 0 <= x < w - 1:
        try:
            scr.addnstr(y, x, text, w - x - 1, attr)
        except curses.error:
            pass


def draw_box(scr, y, x, h, w, attr):
    put(scr, y, x, "┌" + "─" * (w - 2) + "┐", attr)
    for j in range(1, h - 1):
        put(scr, y + j, x, "│" + " " * (w - 2) + "│", attr)
    put(scr, y + h - 1, x, "└" + "─" * (w - 2) + "┘", attr)


def ask(scr, prompt):
    """Строка ввода внизу экрана."""
    h, _ = scr.getmaxyx()
    scr.move(h - 1, 0)
    scr.clrtoeol()
    put(scr, h - 1, 2, prompt, ACCENT)
    curses.echo()
    curses.curs_set(1)
    try:
        raw = scr.getstr(h - 1, 2 + len(prompt), 40)
    finally:
        curses.noecho()
        curses.curs_set(0)
    return raw.decode("utf-8", "ignore").strip()


# ---------- терминал ----------

def run_terminal(cfg):
    """Возвращает действие: 'desktop', 'reboot' или 'poweroff'."""
    cwd = Path.home()
    print("TOS. Введите 'help' для списка команд, 'desktop' для рабочего стола.")
    while True:
        try:
            line = input(f"{cfg['user']}@tos:{cwd}$ ").strip()
        except EOFError:
            return "poweroff"
        except KeyboardInterrupt:
            print()
            continue
        if not line:
            continue
        try:
            cmd, *args = shlex.split(line)
        except ValueError as e:
            print("Ошибка разбора:", e)
            continue

        if cmd == "help":
            print(HELP)
        elif cmd == "pwd":
            print(cwd)
        elif cmd == "ls":
            target = cwd / os.path.expanduser(args[0]) if args else cwd
            try:
                names = sorted(p.name + ("/" if p.is_dir() else "") for p in target.iterdir())
                print("  ".join(names) or "(пусто)")
            except OSError as e:
                print(f"ls: {e.strerror}")
        elif cmd == "cd":
            target = (cwd / os.path.expanduser(args[0])).resolve() if args else Path.home()
            if target.is_dir():
                cwd = target
            else:
                print(f"cd: нет такой папки: {args[0] if args else ''}")
        elif cmd == "cat":
            if not args:
                print("cat: укажите файл")
                continue
            try:
                print((cwd / args[0]).read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError) as e:
                print(f"cat: {e}")
        elif cmd == "echo":
            print(" ".join(args))
        elif cmd == "date":
            print(datetime.datetime.now().strftime("%d.%m.%Y %H:%M:%S"))
        elif cmd == "clear":
            print("\033[2J\033[H", end="")
        elif cmd == "settings":
            curses.wrapper(settings_menu, cfg)
        elif cmd == "desktop":
            return "desktop"
        elif cmd == "reboot":
            return "reboot"
        elif cmd in ("poweroff", "exit"):
            return "poweroff"
        else:
            print(f"{cmd}: команда не найдена. Введите 'help'.")


# ---------- настройки (стиль BIOS Setup) ----------

BIOS_BODY, BIOS_HEAD, BIOS_SEL, BIOS_BAR = 11, 12, 13, 14

BIOS_ITEMS = [
    ("boot_mode", "Режим загрузки",
     "Что открывается сразу после старта системы: терминал или рабочий стол. "
     "Меняется клавишами Enter."),
    ("user", "Имя пользователя",
     "Имя, которое показывается в приглашении терминала (user@tos)."),
    ("theme", "Цветовая тема",
     "Цвет текста в терминале и на рабочем столе: green, amber или white. "
     "Для этого экрана цвета фиксированы."),
    ("autostart", "Автозапуск TOS",
     "Запускать TOS автоматически на первом виртуальном терминале после загрузки."),
    ("steam_user", "Аккаунт Steam",
     "Логин для Big Picture. Интеграция со Steam пока заглушка, пароль не сохраняется."),
    ("desktop_variant", "Настройки визуализации",
     "Встроенный: тестовый рабочий стол TOS. Из файла: плитки берутся из файла "
     "в синтаксисе TOSL, путь к которому указан ниже."),
    ("desktop_file", "Файл визуализации",
     "Путь к .tosl-файлу. Пусто = ~/.tos/desktop.tosl. Файл с ошибкой не принимается."),
]


def bios_colors():
    if curses.has_colors():
        curses.start_color()
        curses.init_pair(BIOS_BODY, curses.COLOR_WHITE, curses.COLOR_BLUE)
        curses.init_pair(BIOS_HEAD, curses.COLOR_YELLOW, curses.COLOR_BLUE)
        curses.init_pair(BIOS_SEL, curses.COLOR_BLACK, curses.COLOR_CYAN)
        curses.init_pair(BIOS_BAR, curses.COLOR_BLACK, curses.COLOR_WHITE)


def bios_value(cfg, key):
    if key == "boot_mode":
        return "Рабочий стол" if cfg[key] == "desktop" else "Терминал"
    if key == "autostart":
        return "Вкл" if cfg[key] else "Выкл"
    if key == "desktop_variant":
        return "Из файла" if cfg[key] == "file" else "Встроенный"
    if key == "desktop_file":
        return cfg[key] or "~/.tos/desktop.py"
    return cfg[key] or "не задано"


def bios_edit(scr, cfg, key):
    """Меняет параметр. Возвращает текст ошибки или None."""
    if key == "boot_mode":
        cfg[key] = "terminal" if cfg[key] == "desktop" else "desktop"
    elif key == "theme":
        names = list(THEMES)
        cfg[key] = names[(names.index(cfg[key]) + 1) % len(names)]
    elif key == "autostart":
        cfg[key] = not cfg[key]
    elif key == "desktop_variant":
        new = "builtin" if cfg[key] == "file" else "file"
        if new == "file":
            try:
                load_tosl(layout_path(cfg))
            except LayoutError as e:
                return f"Не принято: {e}"
        cfg[key] = new
    elif key == "desktop_file":
        value = ask(scr, "Путь к .tosl-файлу: ")
        if value:
            candidate = dict(cfg, desktop_file=value)
            try:
                load_tosl(layout_path(candidate))
            except LayoutError as e:
                return f"Не принято: {e}"
            cfg[key] = value
    elif key in ("user", "steam_user"):
        value = ask(scr, "Новое значение: ")
        if value:
            cfg[key] = value
    return None


def settings_menu(scr, cfg):
    bios_colors()
    curses.curs_set(0)
    scr.keypad(True)
    snapshot = dict(cfg)
    body = curses.color_pair(BIOS_BODY)
    sel = 0
    message = None
    while True:
        h, w = scr.getmaxyx()
        scr.erase()
        scr.bkgd(" ", body)
        if h < 16 or w < 50:
            put(scr, 0, 0, "Увеличьте окно терминала (минимум 50x16)", body)
            scr.refresh()
            if scr.getch() in (27, ord("q")):
                return
            continue

        # Верхняя строка с названием
        title = "TOS SETUP UTILITY"
        put(scr, 0, 0, " " * w, curses.color_pair(BIOS_HEAD))
        put(scr, 0, max(0, (w - len(title)) // 2), title,
            curses.color_pair(BIOS_HEAD) | curses.A_BOLD)

        top, bottom = 2, h - 3
        lw = int(w * 0.58)
        rx, rw = lw + 1, w - lw - 1
        draw_box(scr, top, 0, bottom - top + 1, lw, body)
        draw_box(scr, top, rx, bottom - top + 1, rw, body)

        # Левая часть: список параметров
        vx = min(28, lw - 16)
        put(scr, top + 1, 3, "Параметр", body | curses.A_BOLD)
        put(scr, top + 1, vx, "Значение", body | curses.A_BOLD)
        for i, (key, label, _) in enumerate(BIOS_ITEMS):
            row = top + 3 + i
            if i == sel:
                put(scr, row, 1, " " * (lw - 2), curses.color_pair(BIOS_SEL))
                attr = curses.color_pair(BIOS_SEL) | curses.A_BOLD
            else:
                attr = body
            put(scr, row, 3, label, attr)
            put(scr, row, vx, bios_value(cfg, key), attr)

        # Правая часть: справка по выбранному параметру
        key, label, help_text = BIOS_ITEMS[sel]
        put(scr, top + 1, rx + 2, "Справка", body | curses.A_BOLD)
        for n, line in enumerate(textwrap.wrap(help_text, rw - 4)):
            put(scr, top + 3 + n, rx + 2, line, body)
        if cfg != snapshot:
            put(scr, bottom - 1, rx + 2, "* Есть несохранённые изменения", body | curses.A_BOLD)

        # Нижняя строка с подсказками клавиш
        hints = " ↑↓ Выбор   Enter Изменить   F10/S Сохранить и выйти   Esc/Q Выйти без сохранения"
        put(scr, h - 1, 0, hints.ljust(w), curses.color_pair(BIOS_BAR))
        scr.refresh()

        if message:
            put(scr, h - 2, 2, message, curses.A_BOLD | body)
        k = scr.getch()
        message = None
        if k == curses.KEY_UP:
            sel = (sel - 1) % len(BIOS_ITEMS)
        elif k == curses.KEY_DOWN:
            sel = (sel + 1) % len(BIOS_ITEMS)
        elif k in (10, 13, curses.KEY_ENTER):
            message = bios_edit(scr, cfg, BIOS_ITEMS[sel][0])
        elif k in (curses.KEY_F10, ord("s"), ord("S")):
            save_config(cfg)
            return
        elif k in (27, ord("q"), ord("Q")):
            cfg.clear()
            cfg.update(snapshot)
            return


# ---------- рабочий стол (плитки, как в Droid Deck) ----------

APPS = [
    ("terminal", "Терминал"),
    ("settings", "Настройки"),
    ("browser", "Браузер"),
    ("steam", "Big Picture"),
    ("reboot", "Перезагрузка"),
    ("poweroff", "Выключить"),
]
COLS = 3


# ---------- TOSL: свой синтаксис для рабочего стола ----------
#
# Файл .tosl (TOS Layout) описывает плитки рабочего стола.
# Строки, начинающиеся с #, и пустые строки пропускаются.
#   cols N                 сколько плиток в ряду, от 1 до 6 (по умолчанию 3)
#   tile "Название" действие
#                          одна плитка; название до 20 символов
# Действия: terminal, settings, browser, steam, reboot, poweroff

TOSL_ACTIONS = {"terminal", "settings", "browser", "steam", "reboot", "poweroff"}
TOSL_DEFAULT_NAME = "desktop.tosl"


class LayoutError(Exception):
    pass


def layout_path(cfg):
    return Path(cfg.get("desktop_file") or (HOME_DIR / TOSL_DEFAULT_NAME)).expanduser()


def parse_tosl(text):
    cols = None
    tiles = []
    for num, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            cmd, *args = shlex.split(line)
        except ValueError as e:
            raise LayoutError(f"строка {num}: {e}")
        if cmd == "cols":
            if len(args) != 1 or not args[0].isdigit() or not 1 <= int(args[0]) <= 6:
                raise LayoutError(f"строка {num}: cols принимает число от 1 до 6")
            cols = int(args[0])
        elif cmd == "tile":
            if len(args) != 2:
                raise LayoutError(f'строка {num}: ожидается tile "Название" действие')
            label, action = args
            if action not in TOSL_ACTIONS:
                known = ", ".join(sorted(TOSL_ACTIONS))
                raise LayoutError(f"строка {num}: неизвестное действие «{action}». Доступно: {known}")
            if not label or len(label) > 20:
                raise LayoutError(f"строка {num}: название плитки должно быть от 1 до 20 символов")
            tiles.append((action, label))
        else:
            raise LayoutError(f"строка {num}: неизвестная команда «{cmd}». Доступно: cols, tile")
    if not tiles:
        raise LayoutError("нет ни одной строки tile")
    if cols is None:
        cols = 3
    return tiles, min(cols, len(tiles))


def load_tosl(path):
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise LayoutError(f"файл не найден: {path}")
    except (OSError, UnicodeDecodeError) as e:
        raise LayoutError(f"не удалось прочитать {path}: {e}")
    return parse_tosl(text)


def load_visual_layout(cfg):
    """Плитки для рабочего стола: встроенные или из .tosl-файла."""
    if cfg.get("desktop_variant") != "file":
        return APPS, COLS
    return load_tosl(layout_path(cfg))


def show_layout_error(scr, cfg, error):
    init_ui(scr, cfg)
    scr.erase()
    put(scr, 2, 2, "Ошибка в файле визуализации", ACCENT | curses.A_BOLD)
    put(scr, 4, 2, str(error), ACCENT)
    put(scr, 6, 2, "Файл не принят. Нажмите любую клавишу.", ACCENT)
    scr.refresh()
    scr.getch()


def desktop(scr, cfg):
    """Возвращает ключ действия из плиток или 'terminal' при выходе."""
    init_ui(scr, cfg)
    try:
        apps, cols = load_visual_layout(cfg)
    except LayoutError as e:
        show_layout_error(scr, cfg, e)
        return "terminal"
    sel = 0
    tile_w, tile_h = 24, 7
    while True:
        scr.erase()
        h, w = scr.getmaxyx()
        now = datetime.datetime.now().strftime("%H:%M")
        put(scr, 0, 2, f"TOS · рабочий стол · {now}", ACCENT | curses.A_BOLD)
        x0 = max(2, (w - cols * (tile_w + 2)) // 2)
        for i, (_, label) in enumerate(apps):
            r, c = divmod(i, cols)
            y = 3 + r * (tile_h + 1)
            x = x0 + c * (tile_w + 2)
            attr = (curses.A_REVERSE | ACCENT) if i == sel else ACCENT
            draw_box(scr, y, x, tile_h, tile_w, attr)
            put(scr, y + tile_h // 2, x + (tile_w - len(label)) // 2, label, attr | curses.A_BOLD)
        put(scr, h - 2, 2, "← ↑ → ↓ выбор   Enter открыть   Esc в терминал", ACCENT)
        scr.refresh()

        key = scr.getch()
        n = len(apps)
        if key == curses.KEY_LEFT:
            sel = (sel - 1) % n
        elif key == curses.KEY_RIGHT:
            sel = (sel + 1) % n
        elif key == curses.KEY_UP:
            sel = (sel - cols) % n
        elif key == curses.KEY_DOWN:
            sel = (sel + cols) % n
        elif key in (10, 13, curses.KEY_ENTER):
            return apps[sel][0]
        elif key in (27, ord("q")):
            return "terminal"


TEXT_BROWSERS = ["lynx", "w3m", "links"]


def browser_screen(scr, cfg):
    """Спрашивает адрес и возвращает его (или None)."""
    init_ui(scr, cfg)
    scr.erase()
    url = ask(scr, "Адрес сайта: ")
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


GUI_BROWSER = "firefox-esr"


def open_browser(url):
    """Графический Firefox на отдельном экране X (нужен root и xinit),
    иначе текстовый браузер в консоли."""
    if (os.geteuid() == 0 and shutil.which("xinit") and shutil.which("runuser")
            and shutil.which(GUI_BROWSER)):
        subprocess.run(["runuser", "-u", "tos", "--", "xinit", GUI_BROWSER,
                        "--kiosk", url, "--", ":1", "vt7"])
        return
    for name in TEXT_BROWSERS:
        if shutil.which(name):
            subprocess.run([name, url])
            return
    print("Браузер не установлен.")
    input("Нажмите Enter...")


def steam_screen(scr, cfg):
    """Заглушка Big Picture: интеграция со Steam ещё не написана."""
    init_ui(scr, cfg)
    while True:
        scr.erase()
        put(scr, 0, 2, "BIG PICTURE", ACCENT | curses.A_BOLD)
        put(scr, 2, 2, f"Вход в Steam: {cfg['steam_user'] or 'не выполнен'}", ACCENT)
        put(scr, 4, 2, "Это заглушка: интеграция со Steam ещё не реализована.", ACCENT)
        put(scr, 6, 2, "l  указать аккаунт      q  назад", ACCENT)
        scr.refresh()
        key = scr.getch()
        if key in (ord("q"), 27):
            return
        if key == ord("l"):
            cfg["steam_user"] = ask(scr, "Логин Steam: ")
            save_config(cfg)


# ---------- главный цикл ----------

def main():
    cfg = load_config()
    screen = cfg["boot_mode"]  # "terminal" или "desktop"
    while True:
        if screen == "terminal":
            action = run_terminal(cfg)
            if action == "desktop":
                screen = "desktop"
            elif action in ("reboot", "poweroff"):
                return action
        else:
            action = curses.wrapper(desktop, cfg)
            if action == "terminal":
                screen = "terminal"
            elif action == "settings":
                curses.wrapper(settings_menu, cfg)
                screen = cfg["boot_mode"]
            elif action == "browser":
                url = curses.wrapper(browser_screen, cfg)
                if url:
                    open_browser(url)
            elif action == "steam":
                curses.wrapper(steam_screen, cfg)
            elif action in ("reboot", "poweroff"):
                return action


if __name__ == "__main__":
    locale.setlocale(locale.LC_ALL, "")
    result = main()
    if os.environ.get("TOS_SYSTEM") == "1":
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", result])
        else:
            subprocess.run([f"/sbin/{result}"])
    elif result == "reboot":
        os.execv(sys.executable, [sys.executable, *sys.argv])
    print("TOS: выключение.")
