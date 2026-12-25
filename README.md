<p align="center">
  <img src="assets/banner.svg" alt="Sekolah Dumper — NPSN Edition" width="100%">
</p>

<p align="center">
  <a href="#-fitur"><img alt="Version" src="https://img.shields.io/badge/version-1.5.0-7c3aed?style=for-the-badge"></a>
  <a href="#-kebutuhan"><img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-0ea5e9?style=for-the-badge&logo=python&logoColor=white"></a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Termux%20%7C%20Linux%20%7C%20macOS%20%7C%20Windows-14b8a6?style=for-the-badge">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge"></a>
</p>

<p align="center">
  <b>CLI toolkit buat dump data sekolah lewat NPSN — jalan di Termux, Linux, macOS, dan Windows.</b><br>
  Token harian · refund otomatis · auto-save JSON + CSV · tampilan terminal berwarna.
</p>

<p align="center">
  <a href="#-apa-itu-sekolah-dumper">Apa itu</a> ·
  <a href="#-fitur">Fitur</a> ·
  <a href="#-kebutuhan">Kebutuhan</a> ·
  <a href="#-instalasi">Instalasi</a> ·
  <a href="#-konfigurasi">Konfigurasi</a> ·
  <a href="#-cara-pakai">Cara Pakai</a> ·
  <a href="#-hasil-dump">Hasil Dump</a> ·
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
- **Lintas platform** — Termux, CMD/PowerShell Windows, terminal Linux, macOS.

## 📦 Kebutuhan

| Komponen | Syarat |
|---|---|
| Python | 3.10 atau lebih baru |
| Koneksi | Internet aktif (butuh akses ke server backend) |
| `pip` | Tersedia (dipakai untuk auto-install dependensi) |
| Terminal | Termux, CMD/PowerShell, bash, zsh |

> Run pertama bakal otomatis install `requests` dan `rich`. Log instalasi ada di `~/.sekolah_dump/logs/install.log`.

## 🚀 Instalasi

Semua platform: ambil filenya, lalu jalankan dengan Python.

### 📱 Termux (Android)

```bash
pkg update -y && pkg upgrade -y
pkg install -y python git
git clone https://github.com/hanifhanifpranaja/Sekolah-V1.git
cd Sekolah-V1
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

git clone https://github.com/hanifhanifpranaja/Sekolah-V1.git
cd Sekolah-V1
python3 sekolah_dump.py
```

### 🍎 macOS

```bash
# Homebrew (kalau belum punya): https://brew.sh
brew install python git

git clone https://github.com/hanifhanifpranaja/Sekolah-V1.git
cd Sekolah-V1
python3 sekolah_dump.py
```

### 🪟 Windows (CMD / PowerShell)

1. Install **Python 3.10+** dari [python.org](https://www.python.org/downloads/windows/) — centang **"Add python.exe to PATH"**.
2. Install **Git for Windows** dari [git-scm.com](https://git-scm.com/download/win), atau download ZIP repo lalu extract.
3. Buka **CMD** atau **PowerShell**:

```cmd
git clone https://github.com/hanifhanifpranaja/Sekolah-V1.git
cd Sekolah-V1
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
  "config_version": 4,
  "server_url": "https://alamat-server",
  "preview_rows": 25,
  "timeout": 120
}
```

| Field | Default | Keterangan |
|---|---|---|
| `server_url` | `http://127.0.0.1:8080` | Alamat backend (otomatis dicari ulang kalau mati) |
| `preview_rows` | `25` | Jumlah baris tabel yang tampil di layar |
| `timeout` | `120` | Timeout request dump (detik) |

Env tambahan:

| Env | Fungsi |
|---|---|
| `SEKOLAH_SERVER_URL` | Override alamat backend |
| `SEKOLAH_DUMP_HOME` | Ganti folder data (config, log, hasil dump) |
| `SEKOLAH_NO_ANIM` | Matikan animasi spinner |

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
| `0` | Keluar |

Tidak punya akun? pilih `2`, isi username dan password, lalu otomatis masuk. Aturan akun: username 3–20 karakter (huruf, angka, titik, underscore, strip), password minimal 4 karakter dan diketik dua kali.

### 3. Menu utama

Setelah login, kamu langsung masuk ke prompt perintah:

| Input | Fungsi |
|---|---|
| `20310443` | Dump data sekolah — ketik **NPSN 8 digit** |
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
| `dumps/` | Semua hasil dump |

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

## 📁 Struktur Project

```text
Sekolah-V1/
├── sekolah_dump.py        # aplikasi client (jalankan ini)
├── requirements.txt       # dependensi runtime
├── assets/
│   ├── banner.svg         # banner README
│   └── preview.svg        # preview tampilan terminal
├── server/                # backend (dipakai pengelola, bukan user)
├── LICENSE
└── README.md
```

## 📄 License

[MIT](LICENSE) © 2026 olltaterfx
