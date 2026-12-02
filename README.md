# gdrive-dl

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11+-blue?style=flat-square&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" />
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-lightgrey?style=flat-square" />
  <img src="https://img.shields.io/badge/powered%20by-Playwright-45ba4b?style=flat-square" />
</p>

<p align="center">
  Download Google Drive files that have <strong>download restrictions</strong> enabled —<br>
  files you can view in the browser but can't save.
</p>

---

## How It Works

Google Drive's download restriction is enforced **server-side** — the original PDF bytes never reach your browser. Instead, Drive renders each page as a PNG image and streams only screenshots to the viewer.

`gdrive-dl` works with this, not against it:

```
Drive viewer URL
      │
      ▼
Headless Chromium (Playwright)
      │  intercepts viewer/img responses
      ▼
PNG pages at max resolution (3200px wide)
      │
      ├─► img2pdf → image PDF  (--no-ocr, fast)
      │
      └─► img2pdf → ocrmypdf → searchable PDF  (default, adds text layer)
```

For **videos**, `yt-dlp` extracts Google's internal `videoplayback` stream URL, which bypasses the download restriction entirely and gives you the original quality file.

---

## Features

| Feature | Details |
|---|---|
| **PDFs & documents** | Intercepts viewer page images at maximum resolution (3200px) |
| **Videos** | Full original quality via yt-dlp stream extraction |
| **Searchable output** | OCR text layer added via `ocrmypdf` — copy, paste, search |
| **Fast mode** | `--no-ocr` flag skips OCR for quick downloads |
| **Auto-detection** | Tries video path first, falls back to PDF viewer path |
| **Any file ID format** | Accepts full Drive URLs or bare file IDs |

---

## Requirements

### Python packages

```bash
pip install playwright img2pdf yt-dlp
```

### Chromium (for PDFs)

```bash
playwright install chromium

# Linux only — installs libnspr4, libnss3 and other system deps:
playwright install-deps chromium
```

### OCR (optional, for searchable PDFs)

```bash
# Ubuntu / Debian
sudo apt install ocrmypdf tesseract-ocr

# macOS
brew install ocrmypdf

# Windows
pip install ocrmypdf   # then install Tesseract: https://github.com/UB-Mannheim/tesseract/wiki
```

> OCR is completely optional. Skip it with `--no-ocr` if you just need the pages quickly.

---

## Usage

```bash
python3 gdrive_dl.py <drive_url_or_file_id> [output_path] [--no-ocr]
```

### Examples

```bash
# Download a restricted PDF (searchable output, default)
python3 gdrive_dl.py https://drive.google.com/file/d/1DrJ7MDSt.../view

# Download to a specific path
python3 gdrive_dl.py 1DrJ7MDSt_1O3E2vLlEXttmkt72zL0RuE /path/to/output.pdf

# Skip OCR — faster, image-only PDF
python3 gdrive_dl.py 1DrJ7MDSt_1O3E2vLlEXttmkt72zL0RuE output.pdf --no-ocr

# Download a restricted video
python3 gdrive_dl.py https://drive.google.com/file/d/1Fvideo.../view myvideo.mp4
```

Both full Drive share URLs and bare file IDs are accepted:

```
https://drive.google.com/file/d/FILE_ID/view?usp=sharing  ✓
https://drive.google.com/file/d/FILE_ID/view               ✓
FILE_ID                                                     ✓
```

---

## Output comparison

| | `--no-ocr` (fast) | default (searchable) |
|---|---|---|
| Format | Image PDF | Image PDF + text layer |
| Searchable | ✗ | ✓ |
| Copy-paste text | ✗ | ✓ |
| Page resolution | 3200px wide | 3200px wide |
| Speed | ~10s / page | ~20–30s / page |
| Requires | Playwright + Chromium | + ocrmypdf + Tesseract |

The output is raster (screenshots stitched into a PDF), not the original vector/text PDF. This is unavoidable — the original file never leaves Google's servers.

---

## Installation (all-in-one)

```bash
git clone https://github.com/tayyabali8677/gdrive-dl.git
cd gdrive-dl
pip install -r requirements.txt
playwright install chromium
playwright install-deps chromium  # Linux only
sudo apt install ocrmypdf tesseract-ocr  # Linux, for searchable output
```

---

## Running on a server (Linux VPS / Hetzner / EC2)

Playwright runs headless with no display needed. All the extra flags (`--no-sandbox`, `--disable-gpu`, etc.) are already set in the script.

```bash
# Install deps on a fresh Ubuntu server
sudo apt update
sudo apt install -y python3-pip ocrmypdf tesseract-ocr
pip3 install playwright img2pdf yt-dlp --break-system-packages
playwright install chromium
playwright install-deps chromium

python3 gdrive_dl.py FILE_ID /output/file.pdf
```

---

## Limitations

- **View permission required** — the file must be publicly shared ("Anyone with the link can view"). This tool bypasses the download restriction, not the view permission.
- **Raster output for PDFs** — pages are high-resolution screenshots, not the original vector PDF. Text is recoverable via OCR but won't be pixel-perfect.
- **Language support for OCR** — Tesseract defaults to English. For other languages, install the language pack (e.g. `tesseract-ocr-ara` for Arabic) and pass `--language` to ocrmypdf.
- **Google Drive viewer session** — the viewer/img session token is temporary and tied to a single Playwright run. The whole download must complete in one session.

---

## Legal

This tool only works on files you have **view permission** for. It does not bypass authentication or access controls. Use only on files you own or have explicit permission to access. Respect copyright and the file owner's intent.

---

## License

[MIT](LICENSE) © Muhammad Tayyab Ali
