'use strict';

const Homey = require('homey');
const { deviceFor, cleanAddress } = require('./parse');
const { getStatus } = require('./http');

// Shared by drivers/air and drivers/presence: they only set `sensorType`.
// Pairing: the sensors announce themselves over mDNS (_microsensor._tcp, TXT type/id/fw), so list_devices shows
// every one of this type that Homey has heard; the first pair view also takes an address by hand, for networks
// where mDNS does not get through.
class SensorDriver extends Homey.Driver {

  get sensorType() { throw new Error('sensorType not set'); }

  async onPair(session) {
    session.setHandler('list_devices', async () => this.discovered());
    session.setHandler('manual', async ({ address }) => {
      const a = cleanAddress(address);
      if (!a) throw new Error('Enter an IP address, for example 192.168.1.50, or microsensor-a1b2c3.local');
      let st;
      try {
        st = await getStatus(a);
      } catch (e) {
        throw new Error(`No micro sensor answers at ${a} (${e.message}). Is it on the same Wi-Fi as Homey?`);
      }
      if (st.type !== this.sensorType) {
        const other = st.type === 'air' ? 'Air sensor (CO₂)' : st.type === 'presence' ? 'Presence sensor' : st.type;
        throw new Error(`That is ${other ? `a "${other}"` : 'not a micro sensor'}: add it as that device instead.`);
      }
      const d = deviceFor(st, a);
      if (!d) throw new Error('That device does not look like a micro sensor.');
      d.settings.address = a;          // typed by hand: keep using it, also if mDNS never sees the sensor
      return d;
    });
  }

  async discovered() {
    const results = Object.values(this.getDiscoveryStrategy().getDiscoveryResults());
    const out = [];
    await Promise.all(results.map(async r => {
      const txt = r.txt || {};
      if (txt.type !== this.sensorType || !r.address) return;
      let st = { id: txt.id, type: txt.type };
      try { st = await getStatus(r.address, 2500); } catch (e) { /* list it by its id anyway */ }
      const d = deviceFor(st, r.address);
      if (d) out.push(d);
    }));
    return out.sort((x, y) => x.name.localeCompare(y.name));
  }

}

module.exports = SensorDriver;
