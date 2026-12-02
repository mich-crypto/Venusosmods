"""
Builds docs/io-extension/io-board-installation.pdf from installation.md (A4, images embedded).

    pip install markdown
    python3 tools/installation_pdf.py

Needs node with Playwright and Chromium (as tools/io_board_drawings.py).
"""
import json
import os
import re
import subprocess

import markdown

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, 'docs', 'io-extension')
SRC = os.path.join(DOCS, 'installation.md')
OUT = os.path.join(DOCS, 'io-board-installation.pdf')
REPO = 'https://github.com/mich-crypto/Venusosmods/blob/master/'

CSS = """
@page { size: A4; margin: 14mm 13mm; }
body { font: 10pt/1.4 'DejaVu Sans', Arial, sans-serif; color: #111; }
h1 { font-size: 18pt; margin: 0 0 6pt; }
h2 { font-size: 14pt; margin: 14pt 0 4pt; border-bottom: 1.5pt solid #e07b00; break-after: avoid; }
h3 { font-size: 11pt; margin: 10pt 0 3pt; break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 8pt; font-size: 8.8pt; break-inside: avoid; }
th, td { border: 0.6pt solid #999; padding: 2pt 4pt; vertical-align: top; text-align: left; }
th { background: #f1f1f1; }
img { max-width: 100%; break-inside: avoid; display: block; margin: 4pt auto; }
code, pre { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.6pt; }
pre { background: #f5f5f5; padding: 4pt 6pt; break-inside: avoid; }
a { color: #0a4fa0; text-decoration: none; }
hr { border: 0; break-after: page; }
"""


def main():
    text = open(SRC, encoding='utf-8').read()
    text = re.sub(r'^Printable version:.*?\n', '', text, flags=re.M)   # the PDF itself
    html = markdown.markdown(text, extensions=['tables', 'fenced_code'])

    def link(m):
        href = m.group(1)
        if href.startswith(('http', '#')):
            return m.group(0)
        path = os.path.relpath(os.path.normpath(os.path.join(DOCS, href.split('#')[0])), ROOT)
        frag = '#' + href.split('#')[1] if '#' in href else ''
        return 'href="%s%s%s"' % (REPO, path, frag)
    html = re.sub(r'href="([^"]+)"', link, html)
    page = '<!doctype html><meta charset="utf-8"><style>%s</style><body>%s</body>' % (CSS, html)
    tmp = os.path.join(DOCS, '_installation_tmp.html')
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(page)
    js = ("const {chromium}=require('playwright');(async()=>{const a=JSON.parse(process.argv[1]);"
          "const b=await chromium.launch();const p=await b.newPage();await p.goto('file://'+a.html);"
          "await p.waitForLoadState('networkidle');await p.pdf({path:a.pdf,format:'A4',printBackground:true,"
          "margin:{top:'14mm',bottom:'14mm',left:'13mm',right:'13mm'}});await b.close()})()")
    try:
        subprocess.run(['node', '-e', js, json.dumps({'html': tmp, 'pdf': OUT})], check=True, timeout=120)
    finally:
        os.remove(tmp)
    print('wrote', os.path.relpath(OUT, ROOT))


if __name__ == '__main__':
    main()
