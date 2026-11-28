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
      getItem() {
        return null;
      },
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

const volumeMessages = (sent) => sent.filter((msg) => msg.type === 'volume');

function main() {
  const { widget, socket, sent } = build({
    chilemon_rx_gain: '0.4',
    chilemon_tx_gain: '1.5',
  });
  socket.onopen();
  assert.deepEqual(
    [volumeMessages(sent)[0].rx, volumeMessages(sent)[0].tx],
    [0.4, 1.5]
  );
  assert.equal(volumeMessages(sent)[0].txBoostDb, 0);

  widget.connected = false;
  const before = volumeMessages(sent).length;
  widget.setRxGain(0.9);
  widget.setTxBoostDb(40);
  assert.equal(volumeMessages(sent).length, before);

  socket.onopen();
  assert.deepEqual(
    [volumeMessages(sent).at(-1).rx, volumeMessages(sent).at(-1).tx],
    [0.9, 1.5]
  );
  assert.equal(volumeMessages(sent).at(-1).txBoostDb, 40);

  const bad = build({
    chilemon_rx_gain: 'abc',
    chilemon_tx_gain: '99',
  });
  bad.socket.onopen();
  assert.deepEqual(
    [volumeMessages(bad.sent)[0].rx, volumeMessages(bad.sent)[0].tx],
    [1.0, 2.0]
  );

  console.log('ptt-volume replay: passed');
}

main();
