#!/usr/bin/env python3
"""Localhost web UI buat Sekolah Dumper + OSINT Toolkit.

Zero framework: cuma stdlib http.server + requests/rich yang udah dipakai CLI.
Jalanin dari root repo:

    python3 web/server.py
    python3 web/server.py --port 8765 --host 127.0.0.1

Buka http://127.0.0.1:8765 di browser.
"""
from __future__ import annotations

import argparse
import io
import json
import mimetypes
import os
import re
import socket
import struct
import sys
import threading
import time
import traceback
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import requests  # noqa: E402
from rich.console import Console  # noqa: E402

import osint_tools as osint  # noqa: E402

try:
    from eye import eye_data  # noqa: E402
except Exception:  # pragma: no cover - eye data opsional
    eye_data = None  # type: ignore

VERSION = "1.0.0"

# ------------------------------ TOOL REGISTRY --------------------------------
TOOL_META = [
    ("username", "Username Hunter", "RECON", "Cek satu username di 19 platform paralel: GitHub, TikTok, Telegram, Roblox, Steam, dll.",
     "contoh: torvalds atau https://github.com/torvalds"),
    ("email", "Email Stalker", "IDENTITY", "MX/SPF/DMARC, provider mail, disposable check, Gravatar, GitHub, combolist leak, akun turunan, dork.",
     "contoh: nama@email.com"),
    ("phone", "Track Nomor", "IDENTITY", "Normalisasi 08/+62, operator, cek WhatsApp, combolist leak, email terkait, dork sosmed.",
     "contoh: 0812xxxxxxxx atau +62812xxxxxxxx"),
    ("nik", "NIK Doxer", "IDENTITY", "Parse NIK 16 digit: provinsi, kab/kota, kecamatan, tanggal lahir, umur, gender, zodiak.",
     "16 digit NIK"),
    ("domain", "Domain Recon", "INFRA", "DNS DoH, RDAP whois, TLS cert, HTTP fingerprint + tech, subdomain crt.sh, port scan, Shodan.",
     "contoh: example.com"),
    ("ip", "IP Recon", "INFRA", "Geo ip-api, reverse DNS, port scan, Shodan InternetDB + daftar CVE.",
     "contoh: 8.8.8.8 atau hostname"),
    ("dork", "Google Dork", "SEARCH", "Query dork bebas lewat DuckDuckGo HTML. Bisa pakai site:, inurl:, ext:, intitle:.",
     'contoh: site:target.com inurl:admin'),
    ("leak", "Leak Finder", "SEARCH", "Combolist Proxynova + dork pastebin, gist, rentry, trello, notion, google docs.",
     "email / username / nomor HP"),
    ("dox", "Dox Pack", "COMBO", "Auto-detect email / phone / NIK / username — semua tool terkait jalan sekaligus.",
     "email / phone / NIK / username"),
    ("github", "GitHub Recon", "RECON", "Profil lengkap, repo + bintang, org, SSH public key, email dari commit publik.",
     "contoh: torvalds"),
]

TOOL_DESC = {tid: {"id": tid, "label": label, "tag": tag, "desc": desc,
                   "placeholder": ph}
             for tid, label, tag, desc, ph in TOOL_META}


def _tool_dork(c: Console, target: str) -> dict:
    query = target.strip()
    if not query:
        c.print("[red]Query dork kosong.[/]")
        return {}
    c.print(f"[dim]Dork:[/] [bold white]{osint.escape(query)}[/]")
    results = osint.ddg_search(query, limit=20)
    osint._print_results(c, results, "HASIL DORK")
    data = {"query": query, "results": results}
    path = osint._save("dork", query, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


TOOL_FUNCS = {
    "username": osint.username_hunter,
    "email": osint.email_stalker,
    "phone": osint.track_nomer,
    "nik": osint.nik_doxer,
    "domain": osint.domain_recon,
    "ip": osint.ip_recon,
    "dork": _tool_dork,
    "leak": osint.leak_search,
    "dox": osint.dox_pack,
    "github": osint.github_recon,
}


def run_tool(tool: str, target: str) -> dict:
    fn = TOOL_FUNCS.get(tool)
    if fn is None:
        return {"ok": False, "error": f"Tool tidak dikenal: {tool}", "output": ""}
    target = (target or "").strip()
    if not target:
        return {"ok": False, "error": "Target masih kosong.", "output": ""}
    if len(target) > 600:
        return {"ok": False, "error": "Target kepanjangan (maks 600 karakter).", "output": ""}
    buf = io.StringIO()
    con = Console(file=buf, force_terminal=False, color_system=None,
                  width=100, highlight=False, legacy_windows=False)
    t0 = time.time()
    try:
        data = fn(con, target)
        elapsed = time.time() - t0
        out = buf.getvalue()
        ok = bool(data)
        return {"ok": ok, "output": out, "data": data, "elapsed": round(elapsed, 2)}
    except Exception as exc:  # noqa: BLE001
        elapsed = time.time() - t0
        tb = traceback.format_exc(limit=3)
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}",
                "output": buf.getvalue() + "\n" + tb, "elapsed": round(elapsed, 2)}


# ------------------------------ EYE PANELS -----------------------------------
_EYE_CACHE: dict[str, bytes] = {}
_EYE_LOCK = threading.Lock()


def _png_rgb(w: int, h: int, rgb: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    rows = b"".join(b"\x00" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9))
            + chunk(b"IEND", b""))


def eye_png(name: str) -> bytes | None:
    if eye_data is None:
        return None
    key = name.upper()
    if key not in ("OPEN", "SCAN", "SHATTER"):
        return None
    with _EYE_LOCK:
        if key in _EYE_CACHE:
            return _EYE_CACHE[key]
        raw = eye_data.get_panel(key)
        png = _png_rgb(eye_data.GRID_W, eye_data.GRID_H, raw)
        _EYE_CACHE[key] = png
        return png


# ------------------------------ BACKEND PROXY --------------------------------
_BACKEND_LOCK = threading.Lock()
_backend_cache: dict = {}


def backend_base() -> str:
    env = (os.environ.get("SEKOLAH_SERVER_URL") or "").strip().rstrip("/")
    if env:
        return env
    with _BACKEND_LOCK:
        if "base" in _backend_cache:
            return _backend_cache["base"]
        base = "http://127.0.0.1:8080"
        for cfg_path in (ROOT / "server" / "server_config.json",
                         ROOT / "server" / "server_config.example.json"):
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            port = int(cfg.get("port") or 8080)
            host = str(cfg.get("bind") or "127.0.0.1")
            if host in ("0.0.0.0", "::", ""):
                host = "127.0.0.1"
            base = f"http://{host}:{port}"
            break
        _backend_cache["base"] = base
        return base


def backend_alive() -> bool:
    try:
        parsed = urlparse(backend_base())
        port = parsed.port or 80
        with socket.create_connection((parsed.hostname or "127.0.0.1", port), timeout=0.35):
            return True
    except OSError:
        return False


def backend_request(method: str, path: str, body: dict | None = None,
                    token: str | None = None, timeout: float = 45) -> dict:
    headers = {"Accept": "application/json", "User-Agent": f"sekolah-web/{VERSION}"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        r = requests.request(method, backend_base() + path, json=body,
                             headers=headers, timeout=(5, timeout))
    except requests.Timeout:
        return {"ok": False, "code": "network", "message": "Backend tidak merespons (timeout)."}
    except requests.RequestException as exc:
        return {"ok": False, "code": "network",
                "message": f"Tidak bisa terhubung ke {backend_base()} ({exc.__class__.__name__})."}
    try:
        data = r.json()
    except ValueError:
        return {"ok": False, "code": "bad_response", "message": f"Balasan backend bukan JSON (HTTP {r.status_code})."}
    return data if isinstance(data, dict) else {"ok": False, "code": "bad_response", "message": "Format balasan aneh."}


# ------------------------------ HISTORY --------------------------------------
def history_list(limit: int = 40) -> list[dict]:
    items: list[dict] = []
    try:
        files = sorted(osint.OSINT_DIR.glob("*.json"),
                       key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
    for p in files[:limit]:
        try:
            st = p.stat()
        except OSError:
            continue
        tool = p.name.split("_", 1)[0]
        items.append({"name": p.name, "tool": tool, "size": st.st_size,
                      "mtime": st.st_mtime,
                      "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))})
    return items


def history_read(name: str) -> dict | None:
    safe = Path(name).name
    if safe != name or not safe.endswith(".json"):
        return None
    path = osint.OSINT_DIR / safe
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ------------------------------ HTTP HANDLER ---------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = f"sekolah-web/{VERSION}"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # ringkas, jangan spam terminal
        msg = fmt % args
        if "/api/eye/" in msg:
            return
        sys.stderr.write(f"[web] {self.address_string()} {msg}\n")

    # ---- helpers ----
    def _send(self, status: int, body: bytes, content_type: str,
              extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _read_json(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if length < 0 or length > 1_500_000:
            return None
        raw = self.rfile.read(length) if length else b"{}"
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return obj if isinstance(obj, dict) else None

    def _file(self, rel: str) -> None:
        root = WEB_DIR.resolve()
        path = (root / rel).resolve()
        if root not in path.parents and path != root:
            self._send(403, b"forbidden", "text/plain")
            return
        if not path.is_file():
            self._send(404, b"not found", "text/plain")
            return
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        try:
            body = path.read_bytes()
        except OSError:
            self._send(404, b"not found", "text/plain")
            return
        self._send(200, body, ctype)

    # ---- GET ----
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        if path == "/" or path == "/index.html":
            self._file("index.html")
            return
        if path == "/style.css":
            self._file("style.css")
            return
        if path == "/app.js":
            self._file("app.js")
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        if path.startswith("/api/eye/") and path.endswith(".png"):
            name = path[len("/api/eye/"):-4]
            if not re.match(r"^[A-Za-z]{3,12}$", name):
                self._send(404, b"bad eye name", "text/plain")
                return
            # panel hi-res hasil crop preview.png (kalau ada), fallback data 32x28
            hi = WEB_DIR / "eye" / (name.lower() + ".png")
            if hi.is_file():
                try:
                    self._send(200, hi.read_bytes(), "image/png")
                    return
                except OSError:
                    pass
            png = eye_png(name)
            if not png:
                self._send(404, b"no eye panel", "text/plain")
                return
            self._send(200, png, "image/png")
            return
        if path == "/api/status":
            self._json(200, {
                "ok": True, "version": VERSION,
                "tool_count": len(TOOL_FUNCS),
                "history_count": len(history_list(9999)),
                "backend_online": backend_alive(),
                "backend_url": backend_base(),
                "eye_panels": bool(eye_data),
                "osint_dir": str(osint.OSINT_DIR),
                "host": self.headers.get("Host", ""),
            })
            return
        if path == "/api/tools":
            self._json(200, {"ok": True, "tools": list(TOOL_DESC.values())})
            return
        if path == "/api/history":
            try:
                limit = min(100, max(1, int((qs.get("limit") or ["40"])[0])))
            except ValueError:
                limit = 40
            self._json(200, {"ok": True, "items": history_list(limit)})
            return
        if path.startswith("/api/history/"):
            name = unquote(path[len("/api/history/"):])
            item = history_read(name)
            if item is None:
                self._json(404, {"ok": False, "error": "File tidak ditemukan / nama tidak valid."})
                return
            self._json(200, {"ok": True, "name": name, "content": item})
            return
        self._json(404, {"ok": False, "error": "Endpoint tidak ada."})

    # ---- POST ----
    def do_POST(self):
        path = urlparse(self.path).path
        body = self._read_json()
        if body is None:
            self._json(400, {"ok": False, "error": "Body JSON tidak valid."})
            return

        if path == "/api/run":
            tool = str(body.get("tool") or "").strip()
            target = str(body.get("target") or "")
            result = run_tool(tool, target)
            self._json(200, result)
            return

        if path == "/api/school/login":
            resp = backend_request("POST", "/api/login", {
                "username": str(body.get("username") or "").strip(),
                "password": str(body.get("password") or ""),
            })
            self._json(200, resp)
            return

        if path == "/api/school/register":
            resp = backend_request("POST", "/api/register", {
                "username": str(body.get("username") or "").strip(),
                "password": str(body.get("password") or ""),
            })
            self._json(200, resp)
            return

        if path == "/api/school/dump":
            token = str(body.get("token") or "").strip()
            if not token:
                self._json(200, {"ok": False, "code": "auth", "message": "Belum login."})
                return
            resp = backend_request("POST", "/api/dump",
                                   {"npsn": str(body.get("npsn") or "").strip()},
                                   token=token)
            self._json(200, resp)
            return

        if path == "/api/school/me":
            token = str(body.get("token") or "").strip()
            if not token:
                self._json(200, {"ok": False, "code": "auth", "message": "Belum login."})
                return
            resp = backend_request("GET", "/api/me", token=token, timeout=20)
            self._json(200, resp)
            return

        if path == "/api/school/logout":
            token = str(body.get("token") or "").strip()
            if token:
                backend_request("POST", "/api/logout", {}, token=token, timeout=10)
            self._json(200, {"ok": True})
            return

        self._json(404, {"ok": False, "error": "Endpoint tidak ada."})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    ap = argparse.ArgumentParser(description="Localhost web UI Sekolah Dumper + OSINT")
    ap.add_argument("--host", default="127.0.0.1", help="bind host (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8765, help="port (default 8765)")
    args = ap.parse_args()
    osint.OSINT_DIR.mkdir(parents=True, exist_ok=True)
    httpd = Server((args.host, args.port), Handler)
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print("")
    print("  SEKOLAH DUMPER · GHOST INTEL WEB")
    print(f"  UI lokal  : http://{shown}:{args.port}")
    print(f"  Backend   : {backend_base()}  ({'online' if backend_alive() else 'offline'})")
    print(f"  OSINT dir : {osint.OSINT_DIR}")
    print("  Ctrl+C buat stop.")
    print("")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  Server ditutup.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
