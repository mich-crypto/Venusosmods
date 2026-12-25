"""Telegram: every message key belongs to a kind on the page, and a kind ticked off is not sent (2.37.4)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'data', 'shared_drivers'))
import notifier  # noqa: E402


class TgKindTests(unittest.TestCase):
    def test_keys_map_to_kinds(self):
        k = notifier.tg_kind
        self.assertEqual(k('security-alarm'), 'alarm')
        self.assertEqual(k('security-auto'), 'arm')
        self.assertEqual(k('alarm-JK BMS-/Alarms/LowVoltage-2'), 'victron')
        self.assertEqual(k('health:rssi:Kitchen'), 'wifi-weak')
        self.assertEqual(k('health-ok:rssi:Kitchen'), 'wifi-weak')       # "back to normal" follows its problem
        self.assertEqual(k('health:dev:gas:Gas bottle'), 'mopeka-silent')
        self.assertEqual(k('health:dev:bms:JK'), 'other-silent')
        self.assertEqual(k('co2-ab12'), 'co2')
        self.assertEqual(k('hw-thermal'), 'hardware')
        self.assertEqual(k('mopeka-battery'), 'mopeka-battery')
        self.assertIsNone(k('something-new'))

    def test_mute(self):
        mute = notifier.parse_mute('wifi-weak, mopeka-silent,nonsense')
        self.assertEqual(mute, {'wifi-weak', 'mopeka-silent'})
        self.assertTrue(notifier.muted('health:rssi:Kitchen', mute))
        self.assertFalse(notifier.muted('security-alarm', mute))
        self.assertFalse(notifier.muted('unknown-key', mute))

    def test_ids_are_unique(self):
        ids = [k[1] for k in notifier.TG_KINDS]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == '__main__':
    unittest.main()
