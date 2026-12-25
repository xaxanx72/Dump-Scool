#!/usr/bin/env python3
"""Sekolah Dumper — backend server v1.5.0 (private)."""
from __future__ import annotations

import os
import sys
import json
import time
import queue
import hashlib
import hmac
import secrets
import logging
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(os.environ.get("SEKOLAH_SERVER_HOME") or Path(__file__).resolve().parent).expanduser()
CONFIG_PATH = Path(os.environ.get("SEKOLAH_SERVER_CONFIG") or (BASE_DIR / "server_config.json"))
DB_PATH = BASE_DIR / "server_db.sqlite3"
LOG_DIR = BASE_DIR / "logs"
ACTIVITY_LOG = LOG_DIR / "server.log"
BASE_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


DEFAULT_CONFIG = {
    "bind": "0.0.0.0",
    "port": 8080,
    "api_base": "https://api.dorkmux1337.my.id",
    "api_key": "",
    "dump_path": "/dumpsekolah",
    "api_key_param": "apikey",
    "query_param": "query",
    "health_path": "/",
    "developer": "ollie",
    "version": "1.5.0",
    "dev_username": "developer",
    "dev_password": "ganti-password-developer",
    "daily_tokens": 2,
    "online_window_sec": 300,
    "upstream_timeout": 90,
    "seller_note": "KALAU LAMA MUNCUL DATANYA JANGAN DI MUAT ULANG, TUNGGUIN AJA. "
                   "JANGAN SPAM KALO GA MAU DI BLOK OTOMATIS SAMA SISTEM.",
}
ENV_OVERRIDES = {
    "api_base": "SEKOLAH_API_BASE",
    "api_key": "DORKMUX_API_KEY",
    "bind": "SEKOLAH_SERVER_BIND",
    "port": "SEKOLAH_SERVER_PORT",
    "dev_password": "SEKOLAH_DEV_PASSWORD",
}


def _load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except (OSError, ValueError):
            print(f"[SERVER] config rusak: {CONFIG_PATH}", file=sys.stderr)
    for key, env in ENV_OVERRIDES.items():
        val = os.environ.get(env)
        if val:
            cfg[key] = val
    cfg["port"] = int(cfg.get("port", 8080))
    cfg["daily_tokens"] = int(cfg.get("daily_tokens", 2))
    cfg["online_window_sec"] = int(cfg.get("online_window_sec", 300))
    cfg["upstream_timeout"] = int(cfg.get("upstream_timeout", 90))
    return cfg


CFG = _load_config()

logging.basicConfig(
    filename=str(ACTIVITY_LOG),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    encoding="utf-8",
)
log = logging.getLogger("sekolah-server")

DEFAULT_MAINTENANCE_REASON = "Sistem sedang dalam perbaikan. Silakan coba lagi beberapa saat lagi."
NOT_FOUND_STATUS = {"not_found", "not found", "notfound", "tidak ditemukan", "empty", "false", "0"}


# ------------------------------ DATABASE -----------------------------------
@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return salt.hex() + "$" + dk.hex()


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest = stored.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
        return hmac.compare_digest(dk.hex(), digest)
    except Exception:
        return False


def valid_username(name: str) -> bool:
    return 3 <= len(name) <= 20 and all(c.isalnum() or c in "._-" for c in name)


def init_db() -> None:
    with db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                tokens INTEGER NOT NULL DEFAULT 0,
                last_reset TEXT NOT NULL DEFAULT '',
                banned INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                last_seen REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        dev = conn.execute(
            "SELECT username, password_hash FROM users WHERE role='developer' LIMIT 1"
        ).fetchone()
        if not dev:
            uname = str(CFG["dev_username"]).strip() or "developer"
            conn.execute(
                "INSERT INTO users (username, password_hash, role, tokens, last_reset, created_at) VALUES (?,?,?,?,?,?)",
                (uname, hash_password(str(CFG["dev_password"])), "developer", 0, "", _now_iso()),
            )
            log.info("Akun developer dibuat: %s", uname)
        elif not verify_password(str(CFG["dev_password"]), dev["password_hash"]):
            conn.execute("UPDATE users SET password_hash=? WHERE username=?",
                         (hash_password(str(CFG["dev_password"])), dev["username"]))
            log.info("Password developer disinkronkan dari config")


def get_user(username: str):
    with db() as conn:
        return conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()


def touch_user(username: str) -> None:
    with db() as conn:
        conn.execute("UPDATE users SET last_seen=? WHERE username=?", (time.time(), username))


def online_count() -> int:
    cutoff = time.time() - int(CFG["online_window_sec"])
    with db() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM users WHERE last_seen >= ?", (cutoff,)).fetchone()
        return int(row["c"])


def refresh_daily_tokens(username: str) -> None:
    today = date.today().isoformat()
    with db() as conn:
        row = conn.execute("SELECT role, last_reset FROM users WHERE username=?", (username,)).fetchone()
        if not row or row["role"] == "developer":
            return
        if row["last_reset"] != today:
            conn.execute("UPDATE users SET tokens=?, last_reset=? WHERE username=?",
                         (int(CFG["daily_tokens"]), today, username))
            log.info("Reset token harian %s -> %d", username, int(CFG["daily_tokens"]))


def token_state_for(username: str):
    row = get_user(username)
    if not row:
        return 0, int(CFG["daily_tokens"])
    if row["role"] == "developer":
        return -1, int(CFG["daily_tokens"])
    refresh_daily_tokens(username)
    row = get_user(username)
    return int(row["tokens"]), int(CFG["daily_tokens"])


def consume_token(username: str) -> bool:
    refresh_daily_tokens(username)
    with db() as conn:
        cur = conn.execute(
            "UPDATE users SET tokens = tokens - 1 WHERE username=? AND role='user' AND tokens > 0",
            (username,),
        )
        return cur.rowcount == 1


def refund_token(username: str) -> bool:
    with db() as conn:
        cur = conn.execute("UPDATE users SET tokens = tokens + 1 WHERE username=? AND role='user'", (username,))
        return cur.rowcount == 1


def create_session(username: str) -> str:
    token = secrets.token_urlsafe(32)
    with db() as conn:
        conn.execute("DELETE FROM sessions WHERE username=?", (username,))
        conn.execute("INSERT INTO sessions (token, username, created_at) VALUES (?,?,?)",
                     (token, username, _now_iso()))
    return token


def session_user(token: str):
    if not token:
        return None
    with db() as conn:
        return conn.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.username = s.username WHERE s.token=?",
            (token,),
        ).fetchone()


def delete_session(token: str) -> None:
    if token:
        with db() as conn:
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))


# ------------------------------ SETTINGS -----------------------------------
def get_setting(key: str, default: str = "") -> str:
    with db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )


def maintenance_on() -> bool:
    return get_setting("maintenance", "0") == "1"


def maintenance_payload() -> dict:
    custom = get_setting("maintenance_reason", "").strip()
    return {
        "on": maintenance_on(),
        "reason": custom or DEFAULT_MAINTENANCE_REASON,
        "custom_reason": custom,
        "default_reason": DEFAULT_MAINTENANCE_REASON,
    }


# ------------------------------ UPSTREAM -----------------------------------
class ApiError(Exception):
    pass


class UpstreamError(Exception):
    pass


def upstream_url(path: str) -> str:
    base = str(CFG["api_base"]).strip().rstrip("/")
    p = str(path).strip()
    if not p.startswith("/"):
        p = "/" + p
    return base + p


_health_cache = {"ts": 0.0, "ok": False}


def upstream_online(force: bool = False) -> bool:
    if not str(CFG["api_base"]).strip() or not str(CFG["api_key"]).strip():
        return False
    if not force and time.time() - _health_cache["ts"] < 30:
        return _health_cache["ok"]
    url = upstream_url(CFG["health_path"]) if str(CFG["health_path"]).strip() else upstream_url("/")
    ok = False
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json",
                                                   "User-Agent": f"sekolah-dumper-server/{CFG['version']}"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            ok = resp.status < 500
    except urllib.error.HTTPError as e:
        ok = e.code < 500
    except Exception:
        ok = False
    _health_cache.update({"ts": time.time(), "ok": ok})
    return ok


def _roster_result(body: dict, requested_npsn: str):
    data = body.get("data")
    if not isinstance(data, list):
        return None
    rows = [row for row in data if isinstance(row, dict)]
    if not rows:
        return None
    meta = {k: v for k, v in body.items() if k != "data"}
    try:
        total = int(body.get("total_data", len(rows)))
    except (TypeError, ValueError):
        total = len(rows)
    return {
        "kind": "roster",
        "npsn": str(body.get("npsn") or requested_npsn),
        "nama": str(body.get("sekolah") or body.get("nama_sekolah") or body.get("nama") or ""),
        "total": max(total, len(rows)),
        "rows": rows,
        "meta": meta,
    }


def _unwrap_school(body, requested_npsn: str = ""):
    if isinstance(body, list):
        if body and isinstance(body[0], dict):
            if any(k in body[0] for k in ("nama", "nisn", "rombel", "nik")):
                return {"kind": "roster", "npsn": requested_npsn, "nama": "",
                        "total": len(body), "rows": body, "meta": {}}
            first = body[0]
            return {"kind": "school", "npsn": str(first.get("npsn") or requested_npsn),
                    "nama": str(first.get("nama_sekolah") or first.get("nama") or ""), "info": first}
        return None
    if not isinstance(body, dict):
        return None
    if body.get("success") is False:
        msg = str(body.get("message") or body.get("msg") or "").strip()
        if "tidak ditemukan" in msg.lower() or body.get("data") in (None, []):
            return None
        raise ApiError(msg or "Server penjual membalas success=false.")
    if body.get("found") is False:
        return None
    if body.get("success") is True:
        roster = _roster_result(body, requested_npsn)
        if roster:
            return roster
    status = ""
    for key in ("status", "success", "ok"):
        if key in body and isinstance(body[key], (str, int, bool)):
            status = str(body[key]).strip().lower()
            break
    if status in NOT_FOUND_STATUS:
        return None
    if status in ("error", "failed", "fail"):
        msg = body.get("message") or body.get("msg") or body.get("error") or "Server penjual menolak permintaan."
        raise ApiError(str(msg))
    data = body
    for key in ("result", "results", "sekolah", "school", "payload"):
        if key in body:
            data = body[key]
            break
    if "data" in body and body["data"] is not None and not isinstance(body["data"], list):
        data = body["data"]
    if isinstance(data, list):
        return _unwrap_school(data, requested_npsn)
    if isinstance(data, dict):
        for key in ("sekolah", "school", "data", "result"):
            inner = data.get(key)
            if isinstance(inner, dict) and len(data) <= 3:
                data = inner
                break
        return {
            "kind": "school",
            "npsn": str(data.get("npsn") or requested_npsn),
            "nama": str(data.get("nama_sekolah") or data.get("nama") or body.get("sekolah") or ""),
            "info": data,
        }
    return None


def fetch_upstream(npsn: str):
    """Return ('ok', result) atau ('notfound', msg). Raise UpstreamError/ApiError untuk error."""
    params = urllib.parse.urlencode({
        str(CFG["api_key_param"]): str(CFG["api_key"]),
        str(CFG["query_param"]): npsn,
    })
    url = upstream_url(CFG["dump_path"]) + "?" + params
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": f"sekolah-dumper-server/{CFG['version']}"})
    status, raw = 0, b""
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=int(CFG["upstream_timeout"])) as resp:
                status = resp.status
                raw = resp.read()
        except urllib.error.HTTPError as e:
            status = e.code
            raw = e.read()
        except (urllib.error.URLError, TimeoutError, OSError):
            status, raw = 0, b""
        if status and status < 500:
            break
        if attempt == 0:
            time.sleep(1.5)
    if status == 0:
        raise UpstreamError("Server penjual tidak merespons / tidak bisa dihubungi. Tunggu dulu, jangan spam.")
    try:
        body = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        body = None
    msg = ""
    if isinstance(body, dict):
        msg = str(body.get("message") or body.get("msg") or body.get("error") or "").strip()
    if status == 404:
        return ("notfound", msg or "Sekolah tidak ditemukan di database penjual.")
    if status in (401, 403):
        raise UpstreamError(msg or "API key server ditolak penjual (401/403).")
    if status == 429:
        raise UpstreamError((msg + " — " if msg else "") + "Kena rate limit penjual (429). Tunggu dulu, jangan spam.")
    if status >= 400:
        raise UpstreamError(msg or f"Server penjual membalas HTTP {status}.")
    if not isinstance(body, (dict, list)):
        raise UpstreamError("Balasan server penjual bukan JSON yang valid.")
    result = _unwrap_school(body, npsn)
    if result is None:
        return ("notfound", msg or "Sekolah tidak ditemukan di database penjual.")
    return ("ok", result)


# ------------------------------ HTTP ---------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "SekolahDumpServer/1.5"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        try:
            msg = fmt % args
        except Exception:
            msg = str(fmt)
        if "?" in msg:
            msg = msg.split("?")[0] + "?<redacted>"
        log.info("http %s: %s", self.address_string(), msg)

    def _json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > 1_000_000:
                return None
            parsed = json.loads(self.rfile.read(length).decode("utf-8"))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def _bearer(self) -> str:
        hdr = self.headers.get("Authorization", "")
        if hdr.lower().startswith("bearer "):
            return hdr[7:].strip()
        return ""

    def _authed(self):
        token = self._bearer()
        user = session_user(token)
        if not user:
            return None, {"ok": False, "code": "auth", "message": "Sesi tidak valid atau sudah habis. Silakan login ulang."}
        if user["banned"]:
            return None, {"ok": False, "code": "banned", "message": "Akun kamu diblokir developer. Hubungi developer."}
        return user, None

    def _require_dev(self):
        user, err = self._authed()
        if err:
            self._json(200, err)
            return None
        if user["role"] != "developer":
            self._json(200, {"ok": False, "code": "forbidden", "message": "Menu ini khusus developer."})
            return None
        return user

    def _safe_path(self) -> str:
        return urllib.parse.urlparse(self.path).path.rstrip("/") or "/"

    # ------------------------------ GET ------------------------------------
    def do_GET(self):
        path = self._safe_path()
        try:
            if path in ("/", "/health"):
                self._json(200, {"ok": True, "service": "sekolah-dump-server", "version": CFG["version"],
                                 "upstream_online": upstream_online()})
            elif path == "/api/me":
                self._handle_me()
            elif path == "/api/dev/users":
                self._handle_dev_users()
            else:
                self._json(404, {"ok": False, "code": "not_found", "message": "Endpoint tidak ada."})
        except Exception:
            log.exception("GET %s error", path)
            self._json(500, {"ok": False, "code": "server_error", "message": "Terjadi kesalahan di server."})

    def _handle_me(self):
        user, err = self._authed()
        if err:
            return self._json(200, err)
        touch_user(user["username"])
        tokens, daily = token_state_for(user["username"])
        self._json(200, {
            "ok": True,
            "user": {"username": user["username"], "role": user["role"], "tokens": tokens},
            "daily_tokens": daily,
            "version": CFG["version"],
            "developer": CFG["developer"],
            "online": online_count(),
            "api_online": upstream_online(),
            "announcement": get_setting("announcement", "").strip(),
            "maintenance": maintenance_payload(),
            "seller_note": CFG["seller_note"],
        })

    # ------------------------------ POST -----------------------------------
    def do_POST(self):
        path = self._safe_path()
        body = self._body()
        if body is None:
            return self._json(200, {"ok": False, "code": "bad_request", "message": "Body JSON tidak valid."})
        try:
            if path == "/api/register":
                self._handle_register(body)
            elif path == "/api/login":
                self._handle_login(body)
            elif path == "/api/logout":
                self._handle_logout()
            elif path == "/api/dump":
                self._handle_dump(body)
            elif path == "/api/dev/announcement":
                self._handle_dev_announcement(body)
            elif path == "/api/dev/ban":
                self._handle_dev_ban(body)
            elif path == "/api/dev/token":
                self._handle_dev_token(body)
            elif path == "/api/dev/maintenance":
                self._handle_dev_maintenance(body)
            else:
                self._json(404, {"ok": False, "code": "not_found", "message": "Endpoint tidak ada."})
        except Exception:
            log.exception("POST %s error", path)
            self._json(500, {"ok": False, "code": "server_error", "message": "Terjadi kesalahan di server."})

    def _handle_register(self, body: dict):
        username = str(body.get("username") or "").strip()
        password = str(body.get("password") or "")
        if not valid_username(username):
            return self._json(200, {"ok": False, "code": "invalid_username",
                                    "message": "Nama tidak valid. 3-20 karakter: huruf, angka, titik, underscore, strip."})
        if username.lower() == str(CFG["dev_username"]).lower():
            return self._json(200, {"ok": False, "code": "reserved_name",
                                    "message": "Nama itu khusus developer. Pakai nama lain."})
        if len(password) < 4:
            return self._json(200, {"ok": False, "code": "weak_password", "message": "Password minimal 4 karakter."})
        with db() as conn:
            if conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                return self._json(200, {"ok": False, "code": "exists",
                                        "message": "Nama sudah terdaftar. Silakan login."})
            today = date.today().isoformat()
            try:
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, tokens, last_reset, created_at, last_seen) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (username, hash_password(password), "user", int(CFG["daily_tokens"]), today, _now_iso(), time.time()),
                )
            except sqlite3.IntegrityError:
                return self._json(200, {"ok": False, "code": "exists", "message": "Nama sudah terdaftar. Silakan login."})
        token = create_session(username)
        log.info("Registrasi user baru: %s", username)
        self._json(200, {
            "ok": True, "token": token,
            "user": {"username": username, "role": "user", "tokens": int(CFG["daily_tokens"])},
            "daily_tokens": int(CFG["daily_tokens"]),
            "message": "BERHASIL DAFTAR",
        })

    def _handle_login(self, body: dict):
        username = str(body.get("username") or "").strip()
        password = str(body.get("password") or "")
        row = get_user(username)
        if not row or not verify_password(password, row["password_hash"]):
            log.warning("Login gagal username=%r", username)
            return self._json(200, {"ok": False, "code": "bad_credentials", "message": "Nama atau password salah."})
        if row["banned"]:
            log.warning("Login ditolak (banned): %s", username)
            return self._json(200, {"ok": False, "code": "banned",
                                    "message": "Akun kamu diblokir developer. Hubungi developer."})
        refresh_daily_tokens(username)
        touch_user(username)
        token = create_session(username)
        tokens, daily = token_state_for(username)
        log.info("Login berhasil: %s (%s)", username, row["role"])
        self._json(200, {
            "ok": True, "token": token,
            "user": {"username": username, "role": row["role"], "tokens": tokens},
            "daily_tokens": daily,
        })

    def _handle_logout(self):
        delete_session(self._bearer())
        self._json(200, {"ok": True})

    def _handle_dump(self, body: dict):
        user, err = self._authed()
        if err:
            return self._json(200, err)
        username = user["username"]
        is_dev = user["role"] == "developer"
        npsn = str(body.get("npsn") or "").strip()
        if not (npsn.isdigit() and len(npsn) == 8):
            return self._json(200, {"ok": False, "code": "invalid_npsn", "message": "NPSN harus 8 digit angka."})
        touch_user(username)
        if maintenance_on() and not is_dev:
            return self._json(200, {"ok": False, "code": "maintenance",
                                    "message": "Server sedang maintenance.",
                                    "maintenance": maintenance_payload()})
        if not is_dev:
            refresh_daily_tokens(username)
            if not consume_token(username):
                tokens, daily = token_state_for(username)
                return self._json(200, {"ok": False, "code": "no_token",
                                        "message": "Token harian habis (0). Reset otomatis jam 00:00.",
                                        "tokens": tokens, "daily_tokens": daily})
            tokens_now, _ = token_state_for(username)
            log.info("Token dipotong: %s sisa %d (request NPSN %s)", username, tokens_now, npsn)

        q: queue.Queue = queue.Queue()

        def worker():
            try:
                q.put(fetch_upstream(npsn))
            except (UpstreamError, ApiError) as exc:
                q.put(("error", str(exc)))
            except Exception as exc:  # noqa: BLE001
                log.exception("Upstream worker error NPSN=%s", npsn)
                q.put(("error", f"Kesalahan internal server: {exc.__class__.__name__}"))

        threading.Thread(target=worker, daemon=True).start()
        while q.empty():
            if maintenance_on() and not is_dev:
                refund_token(username)
                tokens_now, daily = token_state_for(username)
                log.info("Dump dibatalkan karena maintenance, token dikembalikan: %s", username)
                return self._json(200, {"ok": False, "code": "maintenance",
                                        "message": "Server baru saja masuk maintenance.",
                                        "maintenance": maintenance_payload(),
                                        "tokens": tokens_now, "daily_tokens": daily})
            time.sleep(0.15)

        kind, payload = q.get()
        if kind == "ok":
            tokens_now, daily = token_state_for(username)
            log.info("Dump sukses NPSN=%s oleh %s", npsn, username)
            return self._json(200, {"ok": True, "result": payload, "tokens": tokens_now, "daily_tokens": daily})
        if not is_dev:
            refund_token(username)
        tokens_now, daily = token_state_for(username)
        if kind == "notfound":
            log.info("Data NPSN %s tidak ditemukan (user %s), token dikembalikan", npsn, username)
            return self._json(200, {"ok": False, "code": "not_found",
                                    "message": payload or "Sekolah tidak ditemukan di database penjual.",
                                    "tokens": tokens_now, "daily_tokens": daily})
        log.warning("Dump gagal NPSN=%s user=%s: %s", npsn, username, payload)
        return self._json(200, {"ok": False, "code": "api_error",
                                "message": payload or "Gagal mengambil data dari server penjual.",
                                "tokens": tokens_now, "daily_tokens": daily})

    def _handle_dev_users(self):
        dev = self._require_dev()
        if not dev:
            return
        with db() as conn:
            names = [r["username"] for r in conn.execute("SELECT username FROM users").fetchall()]
        for name in names:
            refresh_daily_tokens(name)
        with db() as conn:
            rows = conn.execute(
                "SELECT username, role, tokens, banned, last_seen, created_at FROM users "
                "ORDER BY CASE role WHEN 'developer' THEN 0 ELSE 1 END, username ASC"
            ).fetchall()
        users = []
        for r in rows:
            users.append({
                "username": r["username"],
                "role": r["role"],
                "tokens": -1 if r["role"] == "developer" else int(r["tokens"]),
                "banned": bool(r["banned"]),
                "last_seen": float(r["last_seen"] or 0),
                "created_at": r["created_at"],
            })
        log.info("Developer %s melihat daftar user (%d)", dev["username"], len(users))
        self._json(200, {"ok": True, "users": users, "daily_tokens": int(CFG["daily_tokens"]),
                         "online_window_sec": int(CFG["online_window_sec"])})

    def _handle_dev_announcement(self, body: dict):
        dev = self._require_dev()
        if not dev:
            return
        text = str(body.get("text") or "").strip()
        set_setting("announcement", text)
        log.info("Developer %s set pemberitahuan: %r", dev["username"], text[:150])
        self._json(200, {"ok": True, "announcement": text,
                         "message": "Pemberitahuan disimpan." if text else "Pemberitahuan dihapus."})

    def _handle_dev_ban(self, body: dict):
        dev = self._require_dev()
        if not dev:
            return
        target = str(body.get("username") or "").strip()
        banned = bool(body.get("banned"))
        row = get_user(target)
        if not row:
            return self._json(200, {"ok": False, "code": "not_found", "message": f"User '{target}' tidak ditemukan."})
        if row["role"] == "developer":
            return self._json(200, {"ok": False, "code": "forbidden", "message": "Akun developer tidak bisa di-ban."})
        with db() as conn:
            conn.execute("UPDATE users SET banned=? WHERE username=?", (1 if banned else 0, target))
        log.info("Developer %s: banned=%s untuk %s", dev["username"], banned, target)
        self._json(200, {"ok": True, "username": target, "banned": banned,
                         "message": f"User {target} sekarang {'BANNED' if banned else 'AKTIF'}."})

    def _handle_dev_token(self, body: dict):
        dev = self._require_dev()
        if not dev:
            return
        target = str(body.get("username") or "").strip()
        try:
            delta = int(body.get("delta", 0))
        except (TypeError, ValueError):
            delta = 0
        if delta == 0:
            return self._json(200, {"ok": False, "code": "bad_request", "message": "Delta token tidak valid."})
        row = get_user(target)
        if not row:
            return self._json(200, {"ok": False, "code": "not_found", "message": f"User '{target}' tidak ditemukan."})
        if row["role"] == "developer":
            return self._json(200, {"ok": False, "code": "forbidden",
                                    "message": "Akun developer tidak memakai token (UNLIMITED)."})
        refresh_daily_tokens(target)
        with db() as conn:
            cur = conn.execute("SELECT tokens FROM users WHERE username=?", (target,)).fetchone()
            before = int(cur["tokens"])
            after = max(0, before + delta)
            conn.execute("UPDATE users SET tokens=? WHERE username=?", (after, target))
        log.info("Developer %s: token %s %+d -> %d", dev["username"], target, delta, after)
        self._json(200, {"ok": True, "username": target, "before": before, "after": after,
                         "message": f"Token {target}: {before} -> {after}"})

    def _handle_dev_maintenance(self, body: dict):
        dev = self._require_dev()
        if not dev:
            return
        changed = []
        if "on" in body:
            set_setting("maintenance", "1" if body["on"] else "0")
            changed.append("on=" + ("1" if body["on"] else "0"))
        if "reason" in body:
            set_setting("maintenance_reason", str(body.get("reason") or "").strip())
            changed.append("reason")
        if not changed:
            return self._json(200, {"ok": False, "code": "bad_request", "message": "Tidak ada perubahan."})
        log.info("Developer %s update maintenance (%s)", dev["username"], ", ".join(changed))
        self._json(200, {"ok": True, "maintenance": maintenance_payload(),
                         "message": "Maintenance diperbarui."})


# ------------------------------ MAIN ---------------------------------------
class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    init_db()
    if not str(CFG["api_key"]).strip():
        print("[SERVER] PERINGATAN: api_key kosong. Isi di server_config.json atau env DORKMUX_API_KEY.")
    try:
        httpd = Server((str(CFG["bind"]), int(CFG["port"])), Handler)
    except OSError as exc:
        print(f"[SERVER] Gagal bind {CFG['bind']}:{CFG['port']} ({exc}).", file=sys.stderr)
        sys.exit(1)
    log.info("Server start di http://%s:%s (v%s)", CFG["bind"], CFG["port"], CFG["version"])
    print(f"[SERVER] Sekolah Dumper backend jalan di http://{CFG['bind']}:{CFG['port']} (v{CFG['version']})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[SERVER] Berhenti.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
