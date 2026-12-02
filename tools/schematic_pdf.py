#!/usr/bin/env python3
"""Export the I/O board schematic for the docs, straight from the KiCad file.

    python3 tools/schematic_pdf.py

Writes
  hardware/io-board/io-board-schematic.pdf        the whole sheet (one page, vector)
  docs/io-extension/io-board-schematic.pdf        print version: the whole sheet, then each of the
                                                  7 sections on an A3 landscape page at 1:1 scale
  docs/io-extension/io-board/schematic/sheetN.png one image per section for the Markdown pages

Needs kicad-cli (KiCad 7 or newer), pdftocairo/pdftoppm (poppler), pypdf and Pillow. The project is
saved by KiCad 10; when only KiCad 7/8 is installed, a temporary copy is converted to the older
syntax first (only how flags like hide/bold are written changes, not the drawing).
"""
import os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCH = os.path.join(ROOT, 'hardware/io-board/io-board.kicad_sch')
OUT_FULL = os.path.join(ROOT, 'hardware/io-board/io-board-schematic.pdf')
OUT_PRINT = os.path.join(ROOT, 'docs/io-extension/io-board-schematic.pdf')
OUT_PNG = os.path.join(ROOT, 'docs/io-extension/io-board/schematic')
TITLE = 'Venus OS mods I/O board rev 0.5 - schematic'

# Section bands (top, bottom) measured on a 1228 px wide render of the sheet; sections 1-7.
BANDS = [(30, 190), (190, 358), (360, 513), (515, 673), (676, 852), (853, 1028), (1028, 1238)]
LEFT, RIGHT = 12, 1190


def to_kicad7(src, dst):
    """Rewrite KiCad 9/10 schematic syntax so KiCad 7 can load it."""
    txt = open(src, encoding='utf-8').read()
    tok = re.compile(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()"]+')

    def parse(it):
        out = []
        for t in it:
            if t == '(':
                out.append(parse(it))
            elif t == ')':
                return out
            else:
                out.append(t)
        return out

    drop = {'exclude_from_sim', 'in_pos_files', 'duplicate_pin_numbers_are_jumpers', 'show_name',
            'do_not_autoplace', 'embedded_fonts', 'embedded_files', 'generator_version'}
    flags = {'hide', 'bold', 'italic'}

    def conv(n):
        kids, hide = [], False
        for c in n[1:]:
            if isinstance(c, list) and c:
                if c[0] in drop:
                    continue
                if c[0] in flags and len(c) == 2 and c[1] in ('yes', 'no'):
                    if c[1] == 'yes':
                        if c[0] == 'hide' and n[0] == 'property':
                            hide = True
                        else:
                            kids.append(c[0])
                    continue
                if c[0] == 'power':
                    c = ['power']
                kids.append(conv(c))
            else:
                kids.append(c)
        if hide:
            for k in kids:
                if isinstance(k, list) and k and k[0] == 'effects':
                    k.append('hide')
                    break
            else:
                kids.append(['effects', 'hide'])
        return [n[0]] + kids

    def emit(n):
        return '(' + ' '.join(emit(c) if isinstance(c, list) else c for c in n) + ')'

    tree = conv(parse(iter(tok.findall(txt)))[0])
    open(dst, 'w', encoding='utf-8').write(emit(tree) + '\n')


def export_pdf(tmp):
    """kicad-cli export of the whole sheet; falls back to the converted copy on older KiCad."""
    out = os.path.join(tmp, 'full.pdf')
    for d in ('hardware/io-board',):
        for f in ('io-board.kicad_pro', 'sym-lib-table', 'io_board.kicad_sym'):
            shutil.copy(os.path.join(ROOT, d, f), tmp)
    shutil.copy(SCH, os.path.join(tmp, 'io-board.kicad_sch'))
    run = lambda: subprocess.run(['kicad-cli', 'sch', 'export', 'pdf', '-o', out, 'io-board.kicad_sch'],
                                 cwd=tmp, capture_output=True, text=True)
    r = run()
    if 'Failed' in r.stdout + r.stderr or not os.path.exists(out):
        to_kicad7(SCH, os.path.join(tmp, 'io-board.kicad_sch'))
        r = run()
    if not os.path.exists(out):
        sys.exit('kicad-cli could not export the schematic:\n' + r.stdout + r.stderr)
    return out


def print_version(full, dst, tmp):
    from pypdf import PdfReader, PdfWriter, Transformation, PageObject
    page = PdfReader(full).pages[0]
    f = float(page.mediabox.width) / 1228.0
    x0, x1, ov = LEFT * f, RIGHT * f, 30
    a3w, a3h, m = 1190.55, 841.89, 28

    def cut(x, y, w, h, name):
        out = os.path.join(tmp, name)
        subprocess.run(['pdftocairo', '-pdf', '-x', str(int(x)), '-y', str(int(y)), '-W', str(int(w)),
                        '-H', str(int(h)), '-paperw', str(int(w)), '-paperh', str(int(h)), full, out],
                       check=True)
        return PdfReader(out).pages[0]

    w = PdfWriter()
    w.add_page(page)
    for i, (a, b) in enumerate(BANDS, 1):
        y, h, half = a * f, (b - a) * f, (x1 - x0) / 2
        left = cut(x0, y, half + ov, h, f'l{i}.pdf')
        right = cut(x0 + half - ov, y, half + ov, h, f'r{i}.pdf')
        pg = PageObject.create_blank_page(width=a3w, height=a3h)
        s = min(1.0, (a3w - 2 * m) / (half + ov), (a3h - 2 * m - 24) / (2 * h))
        pg.merge_transformed_page(left, Transformation().scale(s).translate(m, a3h - m - h * s))
        pg.merge_transformed_page(right, Transformation().scale(s).translate(m, a3h - m - 2 * h * s - 24))
        w.add_page(pg)
    w.add_metadata({'/Title': TITLE})
    w.write(dst)


def pngs(full, tmp):
    from PIL import Image, ImageChops
    subprocess.run(['pdftoppm', '-r', '150', '-png', '-singlefile', full, os.path.join(tmp, 'hi')], check=True)
    im = Image.open(os.path.join(tmp, 'hi.png')).convert('RGB')
    f = im.size[0] / 1228.0
    for i, (a, b) in enumerate(BANDS, 1):
        c = im.crop((int(LEFT * f), int(a * f), int((RIGHT - 5) * f), int(b * f)))
        bg = Image.new('RGB', c.size, c.getpixel((c.size[0] - 2, c.size[1] // 2)))
        box = ImageChops.difference(c, bg).getbbox()
        if box:
            c = c.crop((0, 0, min(c.size[0], box[2] + 30), c.size[1]))
        c.save(os.path.join(OUT_PNG, f'sheet{i}.png'), optimize=True)


def main():
    tmp = tempfile.mkdtemp()
    full = export_pdf(tmp)
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter(clone_from=PdfReader(full))
    w.add_metadata({'/Title': TITLE})
    w.write(OUT_FULL)
    print_version(full, OUT_PRINT, tmp)
    pngs(full, tmp)
    shutil.rmtree(tmp)
    print('written:', os.path.relpath(OUT_FULL, ROOT), os.path.relpath(OUT_PRINT, ROOT),
          os.path.relpath(OUT_PNG, ROOT) + '/sheet1-7.png')


if __name__ == '__main__':
    main()
