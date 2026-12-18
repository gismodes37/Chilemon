/**
 * Regression: a stale audio_device_list echo must never revert the
 * operator's device selection, and a (re)connect must send the persisted
 * localStorage choice instead of this instance's possibly stale memory.
 * Incident: companion.log 2026-12-18 12:37:54 KSP4 applied -> 12:38:34
 * reverted to 'Micrófono (High Definition Audi' on the same WS connection.
 * Run with: node tests/js/ptt-audio-device-selection-truth.test.js
 */

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const JS = path.join(__dirname, '..', '..', 'public', 'assets', 'js', 'ptt-widget.js');

const LIVE_INPUT = 'Auriculares con micrófono (KSP4';
const DEAD_INPUT = 'Micrófono (High Definition Audi';
const OUTPUT = 'Auriculares (KSP4010)';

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
    console: { log() {}, info() {}, warn() {}, error() {}, debug() {} },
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

function selects(sent) {
  return sent.filter((m) => m.type === 'audio_devices' && m.action === 'select');
}

function dirtyReconnect(widget, socket) {
  // Simulate a WS drop where the operator touched a slider offline.
  widget.connected = false;
  widget.setRxGain(1.1);
  widget.connected = true;
  socket.onopen();
}

function staleEcho(widget) {
  // A list response requested BEFORE the operator's pick was applied
  // still carries the companion's previous (dead) input.
  widget._handleMessage(JSON.stringify({
    type: 'audio_device_list',
    inputs: [
      { name: DEAD_INPUT, label: 'MME · ' + DEAD_INPUT },
      { name: LIVE_INPUT, label: 'MME · ' + LIVE_INPUT },
    ],
    outputs: [{ name: OUTPUT, label: 'MME · ' + OUTPUT }],
    input: DEAD_INPUT,
    output: OUTPUT,
  }));
}

function main() {
  // Scenario A: the operator picked the KSP4 mic; a stale echo arrives
  // afterwards carrying the dead mic. It must not rewrite the selection,
  // and the next replay must still send the KSP4 pick.
  {
    const store = {
      chilemon_audio_input_device: LIVE_INPUT,
      chilemon_audio_output_device: OUTPUT,
    };
    const { widget, socket, sent } = build(store);
    socket.onopen();
    assert.deepEqual(
      [selects(sent)[0].input, selects(sent)[0].output],
      [LIVE_INPUT, OUTPUT],
      'the persisted choice must be replayed on connect'
    );

    widget.setAudioDevices(LIVE_INPUT, OUTPUT);
    assert.equal(
      selects(sent).at(-1).input,
      LIVE_INPUT,
      'an explicit pick must be sent immediately'
    );

    staleEcho(widget);
    assert.equal(
      widget.audioInputDevice,
      LIVE_INPUT,
      'a stale companion echo must never overwrite the operator choice'
    );

    dirtyReconnect(widget, socket);
    assert.equal(
      selects(sent).at(-1).input,
      LIVE_INPUT,
      'the replay after a stale echo must still send the operator pick'
    );
  }

  // Scenario B: another tab persisted a newer choice while this instance
  // was offline. The reconnect replay must read localStorage, not memory.
  {
    const store = {
      chilemon_audio_input_device: DEAD_INPUT,
      chilemon_audio_output_device: OUTPUT,
    };
    const { widget, socket, sent } = build(store);
    socket.onopen();
    assert.equal(selects(sent)[0].input, DEAD_INPUT, 'baseline replay');

    // Another tab picks the live mic; localStorage is the shared truth.
    store.chilemon_audio_input_device = LIVE_INPUT;

    dirtyReconnect(widget, socket);
    assert.equal(
      selects(sent).at(-1).input,
      LIVE_INPUT,
      'the replay must send the persisted choice from localStorage'
    );
  }

  console.log('ptt audio device selection truth: passed');
}

main();
