#!/usr/bin/env python3
"""Regenerate the embedded ASCII Roboto atlas (Pillow + ttf-roboto)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
source = Path('/usr/share/fonts/TTF/Roboto-Regular.ttf')
out = ['/* Generated from Roboto, SIL OFL 1.1; see licenses/Roboto-OFL.txt. */',
       'typedef struct { unsigned offset; unsigned short width, advance; } Glyph;',
       'typedef struct { unsigned height; const Glyph *glyphs; const unsigned char *pixels; } Font;']
for size in (16, 22, 38):
    font = ImageFont.truetype(str(source), size)
    height = size + 8
    glyphs, pixels = [], []
    for code in range(32, 127):
        ch = chr(code)
        advance = round(font.getlength(ch))
        width = max(advance + 3, font.getbbox(ch)[2] + 2)
        img = Image.new('L', (width, height))
        ImageDraw.Draw(img).text((1, 0), ch, font=font, fill=255)
        glyphs.append((len(pixels), width, advance))
        pixels.extend(img.tobytes())
    out.append(f'static const Glyph glyphs_{size}[] = {{')
    out.extend('    {%d,%d,%d},' % g for g in glyphs)
    out.append('};')
    out.append(f'static const unsigned char pixels_{size}[] = {{')
    out.extend('    ' + ','.join(map(str, pixels[i:i+40])) + ',' for i in range(0, len(pixels), 40))
    out.append('};')
    out.append(f'static const Font font_{size} = {{{height}, glyphs_{size}, pixels_{size}}};')
(root / 'firmware/font.h').write_text('\n'.join(out) + '\n')
