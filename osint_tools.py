#!/usr/bin/env python3
"""OSINT Toolkit — Sekolah Dumper.

Menu OSINT gelap (doxing, username hunter, email/phone intel, NIK parser,
domain/IP recon, Google dork, leak finder) dengan banner ASCII sendiri.
Semua fungsi pakai requests + stdlib; hasil bisa disimpan ke
`~/.sekolah_dump/osint/`. Jalan mandiri: `python3 osint_tools.py`.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import socket
import ssl
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import requests
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

BASE_DIR = Path(os.environ.get("SEKOLAH_DUMP_HOME") or (Path.home() / ".sekolah_dump")).expanduser()
OSINT_DIR = BASE_DIR / "osint"

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Language": "id-ID,id;q=0.9,en;q=0.8"})
TIMEOUT = 8

# Banner OSINT sendiri — beda dari banner Sekolah Dumper
OSINT_LOGO_LINES = [
    "   ██████╗ ███████╗██╗███╗   ██╗████████╗",
    "  ██╔═══██╗██╔════╝██║████╗  ██║╚══██╔══╝",
    "  ██║   ██║███████╗██║██╔██╗ ██║   ██║   ",
    "  ██║   ██║╚════██║██║██║╚██╗██║   ██║   ",
    "  ╚██████╔╝███████║██║██║ ╚████║   ██║   ",
    "   ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝   ╚═╝   ",
]
OSINT_LOGO_STYLES = ["bold spring_green1", "bold spring_green2", "bold green3",
                     "bold cyan", "bold dark_cyan", "bold magenta"]
OSINT_TAGLINE = "  [ G H O S T   I N T E L ]   ·   dork · dox · recon · leak"

PROVINCES = {
    "11": "Aceh", "12": "Sumatera Utara", "13": "Sumatera Barat", "14": "Riau",
    "15": "Jambi", "16": "Sumatera Selatan", "17": "Bengkulu", "18": "Lampung",
    "19": "Kepulauan Bangka Belitung", "21": "Kepulauan Riau", "31": "DKI Jakarta",
    "32": "Jawa Barat", "33": "Jawa Tengah", "34": "DI Yogyakarta", "35": "Jawa Timur",
    "36": "Banten", "51": "Bali", "52": "Nusa Tenggara Barat", "53": "Nusa Tenggara Timur",
    "61": "Kalimantan Barat", "62": "Kalimantan Tengah", "63": "Kalimantan Selatan",
    "64": "Kalimantan Timur", "65": "Kalimantan Utara", "71": "Sulawesi Utara",
    "72": "Sulawesi Tengah", "73": "Sulawesi Selatan", "74": "Sulawesi Tenggara",
    "75": "Gorontalo", "76": "Sulawesi Barat", "81": "Maluku", "82": "Maluku Utara",
    "91": "Papua", "92": "Papua Barat", "93": "Papua Pegunungan", "94": "Papua Selatan",
    "95": "Papua Tengah", "96": "Papua Barat Daya",
}

PHONE_PREFIX = {
    "0811": "Telkomsel", "0812": "Telkomsel", "0813": "Telkomsel", "0821": "Telkomsel",
    "0822": "Telkomsel", "0823": "Telkomsel", "0851": "Telkomsel/by.U", "0852": "Telkomsel",
    "0853": "Telkomsel", "0814": "Indosat Ooredoo", "0815": "Indosat Ooredoo",
    "0816": "Indosat Ooredoo", "0855": "Indosat Ooredoo", "0856": "Indosat Ooredoo",
    "0857": "Indosat Ooredoo", "0858": "Indosat Ooredoo", "0817": "XL Axiata",
    "0818": "XL Axiata", "0819": "XL Axiata", "0859": "XL Axiata", "0877": "XL Axiata",
    "0878": "XL Axiata", "0831": "Axis", "0832": "Axis", "0833": "Axis", "0838": "Axis",
    "0895": "Tri (3)", "0896": "Tri (3)", "0897": "Tri (3)", "0898": "Tri (3)", "0899": "Tri (3)",
    "0881": "Smartfren", "0882": "Smartfren", "0883": "Smartfren", "0884": "Smartfren",
    "0885": "Smartfren", "0886": "Smartfren", "0887": "Smartfren", "0888": "Smartfren",
    "0889": "Smartfren",
}

_ZODIAC = (
    ((1, 20), "Capricorn"), ((2, 19), "Aquarius"), ((3, 21), "Pisces"),
    ((4, 20), "Aries"), ((5, 21), "Taurus"), ((6, 21), "Gemini"),
    ((7, 23), "Cancer"), ((8, 23), "Leo"), ((9, 23), "Virgo"),
    ((10, 23), "Libra"), ((11, 22), "Scorpio"), ((12, 22), "Sagittarius"),
    ((12, 32), "Capricorn"),
)

_WILAYAH_CACHE: dict[str, str] = {}


# ------------------------------ helpers -------------------------------------
def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _ask(c: Console, label: str) -> str | None:
    try:
        return c.input(f"[bold spring_green1]{label}[/] [dim]>[/] ").strip()
    except (EOFError, KeyboardInterrupt):
        return None


def _save(kind: str, query: str, data: dict) -> Path | None:
    try:
        OSINT_DIR.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", query)[:48] or "query"
        path = OSINT_DIR / f"{kind}_{safe}_{_stamp()}.json"
        payload = {"tool": kind, "query": query, "time": _now(), "result": data}
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        return path
    except OSError:
        return None


def _get(url: str, **kw) -> requests.Response | None:
    try:
        kw.setdefault("timeout", TIMEOUT)
        kw.setdefault("allow_redirects", True)
        return S.get(url, **kw)
    except requests.RequestException:
        return None


def _doh(name: str, rtype: str) -> list:
    r = _get("https://dns.google/resolve", params={"name": name, "type": rtype}, timeout=6)
    if r is None or r.status_code != 200:
        return []
    try:
        return r.json().get("Answer", []) or []
    except ValueError:
        return []


def _solve_host(host: str) -> str | None:
    try:
        return socket.gethostbyname(host)
    except OSError:
        return None


def _is_ip(text: str) -> bool:
    for fam in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.inet_pton(fam, text)
            return True
        except OSError:
            pass
    return False


def _clean_html(text: str) -> str:
    return html.unescape(re.sub(r"<.*?>", "", text or "")).strip()


def ddg_search(query: str, limit: int = 10) -> list[dict]:
    """Scrape hasil DuckDuckGo HTML (best effort)."""
    try:
        r = S.get("https://html.duckduckgo.com/html/", params={"q": query}, timeout=10)
    except requests.RequestException as exc:
        return [{"title": f"error: {type(exc).__name__}", "url": "", "snippet": ""}]
    if r.status_code != 200:
        return [{"title": f"HTTP {r.status_code} (rate limit?)", "url": "", "snippet": ""}]
    out: list[dict] = []
    pattern = re.compile(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
    for href, title in pattern.findall(r.text):
        m = re.search(r"uddg=([^&]+)", href)
        url = urllib.parse.unquote(m.group(1)) if m else html.unescape(href)
        if url.startswith("//"):
            url = "https:" + url
        out.append({"title": _clean_html(title), "url": url, "snippet": ""})
        if len(out) >= limit:
            break
    return out


def _print_results(c: Console, results: list[dict], title: str = "HASIL") -> None:
    if not results:
        c.print(Panel("[dim]Tidak ada hasil.[/]", border_style="bright_black", title=title))
        return
    grid = Table.grid(padding=(0, 1))
    grid.add_column(style="bold spring_green1", no_wrap=True, width=3)
    grid.add_column()
    for i, item in enumerate(results, 1):
        t = Text(item.get("title") or "-", style="bold white")
        line = Text()
        line.append_text(t)
        if item.get("url"):
            line.append("\n")
            line.append(item["url"], style="cyan")
        grid.add_row(str(i), line)
    c.print(Panel(grid, border_style="spring_green3", title=f"[bold spring_green1]{title}[/]", title_align="left"))


def _extract_username(text: str) -> str:
    text = text.strip()
    if "://" in text or text.startswith("www."):
        parsed = urllib.parse.urlparse(text if "://" in text else "https://" + text)
        parts = [p for p in parsed.path.split("/") if p]
        if parts:
            return parts[-1].lstrip("@")
    return text.lstrip("@").split("?")[0]


def comb_leak(query: str, limit: int = 25) -> dict:
    """Cari query di API publik Proxynova comb (combolist leak)."""
    q = query.strip()
    if len(q) < 3:
        return {"count": 0, "lines": []}
    r = _get("https://api.proxynova.com/comb", params={"query": q}, timeout=14)
    if r is None or r.status_code != 200:
        return {"count": 0, "lines": []}
    try:
        d = r.json()
    except ValueError:
        return {"count": 0, "lines": []}
    lines = [str(x) for x in (d.get("lines") or [])]
    return {"count": int(d.get("count") or 0), "lines": lines[:limit]}


def _print_comb(c: Console, query: str, res: dict) -> None:
    count = int(res.get("count") or 0)
    lines = res.get("lines") or []
    if count <= 0 or not lines:
        c.print(Panel(f"[dim]Tidak ada jejak combolist untuk[/] [bold]{escape(query)}[/]",
                      border_style="bright_black", title="[bold]COMBOLIST LEAK[/]", title_align="left"))
        return
    body = "\n".join(escape(ln) for ln in lines)
    title = f"[bold red]COMBOLIST LEAK — {count} HIT[/]"
    c.print(Panel(body, border_style="red", title=title, title_align="left",
                  subtitle=f"[dim]{escape(query)}[/]"))


def _shodan_internetdb(ip: str) -> dict:
    r = _get(f"https://internetdb.shodan.io/{ip}", timeout=8)
    if r is None or r.status_code != 200:
        return {}
    try:
        d = r.json()
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def _phone_region(local: str) -> str:
    """Tebakan wilayah dari prefix 4 digit (perkiraan kasar)."""
    p = local[:4]
    if p in ("0811", "0812", "0813", "0821", "0822", "0823", "0851", "0852", "0853"):
        return "Jabodetabek / nasional (Telkomsel)"
    if p in ("0814", "0815", "0816", "0855", "0856", "0857", "0858"):
        return "Jabodetabek / nasional (Indosat)"
    if p in ("0817", "0818", "0819", "0859", "0877", "0878"):
        return "Jabodetabek / nasional (XL)"
    if p in ("0831", "0832", "0833", "0838"):
        return "Jabodetabek / nasional (Axis)"
    if p in ("0895", "0896", "0897", "0898", "0899"):
        return "Jabodetabek / nasional (Tri)"
    if p.startswith("088"):
        return "Jabodetabek / nasional (Smartfren)"
    return "-"


# ------------------------------ 1. username hunter --------------------------
def _chk_github(u: str):
    r = _get(f"https://api.github.com/users/{u}", headers={"Accept": "application/vnd.github+json"})
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        d = r.json()
        return True, f"{d.get('name') or '-'} · repo {d.get('public_repos', 0)} · follower {d.get('followers', 0)} · join {str(d.get('created_at') or '')[:10]}"
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_gitlab(u: str):
    r = _get(f"https://gitlab.com/api/v4/users", params={"username": u})
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        arr = r.json()
        if arr:
            return True, f"id {arr[0].get('id')} · {arr[0].get('name') or '-'}"
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_reddit(u: str):
    r = _get(f"https://www.reddit.com/user/{u}/about.json",
             headers={"User-Agent": "Mozilla/5.0 osint-tool/1.0"})
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        try:
            d = r.json().get("data", {})
        except ValueError:
            return None, "parse error"
        if d.get("name"):
            return True, f"karma {d.get('total_karma', 0)} · join {str(d.get('created_utc') or '')[:10]}"
        return False, ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_telegram(u: str):
    r = _get(f"https://t.me/{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        if 'tgme_page_title' in r.text and u.lower() in r.text.lower():
            m = re.search(r'<div class="tgme_page_title"[^>]*>.*?<span[^>]*>(.*?)</span>', r.text, re.S)
            title = _clean_html(m.group(1)) if m else ""
            return True, title
        return False, ""
    return False, ""


def _chk_youtube(u: str):
    r = _get(f"https://www.youtube.com/@{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        m = re.search(r'<meta property="og:title" content="([^"]*)"', r.text)
        return True, html.unescape(m.group(1)) if m else ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_tiktok(u: str):
    r = _get(f"https://www.tiktok.com/@{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        if f'"uniqueId":"{u}"' in r.text:
            m = re.search(r'"nickname":"([^"]*)"', r.text)
            return True, (m.group(1) if m else "")
        if f'"uniqueId":"' not in r.text:
            return False, ""
        return False, ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_soundcloud(u: str):
    r = _get(f"https://soundcloud.com/{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        m = re.search(r'<meta property="og:title" content="([^"]*)"', r.text)
        return True, html.unescape(m.group(1)) if m else ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_hf(u: str):
    r = _get(f"https://huggingface.co/{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        m = re.search(r'<meta property="og:title" content="([^"]*)"', r.text)
        return True, html.unescape(m.group(1)) if m else ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_dockerhub(u: str):
    r = _get(f"https://hub.docker.com/v2/users/{u}/")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        try:
            d = r.json()
        except ValueError:
            d = {}
        if d.get("username") or d.get("id"):
            return True, str(d.get("full_name") or d.get("username") or "")
        return False, ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_pastebin(u: str):
    r = _get(f"https://pastebin.com/u/{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        if "doesn't exist" in r.text.lower() or "not found" in r.text.lower()[:4000]:
            return False, ""
        return True, ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_hn(u: str):
    r = _get(f"https://hacker-news.firebaseio.com/v0/user/{u}.json")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        d = r.json()
        if isinstance(d, dict):
            return True, f"karma {d.get('karma', 0)} · created {datetime.utcfromtimestamp(d.get('created', 0)).strftime('%Y-%m-%d')}"
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_codeforces(u: str):
    r = _get("https://codeforces.com/api/user.info", params={"handles": u})
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        try:
            d = r.json()
        except ValueError:
            return None, "parse error"
        if d.get("status") == "OK" and d.get("result"):
            x = d["result"][0]
            return True, f"rating {x.get('rating', '-')} · rank {x.get('rank', '-')}"
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_leetcode(u: str):
    try:
        r = S.post("https://leetcode.com/graphql",
                   json={"query": "query u($u:String!){matchedUser(username:$u){username}}",
                         "variables": {"u": u}}, timeout=TIMEOUT)
    except requests.RequestException:
        return None, "timeout"
    if r.status_code == 200:
        try:
            d = r.json().get("data", {}).get("matchedUser")
        except ValueError:
            return None, "parse error"
        return (True, "") if d else (False, "")
    return None, f"HTTP {r.status_code}"


def _chk_roblox(u: str):
    try:
        r = S.post("https://users.roblox.com/v1/usernames/users",
                   json={"usernames": [u], "excludeBannedUsers": False}, timeout=TIMEOUT)
    except requests.RequestException:
        return None, "timeout"
    if r.status_code == 200:
        arr = r.json().get("data", [])
        if arr:
            return True, f"id {arr[0].get('id')} · {arr[0].get('displayName') or '-'}"
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_steam(u: str):
    r = _get(f"https://steamcommunity.com/id/{u}/?xml=1")
    if r is None:
        return None, "timeout"
    if r.status_code == 200 and "<steamID64>" in r.text:
        m = re.search(r"<steamID64>(\d+)</steamID64>", r.text)
        return True, (m.group(1) if m else "")
    if r.status_code == 404:
        return False, ""
    return False, ""


def _chk_keybase(u: str):
    r = _get(f"https://keybase.io/{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        return (True, "") if "keybase.io" in r.text else (False, "")
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_medium(u: str):
    r = _get(f"https://medium.com/@{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        m = re.search(r'<meta property="og:title" content="([^"]*)"', r.text)
        return True, html.unescape(m.group(1)) if m else ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_devto(u: str):
    r = _get(f"https://dev.to/{u}")
    if r is None:
        return None, "timeout"
    if r.status_code == 200:
        m = re.search(r'<meta property="og:title" content="([^"]*)"', r.text)
        return True, html.unescape(m.group(1)) if m else ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


def _chk_pinterest(u: str):
    r = _get(f"https://www.pinterest.com/{u}/")
    if r is None:
        return None, "timeout"
    if r.status_code == 200 and "Page not found" not in r.text[:6000]:
        return True, ""
    if r.status_code == 404:
        return False, ""
    return None, f"HTTP {r.status_code}"


PLATFORMS = (
    ("GitHub", "https://github.com/{}", _chk_github),
    ("GitLab", "https://gitlab.com/{}", _chk_gitlab),
    ("Reddit", "https://reddit.com/user/{}", _chk_reddit),
    ("Telegram", "https://t.me/{}", _chk_telegram),
    ("YouTube", "https://youtube.com/@{}", _chk_youtube),
    ("TikTok", "https://tiktok.com/@{}", _chk_tiktok),
    ("Pastebin", "https://pastebin.com/u/{}", _chk_pastebin),
    ("HackerNews", "https://news.ycombinator.com/user?id={}", _chk_hn),
    ("Codeforces", "https://codeforces.com/profile/{}", _chk_codeforces),
    ("LeetCode", "https://leetcode.com/u/{}", _chk_leetcode),
    ("Roblox", "https://www.roblox.com/users/profile?username={}", _chk_roblox),
    ("Steam", "https://steamcommunity.com/id/{}", _chk_steam),
    ("Keybase", "https://keybase.io/{}", _chk_keybase),
    ("Medium", "https://medium.com/@{}", _chk_medium),
    ("Dev.to", "https://dev.to/{}", _chk_devto),
    ("Pinterest", "https://pinterest.com/{}", _chk_pinterest),
    ("SoundCloud", "https://soundcloud.com/{}", _chk_soundcloud),
    ("HuggingFace", "https://huggingface.co/{}", _chk_hf),
    ("Docker Hub", "https://hub.docker.com/u/{}", _chk_dockerhub),
)


def hunt_username(u: str, platforms=PLATFORMS) -> tuple[dict, list[dict]]:
    """Cek username di semua platform secara paralel (tanpa print)."""
    rows: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = {pool.submit(fn, u): (name, url) for name, url, fn in platforms}
        for fut in as_completed(futs):
            name, url = futs[fut]
            try:
                found, detail = fut.result()
            except Exception as exc:  # noqa: BLE001
                found, detail = None, f"error {type(exc).__name__}"
            rows[name] = {"found": found, "detail": detail, "url": url.format(u)}
    hits = []
    for name, _, _ in platforms:
        info = rows.get(name, {})
        if info.get("found") is True:
            hits.append({"platform": name, "url": info["url"], "detail": info.get("detail", "")})
    return rows, hits


def username_hunter(c: Console, username: str) -> dict:
    u = _extract_username(username)
    if not u or len(u) > 64 or not re.match(r"^[A-Za-z0-9_.\-]+$", u):
        c.print(Panel("Username tidak valid.", border_style="red"))
        return {}
    c.print(f"[dim]Hunter {len(PLATFORMS)} platform untuk[/] [bold white]@{u}[/] [dim]...[/]")
    rows, hits = hunt_username(u)
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold", no_wrap=True, width=12)
    grid.add_column(no_wrap=True, width=6)
    grid.add_column()
    for name, _, _ in PLATFORMS:
        info = rows.get(name, {})
        found = info.get("found")
        if found is True:
            status = Text("HIT", style="bold green")
        elif found is False:
            status = Text("—", style="bright_black")
        else:
            status = Text("ERR", style="yellow")
        grid.add_row(name, status, (info.get("detail") or info.get("url") or "").strip())
    c.print(Panel(grid, border_style="green", title=f"[bold green]HASIL @{u}[/]", title_align="left"))
    c.print(f"[bold green]● {len(hits)} akun ketemu[/] [dim]dari {len(PLATFORMS)} platform[/]")
    for h in hits:
        c.print(f"  [green]›[/] [bold]{h['platform']}[/]: [cyan]{h['url']}[/]")
    data = {"username": u, "hits": hits, "all": rows}
    path = _save("username", u, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


# ------------------------------ 2. email stalker ----------------------------
DISPOSABLE_HINTS = (
    "mailinator", "guerrillamail", "10minutemail", "tempmail", "throwaway", "yopmail",
    "sharklasers", "grr.la", "trashmail", "getnada", "dispostable", "maildrop",
    "temp-mail", "fakeinbox", "mintemail", "mohmal", "emailondeck", "spamgourmet",
    "mailnesia", "tempr.email", "dropmail", "inboxkitten",
)

MX_PROVIDERS = (
    ("google", "Google Workspace / Gmail"), ("googlemail", "Google Workspace / Gmail"),
    ("outlook", "Microsoft 365 / Outlook"), ("protection.outlook", "Microsoft 365"),
    ("zoho", "Zoho Mail"), ("yahoodns", "Yahoo Mail"), ("yandex", "Yandex Mail"),
    ("proton", "Proton Mail"), ("icloud", "iCloud Mail"), ("apple", "iCloud Mail"),
    ("cloudflare", "Cloudflare Email Routing"), ("improvmx", "ImprovMX"),
    ("mailgun", "Mailgun"), ("sendgrid", "SendGrid"), ("mimecast", "Mimecast"),
    ("barracuda", "Barracuda"), ("pphosted", "Proofpoint"),
)


def _mx_provider(hosts: list[tuple[int, str]]) -> str:
    joined = " ".join(h.lower() for _, h in hosts)
    for needle, name in MX_PROVIDERS:
        if needle in joined:
            return name
    return ""


def email_stalker(c: Console, email: str) -> dict:
    email = email.strip().lower()
    if not re.match(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", email):
        c.print(Panel("Format email tidak valid.", border_style="red"))
        return {}
    local, domain = email.rsplit("@", 1)
    data: dict = {"email": email, "domain": domain, "local": local}

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold spring_green1", width=16)
    grid.add_column()
    grid.add_row("Email", email)
    grid.add_row("Local part", local)
    grid.add_row("Domain", domain)

    mx = _doh(domain, "MX")
    mx_hosts = sorted([(int(a.get("priority", 0)), str(a.get("data", "")).rstrip("."))
                       for a in mx]) if mx else []
    data["mx"] = mx_hosts
    if mx_hosts:
        grid.add_row("MX", "\n".join(f"{p:>3} {h}" for p, h in mx_hosts))
        provider = _mx_provider(mx_hosts)
        if provider:
            grid.add_row("Provider", f"[bold green]{provider}[/]")
            data["mail_provider"] = provider
    else:
        grid.add_row("MX", "[yellow]tidak ketemu / DoH gagal[/]")

    disposable = any(h in domain for h in DISPOSABLE_HINTS)
    if disposable:
        grid.add_row("Disposable", "[bold red]YA — domain email sekali pakai[/]")
    data["disposable"] = disposable

    txt = _doh(domain, "TXT")
    txts = [str(a.get("data", "")).strip('"') for a in txt]
    spf = [t for t in txts if t.lower().startswith("v=spf")]
    dmarc = [str(a.get("data", "")).strip('"') for a in _doh(f"_dmarc.{domain}", "TXT")]
    if spf:
        grid.add_row("SPF", spf[0][:160])
    if dmarc:
        grid.add_row("DMARC", dmarc[0][:140])
    data["spf"] = spf
    data["dmarc"] = dmarc

    md5 = hashlib.md5(email.encode()).hexdigest()
    data["gravatar_hash"] = md5
    r = _get(f"https://www.gravatar.com/{md5}.json")
    if r is not None and r.status_code == 200:
        try:
            entry = (r.json().get("entry") or [{}])[0]
        except ValueError:
            entry = {}
        if entry:
            grid.add_row("Gravatar", f"[bold green]ADA[/] · {entry.get('displayName') or '-'} · {entry.get('profileUrl') or ''}")
            data["gravatar"] = {"displayName": entry.get("displayName"), "profileUrl": entry.get("profileUrl"),
                                "aboutMe": entry.get("aboutMe"), "accounts": entry.get("accounts")}
            if entry.get("aboutMe"):
                grid.add_row("Bio", str(entry.get("aboutMe"))[:180])
            accs = entry.get("accounts") or []
            if accs:
                links = []
                for a in accs[:15]:
                    if isinstance(a, dict):
                        label = a.get("shortname") or a.get("domain") or "akun"
                        uname = a.get("username") or a.get("display") or ""
                        url = a.get("url") or ""
                        links.append(f"{label}: {uname} {url}".strip())
                if links:
                    grid.add_row("Akun Gravatar", "\n".join(links[:12])[:500])
        else:
            grid.add_row("Gravatar", "[dim]tidak ada[/]")
    else:
        grid.add_row("Gravatar", "[dim]tidak ada / gagal cek[/]")
    grid.add_row("Avatar", f"https://www.gravatar.com/avatar/{md5}?s=512")

    # GitHub: akun yang pakai email ini + commit dengan author-email ini
    gh = _get("https://api.github.com/search/users",
              params={"q": f"{email} in:email"}, headers={"Accept": "application/vnd.github+json"})
    gh_users = []
    if gh is not None and gh.status_code == 200:
        try:
            gh_users = gh.json().get("items", []) or []
        except ValueError:
            gh_users = []
    if gh_users:
        links = ", ".join(f"@{x.get('login')} (https://github.com/{x.get('login')})" for x in gh_users[:6])
        grid.add_row("GitHub user", links)
        data["github_users"] = [x.get("login") for x in gh_users]

    gc = _get("https://api.github.com/search/commits",
              params={"q": f"author-email:{email}", "per_page": 20},
              headers={"Accept": "application/vnd.github+json"})
    gh_commits = []
    if gc is not None and gc.status_code == 200:
        try:
            gh_commits = gc.json().get("items", []) or []
        except ValueError:
            gh_commits = []
    if gh_commits:
        names = []
        for item in gh_commits[:10]:
            ca = ((item.get("commit") or {}).get("author") or {})
            repo_full = (item.get("repository") or {}).get("full_name") or ""
            label = f"{ca.get('name') or '?'} / {repo_full or '?'} / {str(ca.get('date') or '')[:10]}"
            if label not in names:
                names.append(label)
        grid.add_row("GitHub commit", "\n".join(names[:6]))
        data["github_commits"] = [
            {"repo": (it.get("repository") or {}).get("full_name"),
             "author": ((it.get("commit") or {}).get("author") or {}).get("name"),
             "message": str(((it.get("commit") or {}).get("message") or "")).splitlines()[0][:80],
             "url": it.get("html_url")}
            for it in gh_commits[:15]
        ]
    c.print(Panel(grid, border_style="spring_green3",
                  title="[bold spring_green1]EMAIL STALKER[/]", title_align="left"))

    # Combolist leak: email persis + local-part (cari email lain / password yang pakai nama ini)
    comb_email = comb_leak(email, limit=30)
    data["comb_email"] = comb_email
    _print_comb(c, email, comb_email)
    comb_local = {}
    if len(local) >= 4 and re.match(r"^[A-Za-z0-9_.\-]+$", local):
        comb_local = comb_leak(local, limit=20)
        data["comb_local"] = comb_local
        _print_comb(c, local, comb_local)

    # Username turunan dari local-part
    derived = re.sub(r"[^A-Za-z0-9_.\-]", "", local)
    if 3 <= len(derived) <= 32:
        _, hits = hunt_username(derived)
        data["derived_username"] = derived
        data["derived_hits"] = hits
        if hits:
            lines = "\n".join(f"{h['platform']}: {h['url']}" + (f"  ({h['detail']})" if h.get("detail") else "")
                              for h in hits)
            c.print(Panel(lines, border_style="green",
                          title=f"[bold green]USERNAME TURUNAN @{derived} ({len(hits)} HIT)[/]",
                          title_align="left"))

    queries = [
        f'"{email}"',
        f'"{email}" site:pastebin.com',
        f'"{email}" site:github.com',
        f'"{email}" (password OR leak OR dump OR bocor)',
        f'"{email}" site:facebook.com',
    ]
    found: list[dict] = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        futs = {pool.submit(ddg_search, q, 5): q for q in queries}
        for fut in as_completed(futs):
            q = futs[fut]
            try:
                res = fut.result()
            except Exception:  # noqa: BLE001
                continue
            for item in res:
                if item.get("url"):
                    item["query"] = q
                    found.append(item)
    seen, uniq = set(), []
    for item in found:
        if item["url"] not in seen:
            seen.add(item["url"])
            uniq.append(item)
    data["dorks"] = uniq
    _print_results(c, uniq[:15], "DORK / INDEX PUBLIK")
    path = _save("email", email, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


# alias biar pemanggil lama tetap jalan
def email_intel(c: Console, email: str) -> dict:
    return email_stalker(c, email)


# ------------------------------ 3. track nomor ------------------------------
def _wa_registered(intl: str) -> bool | None:
    """Cek nomor terdaftar WhatsApp via halaman api.whatsapp.com (tanpa login)."""
    r = _get(f"https://api.whatsapp.com/send?phone={intl}", timeout=10)
    if r is None:
        return None
    if r.status_code != 200:
        return None
    # Nomor valid diformat "+62 812-3456-7890" (EN: Chat on WhatsApp with,
    # ID: Ngobrol di WhatsApp dengan); nomor ngawur ditampilkan mentah.
    if re.search(r"(?:Chat on WhatsApp with|Ngobrol di WhatsApp dengan)\s*\+", r.text):
        return True
    if re.search(r"(?:Chat on WhatsApp with|Ngobrol di WhatsApp dengan)\s*\d", r.text):
        return False
    return None


def track_nomer(c: Console, raw: str) -> dict:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("62"):
        local = "0" + digits[2:]
    elif digits.startswith("0"):
        local = digits
    else:
        local = "0" + digits
    if not re.match(r"^08\d{8,11}$", local):
        c.print(Panel("Nomor HP Indonesia tidak valid (contoh 0812xxxxxxxx).", border_style="red"))
        return {}
    intl = "62" + local[1:]
    intl_plus = "+" + intl
    prefix4 = local[:4]
    operator = PHONE_PREFIX.get(prefix4, "Tidak dikenal")
    data: dict = {"input": raw, "local": local, "intl": intl, "operator": operator,
                  "prefix": prefix4, "region_guess": _phone_region(local)}

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold spring_green1", width=16)
    grid.add_column()
    grid.add_row("Normalisasi", local)
    grid.add_row("Internasional", intl_plus)
    grid.add_row("Prefix", prefix4)
    grid.add_row("Operator", f"[bold green]{operator}[/]")
    grid.add_row("Wilayah (kasar)", _phone_region(local))
    wa = _wa_registered(intl)
    data["whatsapp_registered"] = wa
    if wa is True:
        grid.add_row("WhatsApp", f"[bold green]TERDAFTAR[/] · https://wa.me/{intl}")
    elif wa is False:
        grid.add_row("WhatsApp", "[yellow]tidak terdaftar / format ditolak[/]")
    else:
        grid.add_row("WhatsApp", f"[dim]tidak bisa dipastikan[/] · https://wa.me/{intl}")
    grid.add_row("Truecaller", f"https://www.truecaller.com/search/id/{intl}")
    grid.add_row("GetContact", f"https://www.getcontact.com/en/lookup/{intl}")
    grid.add_row("Sync.me", f"https://sync.me/search/?number={intl}")
    grid.add_row("WhatsApp link", f"https://wa.me/{intl}")
    c.print(Panel(grid, border_style="spring_green3",
                  title="[bold spring_green1]TRACK NOMOR[/]", title_align="left"))

    # Combolist: cari nomor sebagai password / bagian dari email-password leak
    seen_queries = []
    all_lines: list[str] = []
    total_count = 0
    for q in (local, intl, local[1:]):
        if q in seen_queries:
            continue
        seen_queries.append(q)
        res = comb_leak(q, limit=25)
        total_count = max(total_count, int(res.get("count") or 0))
        key = f"comb_{q}"
        data[key] = res
        for ln in res.get("lines") or []:
            if ln not in all_lines:
                all_lines.append(ln)
        if res.get("count"):
            _print_comb(c, q, res)
    if total_count == 0:
        c.print(Panel(f"[dim]Tidak ada jejak combolist untuk nomor[/] [bold]{escape(local)}[/]",
                      border_style="bright_black", title="[bold]COMBOLIST LEAK[/]", title_align="left"))
    data["comb_count"] = total_count
    data["comb_lines"] = all_lines[:40]

    emails = []
    for ln in all_lines:
        head = ln.split(":", 1)[0].strip()
        if "@" in head and head not in emails:
            emails.append(head)
    if emails:
        data["emails_from_comb"] = emails[:40]
        c.print(Panel("\n".join(escape(e) for e in emails[:25]), border_style="magenta",
                      title=f"[bold magenta]EMAIL TERKAIT NOMOR ({len(emails)})[/]", title_align="left"))

    queries = [
        f'"{local}"', f'"{intl}"', f'"{intl_plus}"', f'"{local}" ({operator})',
        f'"{intl}" site:facebook.com', f'"{intl}" site:instagram.com',
        f'"{local}" site:pastebin.com',
    ]
    found, seen = [], set()
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(ddg_search, q, 5): q for q in queries}
        for fut in as_completed(futs):
            q = futs[fut]
            try:
                res = fut.result()
            except Exception:  # noqa: BLE001
                continue
            for item in res:
                url = item.get("url") or ""
                if url and url not in seen:
                    seen.add(url)
                    item["query"] = q
                    found.append(item)
    data["dorks"] = found
    _print_results(c, found[:20], "JEJAK NOMOR DI INDEX PUBLIK")
    path = _save("phone", local, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


# alias biar pemanggil lama tetap jalan
def phone_osint(c: Console, raw: str) -> dict:
    return track_nomer(c, raw)


# ------------------------------ 4. NIK doxer ---------------------------------
def _wilayah_name(code: str, level: str) -> str | None:
    key = f"{level}:{code}"
    if key in _WILAYAH_CACHE:
        return _WILAYAH_CACHE[key]
    parent, _, _ = code.rpartition(".")
    try:
        if level == "regency":
            r = S.get(f"https://wilayah.id/api/regencies/{parent}.json", timeout=6)
        else:
            r = S.get(f"https://wilayah.id/api/districts/{parent}.json", timeout=6)
        if r.status_code == 200:
            for item in r.json().get("data", []):
                _WILAYAH_CACHE[f"regency:{item.get('code')}"] = item.get("name", "")
                _WILAYAH_CACHE[f"district:{item.get('code')}"] = item.get("name", "")
    except (requests.RequestException, ValueError):
        pass
    return _WILAYAH_CACHE.get(key)


def nik_doxer(c: Console, raw: str) -> dict:
    digits = re.sub(r"\D", "", raw)
    if len(digits) != 16:
        c.print(Panel("NIK harus tepat 16 digit angka.", border_style="red"))
        return {}
    prov_c, kab_c, kec_c = digits[0:2], digits[2:4], digits[4:6]
    day, month, year2 = int(digits[6:8]), int(digits[8:10]), int(digits[10:12])
    uniq = digits[12:16]
    female = day > 40
    if female:
        day -= 40
    now_year = datetime.now().year
    year = 1900 + year2 if year2 > (now_year % 100) else 2000 + year2
    try:
        birth = datetime(year, month, day)
        valid_date = True
    except ValueError:
        birth = None
        valid_date = False

    prov_name = PROVINCES.get(prov_c, "?")
    reg_code = f"{prov_c}.{kab_c}"
    dist_code = f"{prov_c}.{kab_c}.{kec_c}"
    reg_name = _wilayah_name(reg_code, "regency") or "?"
    dist_name = _wilayah_name(dist_code, "district") or "?"

    data = {
        "nik": digits, "province_code": prov_c, "province": prov_name,
        "regency_code": reg_code, "regency": reg_name,
        "district_code": dist_code, "district": dist_name,
        "birth_date": birth.strftime("%Y-%m-%d") if birth else "TIDAK VALID",
        "gender": "Perempuan" if female else "Laki-laki",
        "unique": uniq,
    }
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold spring_green1", width=14)
    grid.add_column()
    grid.add_row("NIK", digits)
    grid.add_row("Provinsi", f"{prov_c} · {prov_name}")
    grid.add_row("Kab/Kota", f"{reg_code} · {reg_name}")
    grid.add_row("Kecamatan", f"{dist_code} · {dist_name}")
    grid.add_row("Tgl lahir", f"{data['birth_date']} ({'valid' if valid_date else 'cek digit'})")
    grid.add_row("Jenis kelamin", data["gender"])
    grid.add_row("Kode unik", uniq)
    if birth:
        age = now_year - birth.year - ((datetime.now().month, datetime.now().day) < (birth.month, birth.day))
        data["age"] = age
        grid.add_row("Umur", f"{age} th")
        z = "Capricorn"
        for (m, d), name in _ZODIAC:
            if (month, day) <= (m, d):
                z = name
                break
        grid.add_row("Zodiak", z)
    c.print(Panel(grid, border_style="magenta", title="[bold magenta]NIK DOXER[/]", title_align="left"))
    path = _save("nik", digits, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


# ------------------------------ 5. domain / IP --------------------------------
COMMON_PORTS = (21, 22, 23, 25, 53, 80, 110, 143, 443, 445, 587, 993, 995, 1433,
                1521, 2049, 2375, 3306, 3389, 5432, 5900, 6379, 8080, 8443, 8888, 9200, 11211, 27017)


def port_scan(host: str, ports=COMMON_PORTS, workers: int = 24, timeout: float = 0.45) -> list[int]:
    open_ports: list[int] = []

    def probe(port: int):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(timeout)
                if sock.connect_ex((host, port)) == 0:
                    return port
        except OSError:
            pass
        return None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for fut in as_completed([pool.submit(probe, p) for p in ports]):
            p = fut.result()
            if p:
                open_ports.append(p)
    return sorted(open_ports)


def _save_ip(c: Console, ip: str, title: str = "IP RECON") -> dict:
    data: dict = {"ip": ip}
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold spring_green1", width=14)
    grid.add_column()
    grid.add_row("IP", ip)
    r = _get(f"http://ip-api.com/json/{ip}",
             params={"fields": "status,country,regionName,city,zip,lat,lon,timezone,isp,org,as,asname,proxy,hosting,mobile,reverse"})
    if r is not None and r.status_code == 200:
        try:
            d = r.json()
        except ValueError:
            d = {}
        if d.get("status") == "success":
            data["geo"] = d
            for label, key in (("Negara", "country"), ("Provinsi", "regionName"), ("Kota", "city"),
                               ("ZIP", "zip"), ("Koordinat", "lat"), ("Bujur", "lon"),
                               ("Timezone", "timezone"), ("ISP", "isp"), ("Org", "org"), ("ASN", "as"),
                               ("Proxy/VPN", "proxy"), ("Hosting", "hosting"), ("Mobile", "mobile")):
                val = d.get(key)
                if key in ("lat", "lon") and val is not None:
                    val = str(val)
                grid.add_row(label, str(val) if val not in (None, "") else "-")
            if d.get("lat") is not None:
                grid.add_row("Maps", f"https://maps.google.com/?q={d.get('lat')},{d.get('lon')}")
        else:
            grid.add_row("Geo", "[yellow]gagal / private IP[/]")
    else:
        grid.add_row("Geo", "[yellow]ip-api tidak merespon[/]")
    try:
        rev = socket.gethostbyaddr(ip)[0]
        grid.add_row("Reverse DNS", rev)
        data["reverse_dns"] = rev
    except OSError:
        grid.add_row("Reverse DNS", "[dim]-[/]")
    private = ip in ("127.0.0.1", "::1") or ip.startswith(("10.", "192.168.", "172."))
    if not private:
        shodan = _shodan_internetdb(ip)
        if shodan:
            data["shodan_internetdb"] = shodan
            if shodan.get("ports"):
                grid.add_row("InternetDB port", ", ".join(map(str, shodan["ports"])))
            if shodan.get("hostnames"):
                grid.add_row("InternetDB host", ", ".join(map(str, shodan["hostnames"][:8]))[:200])
            if shodan.get("tags"):
                grid.add_row("InternetDB tag", ", ".join(map(str, shodan["tags"])))
            if shodan.get("vulns"):
                vulns = [str(v) for v in shodan["vulns"]]
                grid.add_row("CVE / vuln", "\n".join(vulns[:15])[:300])
    if private:
        grid.add_row("Port scan", "[dim]skip (private IP)[/]")
    else:
        open_ports = port_scan(ip)
        data["open_ports"] = open_ports
        grid.add_row("Port terbuka", ", ".join(map(str, open_ports)) if open_ports else "[dim]tidak ada[/]")
    c.print(Panel(grid, border_style="spring_green3", title=f"[bold spring_green1]{title}[/]", title_align="left"))
    return data


def _rdap_domain(domain: str) -> dict:
    r = _get(f"https://rdap.org/domain/{urllib.parse.quote(domain)}", timeout=10)
    if r is None or r.status_code != 200:
        return {}
    try:
        return r.json()
    except ValueError:
        return {}


def _crt_subdomains(domain: str) -> list[str]:
    for _ in range(2):
        r = _get("https://crt.sh/", params={"q": f"%.{domain}", "output": "json"}, timeout=14)
        if r is not None and r.status_code == 200:
            try:
                arr = r.json()
            except ValueError:
                continue
            names = set()
            for item in arr:
                for part in str(item.get("name_value", "")).splitlines():
                    part = part.strip().lower().lstrip("*.")
                    if part.endswith(domain):
                        names.add(part)
            return sorted(names)
    return []


def domain_recon(c: Console, domain: str) -> dict:
    domain = re.sub(r"^https?://", "", domain.strip().lower()).split("/")[0].strip(".")
    if not domain or "." not in domain:
        c.print(Panel("Domain tidak valid.", border_style="red"))
        return {}
    data: dict = {"domain": domain}
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold spring_green1", width=14)
    grid.add_column()
    grid.add_row("Domain", domain)

    ips = []
    for rtype in ("A", "AAAA"):
        ans = _doh(domain, rtype)
        vals = [str(a.get("data")) for a in ans if a.get("data")]
        if vals:
            grid.add_row(rtype, ", ".join(vals))
            data[rtype.lower()] = vals
            if rtype == "A":
                ips = vals
    for rtype in ("NS", "MX", "TXT"):
        ans = _doh(domain, rtype)
        vals = [str(a.get("data")).strip('"') for a in ans if a.get("data")]
        if vals:
            grid.add_row(rtype, "\n".join(vals[:6])[:300])
            data[rtype.lower()] = vals

    rdap = _rdap_domain(domain)
    if rdap:
        registrar = ""
        for ent in rdap.get("entities", []) or []:
            if "registrar" in (ent.get("roles") or []):
                v = (ent.get("vcardArray") or [None, []])[1]
                for item in v:
                    if item and item[0] == "fn":
                        registrar = str(item[3])
                        break
        events = {}
        for ev in rdap.get("events", []) or []:
            events[str(ev.get("eventAction"))] = str(ev.get("eventDate", ""))[:10]
        if registrar:
            data["registrar"] = registrar
            grid.add_row("Registrar", registrar)
        if events:
            for k in ("registration", "expiration", "last changed"):
                if k in events:
                    grid.add_row(k.title(), events[k])
            data["events"] = events
        ns = [str(n.get("ldhName", "")).lower() for n in rdap.get("nameservers", []) or []]
        if ns:
            grid.add_row("Nameservers", "\n".join(ns[:6]))
            data["nameservers"] = ns
        status = rdap.get("status")
        if status:
            grid.add_row("Status", ", ".join(status)[:200])
            data["status"] = status
    c.print(Panel(grid, border_style="spring_green3", title="[bold spring_green1]DOMAIN / WHOIS[/]", title_align="left"))

    # HTTP headers + tech fingerprint
    for scheme in ("https", "http"):
        if scheme == "http" and data.get("https"):
            continue
        try:
            r = S.get(f"{scheme}://{domain}", timeout=8, allow_redirects=True)
        except requests.RequestException:
            continue
        hdrs = {}
        for key in ("Server", "X-Powered-By", "Via", "CF-Ray", "X-AspNet-Version", "X-Generator"):
            if key in r.headers:
                hdrs[key] = r.headers[key]
        title_m = re.search(r"<title[^>]*>(.*?)</title>", r.text[:20000], re.S | re.I)
        tech = []
        low = r.text[:50000].lower()
        for marker, name in (("wp-content", "WordPress"), ("_next/", "Next.js"), ("__nuxt", "Nuxt"),
                             ("react", "React"), ("laravel", "Laravel"), ("bootstrap", "Bootstrap"),
                             ("cloudflare", "Cloudflare"), ("jquery", "jQuery"), ("shopify", "Shopify")):
            if marker in low:
                tech.append(name)
        data["http"] = {"status": r.status_code, "headers": hdrs, "title": _clean_html(title_m.group(1)) if title_m else "", "tech": tech}
        rows = Table.grid(padding=(0, 2))
        rows.add_column(style="bold spring_green1", width=14)
        rows.add_column()
        rows.add_row("URL", r.url)
        rows.add_row("Status", str(r.status_code))
        if title_m:
            rows.add_row("Judul", _clean_html(title_m.group(1))[:120])
        if hdrs:
            rows.add_row("Header", "\n".join(f"{k}: {v}" for k, v in hdrs.items()))
        if tech:
            rows.add_row("Teknologi", ", ".join(tech))
        c.print(Panel(rows, border_style="cyan", title="[bold cyan]HTTP FINGERPRINT[/]", title_align="left"))
        data["https" if scheme == "https" else "http_ok"] = True
        break

    # SSL certificate
    if ips:
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((domain, 443), timeout=5) as raw_sock:
                with ctx.wrap_socket(raw_sock, server_hostname=domain) as tls:
                    cert = tls.getpeercert()
            subj = dict(x[0] for x in cert.get("subject", ()))
            iss = dict(x[0] for x in cert.get("issuer", ()))
            data["ssl"] = {"subject": subj, "issuer": iss, "notAfter": cert.get("notAfter"),
                           "san": [v for _, v in cert.get("subjectAltName", ())]}
            c.print(Panel(
                f"Subject : {subj.get('commonName', '-')}\nIssuer  : {iss.get('organizationName', '-')} / {iss.get('commonName', '-')}\n"
                f"Expiry  : {cert.get('notAfter', '-')}\nSAN     : {', '.join(data['ssl']['san'][:12])}",
                border_style="cyan", title="[bold cyan]TLS CERT[/]", title_align="left"))
        except (OSError, ssl.SSLError, ValueError):
            pass

    # Subdomain via crt.sh
    c.print("[dim]Narik subdomain dari crt.sh ...[/]")
    subs = _crt_subdomains(domain)
    data["subdomains"] = subs
    if subs:
        c.print(Panel("\n".join(subs[:60]) + (f"\n[dim]... +{len(subs) - 60} lagi[/]" if len(subs) > 60 else ""),
                      border_style="yellow", title=f"[bold yellow]SUBDOMAIN ({len(subs)})[/]", title_align="left"))
    else:
        c.print(Panel("[dim]crt.sh tidak membalas / tidak ada subdomain.[/]", border_style="yellow",
                      title="[bold yellow]SUBDOMAIN[/]", title_align="left"))

    if ips:
        port_host = ips[0]
        open_ports = port_scan(port_host)
        data["open_ports"] = open_ports
        c.print(Panel(f"Host {port_host}: " + (", ".join(map(str, open_ports)) if open_ports else "tidak ada port umum terbuka"),
                      border_style="yellow", title="[bold yellow]PORT SCAN[/]", title_align="left"))
        shodan = _shodan_internetdb(port_host)
        if shodan:
            data["shodan_internetdb"] = shodan
            lines = [f"IP: {port_host}"]
            if shodan.get("ports"):
                lines.append("Port: " + ", ".join(map(str, shodan["ports"])))
            if shodan.get("hostnames"):
                lines.append("Hostname: " + ", ".join(map(str, shodan["hostnames"][:10])))
            if shodan.get("tags"):
                lines.append("Tag: " + ", ".join(map(str, shodan["tags"])))
            if shodan.get("vulns"):
                lines.append("Vuln: " + ", ".join(map(str, shodan["vulns"])[:15]))
            c.print(Panel("\n".join(lines), border_style="yellow",
                          title="[bold yellow]SHODAN INTERNETDB[/]", title_align="left"))
    path = _save("domain", domain, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


def ip_recon(c: Console, raw: str) -> dict:
    ip = raw.strip()
    if not _is_ip(ip):
        resolved = _solve_host(ip)
        if not resolved:
            c.print(Panel("IP / host tidak valid atau tidak bisa di-resolve.", border_style="red"))
            return {}
        c.print(f"[dim]{ip} → {resolved}[/]")
        ip = resolved
    data = _save_ip(c, ip, "IP RECON")
    path = _save("ip", ip, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


# ------------------------------ 6. Google dork --------------------------------
DORK_PRESETS = (
    ("Login / admin panel", 'site:{t} (inurl:login OR inurl:admin OR inurl:panel OR inurl:dashboard)'),
    ("Halaman rahasia", 'site:{t} (inurl:private OR inurl:secret OR inurl:internal OR inurl:backup)'),
    ("File sensitif", 'site:{t} (ext:pdf OR ext:doc OR ext:docx OR ext:xls OR ext:xlsx OR ext:sql OR ext:bak OR ext:env OR ext:log)'),
    ("Config leak", 'site:{t} (inurl:.env OR inurl:config.php OR inurl:wp-config OR inurl:settings.py OR inurl:.git)'),
    ("Index of", 'site:{t} intitle:"index of"'),
    ("Semua halaman", 'site:{t}'),
    ("Kamera / IoT", 'site:{t} (inurl:view/view.shtml OR inurl:axis-cgi OR intitle:"webcam")'),
    ("Login page umum", 'site:{t} intitle:"Login" OR intitle:"Sign in"'),
)
DORK_WEB_SITES = (
    ("Pastebin", "pastebin.com"), ("Paste.ee", "paste.ee"), ("Rentry", "rentry.co"),
    ("GitHub Gist", "gist.github.com"), ("ControlC", "controlc.com"), ("Ghostbin", "ghostbin.com"),
    ("Trello", "trello.com"), ("Notion", "notion.site"), ("Google Docs", "docs.google.com"),
)


def google_dork(c: Console, target: str) -> dict:
    c.print(Panel(
        "\n".join(f"[bold spring_green1]{i}.[/] {name}" for i, (name, _) in enumerate(DORK_PRESETS, 1)) +
        f"\n[bold spring_green1]{len(DORK_PRESETS) + 1}.[/] Custom query" +
        f"\n[bold spring_green1]{len(DORK_PRESETS) + 2}.[/] Leak / paste search",
        border_style="spring_green3", title="[bold spring_green1]DORK PRESET[/]", title_align="left"))
    sel = _ask(c, "Pilih preset")
    if sel is None:
        return {}
    t = target.strip()
    if sel.isdigit() and 1 <= int(sel) <= len(DORK_PRESETS):
        q = DORK_PRESETS[int(sel) - 1][1]
        label = DORK_PRESETS[int(sel) - 1][0]
        if "{t}" in q:
            if not t:
                t = _ask(c, "Target domain (mis. target.com)") or ""
                if not t:
                    return {}
            q = q.format(t=t)
    elif sel == str(len(DORK_PRESETS) + 1):
        q = _ask(c, "Query dork lengkap")
        if not q:
            return {}
        label = "Custom"
    elif sel == str(len(DORK_PRESETS) + 2):
        query = t or _ask(c, "Kata kunci leak (email / username / nomor)") or ""
        if not query:
            return {}
        return leak_search(c, query)
    else:
        return {}
    c.print(f"[dim]Dork:[/] [bold white]{q}[/]")
    results = ddg_search(q, limit=15)
    _print_results(c, results, label.upper())
    data = {"query": q, "preset": label, "results": results}
    path = _save("dork", q, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


def leak_search(c: Console, query: str) -> dict:
    comb = comb_leak(query, limit=30)
    _print_comb(c, query, comb)
    queries = [f'"{query}" (password OR leak OR dump OR bocor OR combolist OR database)']
    queries += [f'"{query}" site:{site}' for _, site in DORK_WEB_SITES]
    found: list[dict] = []
    seen = set()
    with ThreadPoolExecutor(max_workers=5) as pool:
        futs = {pool.submit(ddg_search, q, 6): q for q in queries}
        for fut in as_completed(futs):
            q = futs[fut]
            try:
                res = fut.result()
            except Exception:  # noqa: BLE001
                continue
            for item in res:
                url = item.get("url") or ""
                if not url or url in seen or "duckduckgo.com" in url:
                    continue
                seen.add(url)
                item["query"] = q
                found.append(item)
    found.sort(key=lambda x: ("paste" not in (x.get("url") or "").lower(),))
    _print_results(c, found[:25], "LEAK / PASTE FINDER")
    data = {"query": query, "comb": comb, "queries": queries, "results": found}
    path = _save("leak", query, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


# ------------------------------ 8. dox pack ----------------------------------
def dox_pack(c: Console, target: str) -> dict:
    target = target.strip()
    if not target:
        return {}
    data: dict = {"target": target, "parts": {}}
    if re.match(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$", target):
        c.print("[bold spring_green1]» Terdeteksi email — Email Stalker[/]")
        data["parts"]["email"] = email_stalker(c, target)
    elif re.match(r"^(\+?62|0)8\d{7,12}$", re.sub(r"[\s\-]", "", target)):
        c.print("[bold spring_green1]» Terdeteksi nomor HP — Track Nomor[/]")
        data["parts"]["phone"] = track_nomer(c, target)
    elif re.match(r"^\d{16}$", re.sub(r"\D", "", target)) and len(re.sub(r"\D", "", target)) == 16:
        c.print("[bold spring_green1]» Terdeteksi NIK 16 digit — NIK Doxer[/]")
        nik = nik_doxer(c, target)
        data["parts"]["nik"] = nik
        digits = re.sub(r"\D", "", target)
        comb = comb_leak(digits, limit=20)
        data["parts"]["nik_comb"] = comb
        _print_comb(c, digits, comb)
        queries = [f'"{digits}"', f'"{digits}" (NIK OR KTP OR bocor OR leak)', f'"{digits}" site:pastebin.com']
        found = []
        seen = set()
        for q in queries:
            for item in ddg_search(q, limit=5):
                url = item.get("url") or ""
                if url and url not in seen:
                    seen.add(url)
                    item["query"] = q
                    found.append(item)
        data["parts"]["nik_dorks"] = found
        _print_results(c, found[:10], "JEJAK NIK DI INDEX PUBLIK")
    else:
        c.print("[bold spring_green1]» Username Hunter[/]")
        data["parts"]["username"] = username_hunter(c, target)
        c.print("\n[bold spring_green1]» Leak / Paste Search[/]")
        data["parts"]["leak"] = leak_search(c, _extract_username(target))
    path = _save("doxpack", target, data)
    if path:
        c.print(f"[bold spring_green1]● Dox pack tersimpan:[/] {path}")
    return data


# ------------------------------ 10. github recon ----------------------------
def _gh(path: str, params: dict | None = None, timeout: int = 10):
    return _get(f"https://api.github.com{path}", params=params or None,
                headers={"Accept": "application/vnd.github+json"}, timeout=timeout)


def github_recon(c: Console, raw: str) -> dict:
    """Profil GitHub + repo + org + SSH key publik + email dari commit event publik."""
    u = _extract_username(raw).strip().strip("/")
    if not u or not re.match(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$", u):
        c.print(Panel("Username GitHub tidak valid.", border_style="red"))
        return {}
    r = _gh(f"/users/{u}")
    if r is None:
        c.print(Panel("GitHub tidak bisa dihubungi.", border_style="red"))
        return {}
    if r.status_code == 404:
        c.print(Panel(f"Akun GitHub @{u} tidak ditemukan.", border_style="yellow"))
        return {}
    if r.status_code == 403 and "rate limit" in r.text.lower():
        c.print(Panel("Rate limit GitHub API (60/jam tanpa token). Coba lagi nanti.",
                      border_style="yellow"))
        return {}
    if r.status_code != 200:
        c.print(Panel(f"GitHub API HTTP {r.status_code}.", border_style="red"))
        return {}
    try:
        profile = r.json()
    except ValueError:
        c.print(Panel("Gagal parse profil GitHub.", border_style="red"))
        return {}
    data: dict = {"username": u, "profile": profile}

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold spring_green1", width=14)
    grid.add_column()
    for label, key in (("Nama", "name"), ("Login", "login"), ("Bio", "bio"),
                       ("Company", "company"), ("Lokasi", "location"), ("Blog", "blog"),
                       ("Email publik", "email"), ("Twitter/X", "twitter_username"),
                       ("Follow", "followers"), ("Following", "following"),
                       ("Repo publik", "public_repos"), ("Gist publik", "public_gists"),
                       ("Dibuat", "created_at"), ("Update", "updated_at")):
        val = profile.get(key)
        if val not in (None, "", 0):
            grid.add_row(label, escape(str(val)))
    c.print(Panel(grid, border_style="spring_green3", title=f"[bold spring_green1]GITHUB @{u}[/]",
                  title_align="left"))

    # Repo terbaru + bintang
    repos = _gh(f"/users/{u}/repos", {"per_page": 100, "sort": "updated"})
    if repos is not None and repos.status_code == 200:
        try:
            arr = repos.json()
        except ValueError:
            arr = []
        data["repos"] = [{"name": x.get("name"), "fork": x.get("fork"), "language": x.get("language"),
                          "stars": x.get("stargazers_count"), "description": x.get("description"),
                          "url": x.get("html_url"), "updated": x.get("updated_at")} for x in arr]
        if arr:
            tbl = Table(title=f"Repo ({len(arr)})", title_style="bold spring_green1",
                        border_style="spring_green3", header_style="bold white on dark_green")
            tbl.add_column("Nama", style="bold white", no_wrap=True)
            tbl.add_column("Lang", style="cyan")
            tbl.add_column("★", justify="right", style="yellow")
            tbl.add_column("Deskripsi", overflow="fold")
            for x in sorted(arr, key=lambda y: y.get("stargazers_count", 0), reverse=True)[:20]:
                tbl.add_row(str(x.get("name")), str(x.get("language") or "-"),
                            str(x.get("stargazers_count", 0)),
                            str(x.get("description") or "")[:70])
            c.print(tbl)

    # Org
    orgs = _gh(f"/users/{u}/orgs")
    if orgs is not None and orgs.status_code == 200:
        try:
            arr = orgs.json()
        except ValueError:
            arr = []
        data["orgs"] = [x.get("login") for x in arr]
        if arr:
            c.print(f"[bold spring_green1]Org:[/] " + ", ".join(f"[cyan]{str(x.get('login'))}[/]" for x in arr))

    # SSH key publik via github.com/<u>.keys (tanpa auth, bukan API)
    keys = _get(f"https://github.com/{u}.keys")
    if keys is not None and keys.status_code == 200:
        lines = [ln.strip() for ln in keys.text.splitlines() if ln.strip()]
        data["ssh_keys"] = lines
        if lines:
            c.print(Panel("\n".join(f"{i+1}. {ln[:72]}..." for i, ln in enumerate(lines[:10])),
                          border_style="yellow",
                          title=f"[bold yellow]SSH PUBLIC KEY ({len(lines)})[/]", title_align="left"))

    # Email dari commit publik (commit API per repo, max 4 repo biar aman rate limit)
    emails: set[str] = set()
    commits: list[dict] = []
    repo_names = []
    if repos is not None and repos.status_code == 200:
        for x in (data.get("repos") or []):
            if x.get("name") and not x.get("fork"):
                repo_names.append(x["name"])
    for rname in repo_names[:4]:
        cr = _gh(f"/repos/{u}/{rname}/commits", {"author": u, "per_page": 50})
        if cr is None or cr.status_code != 200:
            continue
        try:
            items = cr.json()
        except ValueError:
            continue
        for cm in items:
            if not isinstance(cm, dict):
                continue
            commit = cm.get("commit") or {}
            author = commit.get("author") or {}
            email = str(author.get("email") or "").strip()
            if email:
                emails.add(email)
            commits.append({
                "repo": rname,
                "author": author.get("name"),
                "email": email,
                "message": str(commit.get("message") or "").splitlines()[0][:100],
                "url": cm.get("html_url"),
                "date": str(author.get("date") or "")[:10],
            })
    data["commit_emails"] = sorted(emails)
    data["commits"] = commits[:120]
    if emails:
        c.print(Panel("\n".join(sorted(emails)), border_style="magenta",
                      title=f"[bold magenta]EMAIL DARI COMMIT ({len(emails)})[/]", title_align="left"))
    if commits:
        recent = Table(title="Commit publik terbaru", title_style="bold spring_green1",
                       border_style="spring_green3", header_style="bold white on dark_green")
        recent.add_column("Repo", style="cyan", no_wrap=True)
        recent.add_column("Author", style="bold white", no_wrap=True)
        recent.add_column("Email", style="magenta")
        recent.add_column("Tanggal", style="dim", no_wrap=True)
        recent.add_column("Pesan", overflow="fold")
        seen_c: set[tuple] = set()
        shown = 0
        for cm in commits:
            key = (cm.get("email"), cm.get("message"))
            if key in seen_c:
                continue
            seen_c.add(key)
            recent.add_row(str(cm.get("repo") or "-"), str(cm.get("author") or "-"),
                           str(cm.get("email") or "-"), str(cm.get("date") or "-"),
                           str(cm.get("message") or "")[:55])
            shown += 1
            if shown >= 15:
                break
        c.print(recent)

    path = _save("github", u, data)
    if path:
        c.print(f"[dim]Tersimpan: {path}[/]")
    return data


# ------------------------------ menu ----------------------------------------
def render_osint_banner(c: Console) -> None:
    """Banner OSINT — warna & ASCII beda dari banner utama."""
    for line, style in zip(OSINT_LOGO_LINES, OSINT_LOGO_STYLES):
        c.print(line, style=style)
    c.print(f"[bold magenta]{OSINT_TAGLINE}[/]")
    c.print("[dim]Ini menu OSINT lokal — jalan tanpa login, tanpa server.[/]\n")


def run_osint_menu(eye_event=None, console: Console | None = None) -> None:
    c = console or Console()
    last: dict = {}
    while True:
        if eye_event:
            try:
                eye_event("breathe")
            except Exception:
                pass
        if c.is_terminal:
            c.clear()
        render_osint_banner(c)
        menu = Table.grid(padding=(0, 2))
        menu.add_column(style="bold spring_green1", no_wrap=True, width=3)
        menu.add_column(style="bold white")
        menu.add_column(style="dim")
        items = (
            ("1", "Username Hunter", f"{len(PLATFORMS)} platform (GitHub, TikTok, Telegram, Roblox, dll)"),
            ("2", "Email Stalker", "MX/SPF/DMARC, Gravatar, GitHub, combolist leak, akun turunan, dork"),
            ("3", "Track Nomor", "operator, cek WhatsApp, combolist, email terkait, dork sosmed"),
            ("4", "NIK Doxer", "parse NIK 16 digit: wilayah, tgl lahir, gender, umur + leak"),
            ("5", "Domain Recon", "DNS, RDAP whois, TLS, HTTP, subdomain crt.sh, port, Shodan"),
            ("6", "IP Recon", "ip-api geo, reverse DNS, port scan, Shodan InternetDB + CVE"),
            ("7", "Google Dork", "preset dork + query custom"),
            ("8", "Leak / Paste Finder", "combolist Proxynova + pastebin, gist, trello, dll"),
            ("9", "Dox Pack", "auto-detect email/phone/NIK/username — semua sekaligus"),
            ("10", "GitHub Recon", "profil, repo, org, SSH key, email dari commit publik"),
            ("0", "Kembali", ""),
        )
        for key, label, desc in items:
            menu.add_row(key, label, desc)
        c.print(Panel(menu, border_style="spring_green3", title="[bold spring_green1]OSINT TOOLKIT[/]",
                      subtitle="[dim]ghost intel · no login[/]", padding=(0, 2)))
        choice = _ask(c, "OSINT")
        if choice is None or choice in ("0", "q", "exit", "kembali"):
            return
        try:
            if eye_event:
                eye_event("scan")
            if choice == "1":
                target = _ask(c, "Username / URL profil")
                if target is None:
                    return
                if target:
                    last = username_hunter(c, target)
            elif choice in ("2", "email", "stalker"):
                target = _ask(c, "Email")
                if target is None:
                    return
                if target:
                    last = email_stalker(c, target)
            elif choice in ("3", "phone", "nomor", "track"):
                target = _ask(c, "Nomor HP (08xx / +62)")
                if target is None:
                    return
                if target:
                    last = track_nomer(c, target)
            elif choice == "4":
                target = _ask(c, "NIK 16 digit")
                if target is None:
                    return
                if target:
                    last = nik_doxer(c, target)
            elif choice == "5":
                target = _ask(c, "Domain (contoh target.com)")
                if target is None:
                    return
                if target:
                    last = domain_recon(c, target)
            elif choice == "6":
                target = _ask(c, "IP / host")
                if target is None:
                    return
                if target:
                    last = ip_recon(c, target)
            elif choice == "7":
                target = _ask(c, "Target domain (boleh kosong untuk query custom)")
                if target is None:
                    return
                last = google_dork(c, target or "")
            elif choice == "8":
                target = _ask(c, "Kata kunci (email / username / nomor / nama)")
                if target is None:
                    return
                if target:
                    last = leak_search(c, target)
            elif choice == "9":
                target = _ask(c, "Target (email / phone / NIK / username)")
                if target is None:
                    return
                if target:
                    last = dox_pack(c, target)
            elif choice in ("10", "gh", "github"):
                target = _ask(c, "Username / URL GitHub")
                if target is None:
                    return
                if target:
                    last = github_recon(c, target)
            else:
                c.print("[red]Pilihan tidak dikenal.[/]")
        except KeyboardInterrupt:
            c.print("\n[yellow]Dibatalkan.[/]")
        finally:
            if eye_event:
                try:
                    eye_event("breathe")
                except Exception:
                    pass
        c.print()
        try:
            c.input("[dim]Enter buat lanjut...[/]")
        except (EOFError, KeyboardInterrupt):
            return


if __name__ == "__main__":
    run_osint_menu()
