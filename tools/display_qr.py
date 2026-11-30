#!/usr/bin/env python3
"""
The QR code that sets a factory-reset Android phone up as a Van Display (device owner), like Victron's GX display app.

  python3 tools/display_qr.py --cert cert.der --url https://.../VanDisplay-1.0.0.apk --json provisioning.json [--png qr.png]

cert.der: the signing certificate (keytool -exportcert). Android checks the downloaded app against its SHA-256.
--apk: the app file, to check it really is signed with that certificate (needs apksigner, optional).
"""
import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import sys

PACKAGE = 'io.github.michcrypto.vandisplay'


def checksum(cert_der):
    """SHA-256 of the certificate, base64url without padding: what PROVISIONING_..._SIGNATURE_CHECKSUM wants."""
    return base64.urlsafe_b64encode(hashlib.sha256(cert_der).digest()).decode().rstrip('=')


def provisioning(url, cert_der):
    return {
        'android.app.extra.PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME': PACKAGE + '/' + PACKAGE + '.AdminReceiver',
        'android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION': url,
        'android.app.extra.PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM': checksum(cert_der),
        'android.app.extra.PROVISIONING_LEAVE_ALL_SYSTEM_APPS_ENABLED': True,
        'android.app.extra.PROVISIONING_SKIP_ENCRYPTION': True,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cert', required=True)
    ap.add_argument('--url', required=True)
    ap.add_argument('--json', required=True)
    ap.add_argument('--png')
    ap.add_argument('--apk')
    a = ap.parse_args()
    with open(a.cert, 'rb') as f:
        cert = f.read()
    if a.apk and shutil.which('apksigner'):
        out = subprocess.run(['apksigner', 'verify', '--print-certs', a.apk], capture_output=True, text=True).stdout
        if hashlib.sha256(cert).hexdigest() not in out.replace(':', '').lower():
            sys.exit('the app is not signed with this certificate')
    data = provisioning(a.url, cert)
    with open(a.json, 'w') as f:
        json.dump(data, f, indent=1)
    if a.png:
        import qrcode                                   # pip install qrcode[pil]
        qrcode.make(json.dumps(data, separators=(',', ':')), border=4, box_size=8).save(a.png)
    print(json.dumps(data, indent=1))


if __name__ == '__main__':
    main()
