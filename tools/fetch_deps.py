#!/usr/bin/env python3
"""
Downloads official pre-built dependencies needed for local PoE2 Thai extraction & font rendering:
  1. zao/ooz (bun_extract_file.exe, libbun.dll, libooz.dll) -> PathOfBuilding-PoE2/src/Export/ggpk/
  2. Noto Sans Thai (Regular & Bold TTF) -> PathOfBuilding-PoE2/runtime/SimpleGraphic/Fonts/
"""

import json
import sys
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

POB_DIR = Path(__file__).resolve().parent.parent
GGPK_DIR = POB_DIR / "src" / "Export" / "ggpk"
FONTS_DIR = POB_DIR / "runtime" / "SimpleGraphic" / "Fonts"

HEADERS = {"User-Agent": "PoB2-Thai-Setup/1.0"}


def download_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def fetch_ooz() -> None:
    GGPK_DIR.mkdir(parents=True, exist_ok=True)
    if (GGPK_DIR / "bun_extract_file.exe").exists():
        print("[SKIP] bun_extract_file.exe already exists.")
        return

    print("[INFO] Querying latest zao/ooz release from GitHub...")
    rel = json.loads(download_bytes("https://api.github.com/repos/zao/ooz/releases/latest").decode("utf-8"))
    zip_url = None
    for asset in rel.get("assets", []):
        name = asset.get("name", "").lower()
        if name.endswith(".zip") and ("win" in name or "x64" in name or "bun" in name):
            zip_url = asset["browser_download_url"]
            break
    if not zip_url:
        raise RuntimeError(f"No Windows zip asset found in zao/ooz release {rel.get('tag_name')}")

    print(f"[INFO] Downloading {zip_url} ...")
    zdata = download_bytes(zip_url)
    extracted = []
    with zipfile.ZipFile(BytesIO(zdata)) as zf:
        for member in zf.namelist():
            base = Path(member).name
            if base.lower() in ("bun_extract_file.exe", "libbun.dll", "libooz.dll", "ooz.dll"):
                target = GGPK_DIR / base
                target.write_bytes(zf.read(member))
                extracted.append(base)
    print(f"[DONE] Extracted to {GGPK_DIR}: {', '.join(extracted)}")


def fetch_noto_thai() -> None:
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    targets = {
        "NotoSansThai-Regular.ttf": [
            "https://github.com/notofonts/thai/raw/main/fonts/NotoSansThai/hinted/ttf/NotoSansThai-Regular.ttf",
            "https://github.com/notofonts/noto-fonts/raw/main/hinted/ttf/NotoSansThai/NotoSansThai-Regular.ttf",
        ],
        "NotoSansThai-Bold.ttf": [
            "https://github.com/notofonts/thai/raw/main/fonts/NotoSansThai/hinted/ttf/NotoSansThai-Bold.ttf",
            "https://github.com/notofonts/noto-fonts/raw/main/hinted/ttf/NotoSansThai/NotoSansThai-Bold.ttf",
        ],
    }
    for fname, urls in targets.items():
        dest = FONTS_DIR / fname
        if dest.exists() and dest.stat().st_size > 10000:
            print(f"[SKIP] {fname} already exists.")
            continue
        ok = False
        for url in urls:
            try:
                print(f"[INFO] Downloading {fname} from {url} ...")
                data = download_bytes(url)
                if len(data) > 10000:
                    dest.write_bytes(data)
                    print(f"[DONE] Saved {dest} ({len(data):,} bytes)")
                    ok = True
                    break
            except Exception as exc:
                print(f"[WARN] Failed {url}: {exc}")
        if not ok:
            print(f"[WARN] Could not download {fname}; DirectWrite will fallback to Windows Leelawadee UI.")


def main() -> int:
    fetch_ooz()
    fetch_noto_thai()
    return 0


if __name__ == "__main__":
    sys.exit(main())
