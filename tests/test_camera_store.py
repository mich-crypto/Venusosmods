"""The alarm camera's photo store (camera_store.py): photos, armed switch, "Take photo" requests."""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import camera_store  # noqa: E402

JPEG = b'\xff\xd8\xff\xe0' + b'x' * 400 + b'\xff\xd9'


class Clock(object):
    def __init__(self):
        self.t = 1800000000.0

    def __call__(self):
        return self.t


class CameraStoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.clock = Clock()
        self.store = camera_store.CameraStore(os.path.join(self.dir, 'camera'), self.clock)

    def test_armed_is_kept(self):
        self.assertFalse(self.store.armed)
        self.store.set_armed(True)
        again = camera_store.CameraStore(os.path.join(self.dir, 'camera'), self.clock)
        self.assertTrue(again.armed)                                   # survives a restart of the page

    def test_photos_newest_first_and_trimmed(self):
        ids = []
        for i in range(camera_store.KEEP + 5):
            self.clock.t += 1
            pid, err = self.store.add(JPEG, 'motion')
            self.assertIsNone(err)
            ids.append(pid)
        photos = self.store.photos()
        self.assertEqual(len(photos), camera_store.KEEP)
        self.assertEqual(photos[0]['id'], ids[-1])
        self.assertEqual(photos[0]['reason'], 'motion')
        self.assertEqual(self.store.read(ids[-1]), JPEG)
        self.assertIsNone(self.store.read(ids[0]))                     # the oldest are gone

    def test_photos_in_one_millisecond_are_all_kept(self):
        self.clock.t = int(self.clock.t) + 0.9985                       # the end of a second: the next id is in the next one
        ids = [self.store.add(JPEG, 'motion')[0] for _ in range(4)]
        self.assertEqual(len(set(ids)), 4)
        self.assertEqual([p['id'] for p in self.store.photos()], ids[::-1])

    def test_refuses_bad_photos_and_ids(self):
        self.assertEqual(self.store.add(b'GIF89a' + b'x' * 400, 'motion')[1], 'not a JPEG photo')
        self.assertEqual(self.store.add(JPEG, 'party')[1], 'reason must be motion or request')
        self.assertEqual(self.store.add(b'\xff\xd8\xff' + b'x' * camera_store.MAX_BYTES + b'\xff\xd9', 'motion')[1], 'photo too large')
        for bad in ('../alarm', '../../etc/passwd', '', None, '20260101-120000-000-motion/../x'):
            self.assertIsNone(self.store.read(bad))

    def test_take_photo_request(self):
        rid = self.store.ask()
        self.assertEqual(self.store.summary()['request'], rid)
        self.store.add(JPEG, 'request', 'other')
        self.assertEqual(self.store.pending(), rid)                    # another answer does not clear it
        self.store.add(JPEG, 'request', rid)
        self.assertIsNone(self.store.pending())
        self.store.ask()
        self.clock.t += camera_store.REQUEST_TIMEOUT_S + 1
        self.assertIsNone(self.store.pending())                        # nobody answered: dropped


if __name__ == '__main__':
    unittest.main()
