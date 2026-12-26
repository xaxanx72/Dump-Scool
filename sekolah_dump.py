#!/usr/bin/env python3
"""Sekolah Dumper — client CLI v1.9.0."""
from __future__ import annotations

import atexit
import csv
import getpass
import importlib.util
import json
import logging
import os
import queue
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from threading import Thread

CLIENT_VERSION = "1.9.0"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


BASE_DIR = Path(os.environ.get("SEKOLAH_DUMP_HOME") or (Path.home() / ".sekolah_dump")).expanduser()
LOG_DIR = BASE_DIR / "logs"
CONFIG_PATH = BASE_DIR / "config.json"
ACTIVITY_LOG = LOG_DIR / "activity.log"
INSTALL_LOG = LOG_DIR / "install.log"
DUMPS_DIR = BASE_DIR / "dumps"
for _d in (BASE_DIR, LOG_DIR, DUMPS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


# ------------------------------ SETUP UI ------------------------------------
_IS_TTY = sys.stdout.isatty()
_ANIM = _IS_TTY and not os.environ.get("SEKOLAH_NO_ANIM")
_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
_R = "\033[0m"
_B = "\033[1m"
_D = "\033[2m"
_C = "\033[96m"
_G = "\033[92m"
_RED = "\033[91m"


def _c(code: str, text: str) -> str:
    return f"{code}{text}{_R}" if _IS_TTY else text


def _setup_header() -> None:
    if _IS_TTY:
        sys.stdout.write("\033[2J\033[H")
    logo = (
        "███████╗███████╗██╗  ██╗ ██████╗ ██╗      █████╗ ██╗  ██╗\n"
        "██╔════╝██╔════╝██║ ██╔╝██╔═══██╗██║     ██╔══██╗██║  ██║\n"
        "███████╗█████╗  █████╔╝ ██║   ██║██║     ███████║███████║\n"
        "╚════██║██╔══╝  ██╔═██╗ ██║   ██║██║     ██╔══██║██╔══██║\n"
        "███████║███████╗██║  ██╗╚██████╔╝███████╗██║  ██║██║  ██║\n"
        "╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝"
    )
    for line in logo.splitlines():
        print(_c(_B + _C, line))
    print(_c(_B, "          S E T U P   D E P E N D E N S I"))
    print()


def _setup_box(title: str, lines: list[str], color: str = _C) -> None:
    width = max([len(x) for x in lines] + [len(title) + 4])
    top = f"╭─ {title} " + "─" * max(0, width - len(title) - 1) + "╮"
    bottom = "╰" + "─" * (len(top) - 2) + "╯"
    print(_c(color, top))
    for line in lines:
        print(_c(color, "│") + " " + line.ljust(width) + " " + _c(color, "│"))
    print(_c(color, bottom))


def _run_install(label: str, cmd: list[str], logf) -> int:
    proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT)
    if not _ANIM:
        print(f"  › {label}")
        return proc.wait()
    start = time.time()
    i = 0
    while proc.poll() is None:
        elapsed = time.time() - start
        sys.stdout.write(
            f"\r  {_C}{_FRAMES[i % len(_FRAMES)]}{_R} {label} {_D}{elapsed:4.1f}s{_R}"
        )
        sys.stdout.flush()
        time.sleep(0.08)
        i += 1
    sys.stdout.write("\r" + " " * (len(label) + 28) + "\r")
    sys.stdout.flush()
    return proc.wait()


def _install_log(msg: str) -> None:
    try:
        with open(INSTALL_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{_now()}] {msg}\n")
    except OSError:
        pass


# ------------------------------ EYE DEPS ------------------------------------
EYE_MODULES = (
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("PIL", "Pillow"),
    ("pygame", "pygame"),
    ("moderngl", "moderngl"),
)
EYE_REQ_FILE = Path(__file__).resolve().parent / "requirements-eye.txt"
EYE_FAIL_MARKER = BASE_DIR / "eye_deps_failed"


def _is_termux() -> bool:
    return "TERMUX_VERSION" in os.environ or "com.termux" in os.environ.get("PREFIX", "")


def _has_display() -> bool:
    if sys.platform.startswith(("win", "darwin")):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _configured_eye_mode() -> str:
    env = os.environ.get("SEKOLAH_EYE", "").strip().lower()
    if env in ("auto", "mini", "full", "ascii", "off"):
        return env
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and raw.get("eye"):
            return str(raw["eye"]).strip().lower()
    except (OSError, ValueError):
        pass
    return "auto"


def _eye_gpu_eligible() -> bool:
    if _is_termux() or not _has_display():
        return False
    if _configured_eye_mode() in ("off", "ascii"):
        return False
    return True


def _eye_missing_pkgs() -> list[str]:
    return [pkg for mod, pkg in EYE_MODULES if importlib.util.find_spec(mod) is None]


def _eye_pip_install(missing: list[str], logf) -> int:
    base = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    if EYE_REQ_FILE.is_file():
        base += ["-r", str(EYE_REQ_FILE)]
    else:
        base += missing
    rc = _run_install("Memasang modul visual 3D...", base, logf)
    if rc != 0:
        rc = _run_install("Coba ulang --break-system-packages...",
                          base + ["--break-system-packages"], logf)
    return rc


def _ensure_eye_deps() -> None:
    """Siapkan modul GPU eye di desktop. Gagal bukan masalah — fallback ASCII."""
    if not _eye_gpu_eligible():
        return
    missing = _eye_missing_pkgs()
    if not missing or EYE_FAIL_MARKER.exists():
        return
    _install_log("Modul visual 3D belum ada: " + ", ".join(missing))
    _setup_header()
    _setup_box("SETUP VISUAL 3D (OPSIONAL)", [
        f"Paket  : {', '.join(missing)}",
        f"Python : {sys.executable} ({sys.version.split()[0]})",
        f"Log    : {INSTALL_LOG}",
        "Gagal? Tool tetap jalan pakai eye ASCII.",
    ])
    print()
    with open(INSTALL_LOG, "a", encoding="utf-8") as logf:
        _install_log("Install eye: " + ", ".join(missing))
        rc = _eye_pip_install(missing, logf)
    print()
    if rc != 0:
        _install_log(f"Install modul visual gagal (exit {rc}) — fallback ASCII")
        try:
            EYE_FAIL_MARKER.write_text(f"{_now()} exit={rc}\n", encoding="utf-8")
        except OSError:
            pass
        _setup_box("VISUAL 3D DILEWATI", [
            "Modul visual belum siap — eye ASCII tetap aktif.",
            "Coba pasang manual kapan-kapan:",
            f"  {sys.executable} -m pip install -r {EYE_REQ_FILE.name}",
            f"Hapus penanda gagal buat coba lagi: {EYE_FAIL_MARKER}",
        ], _RED)
        print()
        return
    _install_log("Install modul visual selesai: " + ", ".join(missing))
    _setup_box("VISUAL 3D SIAP", [
        f"Paket : {', '.join(missing)}",
        "Status: OK — eye 3D aktif.",
    ], _G)
    print()
    if _ANIM:
        time.sleep(0.5)


def _ensure_deps() -> None:
    missing = [
        pkg for mod, pkg in (("requests", "requests"), ("rich", "rich"))
        if importlib.util.find_spec(mod) is None
    ]
    if not missing:
        _ensure_eye_deps()
        return
    _install_log("Dependensi belum ada: " + ", ".join(missing))
    _setup_header()
    _setup_box("SETUP DEPENDENSI", [
        f"Paket  : {', '.join(missing)}",
        f"Python : {sys.executable} ({sys.version.split()[0]})",
        f"Log    : {INSTALL_LOG}",
    ])
    print()
    base = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    with open(INSTALL_LOG, "a", encoding="utf-8") as logf:
        _install_log("Install: " + ", ".join(missing))
        rc = _run_install("Menginstal paket via pip...", base + missing, logf)
        if rc != 0:
            rc = _run_install("Coba ulang --break-system-packages...",
                              base + ["--break-system-packages"] + missing, logf)
        if rc != 0 and shutil.which("apt-get"):
            rc = _run_install("Fallback apt-get...",
                              ["apt-get", "install", "-y", "--no-install-recommends",
                               "python3-requests", "python3-rich"], logf)
    print()
    if rc != 0:
        _install_log(f"Install gagal (exit {rc})")
        _setup_box("INSTALASI GAGAL", [
            f"Kode keluar : {rc}",
            f"Cek log     : {INSTALL_LOG}",
            f"Manual      : {sys.executable} -m pip install {' '.join(missing)}",
        ], _RED)
        sys.exit(1)
    _install_log("Install selesai: " + ", ".join(missing))
    _setup_box("INSTALASI SELESAI", [
        f"Paket : {', '.join(missing)}",
        "Status: OK — membuka tools...",
    ], _G)
    print()
    sys.stdout.flush()
    if _ANIM:
        time.sleep(0.6)
    os.execv(sys.executable, [sys.executable, *sys.argv])


_ensure_deps()

import requests  # noqa: E402
from rich.console import Console, Group  # noqa: E402
from rich.live import Live  # noqa: E402
from rich.markup import escape  # noqa: E402
from rich.panel import Panel  # noqa: E402
from rich.spinner import Spinner  # noqa: E402
from rich.table import Table  # noqa: E402
from rich.text import Text  # noqa: E402


# ------------------------------ CONFIG --------------------------------------
DEFAULT_CONFIG = {
    "config_version": 5,
    "server_url": "http://127.0.0.1:8080",
    "preview_rows": 25,
    "timeout": 120,
    "eye": "auto",
}

_EYE_MODES = ("auto", "mini", "full", "ascii", "off")


def _as_int(value, fallback: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(value))
    except (TypeError, ValueError):
        return fallback


def _load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    file_cfg = {}
    existed = CONFIG_PATH.exists()
    if existed:
        try:
            loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                file_cfg = loaded
        except (OSError, ValueError):
            _install_log("config.json rusak, pakai default")
    for key in DEFAULT_CONFIG:
        if key == "config_version":
            continue
        if key in file_cfg:
            cfg[key] = file_cfg[key]
    for key, env in (("server_url", "SEKOLAH_SERVER_URL"),):
        if os.environ.get(env):
            cfg[key] = os.environ[env]
    cfg["preview_rows"] = _as_int(cfg.get("preview_rows"), 25)
    cfg["timeout"] = _as_int(cfg.get("timeout"), 120)
    eye_mode = str(cfg.get("eye") or "auto").strip().lower()
    if eye_mode not in _EYE_MODES:
        eye_mode = "auto"
    cfg["eye"] = eye_mode
    cfg["server_url"] = str(cfg.get("server_url") or DEFAULT_CONFIG["server_url"]).strip().rstrip("/")
    if not existed or file_cfg.get("config_version") != DEFAULT_CONFIG["config_version"]:
        _save_config(cfg)
    eye_env = os.environ.get("SEKOLAH_EYE", "").strip().lower()
    if eye_env in _EYE_MODES:
        cfg["eye"] = eye_env
    return cfg


def _save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError:
        pass


CFG = _load_config()

logging.basicConfig(
    filename=str(ACTIVITY_LOG),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    encoding="utf-8",
)
log = logging.getLogger("sekolah-client")

console = Console(highlight=False)
ANIM = console.is_terminal and not os.environ.get("SEKOLAH_NO_ANIM")

SESSION = {"token": None, "user": None}


# ------------------------------ EYE BRIDGE ----------------------------------
EYE_STATE_PATH = BASE_DIR / "eye_state.json"
EYE_DIR = Path(__file__).resolve().parent / "eye"


class EyeBridge:
    """Jembatan ke companion eye GPU + fallback ASCII.

    Mode (config `eye`):
      auto   -> GPU mini kalau semua modul + display ada, kalau tidak ASCII
      mini   -> paksa GPU mini (fallback ASCII kalau gagal)
      full   -> paksa GPU 540x960 (fallback ASCII kalau gagal)
      ascii  -> paksa eye ASCII di terminal
      off    -> matikan total
    """

    def __init__(self) -> None:
        self.mode = str(CFG.get("eye") or "auto")
        self.proc = None
        self.gpu = False
        self.ascii = False
        self.started = False
        self.state_mode = "breathe"
        self.seq = 0

    def _gpu_ready(self) -> bool:
        if self.mode in ("ascii", "off"):
            return False
        if _is_termux() or not _has_display():
            return False
        if not (EYE_DIR / "companion.py").is_file():
            return False
        return all(importlib.util.find_spec(mod) for mod, _ in EYE_MODULES)

    def start(self) -> None:
        if self.started:
            return
        self.started = True
        if self.mode == "off" or not console.is_terminal:
            return
        if os.environ.get("SEKOLAH_NO_ANIM") and self.mode == "auto":
            return
        if self._gpu_ready():
            try:
                cmd = [sys.executable, str(EYE_DIR / "companion.py"),
                       "--state", str(EYE_STATE_PATH),
                       "--parent-pid", str(os.getpid()),
                       "--size", "full" if self.mode == "full" else "mini"]
                kwargs = {"stdin": subprocess.DEVNULL,
                          "stdout": subprocess.DEVNULL,
                          "stderr": subprocess.DEVNULL}
                if os.name == "nt":
                    kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                self.proc = subprocess.Popen(cmd, **kwargs)
                self.gpu = True
                log.info("Eye companion GPU dijalankan (%s)", self.mode)
            except OSError as exc:
                log.warning("Gagal menjalankan eye companion: %s", exc)
                self.proc = None
        if self.proc is None:
            self.ascii = True
        self._write("boot", event="start")

    def _check_proc(self) -> None:
        if self.gpu and self.proc is not None and self.proc.poll() is not None:
            log.info("Eye companion berhenti (exit %s) — pindah ke eye ASCII", self.proc.returncode)
            self.gpu = False
            self.proc = None
            self.ascii = True

    def event(self, mode: str, progress: float | None = None, event: str | None = None) -> None:
        self.state_mode = mode
        if not self.started or self.mode == "off":
            return
        self._check_proc()
        self._write(mode, progress=progress, event=event)

    def _write(self, mode: str, progress: float | None = None, event: str | None = None) -> None:
        if not self.gpu or self.proc is None or self.proc.poll() is not None:
            return
        self.seq += 1
        payload = {"seq": self.seq, "mode": mode, "progress": progress,
                   "event": event, "ts": time.time()}
        try:
            tmp = EYE_STATE_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(tmp, EYE_STATE_PATH)
        except OSError:
            pass

    def stop(self) -> None:
        if self.proc is not None:
            self.state_mode = "shutdown"
            self._write("shutdown", event="exit")
            try:
                self.proc.wait(timeout=1.5)
            except Exception:
                try:
                    self.proc.terminate()
                    self.proc.wait(timeout=1.0)
                except Exception:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
            self.proc = None
        self.gpu = False


EYE = EyeBridge()
atexit.register(EYE.stop)


def _ascii_eye_lines():
    """Baris eye ASCII buat banner (kosong kalau mode GPU/off)."""
    if not EYE.ascii:
        return []
    try:
        from eye import ascii_eye
        return ascii_eye.eye_lines(ascii_eye.mode_for_state(EYE.state_mode))
    except Exception:
        return []


def _ascii_live_frame(state: str, elapsed: float, progress: float | None = None):
    """Frame eye ASCII beranimasi buat Rich Live (None kalau bukan mode ASCII)."""
    if not EYE.ascii:
        return None
    try:
        from eye import ascii_eye
        return ascii_eye.live_text(state, elapsed, progress)
    except Exception:
        return None


# ------------------------------ CONNECTION ----------------------------------
def _script_dir() -> Path:
    return Path(__file__).resolve().parent


def _server_dirs() -> list[Path]:
    here = _script_dir()
    return [here / "server", Path.cwd() / "server", here.parent / "server"]


def _probe(url: str, timeout: float = 2.5) -> bool:
    try:
        r = requests.get(url.rstrip("/") + "/", timeout=timeout,
                         headers={"Accept": "application/json"})
        if r.status_code != 200:
            return False
        data = r.json()
        return isinstance(data, dict) and data.get("ok") is True
    except (requests.RequestException, ValueError):
        return False


def _tunnel_urls() -> list[str]:
    urls = []
    for sdir in _server_dirs():
        f = sdir / "logs" / "tunnel_url.txt"
        try:
            val = f.read_text(encoding="utf-8").strip().splitlines()[0].strip()
        except (OSError, IndexError):
            continue
        if val.startswith(("http://", "https://")) and val not in urls:
            urls.append(val)
    return urls


def _ensure_local_server_config(sdir: Path) -> bool:
    """Pastikan server punya config. Salin dari instalasi lain dulu, lalu example."""
    cfg = sdir / "server_config.json"
    if cfg.is_file():
        return True
    candidates: list[Path] = []
    for d in _server_dirs():
        if d.resolve() != sdir.resolve():
            candidates.append(d / "server_config.json")
    try:
        for child in Path.home().iterdir():
            if child.is_dir():
                candidates.append(child / "server" / "server_config.json")
    except OSError:
        pass
    for cand in candidates:
        try:
            if cand.is_file() and cand.resolve() != cfg.resolve():
                shutil.copy2(cand, cfg)
                log.info("Config server disalin dari %s", cand)
                return True
        except OSError:
            continue
    example = sdir / "server_config.example.json"
    if example.is_file():
        try:
            shutil.copy2(example, cfg)
            log.info("Config server dibuat dari example: %s", cfg)
            return True
        except OSError:
            return False
    return False


def _start_local_server() -> bool:
    for sdir in _server_dirs():
        script = sdir / "server.py"
        if script.is_file():
            try:
                _ensure_local_server_config(sdir)
                logs = sdir / "logs"
                logs.mkdir(parents=True, exist_ok=True)
                out = open(logs / "server.log", "a", encoding="utf-8")
                proc = subprocess.Popen(
                    [sys.executable, str(script)],
                    cwd=str(sdir), stdin=subprocess.DEVNULL,
                    stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
                )
                out.close()
                for _ in range(32):
                    if proc.poll() is not None:
                        break
                    if _probe("http://127.0.0.1:8080", 1.0):
                        return True
                    time.sleep(0.25)
            except OSError:
                continue
    return False


def _candidate_urls() -> list[str]:
    seen, out = set(), []
    for url in [CFG["server_url"], "http://127.0.0.1:8080", "http://localhost:8080", *_tunnel_urls()]:
        url = str(url).strip().rstrip("/")
        if url and url not in seen:
            seen.add(url)
            out.append(url)
    return out


def _live_call(label: str, fn, minimum: float = 0.3):
    result: queue.Queue = queue.Queue()

    def worker():
        try:
            result.put(fn())
        except Exception as exc:  # noqa: BLE001
            result.put({"ok": False, "code": "network",
                        "message": f"Kesalahan internal klien: {exc.__class__.__name__}"})

    start = time.time()
    Thread(target=worker, daemon=True).start()
    if not ANIM:
        console.print(f"[cyan]{escape(label)}...[/]")
        while result.empty():
            time.sleep(0.05)
        return result.get()
    with Live(console=console, transient=True, refresh_per_second=20) as live:
        while result.empty():
            elapsed = time.time() - start
            spinner = Spinner("dots2", text=Text(f" {label}  {elapsed:.1f}s", style="cyan"))
            frame = _ascii_live_frame("scan", elapsed)
            live.update(Group(frame, Text(""), spinner) if frame is not None else spinner)
            time.sleep(0.05)
        if time.time() - start < minimum:
            time.sleep(minimum - (time.time() - start))
        return result.get()


def _prompt_server_url() -> str | None:
    console.print()
    console.print("[bold cyan]?[/] [bold]Alamat server[/] [dim](Enter = scan ulang, 0 = keluar)[/]: ", end="")
    try:
        raw = input().strip()
    except (EOFError, KeyboardInterrupt):
        return None
    if raw in ("0", "q", "exit"):
        return None
    if raw:
        if not raw.startswith(("http://", "https://")):
            raw = "http://" + raw
        return raw.rstrip("/")
    return ""


def ensure_connection() -> bool:
    console.print(Panel(
        "[bold cyan]SEKOLAH DUMPER[/]  [dim]v" + CLIENT_VERSION + "[/]\n"
        f"[dim]Backend:[/] {escape(CFG['server_url'])}",
        border_style="cyan", padding=(1, 2),
    ))
    first = True
    while True:
        if first:
            EYE.event("scan")
            ok = _live_call("Memeriksa koneksi backend", lambda: _probe(CFG["server_url"], 3.0))
            if ok:
                EYE.event("breathe")
                return True
            if _start_local_server():
                CFG["server_url"] = "http://127.0.0.1:8080"
                _save_config(CFG)
                console.print("[bold green]● Backend lokal dinyalakan[/] [dim](127.0.0.1:8080)[/]")
                return True
            for url in _candidate_urls():
                if url == CFG["server_url"]:
                    continue
                if _probe(url, 2.0):
                    CFG["server_url"] = url
                    _save_config(CFG)
                    console.print(f"[bold green]● Terhubung ke[/] [bold]{escape(url)}[/]")
                    EYE.event("breathe")
                    return True
            first = False
        console.print(Panel(
            "[bold red]TIDAK TERHUBUNG KE SERVER[/]\n"
            f"[dim]URL:[/] {escape(CFG['server_url'])}\n"
            "[dim]Backend mati atau alamatnya salah.[/]",
            border_style="red",
        ))
        answer = _prompt_server_url()
        if answer is None:
            return False
        if answer:
            CFG["server_url"] = answer
            _save_config(CFG)
        if _live_call("Memeriksa koneksi backend", lambda: _probe(CFG["server_url"], 3.0)):
            console.print(f"[bold green]● Terhubung ke[/] [bold]{escape(CFG['server_url'])}[/]")
            EYE.event("breathe")
            return True


def api_url(path: str) -> str:
    p = path if path.startswith("/") else "/" + path
    return CFG["server_url"].rstrip("/") + p


def api_call(method: str, path: str, body: dict | None = None, timeout: float = 30) -> dict:
    headers = {"Accept": "application/json", "User-Agent": f"sekolah-dumper/{CLIENT_VERSION}"}
    if SESSION.get("token"):
        headers["Authorization"] = "Bearer " + str(SESSION["token"])
    try:
        r = requests.request(method, api_url(path), json=body, headers=headers, timeout=(5, timeout))
    except requests.Timeout:
        return {"ok": False, "code": "network", "message": "Server tidak merespons (timeout)."}
    except requests.RequestException as exc:
        return {"ok": False, "code": "network",
                "message": f"Tidak bisa terhubung ke {CFG['server_url']} ({exc.__class__.__name__})."}
    try:
        data = r.json()
    except ValueError:
        return {"ok": False, "code": "bad_response",
                "message": f"Balasan server bukan JSON (HTTP {r.status_code})."}
    if not isinstance(data, dict):
        return {"ok": False, "code": "bad_response", "message": "Format balasan server tidak dikenal."}
    return data


def end_session() -> None:
    if SESSION.get("token"):
        api_call("POST", "/api/logout", timeout=8)
    SESSION["token"] = None
    SESSION["user"] = None


# ------------------------------ UI HELPERS ----------------------------------
def clear() -> None:
    if console.is_terminal:
        console.clear()


_EOF = False


def pause(msg: str = "Tekan Enter...") -> None:
    global _EOF
    try:
        console.input(f"[dim]{escape(msg)}[/]")
    except (EOFError, KeyboardInterrupt):
        _EOF = True


def ask_line(label: str) -> str:
    global _EOF
    try:
        return console.input(f"[bold cyan]?[/] [bold]{escape(label)}:[/] ").strip()
    except (EOFError, KeyboardInterrupt):
        _EOF = True
        return ""


def ask_secret(label: str) -> str:
    global _EOF
    console.print(f"[bold cyan]?[/] [bold]{escape(label)}:[/]", end=" ")
    try:
        value = getpass.getpass("") if sys.stdin.isatty() else input()
    except (EOFError, KeyboardInterrupt):
        _EOF = True
        return ""
    return value.strip()


def valid_username(name: str) -> bool:
    return 3 <= len(name) <= 20 and all(c.isalnum() or c in "._-" for c in name)


LOGO = (
    "███████╗███████╗██╗  ██╗ ██████╗ ██╗      █████╗ ██╗  ██╗\n"
    "██╔════╝██╔════╝██║ ██╔╝██╔═══██╗██║     ██╔══██╗██║  ██║\n"
    "███████╗█████╗  █████╔╝ ██║   ██║██║     ███████║███████║\n"
    "╚════██║██╔══╝  ██╔═██╗ ██║   ██║██║     ██╔══██║██╔══██║\n"
    "███████║███████╗██║  ██╗╚██████╔╝███████╗██║  ██║██║  ██║\n"
    "╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝"
)


def render_banner() -> None:
    if EYE.ascii and console.width >= 50:
        for line in _ascii_eye_lines():
            console.print(line, justify="center")
        console.print()
    console.print(Text(LOGO, style="bold cyan"), justify="center")
    console.print(Text(f"DUMPER  ·  NPSN EDITION  ·  v{CLIENT_VERSION}", style="bold white"), justify="center")
    console.print()


def render_header(me: dict) -> None:
    user = me["user"]
    render_banner()
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="cyan", justify="right", no_wrap=True)
    grid.add_column()
    grid.add_row("Versi", f"[bold]v{escape(str(me.get('version', '-')))}[/]")
    grid.add_row("Developer", f"[bold]{escape(str(me.get('developer', '-')))}[/]")
    grid.add_row("Login", f"[bold]{escape(str(user['username']))}[/] [dim]({escape(str(user['role']))})[/]")
    if user["role"] == "developer":
        tokens = "[bold magenta]UNLIMITED[/]"
    else:
        left = int(user.get("tokens", 0))
        tokens = f"[bold {'green' if left > 0 else 'red'}]{left}/{me.get('daily_tokens', 0)}[/]"
    grid.add_row("Token", tokens)
    grid.add_row("Online", f"[bold]{me.get('online', 0)}[/] user")
    api_ok = bool(me.get("api_online"))
    grid.add_row("API", Text("● Online" if api_ok else "● Bermasalah",
                             style="bold green" if api_ok else "bold red"))
    console.print(Panel(grid, border_style="cyan", padding=(0, 2),
                        title="[bold cyan]SEKOLAH DUMPER[/]", subtitle="[dim]NPSN Edition[/]"))


def show_maintenance(maint) -> None:
    EYE.event("closed")
    if isinstance(maint, dict):
        reason = str(maint.get("reason") or maint.get("default_reason") or "").strip()
    else:
        reason = str(maint or "").strip()
    reason = reason or "Sistem sedang dalam perbaikan."
    clear()
    render_banner()
    console.print(Panel(
        f"[bold red]MAINTENANCE[/]\n\n{escape(reason)}",
        border_style="red", title="[bold red]MOHON TUNGGU[/]", title_align="center",
    ))
    log.info("Layar maintenance ditampilkan")


def render_announcement(me: dict) -> None:
    ann = str(me.get("announcement") or "").strip()
    if ann:
        console.print(Panel(escape(ann), border_style="yellow", title="[bold yellow]PEMBERITAHUAN[/]",
                            title_align="left"))


# ------------------------------ AUTH ----------------------------------------
def register_flow() -> bool:
    EYE.event("scan")
    clear()
    render_banner()
    console.print(Panel("Buat akun baru.", border_style="magenta", title="[bold magenta]DAFTAR[/]",
                        title_align="left"))
    username = ask_line("Username")
    if not username:
        return False
    if not valid_username(username):
        console.print(Panel("3-20 karakter: huruf, angka, titik, underscore, strip.",
                            border_style="red", title="[bold red]USERNAME TIDAK VALID[/]", title_align="left"))
        pause()
        return False
    pw1 = ask_secret("Password")
    if len(pw1) < 4:
        console.print(Panel("Minimal 4 karakter.", border_style="red",
                            title="[bold red]PASSWORD TERLALU PENDEK[/]", title_align="left"))
        pause()
        return False
    pw2 = ask_secret("Ulangi password")
    if pw1 != pw2:
        console.print(Panel("Password tidak sama.", border_style="red",
                            title="[bold red]PASSWORD TIDAK COCOK[/]", title_align="left"))
        pause()
        return False
    resp = _live_call("Mendaftarkan akun",
                      lambda: api_call("POST", "/api/register", {"username": username, "password": pw1}, timeout=25))
    if not resp.get("ok"):
        EYE.event("glitch")
        console.print(Panel(escape(str(resp.get("message") or "Pendaftaran gagal.")),
                            border_style="red", title="[bold red]DAFTAR GAGAL[/]", title_align="left"))
        pause()
        return False
    EYE.event("breathe")
    SESSION["token"] = resp.get("token")
    SESSION["user"] = resp.get("user") or {"username": username, "role": "user", "tokens": 0}
    log.info("Registrasi user baru: %s", username)
    daily = resp.get("daily_tokens", 2)
    console.print(Panel(f"[bold green]BERHASIL[/]\nSelamat datang, [bold]{escape(username)}[/]. "
                        f"Token harian: [bold green]{daily}[/].",
                        border_style="green", title="[bold green]AKUN AKTIF[/]", title_align="left"))
    if ANIM:
        time.sleep(0.8)
    return True


def login_flow() -> bool:
    EYE.event("scan")
    clear()
    render_banner()
    console.print(Panel("Masuk ke akun kamu.", border_style="cyan", title="[bold cyan]LOGIN[/]",
                        title_align="left"))
    username = ask_line("Username")
    password = ask_secret("Password")
    resp = _live_call("Memverifikasi akun",
                      lambda: api_call("POST", "/api/login", {"username": username, "password": password}, timeout=25))
    if not resp.get("ok"):
        code = resp.get("code")
        title = "AKUN DIBLOKIR" if code == "banned" else "LOGIN GAGAL"
        msg = str(resp.get("message") or "Username atau password salah.")
        EYE.event("glitch")
        console.print(Panel(escape(msg), border_style="red", title=f"[bold red]{title}[/]", title_align="left"))
        log.warning("Login gagal username=%r code=%s", username, code)
        pause()
        return False
    SESSION["token"] = resp.get("token")
    SESSION["user"] = resp.get("user") or {}
    EYE.event("breathe")
    log.info("Login berhasil: %s (%s)", username, SESSION["user"].get("role"))
    console.print(Panel(f"[bold green]LOGIN BERHASIL[/]\nHalo, [bold]{escape(username)}[/].",
                        border_style="green", title_align="left"))
    if ANIM:
        time.sleep(0.6)
    return True


def auth_flow():
    while True:
        EYE.event("breathe")
        clear()
        render_banner()
        console.print(Panel("Dump data sekolah lewat NPSN.\n[dim]2 token gratis per hari · reset 00:00[/]",
                            border_style="cyan", padding=(1, 2)))
        menu = Table.grid(padding=(0, 2))
        menu.add_column(style="bold cyan", no_wrap=True)
        menu.add_column()
        menu.add_row("1", "Login")
        menu.add_row("2", "Daftar akun baru")
        menu.add_row("3", "[bold magenta]OSINT / Doxing[/] [dim](no login)[/]")
        menu.add_row("0", "Keluar")
        console.print(Panel(menu, border_style="cyan", padding=(0, 2), width=46))
        choice = ask_line("Pilih")
        if _EOF:
            return None
        if choice == "1":
            if login_flow():
                return SESSION["user"].get("username")
        elif choice == "2":
            if register_flow():
                return SESSION["user"].get("username")
        elif choice in ("3", "osint", "doxing", "dll", "ghost"):
            open_osint_menu()
            continue
        elif choice in ("0", "q", "exit", "keluar"):
            return None
        elif choice:
            console.print("[red]Pilihan tidak dikenal.[/]")
            time.sleep(0.4)


def open_osint_menu() -> None:
    try:
        import osint_tools
    except Exception as exc:  # noqa: BLE001
        console.print(Panel(f"OSINT toolkit gagal dimuat: {escape(str(exc))}",
                            border_style="red", title="[bold red]ERROR[/]", title_align="left"))
        pause()
        return

    def _eye(event: str) -> None:
        try:
            EYE.event(event)
        except Exception:  # noqa: BLE001
            pass

    EYE.event("scan")
    try:
        osint_tools.run_osint_menu(eye_event=_eye, console=console)
    except KeyboardInterrupt:
        pass
    EYE.event("breathe")


# ------------------------------ DUMP ----------------------------------------
FIELD_LABELS = {
    "npsn": "NPSN", "nama_sekolah": "Nama Sekolah", "nama": "Nama Sekolah", "sekolah": "Nama Sekolah",
    "nm_lemb": "Nama Lembaga", "jenjang": "Jenjang", "bentuk_pendidikan": "Bentuk Pendidikan",
    "status_sekolah": "Status Sekolah", "status": "Status", "alamat": "Alamat", "alamat_sekolah": "Alamat",
    "kelurahan": "Kelurahan", "desa": "Desa/Kelurahan", "kecamatan": "Kecamatan", "kabupaten": "Kabupaten",
    "kabupaten_kota": "Kabupaten/Kota", "kota": "Kota", "provinsi": "Provinsi", "kode_pos": "Kode Pos",
    "kode_wilayah": "Kode Wilayah", "email": "Email", "website": "Website", "telp": "Telepon",
    "telepon": "Telepon", "fax": "Fax", "no_telp": "Telepon", "akreditasi": "Akreditasi",
    "tahun_berdiri": "Tahun Berdiri", "tahun_beroperasi": "Tahun Beroperasi", "sk_pendirian": "SK Pendirian",
    "tanggal_sk_pendirian": "Tanggal SK Pendirian", "kepala_sekolah": "Kepala Sekolah",
    "jumlah_siswa": "Jumlah Siswa", "siswa": "Jumlah Siswa", "jumlah_guru": "Jumlah Guru",
    "guru": "Jumlah Guru", "jumlah_rombel": "Jumlah Rombel", "rombel": "Jumlah Rombel",
    "jumlah_pegawai": "Jumlah Pegawai", "operator": "Operator", "yayasan": "Yayasan",
    "kurikulum": "Kurikulum", "kategori": "Kategori", "latitude": "Latitude", "longitude": "Longitude",
    "lintang": "Lintang", "bujur": "Bujur", "daya_listrik": "Daya Listrik", "sumber_listrik": "Sumber Listrik",
    "akses_internet": "Akses Internet", "naungan": "Naungan", "sifat": "Sifat", "npsn_induk": "NPSN Induk",
}
FIELD_ORDER = [
    "npsn", "nama_sekolah", "nama", "sekolah", "nm_lemb", "jenjang", "bentuk_pendidikan", "status_sekolah",
    "status", "akreditasi", "alamat", "alamat_sekolah", "desa", "kelurahan", "kecamatan", "kabupaten_kota",
    "kabupaten", "kota", "provinsi", "kode_pos", "kode_wilayah", "latitude", "longitude", "lintang", "bujur",
    "email", "website", "telp", "telepon", "fax", "no_telp", "kepala_sekolah", "operator", "yayasan",
    "kurikulum", "tahun_berdiri", "tahun_beroperasi", "sk_pendirian", "tanggal_sk_pendirian",
    "jumlah_siswa", "siswa", "jumlah_guru", "guru", "jumlah_rombel", "rombel", "jumlah_pegawai",
    "daya_listrik", "sumber_listrik", "akses_internet", "naungan", "sifat", "kategori",
]


def run_dump(npsn: str) -> dict:
    result: queue.Queue = queue.Queue()
    Thread(target=lambda: result.put(api_call("POST", "/api/dump", {"npsn": npsn},
                                              timeout=int(CFG["timeout"]))), daemon=True).start()
    start = time.time()
    EYE.event("fracture", progress=0.0)
    last_eye = 0.0
    if not ANIM:
        console.print("[cyan]Mengambil data sekolah...[/]")
        while result.empty():
            elapsed = time.time() - start
            if elapsed - last_eye >= 0.2:
                last_eye = elapsed
                EYE.event("fracture", progress=min(0.9, elapsed / 4.0))
            time.sleep(0.05)
        EYE.event("fracture", progress=1.0)
        return result.get()
    try:
        with Live(console=console, transient=True, refresh_per_second=20) as live:
            while result.empty():
                elapsed = time.time() - start
                if elapsed - last_eye >= 0.12:
                    last_eye = elapsed
                    EYE.event("fracture", progress=min(0.9, elapsed / 4.0))
                spinner = Spinner("dots2", text=Text(f" Mengambil data  {elapsed:.1f}s", style="cyan"))
                frame = _ascii_live_frame("fracture", elapsed, min(0.95, elapsed / 4.0))
                live.update(Group(frame, Text(""), spinner) if frame is not None else spinner)
                time.sleep(0.05)
    except KeyboardInterrupt:
        EYE.event("breathe")
        return {"ok": False, "code": "interrupted",
                "message": "Dibatalkan. Token tetap dicek di server."}
    EYE.event("fracture", progress=1.0)
    return result.get()


def prettify_key(key: str) -> str:
    return FIELD_LABELS.get(key, key.replace("_", " ").title())


def format_value(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "Ya" if value else "Tidak"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)[:400]
    text = str(value).strip()
    return text or "-"


def save_dump(npsn: str, nama: str, result: dict):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = DUMPS_DIR / f"npsn_{npsn}_{stamp}"
    json_path, csv_path = base.with_suffix(".json"), base.with_suffix(".csv")
    rows = result["rows"]
    json_path.write_text(json.dumps({
        "npsn": npsn, "sekolah": nama, "total_data": len(rows),
        "meta": result.get("meta") or {}, "saved_at": _now(), "data": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    columns = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    columns = columns or ["nama"]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})
    return json_path, csv_path


def render_roster(result: dict, npsn: str) -> None:
    rows = result["rows"]
    nama = str(result.get("nama") or "Sekolah tanpa nama")
    total = result.get("total", len(rows))
    limit = int(CFG["preview_rows"])
    json_path, csv_path = save_dump(npsn, nama, result)
    log.info("Roster NPSN=%s tersimpan: %s (%d baris)", npsn, json_path, len(rows))
    clear()
    render_banner()
    console.print(Panel(
        f"[bold green]{escape(nama)}[/]\n"
        f"[cyan]NPSN[/] [bold]{escape(npsn)}[/]   ·   [cyan]Total[/] [bold]{total}[/] siswa   ·   "
        f"[cyan]Tampil[/] {min(len(rows), limit)}",
        border_style="green", title="[bold green]DATA SEKOLAH[/]", title_align="left",
    ))
    table = Table(title=f"Daftar Siswa — {escape(nama)}", title_style="bold cyan",
                  border_style="cyan", header_style="bold white on blue", padding=(0, 1))
    table.add_column("No", justify="right", style="dim", width=3, no_wrap=True)
    table.add_column("Nama", style="bold white", min_width=18, overflow="fold")
    table.add_column("NISN", style="cyan", width=10, no_wrap=True)
    table.add_column("JK", justify="center", width=2, no_wrap=True)
    table.add_column("Tgl Lahir", style="green", width=10, no_wrap=True)
    table.add_column("Rombel", style="yellow", width=10, no_wrap=True)
    for idx, row in enumerate(rows[:limit], 1):
        jk = str(row.get("jenis_kelamin") or "-").upper()
        table.add_row(
            str(idx),
            Text(str(row.get("nama") or "-"), style="bold white"),
            escape(str(row.get("nisn") or "-")),
            Text(jk, style="bold blue" if jk == "L" else "bold magenta"),
            escape(str(row.get("tanggal_lahir") or "-")),
            escape(str(row.get("rombel") or "-")),
        )
    console.print(table)
    console.print(f"  [green]JSON[/] {escape(str(json_path))}")
    console.print(f"  [green]CSV [/] {escape(str(csv_path))}")


def render_school_info(result: dict, npsn: str) -> None:
    info = result.get("info") if isinstance(result.get("info"), dict) else result
    clear()
    render_banner()
    nama = str(result.get("nama") or "")
    if not nama or nama == "Sekolah tanpa nama":
        for key in ("nama_sekolah", "nama", "sekolah", "nm_lemb", "name"):
            if info.get(key):
                nama = str(info[key])
                break
    console.print(Panel(
        f"[bold green]{escape(nama or 'Sekolah tanpa nama')}[/]\n"
        f"[cyan]NPSN[/] [bold]{escape(str(info.get('npsn') or npsn))}[/]",
        border_style="green", title="[bold green]DATA SEKOLAH[/]", title_align="left",
    ))
    keys = [k for k in FIELD_ORDER if k in info]
    rest = sorted(k for k in info if k not in keys)
    table = Table(title="Detail Sekolah", title_style="bold cyan", border_style="cyan",
                  header_style="bold white on blue", show_lines=False, pad_edge=True)
    table.add_column("No", justify="right", style="dim", width=4)
    table.add_column("Keterangan", style="bold cyan", min_width=22)
    table.add_column("Data", style="white", overflow="fold")
    for idx, key in enumerate(keys + rest, 1):
        val = format_value(info[key])
        table.add_row(str(idx), escape(prettify_key(key)),
                      Text(val, style="green" if val != "-" else "dim"))
    console.print(table)


def render_school(result, npsn: str) -> None:
    if isinstance(result, dict) and result.get("kind") == "roster":
        render_roster(result, npsn)
    elif isinstance(result, dict) and result.get("kind") == "school":
        render_school_info(result, npsn)
    else:
        render_school_info({"kind": "school", "npsn": npsn, "nama": "",
                            "info": result if isinstance(result, dict) else {}}, npsn)


def dump_flow(username: str, npsn: str, me: dict):
    user = me["user"]
    is_dev = user["role"] == "developer"
    if (me.get("maintenance") or {}).get("on") and not is_dev:
        show_maintenance(me["maintenance"])
        pause()
        return "maintenance"
    note = str(me.get("seller_note") or "").strip()
    if note:
        console.print(Panel(escape(note), border_style="yellow", title="[bold yellow]CATATAN[/]",
                            title_align="left"))
    resp = run_dump(npsn)
    if resp.get("ok"):
        EYE.event("shatter", event="success")
        render_school(resp.get("result"), npsn)
        if not is_dev:
            console.print(f"[dim]Token terpakai 1 · sisa {resp.get('tokens')}/{resp.get('daily_tokens')}[/]")
        log.info("Dump sukses NPSN=%s oleh %s", npsn, username)
        pause()
        return None
    code = resp.get("code")
    if code == "maintenance":
        show_maintenance(resp.get("maintenance") or {"reason": resp.get("message", "")})
        pause()
        return "maintenance"
    if code == "banned":
        clear()
        render_banner()
        console.print(Panel(escape(str(resp.get("message") or "Akses dihentikan developer.")),
                            border_style="red", title="[bold red]AKUN DIBLOKIR[/]", title_align="left"))
        pause()
        return "exit"
    if code == "auth":
        clear()
        render_banner()
        console.print(Panel(escape(str(resp.get("message") or "Silakan login ulang.")),
                            border_style="red", title="[bold red]SESI HABIS[/]", title_align="left"))
        pause()
        return "exit"
    if code == "interrupted":
        EYE.event("breathe")
        console.print(Panel(escape(str(resp.get("message") or "Dibatalkan.")),
                            border_style="yellow", title="[bold yellow]DIBATALKAN[/]", title_align="left"))
        pause()
        return None
    if code == "no_token":
        EYE.event("crimson")
        console.print(Panel(escape(str(resp.get("message") or "Token harian habis.")),
                            border_style="red", title="[bold red]TOKEN HABIS[/]", title_align="left"))
        pause()
        return None
    if code == "network":
        EYE.event("glitch")
        console.print(Panel(escape(str(resp.get("message") or "Cek koneksi.")),
                            border_style="red", title="[bold red]TIDAK TERHUBUNG[/]", title_align="left"))
        pause()
        return None
    if code in ("not_found", "api_error"):
        EYE.event("glitch")
        title = "TIDAK DITEMUKAN" if code == "not_found" else "GAGAL AMBIL DATA"
        color = "yellow" if code == "not_found" else "red"
        body = escape(str(resp.get("message") or "Gagal mengambil data."))
        if not is_dev:
            sisa = f"{resp.get('tokens')}/{resp.get('daily_tokens')}"
            body += f"\n\n[bold green]Token dikembalikan (+1)[/] · sisa {sisa}"
        console.print(Panel(body, border_style=color,
                            title=f"[bold {color}]{title}[/]", title_align="left"))
        pause()
        return None
    EYE.event("glitch")
    console.print(Panel(escape(str(resp.get("message") or "Terjadi kesalahan.")),
                        border_style="red", title="[bold red]GAGAL[/]", title_align="left"))
    pause()
    return None


def token_info(me: dict) -> None:
    user = me["user"]
    clear()
    render_header(me)
    if user["role"] == "developer":
        body = "Akun developer: token tidak terbatas."
    else:
        body = (
            f"Token hari ini: [bold green]{user.get('tokens', 0)}/{me.get('daily_tokens', 0)}[/]\n"
            "Reset otomatis jam 00:00.\n"
            "Token kembali jika dump gagal atau data tidak ditemukan."
        )
    console.print(Panel(body, title="[bold cyan]INFO TOKEN[/]", border_style="cyan", title_align="left"))
    pause()


# ------------------------------ DEVELOPER -----------------------------------
def dev_set_announcement(me: dict) -> None:
    current = str(me.get("announcement") or "").strip()
    clear()
    render_banner()
    console.print(Panel(f"Sekarang: {escape(current) if current else '(kosong)'}",
                        title="[bold yellow]PEMBERITAHUAN[/]", border_style="yellow", title_align="left"))
    text = ask_line("Teks baru (kosong = hapus)")
    resp = api_call("POST", "/api/dev/announcement", {"text": text})
    if resp.get("ok"):
        console.print(Panel("[bold green]PEMBERITAHUAN DISIMPAN[/]" if text
                            else "[bold green]PEMBERITAHUAN DIHAPUS[/]", border_style="green"))
    else:
        console.print(Panel(escape(str(resp.get("message") or "Server menolak.")),
                            border_style="red", title="[bold red]GAGAL[/]", title_align="left"))
    pause()


def dev_list_users() -> None:
    resp = api_call("GET", "/api/dev/users", timeout=25)
    if not resp.get("ok"):
        console.print(Panel(escape(str(resp.get("message") or "Server menolak.")),
                            border_style="red", title="[bold red]GAGAL[/]", title_align="left"))
        pause()
        return
    users = resp.get("users") or []
    daily = resp.get("daily_tokens", 2)
    window = int(resp.get("online_window_sec", 300))
    clear()
    render_banner()
    now = time.time()
    table = Table(title="DAFTAR USER", title_style="bold magenta", border_style="magenta",
                  header_style="bold white on magenta")
    table.add_column("No", justify="right", style="dim")
    table.add_column("Username")
    table.add_column("Role")
    table.add_column("Token", justify="center")
    table.add_column("Status", justify="center")
    table.add_column("Online Terakhir")
    table.add_column("Terdaftar")
    for i, u in enumerate(users, 1):
        is_dev = u.get("role") == "developer"
        tok = "∞" if is_dev else f"{u.get('tokens', 0)}/{daily}"
        name_style = "bold magenta" if is_dev else "bold cyan"
        status = Text("BANNED", style="bold red") if u.get("banned") else Text("AKTIF", style="bold green")
        last_seen = float(u.get("last_seen") or 0)
        if last_seen and now - last_seen < window:
            last = Text("online", style="bold green")
        elif last_seen:
            mins = int((now - last_seen) // 60)
            last = Text(f"{mins} menit lalu" if mins < 60 else f"{mins // 60} jam lalu", style="dim")
        else:
            last = Text("-", style="dim")
        table.add_row(str(i), Text(str(u.get("username", "-")), style=name_style),
                      str(u.get("role", "-")), tok, status, last, str(u.get("created_at", "-")))
    console.print(table)
    banned = sum(1 for u in users if u.get("banned"))
    console.print(f"[dim]Total: {len(users)} · banned: {banned}[/]")
    pause()


def dev_ban(banned: bool) -> None:
    clear()
    render_banner()
    title = "BAN USER" if banned else "UNBAN USER"
    color = "red" if banned else "green"
    console.print(Panel(f"Target username untuk di-{'ban' if banned else 'unban'}.",
                        border_style=color, title=f"[bold {color}]{title}[/]", title_align="left"))
    target = ask_line("Username")
    if not target:
        return
    resp = api_call("POST", "/api/dev/ban", {"username": target, "banned": banned})
    if resp.get("ok"):
        console.print(Panel(f"[bold green]{escape(str(resp.get('message') or 'Beres.'))}[/]", border_style="green"))
    else:
        console.print(Panel(escape(str(resp.get("message") or "Server menolak.")),
                            border_style="red", title="[bold red]GAGAL[/]", title_align="left"))
    pause()


def dev_adjust_token(delta: int) -> None:
    clear()
    render_banner()
    title = "TAMBAH TOKEN" if delta > 0 else "POTONG TOKEN"
    color = "green" if delta > 0 else "red"
    console.print(Panel(f"{'+1' if delta > 0 else '-1'} token untuk username target.",
                        border_style=color, title=f"[bold {color}]{title}[/]", title_align="left"))
    target = ask_line("Username")
    if not target:
        return
    resp = api_call("POST", "/api/dev/token", {"username": target, "delta": delta})
    if resp.get("ok"):
        console.print(Panel(f"Token [bold]{escape(str(resp.get('username')))}[/]: "
                            f"{resp.get('before')} → [bold green]{resp.get('after')}[/]", border_style="green"))
    else:
        console.print(Panel(escape(str(resp.get("message") or "Server menolak.")),
                            border_style="red", title="[bold red]GAGAL[/]", title_align="left"))
    pause()


def dev_maintenance_menu() -> None:
    while True:
        me = api_call("GET", "/api/me", timeout=20)
        if not me.get("ok"):
            console.print(Panel(escape(str(me.get("message") or "Server menolak.")),
                                border_style="red", title="[bold red]GAGAL[/]", title_align="left"))
            pause()
            return
        maint = me.get("maintenance") or {}
        on = bool(maint.get("on"))
        custom = str(maint.get("custom_reason") or "")
        active = str(maint.get("reason") or "")
        clear()
        render_banner()
        console.print(Panel(
            f"Status: {'[bold red]ON[/]' if on else '[bold green]OFF[/]'}\n"
            f"Alasan: [yellow]{escape(active)}[/]\n"
            f"Sumber: {'custom' if custom else 'default'}",
            title="[bold magenta]MAINTENANCE[/]", border_style="red" if on else "green", title_align="left",
        ))
        for key, label in (("1", "Aktifkan"), ("2", "Nonaktifkan"), ("3", "Ubah alasan"),
                           ("4", "Reset alasan"), ("0", "Kembali")):
            console.print(f"[bold magenta]{key}.[/] {label}")
        choice = ask_line("Pilih")
        if _EOF:
            return
        if choice == "1":
            resp = api_call("POST", "/api/dev/maintenance", {"on": True})
            console.print(Panel("[bold red]MAINTENANCE ON[/]" if resp.get("ok")
                                else escape(str(resp.get("message") or "Gagal.")), border_style="red"))
            pause()
        elif choice == "2":
            resp = api_call("POST", "/api/dev/maintenance", {"on": False})
            console.print(Panel("[bold green]MAINTENANCE OFF[/]" if resp.get("ok")
                                else escape(str(resp.get("message") or "Gagal.")), border_style="green"))
            pause()
        elif choice == "3":
            text = ask_line("Alasan (kosong = default)")
            resp = api_call("POST", "/api/dev/maintenance", {"reason": text})
            msg = "[bold green]ALASAN DISIMPAN[/]" if resp.get("ok") else escape(str(resp.get("message") or "Gagal."))
            console.print(Panel(msg, border_style="green" if resp.get("ok") else "red"))
            pause()
        elif choice == "4":
            resp = api_call("POST", "/api/dev/maintenance", {"reason": ""})
            msg = "[bold green]ALASAN DIRESET[/]" if resp.get("ok") else escape(str(resp.get("message") or "Gagal."))
            console.print(Panel(msg, border_style="green" if resp.get("ok") else "red"))
            pause()
        elif choice in ("0", "q", "kembali", "exit", ""):
            return


def dev_maintenance_info(me: dict) -> None:
    maint = me.get("maintenance") or {}
    custom = str(maint.get("custom_reason") or "")
    default_reason = str(maint.get("default_reason") or "")
    clear()
    render_banner()
    console.print(Panel(
        f"Status: [bold {'red' if maint.get('on') else 'green'}]{'ON' if maint.get('on') else 'OFF'}[/]\n"
        f"Custom: {escape(custom) if custom else '[dim](kosong)[/]'}\n"
        f"Default: {escape(default_reason)}",
        title="[bold cyan]KETERANGAN MAINTENANCE[/]", border_style="cyan", title_align="left",
    ))
    pause()


def dev_menu(username: str) -> None:
    while True:
        me = api_call("GET", "/api/me", timeout=20)
        if not me.get("ok"):
            console.print(Panel(escape(str(me.get("message") or "")),
                                border_style="red", title="[bold red]GAGAL[/]", title_align="left"))
            pause()
            return
        if (me.get("user") or {}).get("role") != "developer":
            return
        maint = me.get("maintenance") or {}
        ann = str(me.get("announcement") or "").strip()
        reason = str(maint.get("custom_reason") or "").strip()
        clear()
        render_header(me)
        console.print(Panel(
            f"Maintenance: {'[bold red]ON[/]' if maint.get('on') else '[bold green]OFF[/]'}\n"
            f"Pemberitahuan: {escape(ann[:70]) if ann else '[dim](kosong)[/]'}\n"
            f"Alasan: {escape(reason[:70]) if reason else '[dim](default)[/]'}",
            title="[bold magenta]MENU DEVELOPER[/]", border_style="magenta", title_align="left",
        ))
        items = (
            ("1", "Pemberitahuan"), ("2", "Lihat user"), ("3", "Ban user"), ("4", "Unban user"),
            ("5", "Tambah token"), ("6", "Potong token"), ("7", "Maintenance"),
            ("8", "Info maintenance"), ("0", "Kembali"),
        )
        menu = Table.grid(padding=(0, 2))
        menu.add_column(style="bold magenta", no_wrap=True)
        menu.add_column()
        for key, label in items:
            menu.add_row(key + ".", label)
        console.print(Panel(menu, border_style="magenta", padding=(0, 2), width=42))
        choice = ask_line("Pilih")
        if _EOF:
            return
        if choice == "1":
            dev_set_announcement(me)
        elif choice == "2":
            dev_list_users()
        elif choice == "3":
            dev_ban(True)
        elif choice == "4":
            dev_ban(False)
        elif choice == "5":
            dev_adjust_token(+1)
        elif choice == "6":
            dev_adjust_token(-1)
        elif choice == "7":
            dev_maintenance_menu()
        elif choice == "8":
            dev_maintenance_info(me)
        elif choice in ("0", "q", "kembali", "exit"):
            return


# ------------------------------ MAIN LOOP -----------------------------------
HELP_TEXT = "Ketik NPSN 8 digit · osint = OSINT/Doxing · i = info token · 9 = menu developer · 0 = logout"


def user_loop(username: str) -> None:
    while True:
        me = api_call("GET", "/api/me", timeout=20)
        if not me.get("ok"):
            code = me.get("code")
            clear()
            render_banner()
            if code == "banned":
                console.print(Panel(escape(str(me.get("message") or "Akses dihentikan developer.")),
                                    border_style="red", title="[bold red]AKUN DIBLOKIR[/]", title_align="left"))
            elif code == "auth":
                console.print(Panel(escape(str(me.get("message") or "Silakan login ulang.")),
                                    border_style="red", title="[bold red]SESI HABIS[/]", title_align="left"))
            else:
                console.print(Panel(
                    f"{escape(str(me.get('message') or 'Cek koneksi.'))}\n"
                    f"[dim]server_url: {escape(CFG['server_url'])}[/]",
                    border_style="red", title="[bold red]TIDAK TERHUBUNG[/]", title_align="left"))
            pause()
            end_session()
            return
        user = me["user"]
        maint = me.get("maintenance") or {}
        if maint.get("on") and user["role"] != "developer":
            show_maintenance(maint)
            pause()
            end_session()
            return
        EYE.event("breathe")
        clear()
        render_header(me)
        render_announcement(me)
        if user["role"] != "developer" and int(user.get("tokens", 0)) <= 0:
            console.print(Panel("Token hari ini habis. Reset jam 00:00.", border_style="red",
                                title="[bold red]TOKEN 0[/]", title_align="left"))
        console.print(f"[dim]{HELP_TEXT}[/]\n")
        entry = ask_line("NPSN").strip()
        if _EOF:
            end_session()
            return
        if not entry:
            continue
        low = entry.lower()
        if low in ("0", "exit", "logout", "q", "keluar"):
            end_session()
            return
        if low in ("osint", "doxing", "dll", "ghost"):
            open_osint_menu()
            continue
        if low in ("i", "info", "token"):
            token_info(me)
            continue
        if low in ("9", "dev", "developer", "menu"):
            if user["role"] == "developer":
                dev_menu(username)
            else:
                console.print(Panel("Khusus akun developer.", border_style="yellow",
                                    title="[bold yellow]MENU DEVELOPER[/]", title_align="left"))
                pause()
            continue
        npsn = "".join(entry.split())
        if not (npsn.isdigit() and len(npsn) == 8):
            console.print(Panel("NPSN harus 8 digit angka.", border_style="red",
                                title="[bold red]NPSN TIDAK VALID[/]", title_align="left"))
            pause()
            continue
        if dump_flow(username, npsn, me) in ("maintenance", "exit"):
            end_session()
            return


def main() -> None:
    log.info("Client start (v%s) -> %s", CLIENT_VERSION, CFG["server_url"])
    EYE.start()
    try:
        if EYE.ascii:
            try:
                from eye import ascii_eye
                ascii_eye.splash(console, enabled=ANIM)
            except Exception:
                pass
        if not CFG["server_url"]:
            console.print(Panel("server_url kosong. Isi di config.json atau env SEKOLAH_SERVER_URL.",
                                border_style="red", title="[bold red]KONFIGURASI[/]", title_align="left"))
            return
        try:
            if not ensure_connection():
                return
            while True:
                username = auth_flow()
                if username is None:
                    clear()
                    console.print(Panel("Sampai jumpa.", border_style="cyan"))
                    return
                user_loop(username)
        except KeyboardInterrupt:
            console.print("\n[dim]Keluar...[/]")
        except Exception:
            log.exception("Error tak terduga di loop utama")
            console.print(f"[bold red]Terjadi kesalahan. Cek log: {escape(str(ACTIVITY_LOG))}[/]")
    finally:
        EYE.stop()


if __name__ == "__main__":
    main()
