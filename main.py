#!/usr/bin/env python3
"""TOS: учебная терминальная ОС с рабочим столом.

Режим запуска (терминал или рабочий стол) и другие параметры
меняются командой `settings` и сохраняются в ~/.tos/config.json.
"""
import curses
import datetime
import json
import locale
import os
import shlex
import subprocess
import sys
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


# ---------- настройки ----------

def settings_menu(scr, cfg):
    init_ui(scr, cfg)
    sel = 0
    while True:
        scr.erase()
        h, _ = scr.getmaxyx()
        put(scr, 0, 2, "НАСТРОЙКИ TOS", ACCENT | curses.A_BOLD)
        rows = [
            ("Режим при запуске", "рабочий стол" if cfg["boot_mode"] == "desktop" else "терминал"),
            ("Имя пользователя", cfg["user"]),
            ("Цветовая тема", cfg["theme"]),
            ("Автозапуск", "вкл" if cfg["autostart"] else "выкл"),
            ("Назад", ""),
        ]
        for i, (label, value) in enumerate(rows):
            attr = curses.A_REVERSE | ACCENT if i == sel else ACCENT
            put(scr, 2 + i, 2, f"{label:<22} {value}", attr)
        put(scr, h - 2, 2, "↑/↓ выбор   Enter изменить   q назад", ACCENT)
        scr.refresh()

        key = scr.getch()
        if key == curses.KEY_UP:
            sel = (sel - 1) % len(rows)
        elif key == curses.KEY_DOWN:
            sel = (sel + 1) % len(rows)
        elif key in (ord("q"), 27):
            break
        elif key in (10, 13, curses.KEY_ENTER):
            if sel == 0:
                cfg["boot_mode"] = "terminal" if cfg["boot_mode"] == "desktop" else "desktop"
            elif sel == 1:
                cfg["user"] = ask(scr, "Новое имя: ") or cfg["user"]
            elif sel == 2:
                names = list(THEMES)
                cfg["theme"] = names[(names.index(cfg["theme"]) + 1) % len(names)]
                init_ui(scr, cfg)
            elif sel == 3:
                cfg["autostart"] = not cfg["autostart"]
            elif sel == 4:
                break
            save_config(cfg)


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


def desktop(scr, cfg):
    """Возвращает ключ приложения из APPS или 'terminal' при выходе."""
    init_ui(scr, cfg)
    sel = 0
    tile_w, tile_h = 24, 7
    while True:
        scr.erase()
        h, w = scr.getmaxyx()
        now = datetime.datetime.now().strftime("%H:%M")
        put(scr, 0, 2, f"TOS · рабочий стол · {now}", ACCENT | curses.A_BOLD)
        x0 = max(2, (w - COLS * (tile_w + 2)) // 2)
        for i, (_, label) in enumerate(APPS):
            r, c = divmod(i, COLS)
            y = 3 + r * (tile_h + 1)
            x = x0 + c * (tile_w + 2)
            attr = (curses.A_REVERSE | ACCENT) if i == sel else ACCENT
            draw_box(scr, y, x, tile_h, tile_w, attr)
            put(scr, y + tile_h // 2, x + (tile_w - len(label)) // 2, label, attr | curses.A_BOLD)
        put(scr, h - 2, 2, "← ↑ → ↓ выбор   Enter открыть   Esc в терминал", ACCENT)
        scr.refresh()

        key = scr.getch()
        if key == curses.KEY_LEFT:
            sel = (sel - 1) % len(APPS)
        elif key == curses.KEY_RIGHT:
            sel = (sel + 1) % len(APPS)
        elif key == curses.KEY_UP:
            sel = (sel - COLS) % len(APPS)
        elif key == curses.KEY_DOWN:
            sel = (sel + COLS) % len(APPS)
        elif key in (10, 13, curses.KEY_ENTER):
            return APPS[sel][0]
        elif key in (27, ord("q")):
            return "terminal"


def browser_screen(scr, cfg):
    init_ui(scr, cfg)
    scr.erase()
    url = ask(scr, "Адрес: ")
    if url:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        opened = webbrowser.open(url)
        put(scr, 2, 2, "Открыто в браузере." if opened else "Нет доступного браузера.", ACCENT)
        put(scr, 4, 2, "Нажмите любую клавишу...", ACCENT)
        scr.refresh()
        scr.getch()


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
                curses.wrapper(browser_screen, cfg)
            elif action == "steam":
                curses.wrapper(steam_screen, cfg)
            elif action in ("reboot", "poweroff"):
                return action


if __name__ == "__main__":
    locale.setlocale(locale.LC_ALL, "")
    result = main()
    if os.environ.get("TOS_SYSTEM") == "1":
        subprocess.run(["systemctl", result])
    elif result == "reboot":
        os.execv(sys.executable, [sys.executable, *sys.argv])
    print("TOS: выключение.")
