'use strict';

const Homey = require('homey');
const { cleanAddress } = require('./parse');
const { getStatus } = require('./http');

const UNAVAILABLE_AFTER_MS = 30000;         // like the Pi: a sensor silent this long is shown as not reachable

// Shared by both device types: reads /api/status every `interval` seconds and hands it to `values(status)`
// (drivers/<type>/device.js), which returns capability values or null while the sensor has no reading.
// Read-only: it never changes anything on the sensor, and it does not touch the pairing with the Pi.
class SensorDevice extends Homey.Device {

  values() { throw new Error('values() not set'); }

  async onInit() {
    this.lastOk = Date.now();
    this.timer = null;
    await this.setSettings({ sensor_id: this.getData().id }).catch(this.error);
    this.schedule(500);
  }

  address() {
    return cleanAddress(this.getSetting('address')) || this.getStoreValue('address');
  }

  schedule(ms) {
    if (this.timer) this.homey.clearTimeout(this.timer);
    const every = Math.max(1, Number(this.getSetting('interval')) || 10) * 1000;
    this.timer = this.homey.setTimeout(() => this.poll().catch(this.error), ms === undefined ? every : ms);
  }

  async poll() {
    const addr = this.address();
    try {
      if (!addr) throw new Error('Waiting for Homey to find the sensor on the network');
      const st = await getStatus(addr);
      if (st.id !== this.getData().id) {
        throw new Error(`Another device answers at ${addr} now: Homey is looking for the sensor again`);
      }
      this.lastOk = Date.now();
      if (!this.getAvailable()) await this.setAvailable();
      const v = this.values(st);
      if (v) {
        await this.unsetWarning().catch(() => {});
        for (const [cap, val] of Object.entries(v)) {
          if (val !== null && this.hasCapability(cap) && this.getCapabilityValue(cap) !== val) {
            await this.setCapabilityValue(cap, val).catch(this.error);
          }
        }
      } else {
        await this.setWarning('The sensor has no reading yet').catch(() => {});
      }
      const info = { fw: String(st.fw || ''), address_now: addr };
      if (info.fw !== this.getSetting('fw') || addr !== this.getSetting('address_now')) await this.setSettings(info).catch(this.error);
    } catch (e) {
      if (Date.now() - this.lastOk >= UNAVAILABLE_AFTER_MS && this.getAvailable()) {
        await this.setUnavailable(`Not reachable: ${e.message}`).catch(this.error);
      }
    } finally {
      this.schedule();
    }
  }

  // mDNS: the driver's discovery strategy tells us where the sensor is, also after its IP address changes
  onDiscoveryResult(r) { return r.id === this.getData().id; }

  async onDiscoveryAvailable(r) { await this.found(r); }

  async onDiscoveryAddressChanged(r) { await this.found(r); }

  async onDiscoveryLastSeenChanged(r) { if (!this.getAvailable()) await this.found(r); }

  async found(r) {
    if (r.address && r.address !== this.getStoreValue('address')) await this.setStoreValue('address', r.address);
    this.schedule(0);
  }

  async onSettings({ changedKeys, newSettings }) {
    if (changedKeys.includes('address') && newSettings.address && !cleanAddress(newSettings.address)) {
      throw new Error('Enter an IP address or host name, for example 192.168.1.50, or leave it empty');
    }
    if (changedKeys.includes('address') || changedKeys.includes('interval')) this.homey.setTimeout(() => this.schedule(0), 100);
  }

  async onUninit() { if (this.timer) this.homey.clearTimeout(this.timer); }

  async onDeleted() { if (this.timer) this.homey.clearTimeout(this.timer); }

}

module.exports = SensorDevice;
