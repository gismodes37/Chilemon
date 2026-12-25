/**
 * Tests de la tarjeta del clima. Node puro, sin dependencias:
 *   node tests/js/weather.test.js
 */

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const SOURCE = fs.readFileSync(
  path.join(__dirname, '..', '..', 'public', 'assets', 'js', 'weather.js'), 'utf8'
);

/** DOM mínimo: solo lo que usa weather.js para dibujar. */
class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.text = ''; this.dataset = {}; this.className = ''; }
  set textContent(v) { this.text = String(v); this.children = []; }
  get textContent() { return this.text + this.children.map((c) => c.textContent).join(' '); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; this.text = ''; }
  setAttribute() {}
  querySelector(selector) {
    const name = selector.slice(1);
    for (const c of this.children) {
      if (c.className.split(' ').includes(name)) return c;
      const hit = c.querySelector(selector);
      if (hit) return hit;
    }
    return null;
  }
}

function setup(fetchImpl, admin = '1') {
  const nodes = {};
  for (const id of ['weather-card', 'weather-body', 'weather-meta', 'weather-alerts']) nodes[id] = new Node('div');
  nodes['weather-body'].dataset.admin = admin;
  const window = { CHILEMON_BASE: 'http://pi/' };
  vm.runInNewContext(SOURCE, {
    window,
    document: { getElementById: (id) => nodes[id] || null, createElement: (t) => new Node(t), hidden: false },
    fetch: fetchImpl,
    setInterval() {},
    console: { debug() {} },
  });
  return { nodes, api: window.ChileMonWeather };
}

const day = { name: 'Hoy', icon: 'bi-sun', text: 'Despejado', max: 21, min: 13, gust: 36, rain: 0, probability: 5, snow: 0 };
const report = (over = {}) => ({
  ok: true, configured: true, location: { lat: -29.9, lng: -71.25, label: 'La Serena' },
  weather: {
    current: { temperature: 19, feels_like: 18, text: 'Despejado', wind: 22, gust: 36, wind_from: 'SO' },
    rain24: { mm: 0.4, probability: 5 }, storm: { level: 'none', time: null },
    snow48: null, frost48: null, alerts: [], days: [day], age: 720, stale: false, ...over,
  },
  propagation: { kp: 2.3, kp_time: '12:00', sfi: 128, geomagnetic: 'Tranquilo', hf: 'Buenas', age: 60, stale: false },
});
const reply = (body, status = 200) => async () => ({ status, json: async () => body });
const settle = () => new Promise((resolve) => setImmediate(resolve));

test('dibuja el clima al cargar y omite nieve y helada en zonas templadas', async () => {
  const { nodes } = setup(reply(report()));
  await settle();
  const text = nodes['weather-body'].textContent;
  assert.match(text, /19\s°C/);
  assert.match(text, /0,4\smm/);
  assert.match(text, /128/);
  assert.doesNotMatch(text, /Nieve|Helada/);
  assert.equal(nodes['weather-meta'].textContent, 'La Serena · hace 12 min');
});

test('muestra nieve, helada y avisos cuando corresponden', async () => {
  const { nodes } = setup(reply(report({
    snow48: 3.5, frost48: -4, alerts: [{ level: 'danger', icon: 'bi-wind', text: 'Peligro para la antena' }],
  })));
  await settle();
  assert.match(nodes['weather-body'].textContent, /3,5\scm/);
  assert.match(nodes['weather-body'].textContent, /-4\s°C/);
  assert.equal(nodes['weather-alerts'].children[0].className, 'weather-alert weather-alert-danger');
});

test('sin ubicación el mensaje depende del rol y la propagación se mantiene', async () => {
  const empty = { ...report(), configured: false, location: null, weather: null };
  const admin = setup(reply(empty));
  const user = setup(reply(empty), '0');
  await settle();
  assert.match(admin.nodes['weather-body'].textContent, /Falta configurar/);
  assert.match(user.nodes['weather-body'].textContent, /Un administrador/);
  assert.match(user.nodes['weather-body'].textContent, /128/);
});

test('un dato guardado se identifica como antiguo', async () => {
  const { nodes } = setup(reply(report({ stale: true, age: 7300 })));
  await settle();
  assert.equal(nodes['weather-meta'].textContent, 'La Serena · dato de hace 2 h');
});

test('un fallo de red avisa, pero no borra datos ya mostrados', async () => {
  const down = setup(async () => { throw new Error('offline'); });
  await settle();
  assert.match(down.nodes['weather-body'].textContent, /No se pudo cargar/);

  let first = true;
  const flaky = setup(async () => {
    if (first) { first = false; return reply(report())(); }
    throw new Error('offline');
  });
  await settle();
  assert.match(flaky.nodes['weather-body'].textContent, /19\s°C/);
});

test('nunca usa innerHTML con datos externos', () => {
  assert.doesNotMatch(SOURCE, /\.innerHTML|insertAdjacentHTML/);
});
