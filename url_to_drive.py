#!/usr/bin/env python3
"""
url_to_drive.py — Copy any URL directly into Google Drive
==========================================================
Google's servers fetch the URL and write it to your Drive.
Nothing passes through your machine — zero local download/upload.

Setup (one-time):
  1. Open https://script.google.com → New project
  2. Paste the contents of appsscript/Code.gs → save
  3. Deploy → New deployment → Web App
       Execute as: Me
       Who has access: Anyone
  4. Copy the /exec URL and set it:
       export GDRIVE_SCRIPT_URL="https://script.google.com/macros/s/AKfyc.../exec"
     Or pass it with --script-url on the command line.

Usage:
  python3 url_to_drive.py <url> [options]

Options:
  --folder FOLDER_ID_OR_NAME   Drive folder (ID, name, or omit for root)
  --filename NAME              Override the filename saved in Drive
  --script-url URL             Apps Script /exec URL (overrides env var)

Examples:
  python3 url_to_drive.py https://example.com/report.pdf
  python3 url_to_drive.py https://example.com/data.zip --folder MyFolder
  python3 url_to_drive.py https://cdn.example.com/video.mp4 --filename myvideo.mp4
"""

import argparse
import json
import os
import sys
import urllib.request
import urllib.error


SCRIPT_URL_ENV = "GDRIVE_SCRIPT_URL"


def call_script(script_url: str, url: str, folder: str, filename: str) -> dict:
    payload = {"url": url}
    if folder:
        payload["folder"] = folder
    if filename:
        payload["filename"] = filename

    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        script_url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = resp.read()
    except urllib.error.HTTPError as e:
        body = e.read()
    except urllib.error.URLError as e:
        print(f"ERROR: cannot reach script: {e.reason}", file=sys.stderr)
        sys.exit(1)

    try:
        return json.loads(body)
    except json.JSONDecodeError:
        print(f"ERROR: unexpected response:\n{body[:500]}", file=sys.stderr)
        sys.exit(1)


def main():
    p = argparse.ArgumentParser(
        description="Copy a URL directly into Google Drive (server-to-server, no local download)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("url", help="URL to copy into Drive")
    p.add_argument("--folder", default="", help="Drive folder ID or name (default: root)")
    p.add_argument("--filename", default="", help="Filename to use in Drive")
    p.add_argument("--script-url", default="", help="Apps Script /exec URL (or set GDRIVE_SCRIPT_URL)")
    args = p.parse_args()

    script_url = args.script_url or os.environ.get(SCRIPT_URL_ENV, "")
    if not script_url:
        print(
            "ERROR: Apps Script URL not set.\n"
            "  Set GDRIVE_SCRIPT_URL environment variable, or pass --script-url.\n"
            "  See the setup instructions in appsscript/Code.gs.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"URL    : {args.url}")
    print(f"Folder : {args.folder or '(root)'}")
    if args.filename:
        print(f"Name   : {args.filename}")
    print("Sending to Google Apps Script...")

    result = call_script(script_url, args.url, args.folder, args.filename)

    if not result.get("ok"):
        print(f"\nFAILED: {result.get('error', 'unknown error')}", file=sys.stderr)
        sys.exit(1)

    size_kb = result.get("size", 0) / 1024
    print(f"\nSaved to Drive:")
    print(f"  Name   : {result['name']}")
    print(f"  Folder : {result.get('folder', '—')}")
    print(f"  Size   : {size_kb:,.1f} KB")
    print(f"  URL    : {result.get('url', '—')}")
    print(f"  ID     : {result['id']}")


if __name__ == "__main__":
    main()
