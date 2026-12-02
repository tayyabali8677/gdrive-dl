#!/usr/bin/env python3
"""
gdrive_dl.py — Google Drive restricted file downloader
=======================================================
Bypasses Google Drive download restrictions for files you can VIEW but not download.

Works for:
  - PDFs / documents  → Playwright intercepts viewer/img page images → img2pdf
  - Videos            → yt-dlp extracts direct stream URL

Requirements:
  pip install playwright img2pdf yt-dlp
  playwright install chromium
  playwright install-deps chromium  # Linux only

Usage:
  python3 gdrive_dl.py <drive_url_or_file_id> [output_path]

Examples:
  python3 gdrive_dl.py https://drive.google.com/file/d/1abc.../view
  python3 gdrive_dl.py 1DrJ7MDSt_1O3E2vLlEXttmkt72zL0RuE /tmp/output.pdf
  python3 gdrive_dl.py https://drive.google.com/file/d/1Fvideo.../view myvideo.mp4

How it works (PDF):
  Google Drive's PDF viewer renders each page as a PNG served from
  `drive.google.com/viewer/img?id=...&page=N`. Playwright opens the preview
  page in a headless browser, intercepts all these image responses, then
  img2pdf stitches them into a proper PDF.

How it works (video):
  yt-dlp finds the internal videoplayback streaming URL that Google uses
  regardless of the download restriction flag.
"""

import asyncio, os, re, sys, subprocess, tempfile


def extract_file_id(arg: str) -> str | None:
    m = re.search(r'/file/d/([A-Za-z0-9_\-]+)', arg)
    if m:
        return m.group(1)
    if re.match(r'^[A-Za-z0-9_\-]{20,}$', arg):
        return arg
    return None


def try_yt_dlp(file_id: str, out_path: str) -> tuple[bool, str | None]:
    """Try yt-dlp — works for video files."""
    url = f"https://drive.google.com/file/d/{file_id}/view"
    print(f"[yt-dlp] Trying {url}")
    r = subprocess.run(
        ["yt-dlp", "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
         "--merge-output-format", "mp4", "-o", out_path, url],
        capture_output=True, text=True, timeout=600
    )
    if r.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 100_000:
        return True, None
    return False, r.stderr[-300:].strip()


async def playwright_pdf(file_id: str, out_path: str) -> tuple[bool, str]:
    """
    Download PDF via Playwright by intercepting viewer/img image responses.
    Drive serves each PDF page as PNG from /viewer/img?id=...&page=N.
    """
    from playwright.async_api import async_playwright
    import img2pdf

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

                # Extract base id + session params for later direct fetches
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
        print(f"[browser] Opening {viewer_url}")
        try:
            await page.goto(viewer_url, wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass
        await asyncio.sleep(4)

        # Scroll to trigger lazy-loaded pages
        for _ in range(30):
            await page.keyboard.press("ArrowDown")
            await asyncio.sleep(0.2)
        await asyncio.sleep(2)

        total = total_pages[0] or (max(page_data.keys(), default=-1) + 1)
        print(f"[viewer] captured {len(page_data)}/{total} pages")

        # Fetch any missing pages via direct request (reuses browser session cookies)
        if base_img_id and total > 0:
            ep = "&".join(extra_params)
            for pn in range(total):
                if pn not in page_data:
                    img_url = (
                        f"https://drive.google.com/viewer/img"
                        f"?id={base_img_id[0]}&{ep}"
                        f"&auditContext=forDisplay&page={pn}&w=1600"
                    )
                    try:
                        resp = await page.request.get(img_url)
                        body = await resp.body()
                        if body and len(body) > 1_000:
                            page_data[pn] = body
                            print(f"[direct] page {pn}: {resp.status} {len(body):,}b")
                    except Exception as e:
                        print(f"[direct] page {pn} error: {e}")

        await browser.close()

    if not page_data:
        return False, "No page images captured from viewer"

    # Stitch into PDF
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
    with open(final_path, "wb") as f:
        f.write(img2pdf.convert(sorted(img_files)))

    for f in img_files:
        try:
            os.remove(f)
        except Exception:
            pass
    try:
        os.rmdir(tmp_dir)
    except Exception:
        pass

    return True, final_path


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    arg = sys.argv[1]
    file_id = extract_file_id(arg)
    if not file_id:
        print(f"ERROR: cannot extract file ID from: {arg}")
        sys.exit(1)

    default_out = os.path.join(os.getcwd(), f"gdrive_{file_id[:12]}")
    out = sys.argv[2] if len(sys.argv) > 2 else default_out
    print(f"File ID : {file_id}")
    print(f"Output  : {out}")

    # 1. Try yt-dlp (video path)
    video_out = out if out.endswith(".mp4") else out + ".mp4"
    ok, err = try_yt_dlp(file_id, video_out)
    if ok:
        size = os.path.getsize(video_out)
        print(f"\nSaved: {video_out} ({size:,} bytes)")
        return

    print(f"[yt-dlp] skipped/failed — trying PDF viewer path")

    # 2. Playwright PDF path
    ok, result = asyncio.run(playwright_pdf(file_id, out))
    if ok:
        size = os.path.getsize(result)
        print(f"\nSaved: {result} ({size:,} bytes)")
    else:
        print(f"\nFailed: {result}")
        sys.exit(1)


if __name__ == "__main__":
    main()
