'use strict';

const SensorDevice = require('../../lib/SensorDevice');
const { presenceValues } = require('../../lib/parse');

// alarm_motion: someone is there (moving or sitting still); target_distance: how far, 0 when nobody.
module.exports = class extends SensorDevice {
  values(st) { return presenceValues(st); }
};
