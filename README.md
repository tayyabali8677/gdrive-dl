# gdrive-dl

Download Google Drive files that have **download restrictions** enabled — files you can view in the browser but can't download.

## How It Works

**PDFs / Documents:**  
Google Drive's PDF viewer renders each page as a PNG image served from `drive.google.com/viewer/img?id=...&page=N`. This tool opens the preview page in a headless Chromium browser (via Playwright), intercepts all those image responses, then stitches them back into a proper PDF using `img2pdf`.

**Videos:**  
`yt-dlp` extracts the internal `videoplayback` streaming URL that Google uses regardless of the download restriction flag.

## Install

```bash
pip install playwright img2pdf yt-dlp
playwright install chromium

# Linux only (installs libnspr4, libnss3, etc.):
playwright install-deps chromium
```

## Usage

```bash
# PDF / document (download-restricted)
python3 gdrive_dl.py https://drive.google.com/file/d/FILE_ID/view

# With custom output path
python3 gdrive_dl.py FILE_ID /path/to/output.pdf

# Video
python3 gdrive_dl.py https://drive.google.com/file/d/VIDEO_FILE_ID/view myvideo.mp4
```

Pass either the full Drive URL or just the file ID.

## Requirements

- Python 3.11+
- `playwright`, `img2pdf`, `yt-dlp` (see `requirements.txt`)
- For PDF: headless Chromium (installed by `playwright install chromium`)
- The file must be **publicly viewable** (shared link, "Anyone with the link can view") — this tool bypasses the download restriction, not the view permission

## Legal

This tool only works on files you have **view permission** for — it does not bypass authentication. Use only on files you own or have explicit permission to access. Respect copyright and the file owner's intent.

## Notes

- Output quality matches what the Drive viewer renders (800–1600px wide PNG per page). Not lossless original quality, but visually identical for typical documents.
- The `viewer/img` session token is tied to the Playwright browser session, so the entire download runs in one browser context.
- Tested on Ubuntu 22.04 (Hetzner CX33) and Windows 11.

## License

MIT
