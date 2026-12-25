'use strict';

const SensorDriver = require('../../lib/SensorDriver');

module.exports = class extends SensorDriver {
  get sensorType() { return 'presence'; }
};
