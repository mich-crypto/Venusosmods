#!/usr/bin/env python3
"""web/page.html -> microsensor/web_page.h (the page as one PROGMEM string). Run after editing the page."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(HERE, '..', 'web', 'page.html')
dst = os.path.join(HERE, '..', 'microsensor', 'web_page.h')
html = open(src, encoding='utf-8').read()
if ')rawliteral"' in html:
    sys.exit('page.html must not contain )rawliteral"')
with open(dst, 'w', encoding='utf-8') as f:
    f.write('// Generated from firmware/web/page.html by firmware/tools/embed_page.py: edit the HTML, not this file.\n')
    f.write('#pragma once\n#include <Arduino.h>\n\nstatic const char PAGE[] PROGMEM = R"rawliteral(')
    f.write(html)
    f.write(')rawliteral";\n')
print('%s: %d bytes' % (os.path.relpath(dst), len(html.encode('utf-8'))))
