#!/usr/bin/env python3
"""
Replaces every app icon of the iOS port from one 1024x1024 PNG.

usage: make_app_icons.py <source-1024.png> [repo dir]

The script keeps the existing file names and writes square PNGs (no alpha):
  ios/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png   (asset catalog)
  ios/icons/AppIcon60x60@2x.png                              120x120
  ios/icons/AppIcon60x60@3x.png                              180x180
  ios/icons/AppIcon76x76@2x~ipad.png                         152x152
  ios/icons/AppIcon83.5x83.5@2x~ipad.png                     167x167

The source must be a square 1024x1024 PNG. On macOS the built-in `sips` tool
is used, so Pillow is optional. On other systems Pillow is required
(`pip install pillow`).
"""
import os
import shutil
import subprocess
import sys

TARGETS = [
    ('ios/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png', 1024),
    ('ios/icons/AppIcon60x60@2x.png', 120),
    ('ios/icons/AppIcon60x60@3x.png', 180),
    ('ios/icons/AppIcon76x76@2x~ipad.png', 152),
    ('ios/icons/AppIcon83.5x83.5@2x~ipad.png', 167),
]


def resize_sips(src, dst, size):
    shutil.copyfile(src, dst)
    subprocess.run(['sips', '-z', str(size), str(size), dst],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def resize_pillow(src, dst, size):
    from PIL import Image
    im = Image.open(src)
    if im.mode in ('RGBA', 'LA', 'P'):
        # app icons must be opaque
        im = im.convert('RGBA')
        bg = Image.new('RGBA', im.size, (0, 0, 0, 255))
        im = Image.alpha_composite(bg, im)
    im = im.convert('RGB')
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    im.save(dst, 'PNG', optimize=True)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    source = os.path.abspath(sys.argv[1])
    repo = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    if not os.path.isfile(source):
        sys.exit(f'ERROR: source icon not found: {source}')

    use_sips = shutil.which('sips') is not None
    if not use_sips:
        try:
            import PIL  # noqa: F401
        except ImportError:
            sys.exit('ERROR: need macOS sips or Pillow (pip install pillow)')

    for rel, size in TARGETS:
        dst = os.path.join(repo, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if use_sips:
            resize_sips(source, dst, size)
        else:
            resize_pillow(source, dst, size)
        print(f'[ok] {rel} ({size}x{size})')

    print('App icons updated. Rebuild with scripts/build.sh device.')


if __name__ == '__main__':
    main()
