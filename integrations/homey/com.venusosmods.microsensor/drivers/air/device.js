'use strict';

const SensorDevice = require('../../lib/SensorDevice');
const { airValues } = require('../../lib/parse');

// CO₂ (ppm), temperature, humidity; alarm_co2 follows the sensor's red band (air.level "bad").
module.exports = class extends SensorDevice {
  values(st) { return airValues(st); }
};
