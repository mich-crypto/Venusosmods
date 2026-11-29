"""
Firmware parts that run on a PC: the I/O board's Truma LIN protocol (firmware/io_board/truma_lin.cpp),
built with g++ against tests/firmware/test_truma_lin.cpp. Skipped where no C++ compiler is installed.
"""

import os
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


class PinPlanTests(unittest.TestCase):
    """pins.h must match the board's netlist (hardware/io-board/tools/parts.py)."""

    def test_pins_match_parts(self):
        import re
        import sys
        sys.path.insert(0, os.path.join(ROOT, 'hardware', 'io-board', 'tools'))
        import parts
        u3 = next(p for p in parts.P if p[0] == 'U3')[4]
        gpio = {net: int(k[3:]) for k, net in u3.items() if k.startswith('@IO')}
        pins = {}
        with open(os.path.join(FW, 'pins.h')) as f:
            for line in f:
                m = re.match(r'#define (PIN_\w+)\s+(\d+)', line)
                if m:
                    pins[m.group(1)] = int(m.group(2))
        expect = {
            'PIN_PRESSURE': 'FRESH_PRESSURE', 'PIN_ONEWIRE': 'FRESH_TEMP', 'PIN_GREY_COMMON': 'GREY_COM_DRV',
            'PIN_VBAT': 'VBAT_SENSE', 'PIN_EBL_ON': 'EBL_ON_DRV', 'PIN_EBL_OFF': 'EBL_OFF_DRV',
            'PIN_EBL_12V': 'EBL_12V_SENSE', 'PIN_EBL_MAINS': 'EBL_MAINS_SENSE',
            'PIN_IN1': 'IN1', 'PIN_IN2': 'IN2', 'PIN_IN3': 'IN3',
            'PIN_OUT1_DRV': 'OUT1_DRV', 'PIN_OUT2_DRV': 'OUT2_DRV', 'PIN_OUT1_SENSE': 'OUT1_SENSE', 'PIN_OUT2_SENSE': 'OUT2_SENSE',
            'PIN_USB_EN': 'USB_PD_EN', 'PIN_SDA': 'SDA', 'PIN_SCL': 'SCL', 'PIN_TILT_INT': 'TILT_INT', 'PIN_EXP_INT': 'EXP_INT_MCU',
            'PIN_LIN_RX': 'LIN_RXD', 'PIN_LIN_TX': 'LIN_TXD', 'PIN_LIN_SLP': 'LIN_SLP', 'PIN_LED': 'LED_DATA', 'PIN_BOOT_BUTTON': 'BOOT',
        }
        for pin, net in expect.items():
            self.assertEqual(pins[pin], gpio[net], '%s should be GPIO%d (%s)' % (pin, gpio[net], net))
        rods = [gpio['GREY_ROD%d' % k] for k in range(1, 5)]
        with open(os.path.join(FW, 'pins.h')) as f:
            self.assertIn('{ %s }' % ', '.join(map(str, rods)), f.read())


if __name__ == '__main__':
    unittest.main()
