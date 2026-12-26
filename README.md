<p align="center">
  <img src="assets/banner.svg" alt="Sekolah Dumper — NPSN Edition" width="100%">
</p>

<p align="center">
  <a href="#-fitur"><img alt="Version" src="https://img.shields.io/badge/version-1.9.0-7c3aed?style=for-the-badge"></a>
  <a href="#-kebutuhan"><img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-0ea5e9?style=for-the-badge&logo=python&logoColor=white"></a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Termux%20%7C%20Linux%20%7C%20macOS%20%7C%20Windows-14b8a6?style=for-the-badge">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge"></a>
</p>

<p align="center">
  <b>CLI toolkit buat dump data sekolah lewat NPSN — jalan di Termux, Linux, macOS, dan Windows.</b><br>
  Token harian · refund otomatis · auto-save JSON + CSV · tampilan terminal berwarna · eye 3D yang bereaksi.
</p>

<p align="center">
  <a href="#-apa-itu-sekolah-dumper">Apa itu</a> ·
  <a href="#-fitur">Fitur</a> ·
  <a href="#-kebutuhan">Kebutuhan</a> ·
  <a href="#-instalasi">Instalasi</a> ·
  <a href="#-konfigurasi">Konfigurasi</a> ·
  <a href="#-cara-pakai">Cara Pakai</a> ·
  <a href="#-hasil-dump">Hasil Dump</a> ·
  <a href="#-eye-3d-opsional">Eye 3D</a> ·
  <a href="#-troubleshooting">Troubleshooting</a>
</p>

---

<p align="center">
  <img src="assets/preview.svg" alt="Preview terminal Sekolah Dumper" width="100%">
</p>

## 🧭 Apa itu Sekolah Dumper

**Sekolah Dumper** adalah tool terminal yang menerima **NPSN 8 digit**, lalu mengambil dan menampilkan data sekolah beserta daftar siswanya langsung di layar. Setiap dump yang berhasil otomatis disimpan sebagai `.json` dan `.csv` di folder milikmu.

Tool ini cukup dijalankan pakai **Python 3.10 atau lebih baru** — tidak perlu install aplikasi tambahan, cukup login akun lalu ketik NPSN.

## ✨ Fitur

- **Login akun** — daftar dan login pakai username + password, sesi tersimpan aman.
- **Token harian** — 2 token per akun per hari, reset otomatis jam 00:00.
- **Refund otomatis** — token dikembalikan kalau data tidak ditemukan, kena rate limit, API error, atau dibatalkan maintenance.
- **Auto-save hasil** — hasil dump sukses tersimpan lengkap sebagai `.json` + `.csv`.
- **Auto-install dependensi** — percobaan pertama jalan otomatis menyiapkan `requests` dan `rich`.
- **Tampilan ASCII** — banner, tabel berwarna, spinner, status koneksi, info token.
- **OSINT / Doxing Toolkit** — menu gelap tanpa login: username hunter 19 platform, Email Stalker (combolist + akun turunan), Track Nomor (cek WhatsApp + combolist + email terkait), NIK parser, domain/IP recon + Shodan InternetDB, Google dork, leak finder, GitHub recon, dox pack. ASCII & warna menu sendiri.
- **Eye 3D yang bereaksi** — window mungil animasi mata ASCII 3D yang ikut bereaksi pas login, dump, sukses, error, token habis, dan maintenance. Di Termux/SSH otomatis jatuh ke eye ASCII terminal.
- **Web UI lokal** — dashboard dark bergaya GHOST INTEL di `http://127.0.0.1:8765`: eye hero (OPEN/SCAN/SHATTER dari preview asli), 10 tool OSINT jalan dari browser, school dump lewat backend lokal, Forge (NIK/password/base64), riwayat JSON. Cukup `python3 web/server.py`, tanpa framework.
- **Lintas platform** — Termux, CMD/PowerShell Windows, terminal Linux, macOS.

## 📦 Kebutuhan

| Komponen | Syarat |
|---|---|
| Python | 3.10 atau lebih baru |
| Koneksi | Internet aktif (butuh akses ke server backend) |
| `pip` | Tersedia (dipakai untuk auto-install dependensi) |
| Terminal | Termux, CMD/PowerShell, bash, zsh |

> Run pertama bakal otomatis install `requests` dan `rich`. Di desktop (Windows/macOS/Linux berlayar) tool juga memasang modul eye 3D (`numpy scipy Pillow pygame moderngl`) — kalau gagal, tool tetap jalan pakai eye ASCII. Log instalasi ada di `~/.sekolah_dump/logs/install.log`.

## 🚀 Instalasi

Semua platform: ambil filenya, lalu jalankan dengan Python.

### 📱 Termux (Android)

```bash
pkg update -y && pkg upgrade -y
pkg install -y python git
git clone https://github.com/xaxanx72/Dump-Scool.git
cd Dump-Scool
python sekolah_dump.py
```

Kalau `pip` belum ada:

```bash
pkg install -y python-pip
```

### 🐧 Linux (Debian/Ubuntu/Arch/Fedora)

```bash
# Debian / Ubuntu
sudo apt update && sudo apt install -y python3 python3-pip git

# Arch
sudo pacman -S --noconfirm python python-pip git

# Fedora
sudo dnf install -y python3 python3-pip git

git clone https://github.com/xaxanx72/Dump-Scool.git
cd Dump-Scool
python3 sekolah_dump.py
```

### 🍎 macOS

```bash
# Homebrew (kalau belum punya): https://brew.sh
brew install python git

git clone https://github.com/xaxanx72/Dump-Scool.git
cd Dump-Scool
python3 sekolah_dump.py
```

### 🪟 Windows (CMD / PowerShell)

1. Install **Python 3.10+** dari [python.org](https://www.python.org/downloads/windows/) — centang **"Add python.exe to PATH"**.
2. Install **Git for Windows** dari [git-scm.com](https://git-scm.com/download/win), atau download ZIP repo lalu extract.
3. Buka **CMD** atau **PowerShell**:

```cmd
git clone https://github.com/xaxanx72/Dump-Scool.git
cd Dump-Scool
python sekolah_dump.py
```

PowerShell kadang memakai `py`:

```powershell
py sekolah_dump.py
```

Kalau `python` / `py` tidak dikenali, tutup terminal lalu buka lagi setelah install Python.

## ⚙️ Konfigurasi

Alamat server sudah otomatis mengikuti setelan bawaan. Kalau perlu diarahkan ke alamat lain, pakai salah satu cara ini.

### Cara 1 — env variable (sekali jalan)

**Termux / Linux / macOS**

```bash
SEKOLAH_SERVER_URL="https://alamat-server" python3 sekolah_dump.py
```

**Windows CMD**

```cmd
set SEKOLAH_SERVER_URL=https://alamat-server
python sekolah_dump.py
```

**Windows PowerShell**

```powershell
$env:SEKOLAH_SERVER_URL="https://alamat-server"
python sekolah_dump.py
```

### Cara 2 — file config permanen

Lokasi file config:

| Platform | Path |
|---|---|
| Termux / Linux / macOS | `~/.sekolah_dump/config.json` |
| Windows | `%USERPROFILE%\.sekolah_dump\config.json` |

Isi file:

```json
{
  "config_version": 5,
  "server_url": "https://alamat-server",
  "preview_rows": 25,
  "timeout": 120,
  "eye": "auto"
}
```

| Field | Default | Keterangan |
|---|---|---|
| `server_url` | `http://127.0.0.1:8080` | Alamat backend (otomatis dicari ulang kalau mati) |
| `preview_rows` | `25` | Jumlah baris tabel yang tampil di layar |
| `timeout` | `120` | Timeout request dump (detik) |
| `eye` | `auto` | Mode eye 3D: `auto` / `mini` / `full` / `ascii` / `off` |

Env tambahan:

| Env | Fungsi |
|---|---|
| `SEKOLAH_SERVER_URL` | Override alamat backend |
| `SEKOLAH_DUMP_HOME` | Ganti folder data (config, log, hasil dump) |
| `SEKOLAH_NO_ANIM` | Matikan animasi spinner |
| `SEKOLAH_EYE` | Override mode eye (`auto`, `mini`, `full`, `ascii`, `off`) |

## 🕵️ OSINT / Doxing Toolkit

Menu gelap tanpa login, jalan mandiri tanpa server. Bisa dibuka dari layar awal (pilih `3`) atau dari prompt utama setelah login (ketik `osint`, `doxing`, atau `dll`). ASCII banner-nya beda sendiri (hijau-magenta `GHOST INTEL`). Bisa juga langsung: `python3 osint_tools.py`.

| # | Tool | Isi |
|---|---|---|
| 1 | Username Hunter | Cek 19 platform paralel: GitHub, GitLab, Reddit, Telegram, YouTube, TikTok, Pastebin, HackerNews, Codeforces, LeetCode, Roblox, Steam, Keybase, Medium, Dev.to, Pinterest, SoundCloud, HuggingFace, Docker Hub |
| 2 | Email Stalker | MX/SPF/DMARC via DoH + deteksi provider (Google/Microsoft/Zoho/dll), disposable check, Gravatar + akun terhubung, GitHub user & commit by email, **combolist leak** (email + local-part), username turunan di 19 platform, dork 5 query |
| 3 | Track Nomor | Normalisasi 08/+62, operator + wilayah kasar, **cek WhatsApp terdaftar/tidak**, link Truecaller/GetContact/Sync.me, **combolist leak** (nomor + ekstrak email terkait), dork sosmed + pastebin |
| 4 | NIK Doxer | Parse NIK 16 digit: provinsi/kab/kec (wilayah.id), tanggal lahir, umur, gender, zodiak |
| 5 | Domain Recon | DNS (A/AAAA/NS/MX/TXT via DoH), RDAP whois, TLS cert, HTTP fingerprint + tech, subdomain crt.sh, port scan, Shodan InternetDB |
| 6 | IP Recon | Geo ip-api, reverse DNS, port scan, **Shodan InternetDB** (port + hostname + tag + CVE/vuln) |
| 7 | Google Dork | 8 preset (login panel, file sensitif, config leak, index of, dll) + custom query |
| 8 | Leak / Paste Finder | **Combolist Proxynova** + cari jejak di Pastebin, Paste.ee, Rentry, Gist, ControlC, Ghostbin, Trello, Notion, Google Docs |
| 9 | Dox Pack | Auto-detect email / phone / NIK / username → jalanin tool terkait sekaligus + leak search (NIK ikut combolist + dork) |
| 10 | GitHub Recon | Profil lengkap, repo + bintang, org, SSH public key, email dari commit publik (commit API) |

Hasil tiap pencarian otomatis disimpan ke `~/.sekolah_dump/osint/*.json`. Contoh: `osint_username_<nama>_<tanggal>.json`.

## 🌐 Web UI Lokal (localhost)

Mau lihat semua tool dalam bentuk dashboard? Ada web UI lokal tanpa framework — cuma stdlib + `requests`/`rich` yang sudah dipakai CLI.

```bash
python3 web/server.py
# buka http://127.0.0.1:8765
```

Opsi lain:

```bash
python3 web/server.py --port 8765 --host 127.0.0.1
```

Isi web UI:

| Halaman | Isi |
|---|---|
| Dashboard | Eye hero yang bereaksi (OPEN pas idle, SCAN pas tool jalan, SHATTER pas sukses, merah pas error), statistik, quick launch, aktivitas terakhir |
| OSINT / Doxing | 10 tool OSINT (Username Hunter, Email Stalker, Track Nomor, NIK Doxer, Domain, IP, Dork, Leak, Dox Pack, GitHub) — pilih kartu, isi target, jalankan, output live di panel terminal + tombol Copy / download JSON |
| Sekolah Dump | Login/register ke backend lokal (`server/server.py` di port 8080), cek `/api/me`, dump NPSN 8 digit, hasil tampil sebagai kartu |
| Forge | Generator NIK valid-format (langsung bisa di-parse ke OSINT), password generator, base64 encode/decode — semua di browser |
| Riwayat | Daftar file hasil OSINT di `~/.sekolah_dump/osint`, klik untuk lihat JSON, copy |

Catatan:

- Web UI ini **hanya bind ke 127.0.0.1** secara default. Jangan expose ke internet tanpa auth/reverse proxy.
- Backend Sekolah Dump opsional: kalau `server/server.py` tidak jalan, menu OSINT, Forge, dan Riwayat tetap berfungsi (chip Backend jadi `offline`).
- Panel eye web diambil dari crop hi-res `eye/preview.png` yang tersimpan di `web/eye/{open,scan,shatter}.png`, jadi tetap tampil walau modul GPU tidak terpasang.
- Semua panggilan OSINT dari web memakai thread HTTP server (`ThreadingHTTPServer`), jadi request lambat tidak memblokir halaman lain.

## 🎮 Cara Pakai

### 1. Jalankan tool

```bash
python3 sekolah_dump.py
```

Di Termux bisa juga pakai `python`.

### 2. Login atau daftar

Di layar awal muncul pilihan:

| Input | Fungsi |
|---|---|
| `1` | Login ke akun yang sudah ada |
| `2` | Daftar akun baru |
| `3` / `osint` / `doxing` / `dll` | Buka OSINT / Doxing Toolkit (tanpa login) |
| `0` | Keluar |

Tidak punya akun? pilih `2`, isi username dan password, lalu otomatis masuk. Aturan akun: username 3–20 karakter (huruf, angka, titik, underscore, strip), password minimal 4 karakter dan diketik dua kali.

### 3. Menu utama

Setelah login, kamu langsung masuk ke prompt perintah:

| Input | Fungsi |
|---|---|
| `20310443` | Dump data sekolah — ketik **NPSN 8 digit** |
| `osint` / `doxing` / `dll` | Buka OSINT / Doxing Toolkit |
| `i` / `info` / `token` | Lihat info akun dan sisa token hari ini |
| `0` / `exit` / `logout` / `q` / `keluar` | Logout |

### 4. Dump data sekolah

Ketik NPSN 8 digit, misalnya:

```text
20310443
```

Tool akan menampilkan spinner, lalu menyajikan:

- **Info sekolah** — nama, NPSN, alamat, status, dan data pokok lainnya.
- **Daftar siswa** — tabel siswa yang bisa di-scroll di terminal.
- **Ringkasan** — lokasi file hasil dump.

Satu dump yang berhasil memakai 1 token. Kalau gagal (data tidak ditemukan, kena rate limit, error, atau maintenance), token otomatis refund.

## 💾 Hasil Dump

Setiap dump sukses disimpan otomatis di:

| Platform | Folder hasil |
|---|---|
| Termux / Linux / macOS | `~/.sekolah_dump/dumps/` |
| Windows | `%USERPROFILE%\.sekolah_dump\dumps\` |

Nama file:

```text
npsn_20310443_20260101_120000.json
npsn_20310443_20260101_120000.csv
```

- **`.json`** — payload lengkap: metadata, data sekolah, daftar siswa.
- **`.csv`** — tabel siswa siap dibuka di Excel / Google Sheets.

Folder lain di `~/.sekolah_dump/`:

| Path | Isi |
|---|---|
| `config.json` | Konfigurasi client |
| `logs/activity.log` | Riwayat aktivitas dan error |
| `logs/install.log` | Log auto-install dependensi |
| `logs/eye.log` | Log window eye companion (kalau ada masalah) |
| `eye_state.json` | State eye yang lagi aktif (dibaca companion) |
| `world_cache.npz` | Cache dunia 3D (dibuat sekali, otomatis) |
| `dumps/` | Semua hasil dump |

## 👁️ Eye 3D (opsional)

Sejak v1.6.0 tool ini punya maskot: animasi **mata ASCII 3D** dari engine [Shattered ASCII Eye](https://github.com/Deathmetal-1/shattered-ascii-eye) (© @larpmde, MIT — salinan lisensi ada di `eye/LICENSE-shattered-ascii-eye`). Window mungil 9:16 muncul di pojok kanan atas dan bereaksi sama aktivitas terminal:

| Aksi di terminal | Reaksi mata |
|---|---|
| Buka tool / menu utama | Mata terbuka, melirik, kedip alami |
| Login / daftar akun / scan server | Mode scan — mata melirik lebih cepat |
| Mengambil data dump | Retakan kaca merambat mengikuti progress |
| Dump sukses | Pecah total + terbang ke canyon gotik sebentar, lalu tenang lagi |
| Token habis | Tint merah — crimson code tear |
| Error / gagal koneksi | Glitch merah singkat |
| Maintenance | Kelopak nutup rapat |
| Keluar tool | Mata menutup perlahan |

**Dua lapis tampilan:**

- **GPU companion** (`eye/companion.py`) — window pygame + ModernGL, jalan di desktop. Proses terpisah; kalau mati, terminal tidak terganggu.
- **ASCII fallback** (`eye/ascii_eye.py`) — panel mata asli dari `eye/preview.png` repo Shattered ASCII Eye di-render truecolor half-block di terminal: kedip + saccade alami, mode scan, retakan merambat sesuai progress, pecahan kaca penuh, crimson/glitch. Tampil di banner, splash boot, dan beranimasi selama scan/dump. Dipakai otomatis di Termux, SSH, Linux tanpa layar, atau kalau modul visual tidak ada. Nol dependensi tambahan.

State dikirim lewat file `~/.sekolah_dump/eye_state.json` (ditulis atomik oleh `sekolah_dump.py`).

**Mode eye** (`eye` di `config.json` atau env `SEKOLAH_EYE`):

| Mode | Arti |
|---|---|
| `auto` | Default — GPU mini kalau modul + layar ada, kalau tidak ASCII |
| `mini` | Paksa window GPU kecil 270×480 (pojok kanan atas) |
| `full` | Paksa window GPU besar 540×960; tombol `F` buat fullscreen |
| `ascii` | Paksa eye ASCII terminal (tanpa GPU) |
| `off` | Matikan eye total |

**Dependensi visual:**

- Windows / macOS / Linux desktop: otomatis dipasang saat run pertama dari `requirements-eye.txt` (`numpy scipy Pillow pygame moderngl`). Instal manual kalau mau: `pip install -r requirements-eye.txt`.
- Termux / SSH / server headless: tidak perlu — otomatis pakai eye ASCII.
- Kalau instalasi modul gagal, tool tetap jalan normal dengan eye ASCII. Hapus `~/.sekolah_dump/eye_deps_failed` lalu jalankan ulang buat coba pasang lagi.
- Kinerja: mode mini otomatis memakai profil lite (kepadatan partikel ~45%). Atur manual lewat env `SEKOLAH_EYE_LITE` (0.08–1.0). Cache dunia: `~/.sekolah_dump/world_cache.npz` (dibuat sekali, ~beberapa detik).

Kontrol window eye (mode `full`): `F` fullscreen · `Esc`/`Q` tutup.

## 🧯 Troubleshooting

| Masalah | Penyebab / solusi |
|---|---|
| `python: command not found` | Python belum terpasang atau belum masuk PATH. Install ulang dan buka terminal baru. |
| `py: command not found` (Windows) | Pakai `python` saja, atau install ulang Python dengan opsi "Add to PATH". |
| `Gagal install dependensi` | Install manual: `python3 -m pip install requests rich`. Di Linux baru bisa juga `pip install --break-system-packages requests rich`. |
| `pip` tidak ada di Termux | `pkg install -y python-pip` lalu jalankan ulang. |
| Login gagal terus | Cek username/password; pastikan username tepat (`developer`, bukan `daveloper`). |
| Dump lama tidak muncul hasil | Jangan spam ketik NPSN berulang; token tetap aman kalau request dibatalkan atau error. |
| Token habis padahal belum dipakai | Token reset jam 00:00 waktu server. Cek pakai `i` / `token`. |
| Layar berantakan di Windows CMD | Pakai Windows Terminal atau PowerShell, atau set `SEKOLAH_NO_ANIM=1`. |
| Error koneksi / timeout | Client otomatis scan backend lokal + tunnel dan bisa nyalakan server lokal sendiri. Kalau tetap gagal, masukkan URL server saat diminta. Log: `~/.sekolah_dump/logs/activity.log`. |
| Eye 3D tidak muncul di desktop | Cek `~/.sekolah_dump/logs/eye.log`. Coba `pip install -r requirements-eye.txt`, lalu jalankan dengan `SEKOLAH_EYE=mini` (CMD: `set SEKOLAH_EYE=mini`). Kalau GPU/OpenGL tidak didukung, otomatis pakai eye ASCII. |
| Tidak terhubung ke server | Tool menyalakan server lokal otomatis dari folder `server/`. Kalau `server_config.json` belum ada, client menyalin config dari instalasi lain di home; kalau tidak ketemu, dibuat dari `server_config.example.json` — isi `api_key` di file itu biar dump jalan. Cek log server di `server/logs/server.log`. |
| Eye bikin lemot di laptop kentang | Pakai `SEKOLAH_EYE=off` atau `"eye": "off"` di config, atau turunkan `SEKOLAH_EYE_LITE=0.25`. |
| Eye tidak perlu di Termux / SSH | Biarin `auto` — otomatis ASCII, nol instalasi berat. |

## 📁 Struktur Project

```text
Dump-Scool/
├── sekolah_dump.py        # aplikasi client (jalankan ini)
├── requirements.txt       # dependensi inti (requests, rich)
├── requirements-eye.txt   # modul visual eye 3D (opsional, desktop)
├── osint_tools.py         # menu OSINT / Doxing Toolkit
├── web/                   # web UI lokal (python3 web/server.py)
│   ├── server.py          # HTTP server stdlib + proxy backend/OSINT
│   ├── index.html         # dashboard single page
│   ├── style.css          # tema GHOST INTEL
│   ├── app.js             # logic UI, eye canvas, history, forge
│   └── eye/*.png          # panel eye hi-res (crop preview.png)
├── eye/
│   ├── companion.py       # window eye GPU + pembaca eye_state.json
│   ├── ascii_eye.py       # fallback eye ASCII terminal (panel asli preview.png)
│   ├── eye_data.py        # data piksel eye (dari preview.png @larpmde)
│   ├── preview.png        # preview asli repo Shattered ASCII Eye
│   ├── shattered_eye_ultra.py, eye_core.py, world_gen.py,
│   │   ascii_butterflies.py, sfx_synth.py   # engine @larpmde (MIT)
│   └── LICENSE-shattered-ascii-eye
├── assets/
│   ├── banner.svg         # banner README
│   └── preview.svg        # preview tampilan terminal
├── server/                # backend (dipakai pengelola, bukan user)
├── LICENSE
└── README.md
```

## 📄 License

[MIT](LICENSE) © 2026 olltaterfx

Engine eye 3D di folder `eye/` berasal dari [Deathmetal-1/shattered-ascii-eye](https://github.com/Deathmetal-1/shattered-ascii-eye) © 2026 @larpmde, lisensi MIT (`eye/LICENSE-shattered-ascii-eye`).
