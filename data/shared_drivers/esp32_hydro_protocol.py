"""
The command framing between the Pi and the I/O extension (firmware/io_board), over the Wi-Fi network.

esp32_wifi_link.WifiClient sends each frame b'C' + command text as POST /api/cmd?pi=1 and hands the
answer back ended by EOT, the way the old Bluetooth link did; ReplyCollector joins them into replies.
(The Bluetooth broadcast and GATT link were dropped in mods 2.37 / firmware 5.25.)
"""

EOT = b'\x04'


def auth_frames(password, pins=()):
    """The login: the PIN(s) (changes, firmware 5.1+), then the board's Wi-Fi password (readings).
    The board adds them up, so a wrong or old one does no harm; the password comes last."""
    return [b'Cauth ' + p.encode() for p in pins if p] + [b'Cauth ' + password.encode('utf-8')]


def link_commands(password, pins=()):
    """The frames of one check-in: auth, heartbeat, the PIN, info.
    "pin set <PIN>": the board takes it only from someone who knows its current PIN (or while it
    has none), and ignores it when it is the same: so a PIN changed on the Pi reaches the board."""
    frames = auth_frames(password, pins) + [b'Chb']
    if pins and pins[0]:
        frames.append(b'Cpin set ' + pins[0].encode())
    frames.append(b'Cinfo')
    return frames


class ReplyCollector(object):
    """Joins the answers into replies (each ended by EOT)."""

    def __init__(self):
        self.buf = b''
        self.replies = []

    def feed(self, data):
        self.buf += data
        while EOT in self.buf:
            part, self.buf = self.buf.split(EOT, 1)
            self.replies.append(part.decode('utf-8', 'replace'))
        return self.replies
