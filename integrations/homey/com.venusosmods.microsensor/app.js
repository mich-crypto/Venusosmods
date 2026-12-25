'use strict';

const Homey = require('homey');

module.exports = class MicroSensorApp extends Homey.App {
  async onInit() {
    this.log('Micro Sensor app started');
  }
};
