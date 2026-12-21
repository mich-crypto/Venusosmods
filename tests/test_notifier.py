import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'data', 'shared_drivers'))

import notifier  # noqa: E402


class Sink(object):
    def __init__(self):
        self.t = 0
        self.sent = []

    def clock(self):
        return self.t

    def send(self, key, text, cooldown):
        self.sent.append(text)
        return True

    def make(self, **cfg):
        return notifier.Notifier(cfg, self.send, clock=self.clock)


def bat(soc):
    return {'batteries': [{'name': 'JK BMS', 'soc': soc}]}


class BatteryTests(unittest.TestCase):
    def test_off_by_default(self):
        s = Sink()
        s.make().check(bat(3))
        self.assertEqual(s.sent, [])

    def test_warning_then_alarm_then_quiet_until_recovered(self):
        s = Sink()
        n = s.make(alert_battery='yes')
        for soc in (60, 25, 21):
            n.check(bat(soc))
        self.assertEqual(s.sent, [])
        n.check(bat(19))
        self.assertEqual(len(s.sent), 1)
        self.assertIn('getting low', s.sent[0])
        n.check(bat(18))
        self.assertEqual(len(s.sent), 1)                       # still the same level: quiet
        n.check(bat(9))
        self.assertEqual(len(s.sent), 2)
        self.assertIn('almost empty', s.sent[1])
        s.t += 3600
        n.check(bat(8))
        self.assertEqual(len(s.sent), 2)
        s.t += 3 * 3600
        n.check(bat(8))
        self.assertEqual(len(s.sent), 3)                       # a battery that stays empty is repeated
        n.check(bat(22))                                       # within 5 % of the limit: not recovered yet
        n.check(bat(19))
        self.assertEqual(len(s.sent), 3)
        n.check(bat(40))
        n.check(bat(15))
        self.assertEqual(len(s.sent), 4)                       # and a new dip is reported again

    def test_custom_thresholds_and_switch(self):
        s = Sink()
        n = s.make(alert_battery='yes', battery_warn_pct='50', battery_alarm_pct='30')
        n.check(bat(45))
        self.assertIn('getting low', s.sent[-1])
        n = s.make(alert_battery='no')
        s.sent[:] = []
        n.check(bat(3))
        self.assertEqual(s.sent, [])


class AlarmTests(unittest.TestCase):
    def alarm(self, value, path='/Alarms/LowVoltage'):
        return {'alarms': [{'device': 'JK BMS', 'path': path, 'value': value}] if value is not None else []}

    def test_confirmed_then_cleared(self):
        s = Sink()
        n = s.make()
        n.check(self.alarm(1))
        self.assertEqual(s.sent, [])                           # one look is a blip
        n.check(self.alarm(1))
        self.assertEqual(s.sent, ['🟠 JK BMS: Low voltage (warning)'])
        n.check(self.alarm(1))
        self.assertEqual(len(s.sent), 1)
        n.check(self.alarm(2))
        self.assertEqual(s.sent[-1], '🔴 JK BMS: Low voltage (alarm)')
        n.check(self.alarm(None))
        self.assertEqual(len(s.sent), 2)                       # not yet: it must stay away for a while
        self.assertEqual(n.view()['active_alarms'], [])
        s.t += notifier.ALARM_QUIET_S
        n.check(self.alarm(None))
        self.assertIn('back to normal', s.sent[-1])
        self.assertEqual(len(s.sent), 3)

    def test_flapping_alarm_is_one_message_and_one_all_clear(self):
        # the I/O board's "Van moving" went on and off every few minutes: one message, one all-clear
        s = Sink()
        last = {}

        def send(key, text, cooldown):                         # like the Telegram queue: a cooldown per key
            if cooldown and s.t - last.get(key, -1e9) < cooldown:
                return False
            last[key] = s.t
            s.sent.append(text)
            return True
        n = notifier.Notifier({}, send, clock=s.clock)
        for _ in range(4):
            n.check(self.alarm(2))
            n.check(self.alarm(2))
            s.t += 60
            n.check(self.alarm(None))
            s.t += 120
        self.assertEqual(s.sent, ['🔴 JK BMS: Low voltage (alarm)'])
        s.t += notifier.ALARM_QUIET_S
        n.check(self.alarm(None))
        self.assertIn('back to normal', s.sent[-1])
        n.check(self.alarm(2))                                  # again soon after (or after a restart): quiet
        n.check(self.alarm(2))
        self.assertEqual(len(s.sent), 2)

    def test_a_blip_is_never_reported(self):
        s = Sink()
        n = s.make()
        n.check(self.alarm(2))
        n.check(self.alarm(None))
        self.assertEqual(s.sent, [])

    def test_switch_off(self):
        s = Sink()
        n = s.make(alert_alarms='no')
        n.check(self.alarm(2))
        n.check(self.alarm(2))
        self.assertEqual(s.sent, [])

    def test_pretty(self):
        self.assertEqual(notifier.pretty('/Alarms/HighChargeCurrent'), 'High charge current')
        self.assertEqual(notifier.pretty('/Alarm'), 'Alarm')


class GeofenceAndOrionMovedToTheAlarmTests(unittest.TestCase):
    """Since 2.16.0 the geofence and the Orion XS are alarm triggers (security.py), not notifications."""

    def test_distance(self):
        self.assertAlmostEqual(notifier.distance_m(52, 5, 52.001, 5), 111.2, delta=0.5)

    def test_no_messages_for_moving_or_the_orion(self):
        s = Sink()
        n = s.make(alert_geofence='yes', fence_lat='52.0', fence_lon='5.0', alert_orion='yes')
        for snap in ({'gps': {'lat': 53.0, 'lon': 5.0}, 'dcdc': [{'name': 'Orion XS', 'state': 0, 'mode': 4}]},
                     {'gps': {'lat': 53.0, 'lon': 5.0}, 'dcdc': [{'name': 'Orion XS', 'state': 3, 'mode': 1}]}) * 2:
            n.check(snap)
        self.assertEqual(s.sent, [])
        self.assertEqual(n.last['gps'], {'lat': 53.0, 'lon': 5.0})


class FrostTests(unittest.TestCase):
    def snap(self, outdoor=None, low=None, now=5.0, at='2026-10-31T04:00'):
        return {'outdoor': outdoor, 'forecast': None if low is None else {'now': now, 'min': low, 'at': at}}

    def test_frost_forecast_at_most_once_a_day(self):
        s = Sink()
        n = s.make()
        n.check(self.snap(low=4))
        self.assertEqual(s.sent, [])
        n.check(self.snap(low=-3))
        self.assertEqual(len(s.sent), 1)
        self.assertIn('down to -3 °C around 04:00', s.sent[0])
        for hour, low in enumerate((-4, 0.5, 6, -1, 2, -2, 3, -1) * 2):    # the forecast minimum swings every hour
            s.t += 3600
            n.check(self.snap(low=low))
        self.assertEqual(len(s.sent), 1)                         # 16 hours of swinging: still one message
        s.t += 9 * 3600                                          # a day after the first
        n.check(self.snap(low=-2))
        self.assertEqual(len(s.sent), 2)

    def test_below_zero_for_two_hours_with_the_outdoor_sensor(self):
        s = Sink()
        n = s.make()
        n.check(self.snap(outdoor=-1.0))
        s.t += 3600
        n.check(self.snap(outdoor=-2.0))
        self.assertEqual(s.sent, [])
        s.t += 3700
        n.check(self.snap(outdoor=-2.0))
        self.assertEqual(len(s.sent), 1)
        self.assertIn('below 0 °C at the camper for 2 hours', s.sent[0])
        self.assertIn('outdoor sensor', s.sent[0])
        s.t += 7200
        n.check(self.snap(outdoor=-5.0))
        self.assertEqual(len(s.sent), 1)                         # once per cold spell
        n.check(self.snap(outdoor=3.0))
        n.check(self.snap(outdoor=-1.0))
        s.t += 7300
        n.check(self.snap(outdoor=-1.0))
        self.assertEqual(len(s.sent), 2)

    def test_a_warm_moment_resets_the_two_hours(self):
        s = Sink()
        n = s.make()
        n.check(self.snap(outdoor=-1.0))
        s.t += 5000
        n.check(self.snap(outdoor=2.0))
        s.t += 5000
        n.check(self.snap(outdoor=-1.0))
        self.assertEqual(s.sent, [])

    def test_the_forecast_stands_in_without_a_sensor(self):
        s = Sink()
        n = s.make(alert_freeze='no')
        n.check(self.snap(low=-2, now=-1.0))
        s.t += 7300
        n.check(self.snap(low=-2, now=-1.0))
        self.assertEqual(len(s.sent), 1)
        self.assertIn('forecast service', s.sent[0])

    def test_switches(self):
        s = Sink()
        n = s.make(alert_freeze='no', alert_cold='no')
        n.check(self.snap(outdoor=-5, low=-8))
        s.t += 9000
        n.check(self.snap(outdoor=-5, low=-8))
        self.assertEqual(s.sent, [])

    def test_parse_weather(self):
        text = ('{"current":{"temperature_2m":8.3,"weather_code":2,"wind_speed_10m":14.2},"daily":{"time":["2026-12-07","2026-12-08"],'
                '"weather_code":[2,61],"temperature_2m_max":[11.2,9.0],"temperature_2m_min":[3.1,4.5],"precipitation_probability_max":[10,80]}}')
        self.assertEqual(notifier.parse_weather(text), {'now': {'c': 8.3, 'code': 2, 'wind': 14.2}, 'days': [
            {'date': '2026-12-07', 'code': 2, 'max': 11.2, 'min': 3.1, 'rain': 10},
            {'date': '2026-12-08', 'code': 61, 'max': 9.0, 'min': 4.5, 'rain': 80}]})
        self.assertIsNone(notifier.parse_weather('{"hourly":{}}'))
        self.assertIsNone(notifier.parse_weather('nope'))

    def test_parse_forecast(self):
        text = ('{"current":{"time":"2026-10-30T22:00","temperature_2m":1.5},'
                '"hourly":{"time":["2026-10-30T22:00","2026-10-31T04:00","2026-10-31T05:00"],"temperature_2m":[1.5,-3.2,null]}}')
        self.assertEqual(notifier.parse_forecast(text), {'now': 1.5, 'min': -3.2, 'at': '2026-10-31T04:00'})
        self.assertIsNone(notifier.parse_forecast('not json'))
        self.assertIsNone(notifier.parse_forecast('{"hourly":{"time":[],"temperature_2m":[]}}'))


class RecordTests(unittest.TestCase):
    def test_only_what_was_sent_is_recorded(self):
        rec = []
        n = notifier.Notifier({'alert_battery': 'yes'}, lambda k, t, c: False, record=rec.append)
        n.check(bat(5))
        self.assertEqual(rec, [])
        n = notifier.Notifier({'alert_battery': 'yes'}, lambda k, t, c: True, record=rec.append)
        n.check(bat(5))
        self.assertEqual(len(rec), 1)


if __name__ == '__main__':
    unittest.main()
