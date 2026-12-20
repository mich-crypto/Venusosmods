"""
Firmware parts that run on a PC: the I/O board's Truma LIN protocol (firmware/io_board/truma_lin.cpp),
built with g++ against tests/firmware/test_truma_lin.cpp. Skipped where no C++ compiler is installed.
"""

import os
import sys
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
FW = os.path.join(ROOT, 'firmware', 'io_board')


@unittest.skipUnless(shutil.which('g++'), 'g++ not installed')
class TrumaLinTests(unittest.TestCase):
    def test_truma_lin(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, 'test_truma_lin')
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', FW,
                            os.path.join(HERE, 'firmware', 'test_truma_lin.cpp'), os.path.join(FW, 'truma_lin.cpp'),
                            '-o', exe], check=True)
            r = subprocess.run([exe], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class WifiBackupTests(unittest.TestCase):
    """The backup network (phone hotspot) logic, shared by the I/O board and the micro sensor."""

    def test_same_file_in_both_firmwares(self):
        with open(os.path.join(FW, 'wifi_backup.h')) as a, \
                open(os.path.join(ROOT, 'firmware', 'microsensor', 'microsensor', 'wifi_backup.h')) as b:
            self.assertEqual(a.read(), b.read())

    @unittest.skipUnless(shutil.which('g++'), 'g++ not installed')
    def test_wifi_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, 'test_wifi_backup')
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', FW,
                            os.path.join(HERE, 'firmware', 'test_wifi_backup.cpp'), '-o', exe], check=True)
            r = subprocess.run([exe], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    @unittest.skipUnless(shutil.which('g++'), 'g++ not installed')
    def test_fluid_logic(self):
        """Two-way outputs don't flip back on a repeated command; change notices are rate-limited (5.19)."""
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, 'test_fluid_logic')
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', FW,
                            os.path.join(HERE, 'firmware', 'test_fluid_logic.cpp'), '-o', exe], check=True)
            r = subprocess.run([exe], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_served_page_is_up_to_date(self):
        """The board serves web_page_gz.h: it must be web_page.h compressed (python3 tools/gzip_page.py)."""
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import gzip_page
        with open(os.path.join(FW, 'web_page.h'), encoding='utf-8') as f:
            want = gzip_page.header_text(gzip_page.page_html(f.read()))
        with open(os.path.join(FW, 'web_page_gz.h'), encoding='utf-8') as f:
            self.assertEqual(f.read(), want, 'run python3 tools/gzip_page.py')

    @unittest.skipUnless(shutil.which('g++'), 'g++ not installed')
    def test_wifi_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, 'test_wifi_reason')
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', FW,
                            os.path.join(HERE, 'firmware', 'test_wifi_reason.cpp'), '-o', exe], check=True)
            r = subprocess.run([exe], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


def _block(text, start):
    """The balanced (...) expression of a KiCad file that starts at index start."""
    depth = 0
    for i in range(start, len(text)):
        if text[i] == '(':
            depth += 1
        elif text[i] == ')':
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError('unbalanced')


def board_gpio_nets():
    """{net name: GPIO number} of the ESP32 (U3) on the I/O board, read from the KiCad project:
    pad -> net from io-board.kicad_pcb, pad -> pin name (IO4, ...) from the symbol in io-board.kicad_sch."""
    import re
    hw = os.path.join(ROOT, 'hardware', 'io-board')
    with open(os.path.join(hw, 'io-board.kicad_pcb')) as f:
        pcb = f.read()
    fp = _block(pcb, pcb.rfind('(footprint', 0, pcb.index('"Reference" "U3"')))
    pad_net = {}
    for m in re.finditer(r'\(pad "(\w+)"', fp):
        pad = _block(fp, m.start())
        n = re.search(r'\(net (?:\d+ )?"([^"]*)"\)', pad)
        if n:
            pad_net[m.group(1)] = n.group(1)
    with open(os.path.join(hw, 'io-board.kicad_sch')) as f:
        sch = f.read()
    libs = _block(sch, sch.index('(lib_symbols'))
    sym = _block(libs, libs.rfind('(symbol "', 0, libs.index('ESP32-S3-WROOM-1')))
    names = {num: name for name, num in re.findall(r'\(name "([^"]*)".*?\(number "([^"]*)"', sym, re.S)}
    return {net: int(names[pad][2:]) for pad, net in pad_net.items() if names.get(pad, '').startswith('IO')}


class PinPlanTests(unittest.TestCase):
    """pins.h must match the board as drawn in KiCad (hardware/io-board, rev 0.5)."""

    def test_pins_match_board(self):
        import re
        gpio = board_gpio_nets()
        pins = {}
        with open(os.path.join(FW, 'pins.h')) as f:
            text = f.read()
        board = text[:text.index('#else')]          # the I/O board half, not the dev board half
        for m in re.finditer(r'#define (PIN_\w+)\s+(\d+)', board):
            pins[m.group(1)] = int(m.group(2))
        expect = {
            'PIN_PRESSURE': 'FRESH_PRESSURE', 'PIN_ONEWIRE': 'FRESH_TEMP', 'PIN_GREY_COMMON': 'GREY_COM_DRV',
            'PIN_VBAT': 'VBAT_SENSE', 'PIN_EBL_ON': 'EBL_ON_DRV', 'PIN_EBL_OFF': 'EBL_OFF_DRV',
            'PIN_EBL_12V': 'EBL_12V_SENSE', 'PIN_EBL_MAINS': 'EBL_MAINS_SENSE',
            'PIN_IN1': 'IN1', 'PIN_IN2': 'IN2', 'PIN_IN3': 'IN3',
            'PIN_OUT1_DRV': 'OUT1_DRV', 'PIN_OUT2_DRV': 'OUT2_DRV', 'PIN_OUT1_SENSE': 'OUT1_SENSE', 'PIN_OUT2_SENSE': 'OUT2_SENSE',
            'PIN_USB_EN': 'USB_PD_EN', 'PIN_SDA': 'SDA', 'PIN_SCL': 'SCL', 'PIN_TILT_INT': 'TILT_INT', 'PIN_USB_VSENSE': 'PD_VBUS_SENSE',
            'PIN_LIN_RX': 'LIN_RXD', 'PIN_LIN_TX': 'LIN_TXD', 'PIN_LIN_SLP': 'LIN_SLP', 'PIN_LED': 'LED_DATA', 'PIN_BOOT_BUTTON': 'BOOT',
        }
        for pin, net in expect.items():
            self.assertEqual(pins[pin], gpio[net], '%s should be GPIO%d (%s)' % (pin, gpio[net], net))
        self.assertNotIn('PIN_EXP_INT', text)          # the RJ45 expansion port was removed in rev 0.5
        rods = [gpio['GREY_ROD%d' % k] for k in range(1, 5)]
        self.assertIn('{ %s }' % ', '.join(map(str, rods)), board)


if __name__ == '__main__':
    unittest.main()
