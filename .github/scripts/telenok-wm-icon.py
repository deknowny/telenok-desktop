#!/usr/bin/env python3
# The window's icon as the window manager gets it (_NET_WM_ICON) → PNG.
# usage: xprop -id <window> -notype 32c _NET_WM_ICON | telenok-wm-icon.py <out.png>
# Writes the largest of the icon's sizes; prints every size found.
import struct
import sys
import zlib


def main():
    text = sys.stdin.read()
    if '=' not in text:
        print('no _NET_WM_ICON on the window')
        return 1
    values = [int(v) for v in text.split('=', 1)[1].replace(',', ' ').split()]
    icons = []
    i = 0
    while i + 2 <= len(values):
        w, h = values[i], values[i + 1]
        if w <= 0 or h <= 0 or i + 2 + w * h > len(values):
            break
        icons.append((w, h, values[i + 2:i + 2 + w * h]))
        i += 2 + w * h
    if not icons:
        print('_NET_WM_ICON is empty')
        return 1
    print('icon sizes: ' + ', '.join(f'{w}x{h}' for w, h, _ in icons))
    w, h, argb = max(icons, key=lambda icon: icon[0] * icon[1])
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        for p in argb[y * w:(y + 1) * w]:
            p &= 0xFFFFFFFF
            rows += bytes(((p >> 16) & 255, (p >> 8) & 255, p & 255, p >> 24))

    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data
                + struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(rows), 9))
           + chunk(b'IEND', b''))
    with open(sys.argv[1], 'wb') as f:
        f.write(png)
    print(f'saved {sys.argv[1]} ({w}x{h})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
