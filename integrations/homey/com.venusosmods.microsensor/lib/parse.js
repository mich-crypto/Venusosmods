'use strict';

// Pure helpers: turn a micro sensor's /api/status answer (docs/protocols/microsensor.md §3) into Homey
// capability values. No Homey or network code here, so test/parse.test.js can run them with plain node.

const TYPES = ['air', 'presence'];

function num(v) {
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

/** air node -> {measure_co2, measure_temperature, measure_humidity, alarm_co2}, or null while it has no reading */
function airValues(st) {
  const a = st && st.air;
  if (!a || a.ok !== true) return null;
  const co2 = num(a.co2), t = num(a.t), rh = num(a.rh);
  if (co2 === null && t === null && rh === null) return null;
  return {
    measure_co2: co2,
    measure_temperature: t === null ? null : Math.round(t * 10) / 10,
    measure_humidity: rh === null ? null : Math.round(rh),
    alarm_co2: a.level === 'bad',
  };
}

/** presence node -> {alarm_motion, target_distance}, or null while the radar does not answer */
function presenceValues(st) {
  const r = st && st.radar;
  if (!r || r.ok !== true) return null;
  const present = r.present === true;
  let cm = null;
  if (present) {
    if (r.moving && num(r.mv_cm) !== null) cm = r.mv_cm;
    else if (r.still && num(r.st_cm) !== null) cm = r.st_cm;
  }
  return {
    alarm_motion: present,
    target_distance: cm === null ? 0 : Math.round(cm),
  };
}

/** a discovery result or a status answer -> the device descriptor list_devices / createDevice want */
function deviceFor(st, address) {
  if (!st || typeof st.id !== 'string' || !/^[0-9a-f]{6}$/.test(st.id)) return null;
  if (!TYPES.includes(st.type)) return null;
  const fallback = st.type === 'air' ? 'Micro sensor air' : 'Micro sensor presence';
  return {
    name: (typeof st.name === 'string' && st.name.trim()) || `${fallback} ${st.id}`,
    data: { id: st.id },
    store: { address },
    settings: { address: '' },
  };
}

/** accept "192.168.1.50", "microsensor-a1b2c3.local", "http://host:80/" -> "host[:port]", or null */
function cleanAddress(s) {
  if (typeof s !== 'string') return null;
  let a = s.trim().replace(/^https?:\/\//i, '').replace(/\/.*$/, '');
  if (!a) return null;
  if (!/^[A-Za-z0-9.-]+(:\d{1,5})?$/.test(a)) return null;
  return a;
}

module.exports = { TYPES, airValues, presenceValues, deviceFor, cleanAddress };
