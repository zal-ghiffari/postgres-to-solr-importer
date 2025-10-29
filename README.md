# 📦 PostgreSQL to Solr Importer

> Solusi import data dari PostgreSQL ke Apache Solr 9.x tanpa DIH (Data Import Handler)

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Project ini menyediakan skrip Python untuk mengambil data dari PostgreSQL (tabel `your_table`) dan mengindeksnya ke Apache Solr 9.x menggunakan **JSON Update API**. Termasuk fitur **auto-polling** untuk sinkronisasi data baru secara berkala.

## ✨ Features

- 🚀 **Import Batch dengan Performance Optimal** - Batching support untuk handling dataset besar
- 🔄 **Incremental Sync Mode** - Auto-polling data baru berdasarkan interval waktu
- 📝 **Auto Schema Setup** - Setup field di Solr secara otomatis
- 💾 **Checkpoint System** - Menyimpan posisi terakhir untuk recovery
- ⚙️ **Customizable** - Configurable batch size, interval, dan commit strategy

## 📋 Prasyarat

- **Python 3.9+**
- **PostgreSQL** dengan database `your_db` dan tabel `your_table`
- **Apache Solr 9.x** (lokal atau remote)
- Struktur tabel `your_table`: `id`, `title`, `content`, `url`, `media`

## 🚀 Quick Start

### 1. Clone & Install

#### Windows (PowerShell)

```powershell
# Clone repository
git clone <your-repo-url>
cd solr\importer

# Setup virtual environment (opsional tapi direkomendasikan)
py -3 -m venv .venv
. .\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

#### Linux / macOS

```bash
# Clone repository
git clone <your-repo-url>
cd solr/importer

# Setup virtual environment (opsional tapi direkomendasikan)
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Konfigurasi

#### Windows

```powershell
# Salin file environment
Copy-Item env.example .env

# Edit .env dan sesuaikan konfigurasi database & Solr
notepad .env
```

#### Linux / macOS

```bash
# Salin file environment
cp env.example .env

# Edit .env dan sesuaikan konfigurasi database & Solr
nano .env  # atau vim .env, atau code .env
```

Edit isi `.env`:
```env
# PostgreSQL Configuration
PGHOST=localhost
PGPORT=5432
PGDATABASE=your_db
PGUSER=postgres
PGPASSWORD=your_password_here

# Solr Configuration
SOLR_BASE_URL=http://localhost:8983
SOLR_COLLECTION=your_collection
```

### 3. Buat Solr Collection

#### Windows

```powershell
# Start Solr (adjust path sesuai instalasi Anda)
& "C:\solr-9.0.0\bin\solr.cmd" start

# Create collection
& "C:\solr-9.0.0\bin\solr.cmd" create -c my_collection -n _default
```

#### Linux / macOS

```bash
# Start Solr (adjust path sesuai instalasi Anda)
solr start

# Create collection
solr create -c my_collection -n _default
```

### 4. Setup Schema (Sekali Saja)

#### Windows

```powershell
python importer.py --setup-schema
```

#### Linux / macOS

```bash
python3 importer.py --setup-schema
```

### 5. Import Data

#### Windows

**Import sekali (full import):**
```powershell
python importer.py --batch-size 1000 --commit-within 5000
```

**Auto-polling (setiap 5 menit):**
```powershell
python importer.py --interval-minutes 5
```

#### Linux / macOS

**Import sekali (full import):**
```bash
python3 importer.py --batch-size 1000 --commit-within 5000
```

**Auto-polling (setiap 5 menit):**
```bash
python3 importer.py --interval-minutes 5
```

## 📖 Usage

### Import Modes

#### One-Shot Import
Import semua data dalam sekali jalan:
```bash
# Import dengan batch size 1000
python importer.py --batch-size 1000

# Import dengan limit rows tertentu
python importer.py --limit 10000

# Import dengan truncate (hapus data lama dulu)
python importer.py --truncate --batch-size 1000
```

#### Incremental/Polling Mode
Auto-sync data baru berdasarkan interval:
```bash
# Poll setiap 5 menit
python importer.py --interval-minutes 5

# Poll setiap 15 menit dengan batch size 500
python importer.py --interval-minutes 15 --batch-size 500

# Poll setiap 30 menit, mulai dari ID tertentu
python importer.py --interval-minutes 30 --since-id 12345

# Poll dengan lokasi checkpoint custom
python importer.py --interval-minutes 60 --checkpoint-file ".\state\checkpoint.json"
```

### Advanced Options

```bash
python importer.py \
  --batch-size 1000 \              # Batch size untuk transfer
  --commit-within 5000 \           # Commit within (ms)
  --limit 10000 \                  # Limit rows
  --setup-schema \                 # Setup schema
  --truncate \                     # Delete all docs first
  --interval-minutes 15 \          # Polling interval (minutes)
  --since-id 100 \                 # Start from ID
  --checkpoint-file ./checkpoint.json
```

### Command Options

| Option | Description | Default |
|--------|-------------|---------|
| `--batch-size` | Batch size untuk transfer data | 1000 |
| `--commit-within` | Commit within (ms) | 5000 |
| `--limit` | Limit jumlah rows | None |
| `--truncate` | Hapus semua docs sebelum import | False |
| `--setup-schema` | Setup Solr schema | False |
| `--interval-minutes` | Interval polling (0 = one-shot) | 0 |
| `--since-id` | Start dari ID tertentu | None |
| `--checkpoint-file` | Lokasi checkpoint file | checkpoint.json |

## 🧪 Verifikasi Query

### Via Terminal

#### Windows (PowerShell)
```powershell
Invoke-WebRequest -Uri "http://localhost:8983/solr/my_collection/select?q=*:*&rows=10" | Select-Object -ExpandProperty Content
```

#### Linux / macOS (curl)
```bash
curl "http://localhost:8983/solr/my_collection/select?q=*:*&rows=10"
```

### Via Browser

**Semua dokumen:**
```
http://localhost:8983/solr/my_collection/query?q=*:*
```

**Query dengan filter:**
```
http://localhost:8983/solr/my_collection/query?q=title:keyword&rows=20
```

## 📊 Schema Fields

Field yang otomatis dibuat:

| Field | Type | Stored | Indexed |
|-------|------|--------|---------|
| `id` | string | ✅ | ✅ |
| `title` | text_general | ✅ | ✅ |
| `content` | text_general | ✅ | ✅ |
| `url` | string | ✅ | ✅ |
| `media` | string | ✅ | ✅ |

## 🔧 Troubleshooting

### Error: Connection refused
```
Solr tidak berjalan. Pastikan Solr sudah start:
& "C:\solr-9.0.0\bin\solr.cmd" start
```

### Error: Authentication failed
```
Cek kredensial database di file .env
```

### Error: Field not found
```
Run schema setup:
python importer.py --setup-schema
```

### Data tidak muncul di Solr
```
Pastikan commit sudah berhasil. Check manual:
python importer.py --final-commit
```

## 📁 Project Structure

```
importer/
├── importer.py          # Main script
├── requirements.txt     # Dependencies
├── env.example          # Environment template
├── README.md           # Documentation
└── .gitignore          # Git ignore rules
```

## 🤝 Contributing

Pull requests are welcome! Untuk perubahan besar, silakan buka issue terlebih dahulu.

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 👤 Author

**Your Name**
- GitHub: [@zal-ghiffari](https://github.com/zal-ghiffari)

## ⭐ Acknowledgments

- [Apache Solr](https://solr.apache.org/) - Search platform
- [psycopg2](https://www.psycopg.org/) - PostgreSQL adapter for Python
- [requests](https://requests.readthedocs.io/) - HTTP library for Python

---

⭐ **Jika project ini membantu, jangan lupa kasih star!**

## ⭐ Star History

[![Star History Chart](https://api.star-history.com/svg?repos=zal-ghiffari/postgres-to-solr-importer&type=Date)](https://star-history.com/#zal-ghiffari/postgres-to-solr-importer&Date)
