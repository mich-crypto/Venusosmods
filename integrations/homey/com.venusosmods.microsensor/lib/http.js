'use strict';

// Read a micro sensor's /api/status. Plain http (the sensors speak no TLS), with a timeout,
// so a sensor that is out of range does not hold the poll.

const http = require('http');

function getStatus(address, timeoutMs = 4000) {
  return new Promise((resolve, reject) => {
    const [host, port] = address.split(':');
    const req = http.get({ host, port: port ? Number(port) : 80, path: '/api/status', timeout: timeoutMs,
      headers: { Accept: 'application/json', 'User-Agent': 'homey-microsensor' } }, res => {
      if (res.statusCode !== 200) {
        res.resume();
        reject(new Error(`HTTP ${res.statusCode}`));
        return;
      }
      let body = '';
      res.setEncoding('utf8');
      res.on('data', c => { body += c; if (body.length > 64 * 1024) req.destroy(new Error('answer too long')); });
      res.on('end', () => {
        try { resolve(JSON.parse(body)); } catch (e) { reject(new Error('not a micro sensor (no JSON)')); }
      });
    });
    req.on('timeout', () => req.destroy(new Error('no answer')));
    req.on('error', reject);
  });
}

module.exports = { getStatus };
