#!/usr/bin/env python3
"""Checks the relative links of every Markdown and HTML document in the repository (files and #anchors).

  python3 tools/check_links.py        -> lists broken links, exit code 1 if there are any
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MD_LINK = re.compile(r'!?\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
HTML_LINK = re.compile(r'(?:href|src)="([^"]+)"')


def slug(title):
    """GitHub's anchor for a heading."""
    t = re.sub(r'<[^>]+>|[*`_]', '', title.strip().lower())
    t = re.sub(r'[^\w\- ]', '', t)
    return t.replace(' ', '-')


def anchors(path):
    out = set()
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                m = re.match(r'^#{1,6}\s+(.*)', line)
                if m:
                    out.add(slug(m.group(1)))
                for a in re.findall(r'id="([^"]+)"', line):
                    out.add(a)
    except OSError:
        pass
    return out


def main():
    files = subprocess.run(['git', 'ls-files', '*.md', '*.html'], cwd=ROOT, capture_output=True, text=True).stdout.split()
    files = [f for f in files if not f.startswith('data/shared_drivers/web/')]      # the pages link to the Pi, not files
    bad = []
    for rel in files:
        path = os.path.join(ROOT, rel)
        with open(path, encoding='utf-8') as f:
            text = f.read()
        text = re.sub(r'```.*?```', '', text, flags=re.S)                           # no links inside code blocks
        links = MD_LINK.findall(text) + (HTML_LINK.findall(text) if rel.endswith('.html') else [])
        for link in links:
            if re.match(r'^[a-z]+:', link) or link.startswith('//'):
                continue                                                           # http:, https:, mailto:, data:
            target, _, anchor = link.partition('#')
            dest = os.path.normpath(os.path.join(os.path.dirname(path), target)) if target else path
            if not os.path.exists(dest):
                bad.append('%s: %s (missing)' % (rel, link))
            elif anchor and dest.endswith('.md') and anchor not in anchors(dest):
                bad.append('%s: %s (no such heading)' % (rel, link))
    for b in bad:
        print(b)
    print('%d documents, %d broken links' % (len(files), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
