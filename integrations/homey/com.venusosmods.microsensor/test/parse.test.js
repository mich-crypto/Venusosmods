'use strict';

const test = require('node:test');
const assert = require('node:assert');
const { airValues, presenceValues, deviceFor, cleanAddress } = require('../lib/parse');

// examples straight from docs/protocols/microsensor.md §3
const AIR = { id: 'a1b2c3', type: 'air', name: 'Van air', fw: '1.0.1', air: { ok: true, co2: 640, t: 21.43, rh: 48.4, level: 'good' } };
const PRES = { id: 'd4e5f6', type: 'presence', fw: '1.0.1',
  radar: { ok: true, present: true, moving: true, mv_cm: 180, still: false, st_cm: 0 } };

test('air values', () => {
  assert.deepStrictEqual(airValues(AIR), { measure_co2: 640, measure_temperature: 21.4, measure_humidity: 48, alarm_co2: false });
  assert.strictEqual(airValues({ air: { ...AIR.air, level: 'bad' } }).alarm_co2, true);
});

test('air without a reading gives nothing', () => {
  assert.strictEqual(airValues({ air: { ok: false, co2: 0 } }), null);
  assert.strictEqual(airValues({}), null);
  assert.strictEqual(airValues(null), null);
  assert.strictEqual(airValues({ air: { ok: true } }), null);
});

test('air keeps the values it has', () => {
  assert.deepStrictEqual(airValues({ air: { ok: true, co2: 900, t: 'x' } }),
    { measure_co2: 900, measure_temperature: null, measure_humidity: null, alarm_co2: false });
});

test('presence: moving, still, nobody, radar silent', () => {
  assert.deepStrictEqual(presenceValues(PRES), { alarm_motion: true, target_distance: 180 });
  assert.deepStrictEqual(presenceValues({ radar: { ok: true, present: true, moving: false, still: true, st_cm: 95.6 } }),
    { alarm_motion: true, target_distance: 96 });
  assert.deepStrictEqual(presenceValues({ radar: { ok: true, present: false, moving: true, mv_cm: 300 } }),
    { alarm_motion: false, target_distance: 0 });
  assert.strictEqual(presenceValues({ radar: { ok: false } }), null);
});

test('device descriptor', () => {
  assert.deepStrictEqual(deviceFor(AIR, '192.168.1.50'),
    { name: 'Van air', data: { id: 'a1b2c3' }, store: { address: '192.168.1.50' }, settings: { address: '' } });
  assert.strictEqual(deviceFor(PRES, 'x').name, 'Micro sensor presence d4e5f6');
  assert.strictEqual(deviceFor({ id: 'A1B2C3', type: 'air' }, 'x'), null);
  assert.strictEqual(deviceFor({ id: 'a1b2c3', type: 'lamp' }, 'x'), null);
  assert.strictEqual(deviceFor({ type: 'air' }, 'x'), null);
});

test('addresses', () => {
  assert.strictEqual(cleanAddress(' 192.168.1.50 '), '192.168.1.50');
  assert.strictEqual(cleanAddress('http://microsensor-a1b2c3.local/'), 'microsensor-a1b2c3.local');
  assert.strictEqual(cleanAddress('10.0.0.5:8080'), '10.0.0.5:8080');
  assert.strictEqual(cleanAddress(''), null);
  assert.strictEqual(cleanAddress('a b'), null);
  assert.strictEqual(cleanAddress(undefined), null);
});
