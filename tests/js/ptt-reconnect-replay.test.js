/**
 * Regression: node switches reconnect the companion WS. Saved volume and
 * device selection must not be replayed on every reconnect: it resets the
 * operator's manual RX level and restarts the audio stream.
 * Run with: node tests/js/ptt-reconnect-replay.test.js
 */

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const JS = path.join(__dirname, '..', '..', 'public', 'assets', 'js', 'ptt-widget.js');

function build() {
  const store = {
    chilemon_rx_gain: '1.3',
    chilemon_tx_gain: '0.55',
    chilemon_tx_boost_db: '37',
    chilemon_audio_input_device: 'Old Mic',
    chilemon_audio_output_device: 'Speaker',
  };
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
      getItem(key) { return store[key] ?? null; },
      setItem(key, value) { store[key] = value; },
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
    ctx,
    { filename: 'ptt-widget.js' }
  );

  return { widget: ctx.__w, socket, sent, store };
}

function counts(sent) {
  return {
    volume: sent.filter((msg) => msg.type === 'volume').length,
    select: sent.filter((msg) => msg.type === 'audio_devices' && msg.action === 'select').length,
    list: sent.filter((msg) => msg.type === 'audio_devices' && msg.action === 'list').length,
  };
}

function main() {
  const { widget, socket, sent, store } = build();

  widget._openWebSocket();
  socket.onopen();
  assert.deepEqual(counts(sent), { volume: 1, select: 1, list: 1 });
  assert.equal(
    sent.find((msg) => msg.type === 'volume').replay,
    true,
    'the replayed saved volume must be marked so the OS level is not forced'
  );

  // A node switch reconnects the same widget instance.
  widget._openWebSocket();
  socket.onopen();
  assert.deepEqual(
    counts(sent),
    { volume: 1, select: 1, list: 2 },
    'reconnect must not reapply saved volume or device selection'
  );

  widget.setRxGain(0.5);
  widget.setAudioDevices('', 'Speaker');
  const after = counts(sent);
  assert.equal(after.volume, 2, 'an explicit slider change must still send volume');
  assert.equal(
    sent.filter((msg) => msg.type === 'volume')[1].replay,
    undefined,
    'an explicit slider change must apply the OS level normally'
  );
  assert.equal(after.select, 2, 'an explicit device change must still be sent');
  assert.equal(store.chilemon_rx_gain, '0.5');

  console.log('ptt reconnect replay: passed');
}

main();
