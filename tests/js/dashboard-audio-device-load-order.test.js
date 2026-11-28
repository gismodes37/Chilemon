/**
 * Regression: dashboard.js loads before scripts.php creates window.pttWidget.
 * The device dropdown must bind lazily and replay a list already received.
 * Run with: node tests/js/dashboard-audio-device-load-order.test.js
 */

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const DASHBOARD_JS = path.join(
  __dirname, '..', '..', 'public', 'assets', 'js', 'dashboard.js'
);

function makeElement(id) {
  return {
    id,
    value: '',
    textContent: '',
    disabled: false,
    listeners: {},
    children: [],
    set innerHTML(value) {
      if (value === '') this.children = [];
    },
    addEventListener(type, fn) {
      this.listeners[type] = fn;
    },
    dispatch(type) {
      if (this.listeners[type]) this.listeners[type]();
    },
    appendChild(child) {
      this.children.push(child);
    },
  };
}

function main() {
  const timers = [];
  const calls = [];
  const widget = {
    connected: true,
    callActive: false,
    pttActive: false,
    audioDeviceList: {
      inputs: [{ name: 'Mic de solapa', label: 'MME · Mic de solapa' }],
      outputs: [{ name: 'Auriculares', label: 'MME · Auriculares' }],
    },
    onAudioDevices: null,
    placeCall() {},
    unkeyPtt() {},
    hangupCall() {},
    setRxGain() {},
    setTxGain() {},
    setTxBoostDb() {},
    setAudioDevices() {},
    refreshAudioDevices() { calls.push('refresh'); },
  };

  const ids = [
    'btn-audio-settings', 'audioSettingsModal', 'rx-gain-slider',
    'tx-gain-slider', 'tx-boost-slider', 'rx-gain-value', 'tx-gain-value',
    'tx-boost-value', 'audio-reset-defaults', 'audio-test-tone',
    'audio-input-device', 'audio-output-device', 'node-number',
  ];
  const elements = new Map(ids.map((id) => [id, makeElement(id)]));

  const sandboxWindow = { CHILEMON_BASE: './' };
  const document = {
    addEventListener() {},
    querySelector() { return null; },
    documentElement: { getAttribute() { return 'light'; } },
    getElementById(id) { return elements.get(id) || null; },
    createElement(tag) { return makeElement(tag); },
  };

  const ctx = vm.createContext({
    window: sandboxWindow,
    document,
    bootstrap: { Modal: function () { return { show() {} }; } },
    console: { log() {}, warn() {}, error() {} },
    alert() {},
    confirm() { return true; },
    setTimeout(fn) { timers.push(fn); return timers.length; },
    clearTimeout() {},
    setInterval() {},
    clearInterval() {},
    location: { href: '' },
    localStorage: {
      getItem() { return null; },
      setItem() {},
    },
  });

  vm.runInContext(fs.readFileSync(DASHBOARD_JS, 'utf8'), ctx, {
    filename: 'dashboard.js',
  });

  ctx.setupAudioSettings();
  assert.equal(widget.onAudioDevices, null, 'widget does not exist yet');

  // scripts.php creates the widget in a later DOMContentLoaded listener.
  sandboxWindow.pttWidget = widget;
  while (timers.length) timers.shift()();

  assert.equal(typeof widget.onAudioDevices, 'function', 'hook must bind lazily');

  const input = elements.get('audio-input-device');
  const output = elements.get('audio-output-device');
  assert.deepEqual(
    input.children.map((child) => child.value),
    ['', 'Mic de solapa'],
    'a list received before binding must be replayed'
  );
  assert.deepEqual(output.children.map((child) => child.value), ['', 'Auriculares']);

  elements.get('btn-audio-settings').dispatch('click');
  assert.ok(calls.includes('refresh'), 'opening the modal must request a fresh list');

  console.log('dashboard audio device load-order: passed');
}

main();
