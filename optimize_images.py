#!/usr/bin/env python3
"""
CyberGuide image optimizer
--------------------------
Run this from your website folder (the one that contains index.html and the
"images" folder):

    pip install Pillow
    python optimize_images.py

What it does
  1. Copies your originals to a "_originals" folder (nothing is lost).
  2. Resizes any image wider than MAX_WIDTH and saves it as a WebP file.
  3. Updates every .html file: points each <img> at the new .webp file and adds
     the real width and height attributes (fixes Lighthouse's
     "Image elements do not have explicit width and height").
  4. Prints a before / after size report for your write-up.

Run it only once. Re-running is safe (already converted images are skipped).
Open the site afterwards and check every page before you commit.
"""

import re
import shutil
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    sys.exit("Pillow is not installed. Run:  pip install Pillow")

MAX_WIDTH = 1400        # pixels; ~2x the largest size any image is shown at
WEBP_QUALITY = 80       # 75-85 is a good range
IMAGE_DIR = Path("images")
BACKUP_DIR = Path("_originals")
SOURCE_EXTS = {".png", ".jpg", ".jpeg"}

if not IMAGE_DIR.is_dir():
    sys.exit('Cannot find an "images" folder here. Run this from your site folder.')

BACKUP_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------- images
converted = {}   # "images/phishing1.png" -> ("images/phishing1.webp", w, h)
report = []

for src in sorted(IMAGE_DIR.iterdir()):
    if src.suffix.lower() not in SOURCE_EXTS:
        continue

    before = src.stat().st_size
    shutil.copy2(src, BACKUP_DIR / src.name)

    with Image.open(src) as img:
        img.load()
        if img.width > MAX_WIDTH:
            new_h = round(img.height * MAX_WIDTH / img.width)
            img = img.resize((MAX_WIDTH, new_h), Image.LANCZOS)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")

        dest = src.with_suffix(".webp")
        img.save(dest, "WEBP", quality=WEBP_QUALITY, method=6)
        width, height = img.size

    after = dest.stat().st_size
    src.unlink()   # original is safe in _originals; keep images/ lean

    # Match however the HTML spells the file name (any capitalization)
    converted[src.name.lower()] = (dest.name, width, height)
    report.append((src.name, before, after, width, height))

# ------------------------------------------------------------------ html
IMG_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE | re.DOTALL)
SRC_ATTR = re.compile(r'(\bsrc\s*=\s*)(["\'])(.*?)\2', re.IGNORECASE | re.DOTALL)


def fix_tag(match):
    tag = match.group(0)
    src_match = SRC_ATTR.search(tag)
    if not src_match:
        return tag

    path = src_match.group(3)
    name = path.split("/")[-1]
    info = converted.get(name.lower())
    if not info:
        return tag

    new_name, width, height = info
    new_path = path[: len(path) - len(name)] + new_name
    tag = SRC_ATTR.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{new_path}{m.group(2)}", tag, count=1
    )

    additions = ""
    if not re.search(r"\swidth\s*=", tag, re.IGNORECASE):
        additions += f' width="{width}"'
    if not re.search(r"\sheight\s*=", tag, re.IGNORECASE):
        additions += f' height="{height}"'

    if additions:
        # insert just before the closing ">" (or "/>")
        tag = re.sub(r"\s*(/?>)\s*$", lambda m: additions + "\n" + m.group(1) if "\n" in tag
                     else additions + m.group(1), tag)
    return tag


html_changed = 0
for page in sorted(Path(".").glob("*.html")):
    original = page.read_text(encoding="utf-8")
    updated = IMG_TAG.sub(fix_tag, original)
    if updated != original:
        shutil.copy2(page, BACKUP_DIR / (page.name + ".bak"))
        page.write_text(updated, encoding="utf-8")
        html_changed += 1
        print(f"updated {page.name}")

# ---------------------------------------------------------------- report
print("\nImage             before      after     size")
total_b = total_a = 0
for name, b, a, w, h in report:
    total_b += b
    total_a += a
    print(f"{name:<18}{b/1024:>7.0f} KB {a/1024:>7.0f} KB   {w}x{h}")
print("-" * 52)
print(f"{'TOTAL':<18}{total_b/1024:>7.0f} KB {total_a/1024:>7.0f} KB")
if total_b:
    print(f"Saved {100 - 100 * total_a / total_b:.0f}% across {len(report)} images; "
          f"{html_changed} HTML files updated.")
print('\nOriginals and old HTML are in "_originals". Don\'t upload that folder.')
