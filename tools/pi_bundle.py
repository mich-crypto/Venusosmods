#!/usr/bin/env python3
"""Write dist/pi.tar.gz: only what the Pi installs (data/), about 0.4 MB.

update.sh and get.sh download this file instead of the whole repository archive (24 MB and growing: firmware
images, hardware files, the Android app), so an update over a weak van connection takes seconds, not minutes.
They fetch it at the exact commit (raw.githubusercontent.com/<owner>/<repo>/<sha>/dist/pi.tar.gz), so it is never
older than the version they record. Run after every change in data/; tests/test_install.py checks it is up to date.

    python3 tools/pi_bundle.py
"""
import gzip
import io
import os
import subprocess
import tarfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
DST = os.path.join(ROOT, 'dist', 'pi.tar.gz')


def tracked():
    """[(path, mode)] of every file in data/ that git tracks, sorted."""
    out = subprocess.run(['git', 'ls-files', '-s', 'data'], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    files = []
    for line in out.splitlines():
        meta, path = line.split('\t', 1)
        mode = 0o755 if meta.split()[0] == '100755' else 0o644
        files.append((path, mode))
    return sorted(files)


def contents():
    """{path: (mode, bytes)} as the bundle must hold them (the working tree's files)."""
    out = {}
    for path, mode in tracked():
        with open(os.path.join(ROOT, path), 'rb') as f:
            out[path] = (mode, f.read())
    return out


def build():
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for path, (mode, data) in sorted(contents().items()):
            info = tarfile.TarInfo(path)
            info.size, info.mode, info.mtime = len(data), mode, 0
            info.uname = info.gname = 'root'
            tar.addfile(info, io.BytesIO(data))
    return gzip.compress(raw.getvalue(), compresslevel=9, mtime=0)


def read_bundle(path=DST):
    """{path: (mode, bytes)} of an existing bundle."""
    out = {}
    with tarfile.open(path, 'r:gz') as tar:
        for m in tar.getmembers():
            if m.isfile():
                out[m.name] = (m.mode & 0o777, tar.extractfile(m).read())
    return out


if __name__ == '__main__':
    os.makedirs(os.path.dirname(DST), exist_ok=True)
    data = build()
    with open(DST, 'wb') as f:
        f.write(data)
    print('%s: %d files, %d bytes' % (os.path.relpath(DST, ROOT), len(tracked()), len(data)))
