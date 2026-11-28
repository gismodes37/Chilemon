const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const JS = path.join(__dirname, '..', '..', 'public', 'assets', 'js', 'ptt-widget.js');

function build(store) {
  const sent = [];
  const socket = {
    readyState: 1,
    send(payload) {
      sent.push(JSON.parse(payload));
    },
    close() {},
  };
  const Ws = function () {
    return socket;
  };
  Ws.OPEN = 1;

  const ctx = vm.createContext({
    console: { log() {}, warn() {}, error() {}, debug() {} },
    WebSocket: Ws,
    localStorage: {
      getItem(key) {
        return store[key] ?? null;
      },
      setItem(key, value) {
        store[key] = value;
      },
    },
    sessionStorage: {
      getItem() { return null; },
      setItem() {},
      removeItem() {},
    },
    setTimeout() {},
    clearTimeout() {},
    setInterval() {},
    clearInterval() {},
    location: { protocol: 'http:', hostname: 'pi.local' },
    navigator: { userAgent: 'test' },
    window: { location: { hostname: 'pi.local' } },
  });

  vm.runInContext(
    fs.readFileSync(JS, 'utf8') + '\n;globalThis.__w = new PTTWidget();',
    ctx
  );
  const widget = ctx.__w;
  widget._openWebSocket();
  return { widget, socket, sent };
}

function main() {
  const store = {
    chilemon_audio_input_device: 'Mic de solapa',
    chilemon_audio_output_device: '',
  };
  const { widget, socket, sent } = build(store);
  socket.onopen();

  const lists = sent.filter((msg) => msg.type === 'audio_devices' && msg.action === 'list');
  assert.equal(lists.length, 1, 'WS open must request the companion device list');

  const selections = sent.filter((msg) => msg.type === 'audio_devices' && msg.action === 'select');
  assert.deepEqual(
    [selections[0].input, selections[0].output],
    ['Mic de solapa', ''],
    'saved device selection must be replayed on connect'
  );

  let delivered = null;
  widget.onAudioDevices = (list) => { delivered = list; };
  widget._handleMessage(JSON.stringify({
    type: 'audio_device_list',
    inputs: [{ name: 'Mic de solapa', label: 'MME · Mic de solapa' }],
    outputs: [{ name: 'Auriculares', label: 'MME · Auriculares' }],
    input: 'Mic de solapa',
    output: '',
  }));
  assert.equal(delivered.inputs.length, 1);
  assert.equal(widget.audioDeviceList.outputs[0].name, 'Auriculares');
  assert.equal(widget.audioInputDevice, 'Mic de solapa');

  widget.setAudioDevices('Auriculares con mic', 'Auriculares');
  assert.equal(store.chilemon_audio_input_device, 'Auriculares con mic');
  const last = sent.filter((msg) => msg.type === 'audio_devices' && msg.action === 'select').at(-1);
  assert.deepEqual([last.input, last.output], ['Auriculares con mic', 'Auriculares']);

  widget.connected = false;
  const before = sent.length;
  widget.refreshAudioDevices();
  widget.setAudioDevices('', '');
  assert.equal(sent.length, before, 'offline calls must stay local only');
  assert.equal(store.chilemon_audio_input_device, '');

  console.log('ptt audio devices: passed');
}

main();
