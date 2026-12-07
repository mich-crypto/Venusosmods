"""
The pure helpers of routes_system.py (Overview › System: the Pi's load, memory and storage).
"""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import routes_system as rs  # noqa: E402


class Helpers(unittest.TestCase):
    def test_meminfo(self):
        text = 'MemTotal:         967712 kB\nMemFree:          100000 kB\nMemAvailable:     648000 kB\n'
        self.assertEqual(rs.parse_meminfo(text), {'total_mb': 945, 'used_mb': 312})
        self.assertEqual(rs.parse_meminfo('MemTotal: 2048 kB\nMemFree: 1024 kB\n')['used_mb'], 1)
        self.assertIsNone(rs.parse_meminfo(''))

    def test_cpu(self):
        a = rs.cpu_sample('cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 1 2 3 4\n')
        b = rs.cpu_sample('cpu  150 0 150 750 150 0 0 0 0 0\n')
        self.assertEqual(a, (800, 1000))
        self.assertEqual(rs.cpu_percent(a, b), 50)
        self.assertIsNone(rs.cpu_percent(None, b))
        self.assertIsNone(rs.cpu_percent(b, b))
        self.assertIsNone(rs.cpu_sample('nothing'))

    def test_loadavg_and_disk(self):
        self.assertEqual(rs.parse_loadavg('0.41 0.30 0.22 1/123 4567'), 0.41)
        self.assertIsNone(rs.parse_loadavg(''))
        st = types.SimpleNamespace(f_blocks=1000, f_frsize=4194304, f_bavail=600)
        self.assertEqual(rs.disk_usage(st), {'total_mb': 4000, 'used_mb': 1600})


if __name__ == '__main__':
    unittest.main()
