"""
Game Booster & PC Optimizer
Приложение для оптимизации Windows, повышения FPS в играх и управления системой.
Требует Python 3.8+, psutil (pip install psutil)
Опционально: GPUtil (pip install gputil)
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import subprocess
import os
import sys
import time
import shutil
import winreg
import ctypes
import platform
import importlib
from pathlib import Path
from datetime import datetime


# ============================================================
# Система управления зависимостями
# ============================================================

# Описание всех внешних зависимостей приложения
DEPENDENCIES = {
    "psutil": {
        "pip_name":    "psutil",
        "import_name": "psutil",
        "description": "Мониторинг CPU, RAM, дисков, процессов",
        "required":    True,   # Без него мониторинг не работает
        "version_min": "5.9.0",
    },
    "GPUtil": {
        "pip_name":    "gputil",
        "import_name": "GPUtil",
        "description": "Мониторинг GPU (загрузка, VRAM)",
        "required":    False,
        "version_min": "1.4.0",
    },
    "requests": {
        "pip_name":    "requests",
        "import_name": "requests",
        "description": "Сетевые запросы (проверка обновлений)",
        "required":    False,
        "version_min": "2.28.0",
    },
    "wmi": {
        "pip_name":    "wmi",
        "import_name": "wmi",
        "description": "Windows Management Instrumentation (альт. мониторинг GPU/CPU)",
        "required":    False,
        "version_min": "1.5.1",
    },
}


def _get_installed_version(import_name: str) -> str | None:
    """Возвращает установленную версию пакета или None."""
    try:
        mod = importlib.import_module(import_name)
        return getattr(mod, "__version__", "?")
    except ImportError:
        return None


def _check_dep(key: str) -> dict:
    """Проверяет статус одной зависимости, возвращает словарь состояния."""
    dep = DEPENDENCIES[key]
    ver = _get_installed_version(dep["import_name"])
    return {
        "key":         key,
        "pip_name":    dep["pip_name"],
        "import_name": dep["import_name"],
        "description": dep["description"],
        "required":    dep["required"],
        "version_min": dep["version_min"],
        "installed":   ver is not None,
        "version":     ver or "—",
    }


def check_all_deps() -> list[dict]:
    return [_check_dep(k) for k in DEPENDENCIES]


def pip_install(pip_name: str, log_cb=None) -> bool:
    """Устанавливает пакет через pip. log_cb(str) — коллбэк вывода."""
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", pip_name]
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="ignore"
        )
        for line in proc.stdout:
            line = line.rstrip()
            if line and log_cb:
                log_cb(line)
        proc.wait()
        return proc.returncode == 0
    except Exception as e:
        if log_cb:
            log_cb(f"Ошибка: {e}")
        return False


def pip_uninstall(pip_name: str, log_cb=None) -> bool:
    """Удаляет пакет через pip."""
    cmd = [sys.executable, "-m", "pip", "uninstall", "-y", pip_name]
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="ignore"
        )
        for line in proc.stdout:
            line = line.rstrip()
            if line and log_cb:
                log_cb(line)
        proc.wait()
        return proc.returncode == 0
    except Exception as e:
        if log_cb:
            log_cb(f"Ошибка: {e}")
        return False


# --- Попытка импорта внешних библиотек ---
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

try:
    import GPUtil
    GPUTIL_AVAILABLE = True
except ImportError:
    GPUTIL_AVAILABLE = False


# ============================================================
# Утилиты
# ============================================================

def is_admin() -> bool:
    """Проверяет, запущено ли приложение с правами администратора."""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def run_as_admin():
    """Перезапускает приложение с правами администратора."""
    try:
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, " ".join(sys.argv), None, 1
        )
        sys.exit()
    except Exception as e:
        messagebox.showerror("Ошибка", f"Не удалось запустить от имени администратора:\n{e}")


def bytes_to_gb(b: int) -> float:
    """Конвертирует байты в гигабайты."""
    return round(b / (1024 ** 3), 2)


def run_cmd(cmd: str, shell: bool = True) -> tuple[int, str, str]:
    """Выполняет команду и возвращает (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd, shell=shell, capture_output=True, text=True,
            encoding="utf-8", errors="ignore", timeout=30
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "Таймаут выполнения команды"
    except Exception as e:
        return -1, "", str(e)


def get_gpu_info() -> dict:
    """Получает информацию о GPU различными способами."""
    info = {"name": "Недоступно", "load": "N/A", "memory": "N/A"}

    # Попытка через GPUtil
    if GPUTIL_AVAILABLE:
        try:
            gpus = GPUtil.getGPUs()
            if gpus:
                gpu = gpus[0]
                info["name"] = gpu.name
                info["load"] = f"{gpu.load * 100:.1f}%"
                info["memory"] = f"{gpu.memoryUsed:.0f}/{gpu.memoryTotal:.0f} МБ"
                return info
        except Exception:
            pass

    # Попытка через nvidia-smi
    try:
        rc, out, _ = run_cmd(
            "nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total "
            "--format=csv,noheader,nounits"
        )
        if rc == 0 and out.strip():
            parts = [p.strip() for p in out.strip().split(",")]
            if len(parts) >= 4:
                info["name"] = parts[0]
                info["load"] = f"{parts[1]}%"
                info["memory"] = f"{parts[2]}/{parts[3]} МБ"
                return info
    except Exception:
        pass

    # Попытка через WMI (только имя)
    try:
        rc, out, _ = run_cmd("wmic path win32_VideoController get name /value")
        if rc == 0:
            for line in out.splitlines():
                if line.startswith("Name=") and line[5:].strip():
                    info["name"] = line[5:].strip()
                    break
    except Exception:
        pass

    return info


def get_cpu_temp() -> str:
    """Пытается получить температуру CPU."""
    if not PSUTIL_AVAILABLE:
        return "N/A"
    try:
        temps = psutil.sensors_temperatures()
        if not temps:
            return "N/A"
        # Ищем coretemp или k10temp
        for key in ("coretemp", "k10temp", "cpu_thermal", "acpitz"):
            if key in temps and temps[key]:
                return f"{temps[key][0].current:.0f}°C"
        # Первый попавшийся сенсор
        for entries in temps.values():
            if entries:
                return f"{entries[0].current:.0f}°C"
    except Exception:
        pass
    return "N/A"


# ============================================================
# Главный класс приложения
# ============================================================

class OptimizerApp:
    """Главный класс приложения Game Booster & PC Optimizer."""

    VERSION = "1.0.0"
    TITLE = "Game Booster & PC Optimizer"
    WIN_W, WIN_H = 1000, 700

    # Цветовая тема (тёмная)
    BG_DARK    = "#0f1117"
    BG_PANEL   = "#1a1d27"
    BG_CARD    = "#22263a"
    ACCENT     = "#00e5ff"
    ACCENT2    = "#ff4081"
    TEXT_MAIN  = "#e8eaf6"
    TEXT_DIM   = "#7986cb"
    TEXT_WARN  = "#ffb300"
    TEXT_OK    = "#69f0ae"
    TEXT_ERR   = "#ff5252"
    BTN_BG     = "#283593"
    BTN_HOVER  = "#3949ab"
    BTN_DANGER = "#b71c1c"

    def __init__(self, root: tk.Tk):
        self.root = root
        self.admin = is_admin()
        self.game_mode_active = False
        self.monitor_running = True
        self._stopped_services: list[str] = []

        self._setup_window()
        self._apply_theme()
        self._build_ui()
        self._start_monitor_thread()

    # ----------------------------------------------------------
    # Настройка окна и темы
    # ----------------------------------------------------------

    def _setup_window(self):
        self.root.title(self.TITLE)
        self.root.geometry(f"{self.WIN_W}x{self.WIN_H}")
        self.root.minsize(800, 600)
        self.root.configure(bg=self.BG_DARK)
        try:
            # Иконка (если есть)
            self.root.iconbitmap(default="")
        except Exception:
            pass
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_theme(self):
        """Настраивает стиль ttk."""
        style = ttk.Style(self.root)
        style.theme_use("clam")

        # Основные стили
        style.configure(".", background=self.BG_DARK, foreground=self.TEXT_MAIN,
                        font=("Consolas", 10))
        style.configure("TNotebook", background=self.BG_DARK, borderwidth=0)
        style.configure("TNotebook.Tab",
                        background=self.BG_PANEL, foreground=self.TEXT_DIM,
                        padding=(16, 8), font=("Consolas", 10, "bold"))
        style.map("TNotebook.Tab",
                  background=[("selected", self.BG_CARD)],
                  foreground=[("selected", self.ACCENT)])
        style.configure("TFrame", background=self.BG_DARK)
        style.configure("Card.TFrame", background=self.BG_CARD)
        style.configure("TLabel", background=self.BG_DARK, foreground=self.TEXT_MAIN)
        style.configure("Card.TLabel", background=self.BG_CARD, foreground=self.TEXT_MAIN)
        style.configure("Dim.TLabel", background=self.BG_DARK, foreground=self.TEXT_DIM)
        style.configure("Accent.TLabel", background=self.BG_DARK,
                        foreground=self.ACCENT, font=("Consolas", 12, "bold"))
        style.configure("Warn.TLabel", background=self.BG_DARK, foreground=self.TEXT_WARN)
        style.configure("Ok.TLabel", background=self.BG_DARK, foreground=self.TEXT_OK)
        style.configure("Err.TLabel", background=self.BG_DARK, foreground=self.TEXT_ERR)

        # Прогресс-бары
        style.configure("CPU.Horizontal.TProgressbar",
                        troughcolor=self.BG_PANEL, background=self.ACCENT,
                        thickness=18, borderwidth=0)
        style.configure("RAM.Horizontal.TProgressbar",
                        troughcolor=self.BG_PANEL, background="#7c4dff",
                        thickness=18, borderwidth=0)
        style.configure("DISK.Horizontal.TProgressbar",
                        troughcolor=self.BG_PANEL, background=self.TEXT_WARN,
                        thickness=18, borderwidth=0)

        style.configure("TCheckbutton", background=self.BG_DARK,
                        foreground=self.TEXT_MAIN, font=("Consolas", 10))
        style.map("TCheckbutton", background=[("active", self.BG_DARK)])

        style.configure("TScrollbar", background=self.BG_PANEL,
                        troughcolor=self.BG_DARK, borderwidth=0)
        style.configure("Treeview",
                        background=self.BG_CARD, foreground=self.TEXT_MAIN,
                        fieldbackground=self.BG_CARD, rowheight=24,
                        font=("Consolas", 9))
        style.configure("Treeview.Heading",
                        background=self.BG_PANEL, foreground=self.ACCENT,
                        font=("Consolas", 9, "bold"))
        style.map("Treeview", background=[("selected", self.BTN_BG)])

    # ----------------------------------------------------------
    # Построение UI
    # ----------------------------------------------------------

    def _build_ui(self):
        # Заголовок
        header = tk.Frame(self.root, bg=self.BG_PANEL, height=54)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(header, text="⚡ " + self.TITLE,
                 bg=self.BG_PANEL, fg=self.ACCENT,
                 font=("Consolas", 16, "bold")).pack(side="left", padx=20, pady=10)

        admin_text = "🛡 Администратор" if self.admin else "⚠ Без прав администратора"
        admin_color = self.TEXT_OK if self.admin else self.TEXT_WARN
        tk.Label(header, text=admin_text,
                 bg=self.BG_PANEL, fg=admin_color,
                 font=("Consolas", 10)).pack(side="right", padx=10)

        if not self.admin:
            tk.Button(header, text="Повысить права",
                      bg=self.BTN_DANGER, fg="white",
                      font=("Consolas", 9, "bold"), relief="flat",
                      cursor="hand2", command=run_as_admin).pack(side="right", padx=6)

        # Вкладки
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=(4, 0))

        self._build_tab_monitor()
        self._build_tab_game()
        self._build_tab_clean()
        self._build_tab_startup()
        self._build_tab_tips()
        self._build_tab_deps()

        # Нижняя панель
        footer = tk.Frame(self.root, bg=self.BG_PANEL, height=38)
        footer.pack(fill="x")
        footer.pack_propagate(False)

        tk.Button(footer, text="О программе",
                  bg=self.BG_CARD, fg=self.TEXT_DIM,
                  font=("Consolas", 9), relief="flat", cursor="hand2",
                  command=self._show_about).pack(side="left", padx=12, pady=6)
        tk.Button(footer, text="✖ Выход",
                  bg=self.BTN_DANGER, fg="white",
                  font=("Consolas", 9, "bold"), relief="flat", cursor="hand2",
                  command=self._on_close).pack(side="right", padx=12, pady=6)

        tk.Label(footer,
                 text=f"Python {platform.python_version()} | Windows {platform.win32_ver()[0]}",
                 bg=self.BG_PANEL, fg=self.TEXT_DIM,
                 font=("Consolas", 8)).pack(side="right", padx=16)

    # ----------------------------------------------------------
    # Вкладка «Мониторинг»
    # ----------------------------------------------------------

    def _build_tab_monitor(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="  📊 Мониторинг  ")
        frame.configure(style="TFrame")

        # Сетка карточек 2x3
        frame.columnconfigure((0, 1), weight=1)
        for r in range(4):
            frame.rowconfigure(r, weight=1)

        self._mon_vars = {}

        cards = [
            ("cpu",  "🖥  CPU",          "CPU.Horizontal.TProgressbar"),
            ("ram",  "💾 RAM",           "RAM.Horizontal.TProgressbar"),
            ("gpu",  "🎮 GPU",           None),
            ("disk", "💿 Диск C:",       "DISK.Horizontal.TProgressbar"),
            ("proc", "⚙ Процессы",      None),
            ("temp", "🌡 Температура",   None),
        ]

        positions = [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)]

        for (key, label_text, bar_style), (row, col) in zip(cards, positions):
            card = tk.Frame(frame, bg=self.BG_CARD, padx=16, pady=12)
            card.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)
            card.columnconfigure(0, weight=1)

            tk.Label(card, text=label_text,
                     bg=self.BG_CARD, fg=self.TEXT_DIM,
                     font=("Consolas", 10)).grid(row=0, column=0, sticky="w")

            val_var = tk.StringVar(value="...")
            self._mon_vars[key] = val_var
            tk.Label(card, textvariable=val_var,
                     bg=self.BG_CARD, fg=self.ACCENT,
                     font=("Consolas", 14, "bold")).grid(row=1, column=0, sticky="w", pady=4)

            if bar_style:
                bar_var = tk.DoubleVar(value=0)
                self._mon_vars[f"{key}_bar"] = bar_var
                ttk.Progressbar(card, variable=bar_var, maximum=100,
                                style=bar_style, length=300).grid(
                    row=2, column=0, sticky="ew", pady=(2, 0))

        # Кнопка обновить + время
        ctrl = tk.Frame(frame, bg=self.BG_DARK)
        ctrl.grid(row=3, column=0, columnspan=2, sticky="ew", padx=6, pady=4)
        tk.Button(ctrl, text="↻ Обновить",
                  bg=self.BTN_BG, fg=self.ACCENT,
                  font=("Consolas", 10, "bold"), relief="flat", cursor="hand2",
                  command=self._update_monitor_once).pack(side="left", padx=4)
        self._mon_time_var = tk.StringVar(value="")
        tk.Label(ctrl, textvariable=self._mon_time_var,
                 bg=self.BG_DARK, fg=self.TEXT_DIM,
                 font=("Consolas", 9)).pack(side="left", padx=16)

        if not PSUTIL_AVAILABLE:
            tk.Label(frame,
                     text="⚠ psutil не установлен. Установите: pip install psutil",
                     bg=self.BG_DARK, fg=self.TEXT_WARN,
                     font=("Consolas", 10)).grid(row=4, column=0, columnspan=2, pady=4)

    def _update_monitor_once(self):
        """Однократное обновление данных мониторинга (в основном потоке)."""
        threading.Thread(target=self._fetch_monitor_data, daemon=True).start()

    def _fetch_monitor_data(self):
        """Собирает данные и обновляет UI через after()."""
        data = {}
        if PSUTIL_AVAILABLE:
            try:
                cpu_pct = psutil.cpu_percent(interval=0.5)
                data["cpu"] = f"{cpu_pct:.1f}%"
                data["cpu_bar"] = cpu_pct

                mem = psutil.virtual_memory()
                used_gb = bytes_to_gb(mem.used)
                total_gb = bytes_to_gb(mem.total)
                data["ram"] = f"{used_gb} / {total_gb} ГБ ({mem.percent:.0f}%)"
                data["ram_bar"] = mem.percent

                disk = psutil.disk_usage("C:\\")
                used_d = bytes_to_gb(disk.used)
                total_d = bytes_to_gb(disk.total)
                data["disk"] = f"{used_d} / {total_d} ГБ ({disk.percent:.0f}%)"
                data["disk_bar"] = disk.percent

                data["proc"] = f"{len(list(psutil.process_iter()))} процессов"
            except Exception as e:
                data.setdefault("cpu", f"Ошибка: {e}")

        data["temp"] = get_cpu_temp()
        gpu = get_gpu_info()
        data["gpu"] = f"{gpu['name']}\nЗагрузка: {gpu['load']}  VRAM: {gpu['memory']}"
        data["_time"] = datetime.now().strftime("%H:%M:%S")

        self.root.after(0, lambda: self._apply_monitor_data(data))

    def _apply_monitor_data(self, data: dict):
        for key, val in data.items():
            if key == "_time":
                self._mon_time_var.set(f"Обновлено: {val}")
            elif key in self._mon_vars:
                if key.endswith("_bar"):
                    self._mon_vars[key].set(float(val) if val else 0)
                else:
                    self._mon_vars[key].set(str(val))

    def _start_monitor_thread(self):
        """Запускает фоновый поток мониторинга."""
        def loop():
            while self.monitor_running:
                self._fetch_monitor_data()
                time.sleep(2)
        t = threading.Thread(target=loop, daemon=True)
        t.start()

    # ----------------------------------------------------------
    # Вкладка «Ускорение игр»
    # ----------------------------------------------------------

    def _build_tab_game(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="  🚀 Ускорение игр  ")

        canvas = tk.Canvas(frame, bg=self.BG_DARK, highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=self.BG_DARK)
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # --- Статус ---
        status_card = tk.Frame(inner, bg=self.BG_CARD, padx=16, pady=12)
        status_card.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(status_card, text="Статус игрового режима",
                 bg=self.BG_CARD, fg=self.TEXT_DIM,
                 font=("Consolas", 10)).pack(anchor="w")
        self._game_status_var = tk.StringVar(value="⏹ Выключен")
        tk.Label(status_card, textvariable=self._game_status_var,
                 bg=self.BG_CARD, fg=self.TEXT_ERR,
                 font=("Consolas", 14, "bold")).pack(anchor="w", pady=4)

        # --- Выбор процесса ---
        proc_card = tk.Frame(inner, bg=self.BG_CARD, padx=16, pady=12)
        proc_card.pack(fill="x", padx=10, pady=4)
        tk.Label(proc_card, text="Процесс игры (например: game.exe)",
                 bg=self.BG_CARD, fg=self.TEXT_DIM,
                 font=("Consolas", 10)).pack(anchor="w")

        proc_row = tk.Frame(proc_card, bg=self.BG_CARD)
        proc_row.pack(fill="x", pady=6)
        self._proc_entry = tk.Entry(proc_row, bg=self.BG_PANEL, fg=self.TEXT_MAIN,
                                    insertbackground=self.ACCENT,
                                    font=("Consolas", 10), relief="flat",
                                    width=30)
        self._proc_entry.pack(side="left", padx=(0, 8), ipady=4)
        tk.Button(proc_row, text="⬆ Высокий приоритет",
                  bg=self.BTN_BG, fg=self.ACCENT,
                  font=("Consolas", 9, "bold"), relief="flat", cursor="hand2",
                  command=self._set_high_priority).pack(side="left", padx=4)

        # Список запущенных процессов
        tk.Label(proc_card, text="Запущенные процессы (двойной клик — вставить):",
                 bg=self.BG_CARD, fg=self.TEXT_DIM,
                 font=("Consolas", 9)).pack(anchor="w", pady=(8, 2))
        self._proc_listbox = tk.Listbox(proc_card, bg=self.BG_PANEL, fg=self.TEXT_MAIN,
                                         selectbackground=self.BTN_BG,
                                         font=("Consolas", 9), height=6,
                                         relief="flat", exportselection=False)
        self._proc_listbox.pack(fill="x", pady=2)
        self._proc_listbox.bind("<Double-Button-1>", self._proc_list_select)
        tk.Button(proc_card, text="↻ Обновить список",
                  bg=self.BG_PANEL, fg=self.TEXT_DIM,
                  font=("Consolas", 9), relief="flat", cursor="hand2",
                  command=self._refresh_proc_list).pack(anchor="w", pady=2)
        self._refresh_proc_list()

        # --- Кнопки режима ---
        btn_card = tk.Frame(inner, bg=self.BG_CARD, padx=16, pady=12)
        btn_card.pack(fill="x", padx=10, pady=4)
        btn_row = tk.Frame(btn_card, bg=self.BG_CARD)
        btn_row.pack()
        tk.Button(btn_row, text="▶ Включить игровой режим",
                  bg="#1b5e20", fg=self.TEXT_OK,
                  font=("Consolas", 12, "bold"), relief="flat", cursor="hand2",
                  padx=16, pady=8,
                  command=self._enable_game_mode).pack(side="left", padx=8)
        tk.Button(btn_row, text="■ Выключить игровой режим",
                  bg=self.BTN_DANGER, fg="white",
                  font=("Consolas", 12, "bold"), relief="flat", cursor="hand2",
                  padx=16, pady=8,
                  command=self._disable_game_mode).pack(side="left", padx=8)

        # --- Лог действий ---
        tk.Label(inner, text="Журнал действий:",
                 bg=self.BG_DARK, fg=self.TEXT_DIM,
                 font=("Consolas", 9)).pack(anchor="w", padx=12, pady=(8, 2))
        self._game_log = scrolledtext.ScrolledText(
            inner, height=8, bg=self.BG_PANEL, fg=self.TEXT_MAIN,
            font=("Consolas", 9), relief="flat",
            insertbackground=self.ACCENT, state="disabled")
        self._game_log.pack(fill="x", padx=10, pady=2)

        # --- Рекомендации ---
        rec_card = tk.Frame(inner, bg=self.BG_CARD, padx=16, pady=12)
        rec_card.pack(fill="x", padx=10, pady=(4, 10))
        rec_header = tk.Frame(rec_card, bg=self.BG_CARD)
        rec_header.pack(fill="x")
        tk.Label(rec_header, text="💡 Рекомендации (процессы > 5% CPU):",
                 bg=self.BG_CARD, fg=self.TEXT_WARN,
                 font=("Consolas", 10, "bold")).pack(side="left")
        tk.Button(rec_header, text="↻",
                  bg=self.BG_CARD, fg=self.TEXT_DIM,
                  font=("Consolas", 10), relief="flat", cursor="hand2",
                  command=self._update_recommendations).pack(side="right")
        self._rec_text = tk.Text(rec_card, height=5, bg=self.BG_PANEL, fg=self.TEXT_WARN,
                                  font=("Consolas", 9), relief="flat", state="disabled")
        self._rec_text.pack(fill="x", pady=4)
        self._update_recommendations()

    def _game_log_add(self, msg: str):
        self._game_log.configure(state="normal")
        self._game_log.insert("end", f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        self._game_log.see("end")
        self._game_log.configure(state="disabled")

    def _refresh_proc_list(self):
        self._proc_listbox.delete(0, "end")
        if not PSUTIL_AVAILABLE:
            self._proc_listbox.insert("end", "psutil не установлен")
            return
        try:
            procs = {}
            for p in psutil.process_iter(["name", "cpu_percent"]):
                try:
                    name = p.info["name"]
                    if name and name not in procs:
                        procs[name] = True
                except Exception:
                    pass
            for name in sorted(procs.keys()):
                self._proc_listbox.insert("end", name)
        except Exception as e:
            self._proc_listbox.insert("end", f"Ошибка: {e}")

    def _proc_list_select(self, event):
        selection = self._proc_listbox.curselection()
        if selection:
            val = self._proc_listbox.get(selection[0])
            self._proc_entry.delete(0, "end")
            self._proc_entry.insert(0, val)

    def _set_high_priority(self):
        proc_name = self._proc_entry.get().strip()
        if not proc_name:
            messagebox.showwarning("Внимание", "Введите имя процесса")
            return
        if not PSUTIL_AVAILABLE:
            messagebox.showerror("Ошибка", "psutil не установлен")
            return
        found = False
        count = 0
        for p in psutil.process_iter(["name"]):
            try:
                if p.info["name"].lower() == proc_name.lower():
                    p.nice(psutil.HIGH_PRIORITY_CLASS)
                    count += 1
                    found = True
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                pass
            except Exception:
                pass
        if found:
            self._game_log_add(f"✅ Высокий приоритет установлен для {count} экземпляра(ов) {proc_name}")
        else:
            self._game_log_add(f"⚠ Процесс '{proc_name}' не найден")

    def _enable_game_mode(self):
        if self.game_mode_active:
            messagebox.showinfo("Информация", "Игровой режим уже активен")
            return
        self._game_log_add("=== Включение игрового режима ===")

        def task():
            # 1. Высокая производительность
            rc, _, err = run_cmd("powercfg /setactive 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c")
            if rc == 0:
                self._game_log_add("⚡ Схема питания: Высокая производительность")
            else:
                self._game_log_add(f"⚠ Схема питания: {err.strip() or 'нет доступа'}")

            # 2. Отключаем службы
            services = [
                ("WSearch",   "Windows Search"),
                ("SysMain",   "SysMain (Superfetch)"),
                ("XblGameSave","Xbox Game Save"),
            ]
            self._stopped_services = []
            for svc_name, svc_label in services:
                rc, _, err = run_cmd(f"net stop {svc_name} /y")
                if rc == 0:
                    self._stopped_services.append(svc_name)
                    self._game_log_add(f"🛑 Служба остановлена: {svc_label}")
                else:
                    self._game_log_add(f"— {svc_label}: {err.strip()[:60] or 'пропущено'}")

            # 3. Применяем приоритет к введённому процессу
            proc_name = self._proc_entry.get().strip()
            if proc_name:
                self.root.after(0, self._set_high_priority)

            # 4. Очистка Standby-памяти через PowerShell
            ps_cmd = (
                "powershell -NoProfile -Command "
                "\"[System.GC]::Collect(); "
                "[System.GC]::WaitForPendingFinalizers(); "
                "[System.GC]::Collect()\""
            )
            run_cmd(ps_cmd)
            self._game_log_add("🧹 Сборка мусора .NET выполнена")

            # Финал
            self.game_mode_active = True
            self.root.after(0, lambda: self._game_status_var.set("▶ Активен"))
            self.root.after(0, lambda: self._game_log_add("✅ Игровой режим включён"))

        threading.Thread(target=task, daemon=True).start()

    def _disable_game_mode(self):
        if not self.game_mode_active:
            return
        self._game_log_add("=== Выключение игрового режима ===")

        def task():
            # Восстанавливаем сбалансированную схему
            rc, _, _ = run_cmd("powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e")
            if rc == 0:
                self._game_log_add("⚡ Схема питания: Сбалансированная")

            # Запускаем остановленные службы
            for svc_name in self._stopped_services:
                rc, _, _ = run_cmd(f"net start {svc_name}")
                if rc == 0:
                    self._game_log_add(f"▶ Служба запущена: {svc_name}")

            self._stopped_services = []
            self.game_mode_active = False
            self.root.after(0, lambda: self._game_status_var.set("⏹ Выключен"))
            self.root.after(0, lambda: self._game_log_add("✅ Игровой режим выключен"))

        threading.Thread(target=task, daemon=True).start()

    def _update_recommendations(self):
        self._rec_text.configure(state="normal")
        self._rec_text.delete("1.0", "end")
        if not PSUTIL_AVAILABLE:
            self._rec_text.insert("end", "psutil не установлен\n")
            self._rec_text.configure(state="disabled")
            return
        try:
            high = []
            for p in psutil.process_iter(["name", "cpu_percent"]):
                try:
                    cpu = p.cpu_percent(interval=0.1)
                    if cpu > 5:
                        high.append((p.info["name"], cpu))
                except Exception:
                    pass
            high.sort(key=lambda x: x[1], reverse=True)
            if high:
                self._rec_text.insert("end", "Рассмотрите закрытие этих приложений:\n")
                for name, pct in high[:10]:
                    self._rec_text.insert("end", f"  • {name:<35} {pct:.1f}% CPU\n")
            else:
                self._rec_text.insert("end", "✅ Нет явно нагруженных фоновых процессов\n")
        except Exception as e:
            self._rec_text.insert("end", f"Ошибка: {e}\n")
        self._rec_text.configure(state="disabled")

    # ----------------------------------------------------------
    # Вкладка «Очистка»
    # ----------------------------------------------------------

    def _build_tab_clean(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="  🧹 Очистка  ")

        left = tk.Frame(frame, bg=self.BG_DARK, width=340)
        left.pack(side="left", fill="y", padx=10, pady=10)
        left.pack_propagate(False)

        tk.Label(left, text="Выберите области для очистки:",
                 bg=self.BG_DARK, fg=self.TEXT_DIM,
                 font=("Consolas", 10, "bold")).pack(anchor="w", pady=(0, 8))

        self._clean_vars = {}
        options = [
            ("temp",    "Временные файлы Windows (%TEMP%, C:\\Windows\\Temp)"),
            ("prefetch","Prefetch (C:\\Windows\\Prefetch)"),
            ("browser", "Кэш браузеров (Chrome, Edge, Firefox)"),
            ("recycle", "Корзина"),
            ("thumbs",  "Thumbs.db (кэш эскизов)"),
            ("fontcache","Кэш шрифтов"),
        ]
        for key, text in options:
            var = tk.BooleanVar(value=True)
            self._clean_vars[key] = var
            ttk.Checkbutton(left, text=text, variable=var).pack(anchor="w", pady=2)

        # Кнопки
        btn_frame = tk.Frame(left, bg=self.BG_DARK)
        btn_frame.pack(pady=12)
        tk.Button(btn_frame, text="🔍 Анализировать",
                  bg=self.BTN_BG, fg=self.ACCENT,
                  font=("Consolas", 10, "bold"), relief="flat", cursor="hand2",
                  command=self._analyze_clean).pack(side="left", padx=4)
        tk.Button(btn_frame, text="🗑 Очистить выбранное",
                  bg="#b71c1c", fg="white",
                  font=("Consolas", 10, "bold"), relief="flat", cursor="hand2",
                  command=self._do_clean).pack(side="left", padx=4)

        self._clean_size_var = tk.StringVar(value="")
        tk.Label(left, textvariable=self._clean_size_var,
                 bg=self.BG_DARK, fg=self.TEXT_OK,
                 font=("Consolas", 11, "bold")).pack(anchor="w")

        # Лог
        right = tk.Frame(frame, bg=self.BG_DARK)
        right.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        tk.Label(right, text="Журнал очистки:",
                 bg=self.BG_DARK, fg=self.TEXT_DIM,
                 font=("Consolas", 9)).pack(anchor="w")
        self._clean_log = scrolledtext.ScrolledText(
            right, bg=self.BG_PANEL, fg=self.TEXT_MAIN,
            font=("Consolas", 9), relief="flat", state="disabled")
        self._clean_log.pack(fill="both", expand=True)

    def _get_clean_targets(self) -> dict:
        """Возвращает словарь {ключ: [список папок/файлов]}."""
        user = os.path.expanduser("~")
        targets = {
            "temp": [
                os.environ.get("TEMP", ""),
                "C:\\Windows\\Temp",
            ],
            "prefetch": ["C:\\Windows\\Prefetch"],
            "browser": [
                os.path.join(user, "AppData", "Local", "Google", "Chrome", "User Data", "Default", "Cache"),
                os.path.join(user, "AppData", "Local", "Google", "Chrome", "User Data", "Default", "Code Cache"),
                os.path.join(user, "AppData", "Local", "Microsoft", "Edge", "User Data", "Default", "Cache"),
                os.path.join(user, "AppData", "Local", "Mozilla", "Firefox", "Profiles"),
            ],
            "thumbs":   [],   # обрабатывается отдельно
            "fontcache": [
                "C:\\Windows\\ServiceProfiles\\LocalService\\AppData\\Local\\FontCache",
            ],
            "recycle": [],    # обрабатывается отдельно
        }
        return targets

    def _calc_dir_size(self, path: str) -> int:
        total = 0
        try:
            for root, dirs, files in os.walk(path):
                for f in files:
                    try:
                        total += os.path.getsize(os.path.join(root, f))
                    except Exception:
                        pass
        except Exception:
            pass
        return total

    def _analyze_clean(self):
        def task():
            total = 0
            targets = self._get_clean_targets()
            self._clean_log_add("🔍 Анализ...")
            for key, paths in targets.items():
                if not self._clean_vars.get(key, tk.BooleanVar()).get():
                    continue
                for p in paths:
                    if p and os.path.exists(p):
                        sz = self._calc_dir_size(p)
                        total += sz
                        if sz > 0:
                            self._clean_log_add(f"  {p}: {bytes_to_gb(sz):.3f} ГБ")
            gb = bytes_to_gb(total)
            mb = total / (1024 ** 2)
            disp = f"{gb:.2f} ГБ" if gb >= 0.1 else f"{mb:.1f} МБ"
            self.root.after(0, lambda: self._clean_size_var.set(f"Можно освободить: {disp}"))
            self._clean_log_add(f"✅ Итого: {disp}")
        threading.Thread(target=task, daemon=True).start()

    def _do_clean(self):
        if not messagebox.askyesno("Подтверждение",
                                   "Выбранные файлы будут удалены безвозвратно.\nПродолжить?"):
            return

        def task():
            targets = self._get_clean_targets()
            freed = 0
            self._clean_log_add("=== Начало очистки ===")

            for key, paths in targets.items():
                var = self._clean_vars.get(key)
                if not var or not var.get():
                    continue

                if key == "recycle":
                    try:
                        # Очистка корзины через PowerShell
                        run_cmd("powershell -NoProfile -Command \"Clear-RecycleBin -Force -ErrorAction SilentlyContinue\"")
                        self._clean_log_add("🗑 Корзина очищена")
                    except Exception as e:
                        self._clean_log_add(f"⚠ Корзина: {e}")
                    continue

                for p in paths:
                    if not p or not os.path.exists(p):
                        continue
                    deleted = self._delete_dir_contents(p)
                    freed += deleted
                    if deleted > 0:
                        self._clean_log_add(f"✅ {p}: освобождено {bytes_to_gb(deleted):.3f} ГБ")

            gb = bytes_to_gb(freed)
            mb = freed / (1024 ** 2)
            disp = f"{gb:.2f} ГБ" if gb >= 0.1 else f"{mb:.1f} МБ"
            self._clean_log_add(f"=== Завершено. Освобождено: {disp} ===")
            self.root.after(0, lambda: self._clean_size_var.set(f"Освобождено: {disp}"))

        threading.Thread(target=task, daemon=True).start()

    def _delete_dir_contents(self, path: str) -> int:
        freed = 0
        try:
            for item in os.listdir(path):
                item_path = os.path.join(path, item)
                try:
                    sz = self._calc_dir_size(item_path) if os.path.isdir(item_path) \
                         else os.path.getsize(item_path)
                    if os.path.isdir(item_path):
                        shutil.rmtree(item_path, ignore_errors=True)
                    else:
                        os.remove(item_path)
                    freed += sz
                except Exception:
                    pass
        except Exception:
            pass
        return freed

    def _clean_log_add(self, msg: str):
        def _add():
            self._clean_log.configure(state="normal")
            self._clean_log.insert("end", f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
            self._clean_log.see("end")
            self._clean_log.configure(state="disabled")
        self.root.after(0, _add)

    # ----------------------------------------------------------
    # Вкладка «Автозагрузка»
    # ----------------------------------------------------------

    def _build_tab_startup(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="  ⚡ Автозагрузка  ")

        toolbar = tk.Frame(frame, bg=self.BG_DARK)
        toolbar.pack(fill="x", padx=10, pady=(8, 2))
        tk.Button(toolbar, text="↻ Обновить список",
                  bg=self.BTN_BG, fg=self.ACCENT,
                  font=("Consolas", 10, "bold"), relief="flat", cursor="hand2",
                  command=self._refresh_startup).pack(side="left", padx=4)
        tk.Button(toolbar, text="🗑 Удалить выбранное",
                  bg=self.BTN_DANGER, fg="white",
                  font=("Consolas", 10, "bold"), relief="flat", cursor="hand2",
                  command=self._delete_startup_item).pack(side="left", padx=4)
        tk.Label(toolbar,
                 text="⚠ Удаление из HKLM требует прав администратора",
                 bg=self.BG_DARK, fg=self.TEXT_WARN,
                 font=("Consolas", 9)).pack(side="right", padx=8)

        # Treeview
        cols = ("Название", "Путь", "Источник")
        self._startup_tree = ttk.Treeview(frame, columns=cols, show="headings",
                                           selectmode="browse")
        self._startup_tree.heading("Название", text="Название")
        self._startup_tree.heading("Путь", text="Путь")
        self._startup_tree.heading("Источник", text="Источник")
        self._startup_tree.column("Название", width=180, minwidth=120)
        self._startup_tree.column("Путь", width=480, minwidth=200)
        self._startup_tree.column("Источник", width=160, minwidth=100)

        vsb = ttk.Scrollbar(frame, orient="vertical", command=self._startup_tree.yview)
        hsb = ttk.Scrollbar(frame, orient="horizontal", command=self._startup_tree.xview)
        self._startup_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self._startup_tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=4)
        vsb.pack(side="right", fill="y", pady=4)
        hsb.pack(side="bottom", fill="x", padx=10)

        self._refresh_startup()

    def _get_startup_entries(self) -> list[dict]:
        entries = []

        # --- Реестр HKCU ---
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Run")
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(key, i)
                    entries.append({"name": name, "path": val,
                                    "source": "HKCU\\Run", "type": "reg_hkcu"})
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except Exception:
            pass

        # --- Реестр HKLM ---
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                 r"Software\Microsoft\Windows\CurrentVersion\Run")
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(key, i)
                    entries.append({"name": name, "path": val,
                                    "source": "HKLM\\Run", "type": "reg_hklm"})
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except Exception:
            pass

        # --- Папка автозагрузки ---
        startup_dir = os.path.join(
            os.environ.get("APPDATA", ""),
            r"Microsoft\Windows\Start Menu\Programs\Startup"
        )
        try:
            for f in os.listdir(startup_dir):
                fp = os.path.join(startup_dir, f)
                entries.append({"name": f, "path": fp,
                                 "source": "Startup Folder", "type": "folder",
                                 "folder_path": fp})
        except Exception:
            pass

        return entries

    def _refresh_startup(self):
        for item in self._startup_tree.get_children():
            self._startup_tree.delete(item)
        self._startup_entries_data = self._get_startup_entries()
        for e in self._startup_entries_data:
            self._startup_tree.insert("", "end",
                                       values=(e["name"], e["path"], e["source"]))

    def _delete_startup_item(self):
        sel = self._startup_tree.selection()
        if not sel:
            messagebox.showinfo("Внимание", "Выберите элемент для удаления")
            return
        item_idx = self._startup_tree.index(sel[0])
        if item_idx >= len(self._startup_entries_data):
            return
        entry = self._startup_entries_data[item_idx]

        if not messagebox.askyesno("Подтверждение",
                                   f"Удалить из автозагрузки:\n{entry['name']}\n\nПродолжить?"):
            return

        try:
            if entry["type"] == "reg_hkcu":
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                     r"Software\Microsoft\Windows\CurrentVersion\Run",
                                     0, winreg.KEY_WRITE)
                winreg.DeleteValue(key, entry["name"])
                winreg.CloseKey(key)
                messagebox.showinfo("Готово", f"Удалено: {entry['name']}")

            elif entry["type"] == "reg_hklm":
                if not self.admin:
                    messagebox.showwarning("Нет прав",
                                           "Для удаления из HKLM требуются права администратора")
                    return
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                     r"Software\Microsoft\Windows\CurrentVersion\Run",
                                     0, winreg.KEY_WRITE)
                winreg.DeleteValue(key, entry["name"])
                winreg.CloseKey(key)
                messagebox.showinfo("Готово", f"Удалено: {entry['name']}")

            elif entry["type"] == "folder":
                fp = entry.get("folder_path", entry["path"])
                if os.path.exists(fp):
                    os.remove(fp)
                    messagebox.showinfo("Готово", f"Удалено: {entry['name']}")

            self._refresh_startup()
        except PermissionError:
            messagebox.showerror("Ошибка", "Нет прав доступа. Запустите программу от имени администратора.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    # ----------------------------------------------------------
    # Вкладка «Системные советы»
    # ----------------------------------------------------------

    def _build_tab_tips(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="  💡 Советы  ")

        text = scrolledtext.ScrolledText(
            frame, bg=self.BG_PANEL, fg=self.TEXT_MAIN,
            font=("Consolas", 10), relief="flat",
            insertbackground=self.ACCENT, wrap="word",
            padx=16, pady=12)
        text.pack(fill="both", expand=True, padx=10, pady=10)

        TIPS = """
╔══════════════════════════════════════════════════════════════╗
║          СОВЕТЫ ПО ОПТИМИЗАЦИИ ДЛЯ ИГР И СИСТЕМЫ           ║
╚══════════════════════════════════════════════════════════════╝

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  🎮  ПОВЫШЕНИЕ FPS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. Схема электропитания
   Установите «Высокая производительность» или «Максимальная
   производительность» через Панель управления → Электропитание.
   Используйте вкладку «Ускорение игр» для быстрого переключения.

2. Параметры запуска игр (Steam)
   Правой кнопкой по игре → Свойства → Параметры запуска:
   - -novid (пропуск заставки)
   - -high   (высокий приоритет процесса, для некоторых игр)
   - +fps_max 0 (снятие лимита FPS, для Source-игр)

3. Режим совместимости
   Для старых игр: ПКМ на exe → Свойства → Совместимость.
   Отключите полноэкранную оптимизацию для лучшего fullscreen.

4. NVIDIA Control Panel
   • Управление параметрами 3D → Предпочтительный GPU: выберите дискретную карту
   • Режим управления питанием: Предпочтительна максимальная производительность
   • Вертикальная синхронизация: Выкл (или Адаптивная)
   • Отложенный рендеринг кадров: 1 (снижает задержку ввода)

5. AMD Radeon Settings
   • Anti-Lag: Включить (снижает input lag)
   • Radeon Boost: Включить (динамическое разрешение)
   • Shader Cache: Включить AMD Optimized

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  🖥  ОПТИМИЗАЦИЯ WINDOWS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

6. Визуальные эффекты
   Win+R → sysdm.cpl → Дополнительно → Быстродействие → Параметры
   → «Обеспечить наилучшее быстродействие» или настроить вручную.
   Отключите анимации, прозрачность, тени.

7. Отключение Xbox Game Bar
   Параметры → Игры → Xbox Game Bar → Выкл
   Параметры → Игры → Записать фоновый звук → Выкл
   Это освобождает CPU и RAM.

8. Файл подкачки
   Рекомендуется: 1.5–2x от объёма RAM.
   sysdm.cpl → Дополнительно → Быстродействие → Виртуальная память.
   При 16+ ГБ RAM можно уменьшить или перенести на быстрый диск.

9. Дефрагментация / Оптимизация SSD
   Для HDD: Пуск → «Дефрагментация» → запустить.
   Для SSD: Windows автоматически выполняет TRIM.

10. Очистка реестра
    Используйте CCleaner или аналоги с осторожностью.
    Создавайте точку восстановления перед очисткой.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  🌡  ТЕМПЕРАТУРА И ОХЛАЖДЕНИЕ
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

11. Нормальные рабочие температуры
    • CPU при нагрузке: < 80°C (Intel), < 85°C (AMD Ryzen)
    • GPU при нагрузке: < 85°C (большинство карт)
    Мониторинг: HWiNFO64, MSI Afterburner, GPU-Z

12. Термопаста
    Рекомендуется менять каждые 2–4 года.
    Признак необходимости: температуры выросли на 10°C+.

13. Продувка системного блока
    Раз в 6 месяцев продувайте пылесосом/баллончиком.
    Грязь в системе охлаждения = высокие температуры.

14. Кривые вентиляторов
    MSI Afterburner или BIOS → настройте агрессивную кривую
    вентиляторов для лучшего охлаждения в играх.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  🔧  ОБНОВЛЕНИЯ И ДРАЙВЕРЫ
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

15. Драйверы GPU
    Обновляйте регулярно — каждый крупный релиз может дать 5–15% FPS.
    NVIDIA: GeForce Experience или nvidia.com/drivers
    AMD: Radeon Software или amd.com/drivers

16. DirectX / Visual C++ / .NET
    Многие игры требуют актуальных версий.
    Устанавливаются вместе с игрой или с официального сайта Microsoft.

17. Драйверы чипсета
    Для AMD: AMD Chipset Drivers (amd.com)
    Для Intel: Intel Driver & Support Assistant

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  💾  ПАМЯТЬ И ХРАНИЛИЩЕ
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

18. Профиль памяти XMP/EXPO
    В BIOS включите XMP (Intel) или EXPO (AMD) для работы RAM
    на номинальной частоте (обычно 3200–6000 МГц).

19. Режим Dual Channel
    Устанавливайте оперативную память в правильные слоты
    (1 и 3 или 2 и 4 — смотрите руководство материнской платы).
    Прирост производительности 10–20%.

20. SSD для игр
    Установите игры на SSD — ускоряет загрузку в 3–5 раз.
    NVMe PCIe 4.0 даёт лучший результат для больших открытых миров.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  🛠  ПОЛЕЗНЫЕ ИНСТРУМЕНТЫ (БЕСПЛАТНЫЕ)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

• MSI Afterburner      — мониторинг GPU, оверклок, кривые вентиляторов
• HWiNFO64             — детальный мониторинг всей системы
• GPU-Z                — информация о видеокарте
• CPU-Z                — информация о процессоре и памяти
• CrystalDiskInfo      — состояние дисков (S.M.A.R.T.)
• Process Lasso        — управление приоритетами процессов
• LatencyMon           — анализ задержек системы (DPC latency)
• RAMMap               — анализ использования памяти
• Autoruns             — управление автозагрузкой (Sysinternals)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ⚠  ВАЖНЫЕ ПРЕДОСТЕРЕЖЕНИЯ
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

• Всегда создавайте точку восстановления перед изменением системы
• Не отключайте службы Windows, не зная их назначения
• Оверклок без охлаждения может повредить железо
• Антивирус должен оставаться активным для безопасности
• Скачивайте драйверы только с официальных сайтов производителей
"""
        text.insert("1.0", TIPS)
        text.configure(state="disabled")

    # ----------------------------------------------------------
    # Вкладка «Зависимости»
    # ----------------------------------------------------------

    def _build_tab_deps(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="  📦 Зависимости  ")

        # --- Верхняя панель управления ---
        toolbar = tk.Frame(frame, bg=self.BG_DARK)
        toolbar.pack(fill="x", padx=10, pady=(10, 4))

        tk.Label(toolbar, text="Управление Python-библиотеками",
                 bg=self.BG_DARK, fg=self.ACCENT,
                 font=("Consolas", 12, "bold")).pack(side="left")

        tk.Button(toolbar, text="↻ Проверить",
                  bg=self.BTN_BG, fg=self.ACCENT,
                  font=("Consolas", 10, "bold"), relief="flat", cursor="hand2",
                  command=self._refresh_deps).pack(side="right", padx=4)

        tk.Button(toolbar, text="⬇ Установить все",
                  bg="#1b5e20", fg=self.TEXT_OK,
                  font=("Consolas", 10, "bold"), relief="flat", cursor="hand2",
                  command=self._install_all_missing).pack(side="right", padx=4)

        # --- Таблица зависимостей ---
        cols = ("Пакет", "Описание", "Мин. версия", "Установлена", "Статус")
        self._deps_tree = ttk.Treeview(frame, columns=cols, show="headings",
                                        selectmode="browse", height=6)
        self._deps_tree.heading("Пакет",        text="Пакет")
        self._deps_tree.heading("Описание",     text="Описание")
        self._deps_tree.heading("Мин. версия",  text="Мин. версия")
        self._deps_tree.heading("Установлена",  text="Установлена")
        self._deps_tree.heading("Статус",       text="Статус")

        self._deps_tree.column("Пакет",       width=90,  minwidth=70)
        self._deps_tree.column("Описание",    width=300, minwidth=180)
        self._deps_tree.column("Мин. версия", width=90,  minwidth=70)
        self._deps_tree.column("Установлена", width=90,  minwidth=70)
        self._deps_tree.column("Статус",      width=120, minwidth=80)

        # Цветовые теги строк
        self._deps_tree.tag_configure("ok",      foreground=self.TEXT_OK)
        self._deps_tree.tag_configure("missing",  foreground=self.TEXT_ERR)
        self._deps_tree.tag_configure("optional", foreground=self.TEXT_WARN)

        vsb = ttk.Scrollbar(frame, orient="vertical", command=self._deps_tree.yview)
        self._deps_tree.configure(yscrollcommand=vsb.set)
        self._deps_tree.pack(side="left", fill="x", expand=False,
                              padx=(10, 0), pady=4)
        vsb.pack(side="left", fill="y", pady=4)

        # --- Кнопки для выбранного пакета ---
        action_frame = tk.Frame(frame, bg=self.BG_DARK)
        action_frame.pack(fill="x", padx=10, pady=(0, 4))

        tk.Label(action_frame, text="Для выбранного пакета:",
                 bg=self.BG_DARK, fg=self.TEXT_DIM,
                 font=("Consolas", 9)).pack(side="left", padx=(0, 8))

        tk.Button(action_frame, text="⬇ Установить",
                  bg="#1b5e20", fg=self.TEXT_OK,
                  font=("Consolas", 9, "bold"), relief="flat", cursor="hand2",
                  command=self._install_selected_dep).pack(side="left", padx=4)

        tk.Button(action_frame, text="⬆ Обновить",
                  bg=self.BTN_BG, fg=self.ACCENT,
                  font=("Consolas", 9, "bold"), relief="flat", cursor="hand2",
                  command=self._upgrade_selected_dep).pack(side="left", padx=4)

        tk.Button(action_frame, text="🗑 Удалить",
                  bg=self.BTN_DANGER, fg="white",
                  font=("Consolas", 9, "bold"), relief="flat", cursor="hand2",
                  command=self._uninstall_selected_dep).pack(side="left", padx=4)

        # Подсказка о перезапуске
        tk.Label(action_frame,
                 text="⚠ После установки требуется перезапуск программы",
                 bg=self.BG_DARK, fg=self.TEXT_WARN,
                 font=("Consolas", 8)).pack(side="right", padx=8)

        # --- Лог pip ---
        log_label_row = tk.Frame(frame, bg=self.BG_DARK)
        log_label_row.pack(fill="x", padx=10)
        tk.Label(log_label_row, text="Вывод pip:",
                 bg=self.BG_DARK, fg=self.TEXT_DIM,
                 font=("Consolas", 9)).pack(side="left")
        tk.Button(log_label_row, text="Очистить",
                  bg=self.BG_PANEL, fg=self.TEXT_DIM,
                  font=("Consolas", 8), relief="flat", cursor="hand2",
                  command=self._clear_deps_log).pack(side="right", padx=4)

        self._deps_log = scrolledtext.ScrolledText(
            frame, height=10, bg=self.BG_PANEL, fg=self.TEXT_MAIN,
            font=("Consolas", 9), relief="flat", state="disabled",
            insertbackground=self.ACCENT)
        self._deps_log.pack(fill="both", expand=True, padx=10, pady=(2, 10))

        # Теги расцветки лога
        self._deps_log.tag_configure("ok",   foreground=self.TEXT_OK)
        self._deps_log.tag_configure("err",  foreground=self.TEXT_ERR)
        self._deps_log.tag_configure("warn", foreground=self.TEXT_WARN)
        self._deps_log.tag_configure("info", foreground=self.ACCENT)

        # Первичное заполнение таблицы
        self._refresh_deps()

    def _deps_log_add(self, msg: str, tag: str = ""):
        """Добавляет строку в лог зависимостей (thread-safe)."""
        def _add():
            self._deps_log.configure(state="normal")
            ts = datetime.now().strftime("%H:%M:%S")
            self._deps_log.insert("end", f"[{ts}] {msg}\n", tag)
            self._deps_log.see("end")
            self._deps_log.configure(state="disabled")
        self.root.after(0, _add)

    def _clear_deps_log(self):
        self._deps_log.configure(state="normal")
        self._deps_log.delete("1.0", "end")
        self._deps_log.configure(state="disabled")

    def _refresh_deps(self):
        """Перечитывает статус всех зависимостей и обновляет таблицу."""
        for item in self._deps_tree.get_children():
            self._deps_tree.delete(item)

        statuses = check_all_deps()
        missing_required = []
        for s in statuses:
            if s["installed"]:
                status_text = "✅ Установлен"
                tag = "ok"
            elif s["required"]:
                status_text = "❌ Отсутствует!"
                tag = "missing"
                missing_required.append(s["pip_name"])
            else:
                status_text = "— Опциональный"
                tag = "optional"

            self._deps_tree.insert("", "end", values=(
                s["pip_name"],
                s["description"],
                s["version_min"],
                s["version"],
                status_text,
            ), tags=(tag,))

        # Если есть обязательные отсутствующие — предложить установить
        if missing_required:
            self._deps_log_add(
                f"⚠ Не установлены обязательные пакеты: {', '.join(missing_required)}. "
                "Нажмите «Установить все» для автоматической установки.", "warn"
            )

    def _get_selected_dep(self) -> dict | None:
        """Возвращает данные выбранной в таблице зависимости."""
        sel = self._deps_tree.selection()
        if not sel:
            messagebox.showinfo("Внимание", "Выберите пакет в таблице")
            return None
        idx = self._deps_tree.index(sel[0])
        statuses = check_all_deps()
        if idx < len(statuses):
            return statuses[idx]
        return None

    def _install_dep(self, pip_name: str, label: str = ""):
        """Устанавливает пакет в фоновом потоке."""
        lbl = label or pip_name

        def task():
            self._deps_log_add(f"⬇ Установка {lbl}...", "info")
            ok = pip_install(pip_name, log_cb=lambda m: self._deps_log_add(m))
            if ok:
                self._deps_log_add(f"✅ {lbl} успешно установлен", "ok")
                self._deps_log_add(
                    "ℹ Перезапустите программу для применения изменений", "warn"
                )
            else:
                self._deps_log_add(f"❌ Ошибка установки {lbl}", "err")
            self.root.after(0, self._refresh_deps)

        threading.Thread(target=task, daemon=True).start()

    def _install_selected_dep(self):
        dep = self._get_selected_dep()
        if dep:
            if dep["installed"]:
                messagebox.showinfo("Информация",
                                    f"{dep['pip_name']} уже установлен (версия {dep['version']})")
                return
            self._install_dep(dep["pip_name"])

    def _upgrade_selected_dep(self):
        dep = self._get_selected_dep()
        if dep:
            self._install_dep(dep["pip_name"], label=f"{dep['pip_name']} (обновление)")

    def _uninstall_selected_dep(self):
        dep = self._get_selected_dep()
        if not dep:
            return
        if dep["required"]:
            if not messagebox.askyesno(
                "Предупреждение",
                f"{dep['pip_name']} — обязательная зависимость.\n"
                "После удаления часть функций перестанет работать.\nПродолжить?"
            ):
                return
        elif not dep["installed"]:
            messagebox.showinfo("Информация", f"{dep['pip_name']} не установлен")
            return
        else:
            if not messagebox.askyesno("Подтверждение",
                                        f"Удалить пакет {dep['pip_name']}?"):
                return

        def task():
            self._deps_log_add(f"🗑 Удаление {dep['pip_name']}...", "warn")
            ok = pip_uninstall(dep["pip_name"], log_cb=lambda m: self._deps_log_add(m))
            if ok:
                self._deps_log_add(f"✅ {dep['pip_name']} удалён", "ok")
                self._deps_log_add(
                    "ℹ Перезапустите программу для применения изменений", "warn"
                )
            else:
                self._deps_log_add(f"❌ Ошибка удаления {dep['pip_name']}", "err")
            self.root.after(0, self._refresh_deps)

        threading.Thread(target=task, daemon=True).start()

    def _install_all_missing(self):
        """Устанавливает все отсутствующие зависимости последовательно."""
        statuses = check_all_deps()
        missing = [s for s in statuses if not s["installed"]]
        if not missing:
            messagebox.showinfo("Готово", "Все зависимости уже установлены!")
            return

        names = ", ".join(s["pip_name"] for s in missing)
        if not messagebox.askyesno("Установка зависимостей",
                                    f"Будет установлено: {names}\n\nПродолжить?"):
            return

        def task():
            self._deps_log_add(f"=== Установка {len(missing)} пакетов ===", "info")
            for s in missing:
                self._deps_log_add(f"⬇ Устанавливаю {s['pip_name']}...", "info")
                ok = pip_install(s["pip_name"], log_cb=lambda m: self._deps_log_add(m))
                if ok:
                    self._deps_log_add(f"✅ {s['pip_name']} установлен", "ok")
                else:
                    self._deps_log_add(f"❌ Ошибка установки {s['pip_name']}", "err")
            self._deps_log_add("=== Завершено. Перезапустите программу ===", "warn")
            self.root.after(0, self._refresh_deps)
            self.root.after(0, lambda: messagebox.showinfo(
                "Готово",
                "Установка завершена.\n\nПерезапустите программу для применения изменений."
            ))

        threading.Thread(target=task, daemon=True).start()

    # ----------------------------------------------------------
    # Вспомогательные методы
    # ----------------------------------------------------------

    def _show_about(self):
        win = tk.Toplevel(self.root)
        win.title("О программе")
        win.geometry("440x340")
        win.configure(bg=self.BG_DARK)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        tk.Label(win, text="⚡ " + self.TITLE,
                 bg=self.BG_DARK, fg=self.ACCENT,
                 font=("Consolas", 14, "bold")).pack(pady=(20, 4))
        tk.Label(win, text=f"Версия {self.VERSION}",
                 bg=self.BG_DARK, fg=self.TEXT_DIM,
                 font=("Consolas", 10)).pack()

        statuses = check_all_deps()
        dep_lines = []
        for s in statuses:
            icon = "✅" if s["installed"] else ("❌" if s["required"] else "—")
            dep_lines.append(f"  {icon} {s['pip_name']:<12} v{s['version']}")

        info = [
            f"Python {platform.python_version()}",
            f"ОС: Windows {platform.win32_ver()[0]}",
            f"Права администратора: {'Да ✅' if self.admin else 'Нет ⚠'}",
            "",
            "Зависимости:",
        ] + dep_lines

        tk.Label(win, text="\n".join(info),
                 bg=self.BG_DARK, fg=self.TEXT_MAIN,
                 font=("Consolas", 9), justify="left").pack(pady=12, padx=24, anchor="w")

        tk.Button(win, text="Закрыть",
                  bg=self.BTN_BG, fg=self.ACCENT,
                  font=("Consolas", 10), relief="flat", cursor="hand2",
                  command=win.destroy).pack(pady=8)

    def _on_close(self):
        self.monitor_running = False
        if self.game_mode_active:
            if messagebox.askyesno("Выход",
                                   "Игровой режим активен. Выключить перед выходом?"):
                self._disable_game_mode()
                self.root.after(1500, self.root.destroy)
                return
        self.root.destroy()


# ============================================================
# Точка входа
# ============================================================

def main():
    # Проверка платформы
    if platform.system() != "Windows":
        print("Эта программа предназначена только для Windows.")
        sys.exit(1)

    if not PSUTIL_AVAILABLE:
        print("ПРЕДУПРЕЖДЕНИЕ: psutil не установлен. Установите: pip install psutil")

    root = tk.Tk()
    app = OptimizerApp(root)

    # Проверка отсутствующих зависимостей при старте
    def _check_missing_on_start():
        statuses = check_all_deps()
        missing_required = [s for s in statuses if s["required"] and not s["installed"]]
        missing_optional = [s for s in statuses if not s["required"] and not s["installed"]]

        if missing_required:
            names = ", ".join(s["pip_name"] for s in missing_required)
            answer = messagebox.askyesno(
                "Отсутствуют обязательные зависимости",
                f"Не установлены обязательные библиотеки:\n  {names}\n\n"
                "Без них мониторинг и другие функции не работают.\n\n"
                "Установить автоматически сейчас?"
            )
            if answer:
                # Переключаемся на вкладку зависимостей и запускаем установку
                app.notebook.select(5)   # индекс вкладки «Зависимости»
                app._install_all_missing()
        elif missing_optional:
            names = ", ".join(s["pip_name"] for s in missing_optional)
            answer = messagebox.askyesno(
                "Опциональные зависимости",
                f"Не установлены опциональные библиотеки:\n  {names}\n\n"
                "Они расширяют функциональность (GPU-мониторинг и др.).\n\n"
                "Установить?"
            )
            if answer:
                app.notebook.select(5)
                app._install_all_missing()

    root.after(1000, _check_missing_on_start)

    # Предупреждение о правах
    if not app.admin:
        root.after(800, lambda: messagebox.showwarning(
            "Ограниченные права",
            "Программа запущена без прав администратора.\n\n"
            "Часть функций будет недоступна:\n"
            "• Управление службами\n"
            "• Схемы электропитания\n"
            "• Удаление некоторых файлов\n"
            "• Удаление записей HKLM автозагрузки\n\n"
            "Нажмите «Повысить права» в заголовке для перезапуска."
        ))

    root.mainloop()


if __name__ == "__main__":
    main()
