#!/usr/bin/env python3
"""
gdrive_dl.py — Google Drive restricted file downloader
=======================================================
Bypasses Google Drive download restrictions for files you can VIEW but not download.

Works for:
  - PDFs / documents  → Playwright intercepts viewer/img page images at max res → OCR → searchable PDF
  - Videos            → yt-dlp extracts direct stream URL

The original PDF never reaches the browser (Google renders server-side).
Best achievable: max-resolution PNG pages + OCR text layer = searchable PDF.

Requirements:
  pip install playwright img2pdf yt-dlp
  playwright install chromium
  playwright install-deps chromium        # Linux only
  apt install ocrmypdf tesseract-ocr      # Linux, for searchable output
  brew install ocrmypdf                   # macOS

Usage:
  python3 gdrive_dl.py <drive_url_or_file_id> [output.pdf]
  python3 gdrive_dl.py FILE_ID output.pdf --no-ocr   # skip OCR, faster

Examples:
  python3 gdrive_dl.py https://drive.google.com/file/d/1abc.../view
  python3 gdrive_dl.py 1DrJ7MDSt_1O3E2vLlEXttmkt72zL0RuE /tmp/output.pdf
"""

import asyncio, os, re, sys, subprocess, shutil, tempfile


def extract_file_id(arg: str) -> str | None:
    m = re.search(r'/file/d/([A-Za-z0-9_\-]+)', arg)
    if m:
        return m.group(1)
    if re.match(r'^[A-Za-z0-9_\-]{20,}$', arg):
        return arg
    return None


def try_yt_dlp(file_id: str, out_path: str) -> tuple[bool, str | None]:
    url = f"https://drive.google.com/file/d/{file_id}/view"
    print(f"[yt-dlp] {url}")
    r = subprocess.run(
        ["yt-dlp", "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
         "--merge-output-format", "mp4", "-o", out_path, url],
        capture_output=True, text=True, timeout=600
    )
    if r.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 100_000:
        return True, None
    return False, r.stderr[-300:].strip()


async def fetch_pages_playwright(file_id: str) -> tuple[dict[int, bytes], int]:
    """
    Open Drive preview in headless Chrome, intercept all viewer/img responses.
    Returns {page_num: png_bytes} and total page count.
    Pages are requested at w=3200 (Drive's maximum resolution).
    """
    from playwright.async_api import async_playwright

    page_data: dict[int, bytes] = {}
    total_pages: list[int | None] = [None]
    base_img_id: list[str] = []
    extra_params: list[str] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox",
                  "--disable-dev-shm-usage", "--disable-gpu"]
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 2000},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
            ),
        )

        async def on_response(resp):
            url = resp.url
            if "viewer/meta" in url:
                try:
                    body = await resp.body()
                    m = re.search(rb'"pages":(\d+)', body)
                    if m:
                        total_pages[0] = int(m.group(1))
                        print(f"[viewer] {total_pages[0]} pages in document")
                except Exception:
                    pass
            elif "viewer/img" in url:
                m_page = re.search(r'[?&]page=(\d+)', url)
                pnum = int(m_page.group(1)) if m_page else -1
                if not base_img_id:
                    m_id = re.search(r'[?&]id=([^&]+)', url)
                    if m_id:
                        base_img_id.append(m_id.group(1))
                        for param in ('fssid', 'dsmi'):
                            m_p = re.search(rf'[?&]{param}=([^&]+)', url)
                            if m_p:
                                extra_params.append(f"{param}={m_p.group(1)}")
                try:
                    body = await resp.body()
                    if body and len(body) > 1_000:
                        page_data[pnum] = body
                        print(f"[viewer] page {pnum}: {len(body):,}b")
                except Exception:
                    pass

        context.on("response", on_response)
        page = await context.new_page()

        viewer_url = f"https://drive.google.com/file/d/{file_id}/preview"
        print(f"[browser] {viewer_url}")
        try:
            await page.goto(viewer_url, wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass
        await asyncio.sleep(4)

        for _ in range(30):
            await page.keyboard.press("ArrowDown")
            await asyncio.sleep(0.2)
        await asyncio.sleep(2)

        total = total_pages[0] or (max(page_data.keys(), default=-1) + 1)
        print(f"[viewer] captured {len(page_data)}/{total} at default res — re-fetching at 3200px")

        # Re-fetch ALL pages at maximum resolution (w=3200)
        if base_img_id and total > 0:
            ep = "&".join(extra_params)
            for pn in range(total):
                img_url = (
                    f"https://drive.google.com/viewer/img"
                    f"?id={base_img_id[0]}&{ep}"
                    f"&auditContext=forDisplay&page={pn}&w=3200"
                )
                try:
                    resp = await page.request.get(img_url)
                    body = await resp.body()
                    if body and len(body) > 1_000:
                        page_data[pn] = body
                        print(f"[hires] page {pn}: {resp.status} {len(body):,}b")
                except Exception as e:
                    print(f"[hires] page {pn} error: {e}")

        await browser.close()

    return page_data, total_pages[0] or len(page_data)


def stitch_and_ocr(page_data: dict[int, bytes], out_path: str, run_ocr: bool) -> str:
    """Save page PNGs, stitch into PDF with img2pdf, optionally run ocrmypdf."""
    import img2pdf

    tmp_dir = tempfile.mkdtemp(prefix="gdrive_dl_")
    img_files = []
    for pn in sorted(page_data.keys()):
        body = page_data[pn]
        ext = "png" if body[:8] == b'\x89PNG\r\n\x1a\n' else "jpg"
        fpath = os.path.join(tmp_dir, f"page_{pn:04d}.{ext}")
        with open(fpath, "wb") as f:
            f.write(body)
        img_files.append(fpath)

    final_path = out_path if out_path.endswith(".pdf") else out_path + ".pdf"
    image_pdf = final_path if not run_ocr else os.path.join(tmp_dir, "image_only.pdf")

    with open(image_pdf, "wb") as f:
        f.write(img2pdf.convert(sorted(img_files)))
    print(f"[img2pdf] image PDF: {os.path.getsize(image_pdf):,}b")

    for f in img_files:
        try:
            os.remove(f)
        except Exception:
            pass

    if run_ocr and shutil.which("ocrmypdf"):
        print("[ocr] running ocrmypdf — adding searchable text layer...")
        r = subprocess.run(
            ["ocrmypdf",
             "--skip-text",        # skip pages that already have text
             "--optimize", "1",    # light compression
             "--output-type", "pdf",
             image_pdf, final_path],
            capture_output=True, text=True, timeout=300
        )
        if r.returncode == 0 and os.path.exists(final_path):
            print(f"[ocr] done: {os.path.getsize(final_path):,}b")
        else:
            print(f"[ocr] failed ({r.stderr[-200:]}), keeping image-only PDF")
            if image_pdf != final_path:
                import shutil as _sh
                _sh.copy2(image_pdf, final_path)
    elif run_ocr:
        print("[ocr] ocrmypdf not found — keeping image-only PDF (install: apt install ocrmypdf)")
        if image_pdf != final_path:
            import shutil as _sh
            _sh.copy2(image_pdf, final_path)

    try:
        os.rmdir(tmp_dir)
    except Exception:
        pass

    return final_path


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    args = sys.argv[1:]
    no_ocr = "--no-ocr" in args
    args = [a for a in args if not a.startswith("--")]

    file_id = extract_file_id(args[0])
    if not file_id:
        print(f"ERROR: cannot extract file ID from: {args[0]}")
        sys.exit(1)

    default_out = os.path.join(os.getcwd(), f"gdrive_{file_id[:12]}")
    out = args[1] if len(args) > 1 else default_out
    run_ocr = not no_ocr

    print(f"File ID : {file_id}")
    print(f"Output  : {out}")
    print(f"OCR     : {'yes (searchable PDF)' if run_ocr else 'no (image PDF)'}")

    # 1. Try yt-dlp (video path)
    video_out = out if out.endswith(".mp4") else out + ".mp4"
    ok, err = try_yt_dlp(file_id, video_out)
    if ok:
        size = os.path.getsize(video_out)
        print(f"\nSaved: {video_out} ({size:,} bytes)")
        return

    print("[yt-dlp] not a video or failed — using PDF viewer path")

    # 2. Playwright high-res + OCR path
    page_data, total = asyncio.run(fetch_pages_playwright(file_id))
    if not page_data:
        print("ERROR: no page images captured")
        sys.exit(1)

    result = stitch_and_ocr(page_data, out, run_ocr)
    size = os.path.getsize(result)
    print(f"\nSaved: {result} ({size:,} bytes, {total} pages)")
    if run_ocr and shutil.which("ocrmypdf"):
        print("Text is searchable and copy-pasteable.")
    else:
        print("Image-only PDF. Install ocrmypdf for a searchable version.")


if __name__ == "__main__":
    main()
