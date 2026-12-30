/**
 * The PTT layout choice: floating by default, optional fixed bar.
 *
 * Run with plain Node, no dependencies:
 *   node tests/js/ptt-layout.test.js
 */

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(
  path.join(__dirname, '..', '..', 'public', 'assets', 'js', 'ptt-widget.js'), 'utf8'
);

function makeWidget(localStorage, document = { activeElement: null }) {
  const context = vm.createContext({ localStorage, document, window: {}, console });
  vm.runInContext(`${source}\nthis.PTTWidget = PTTWidget;`, context);
  const widget = new context.PTTWidget();
  const classes = new Set();
  widget.widget = { classList: { toggle(name, on) { on ? classes.add(name) : classes.delete(name); } } };
  return { widget, classes };
}

function makeStorage(initial = {}) {
  const data = new Map(Object.entries(initial));
  return { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, String(v)) };
}

// Floating is the default, also for unknown stored values.
assert.equal(makeWidget(makeStorage()).widget._readLayout(), 'floating');
assert.equal(makeWidget(makeStorage({ chilemon_ptt_layout: 'x' })).widget._readLayout(), 'floating');

// The choice is applied and remembered, and can be undone.
const storage = makeStorage();
const { widget, classes } = makeWidget(storage);
widget.setLayout('bar');
assert.ok(classes.has('ptt-widget--bar'));
assert.equal(makeWidget(storage).widget._readLayout(), 'bar');
widget.setLayout('floating');
assert.ok(!classes.has('ptt-widget--bar'));
assert.equal(makeWidget(storage).widget._readLayout(), 'floating');

// Blocked storage must not break the widget.
const blocked = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
const offline = makeWidget(blocked);
assert.equal(offline.widget._readLayout(), 'floating');
offline.widget.setLayout('bar');
assert.ok(offline.classes.has('ptt-widget--bar'));

// Space inside the layout menu picks an option; elsewhere it transmits.
const option = { tagName: 'BUTTON' };
const doc = { activeElement: option };
const { widget: keys } = makeWidget(makeStorage(), doc);
keys.layoutPicker = { contains: (el) => el === option };
let keyed = 0;
let unkeyed = 0;
keys.keyPtt = () => { keyed += 1; };
keys.unkeyPtt = () => { unkeyed += 1; };
const space = { code: 'Space', repeat: false, preventDefault() {} };
keys._onKeyDown(space);
assert.equal(keyed, 0);
doc.activeElement = { tagName: 'BODY' };
keys._onKeyDown(space);
assert.equal(keyed, 1);

// An ongoing transmission is always released, wherever the focus is.
doc.activeElement = option;
keys.pttActive = true;
keys._onKeyUp(space);
assert.equal(unkeyed, 1);

console.log('ptt layout: passed');
