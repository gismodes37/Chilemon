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
  const store = {
    chilemon_audio_input_device: '',
    chilemon_audio_output_device: '',
  };
  const calls = [];
  const pttWidget = {
    connected: true,
    callActive: false,
    pttActive: false,
    placeCall() {},
    unkeyPtt() {},
    hangupCall() {},
    refreshAudioDevices() { calls.push(['refresh']); },
    setRxGain() {},
    setTxGain() {},
    setTxBoostDb() {},
    setAudioDevices(input, output) { calls.push(['select', input, output]); },
    onAudioDevices: null,
  };

  const elements = new Map();
  const ids = [
    'btn-audio-settings', 'audioSettingsModal', 'rx-gain-slider',
    'tx-gain-slider', 'tx-boost-slider', 'rx-gain-value', 'tx-gain-value',
    'tx-boost-value', 'audio-reset-defaults', 'audio-test-tone',
    'audio-input-device', 'audio-output-device',
    'node-number',
  ];
  for (const id of ids) elements.set(id, makeElement(id));

  const document = {
    addEventListener() {},
    querySelector() { return null; },
    documentElement: { getAttribute() { return 'light'; } },
    getElementById(id) { return elements.get(id) || null; },
    createElement(tag) { return makeElement(tag); },
  };

  const ctx = vm.createContext({
    window: { CHILEMON_BASE: './', pttWidget },
    document,
    bootstrap: { Modal: function () { return { show() {} }; } },
    console: { log() {}, warn() {}, error() {} },
    alert() {},
    confirm() { return true; },
    setTimeout() {},
    clearTimeout() {},
    setInterval() {},
    clearInterval() {},
    location: { href: '' },
    localStorage: {
      getItem(key) { return store[key] ?? null; },
      setItem(key, value) { store[key] = value; },
    },
  });

  vm.runInContext(fs.readFileSync(DASHBOARD_JS, 'utf8'), ctx, { filename: 'dashboard.js' });
  ctx.setupAudioSettings();

  elements.get('btn-audio-settings').dispatch('click');
  assert.equal(calls.filter((c) => c[0] === 'refresh').length, 1);

  assert.equal(typeof pttWidget.onAudioDevices, 'function');
  pttWidget.onAudioDevices({
    inputs: [
      { name: 'Mic de solapa', label: 'MME · Mic de solapa' },
      { name: 'FaceCam', label: 'MME · FaceCam' },
    ],
    outputs: [{ name: 'Auriculares', label: 'MME · Auriculares' }],
  });

  const input = elements.get('audio-input-device');
  const output = elements.get('audio-output-device');
  assert.deepEqual(
    input.children.map((child) => child.value),
    ['', 'Mic de solapa', 'FaceCam'],
    'input dropdown must offer Automático plus companion devices'
  );
  assert.deepEqual(output.children.map((child) => child.value), ['', 'Auriculares']);

  input.value = 'Mic de solapa';
  input.dispatch('change');
  assert.deepEqual(calls.at(-1), ['select', 'Mic de solapa', '']);
  assert.equal(store.chilemon_audio_input_device, 'Mic de solapa');

  elements.get('audio-reset-defaults').dispatch('click');
  assert.equal(input.value, '');
  assert.equal(output.value, '');
  assert.deepEqual(calls.at(-1), ['select', '', '']);

  console.log('dashboard audio devices: passed');
}

main();
