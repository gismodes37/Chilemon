/**
 * Editing a favorite must leave the node id editable, bring the form into
 * view and tell the API which favorite is being changed.
 *
 *   node tests/js/favorites-edit.test.js
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const SOURCE = fs.readFileSync(
  path.join(__dirname, '..', '..', 'public', 'assets', 'js', 'dashboard.js'), 'utf8'
);

function setup() {
  const input = () => ({
    value: '', disabled: false, dataset: {}, focused: false, scrolled: false,
    focus() { this.focused = true; },
    scrollIntoView() { this.scrolled = true; },
  });
  const handlers = {};
  const posts = [];
  const elements = {
    fav_node_id: input(), fav_alias: input(), fav_desc: input(),
    favoritesModal: { addEventListener() {} },
    favForm: { addEventListener(type, fn) { handlers[type] = fn; } },
  };
  const attrs = { 'data-fav-edit': '9999', 'data-fav-alias': 'Echo', 'data-fav-desc': 'Test' };
  const editButton = {
    getAttribute: (name) => attrs[name],
    addEventListener(_type, fn) { handlers.edit = fn; },
  };
  const context = vm.createContext({
    window: { CHILEMON_BASE: './' },
    document: {
      addEventListener() {}, querySelector: () => null,
      documentElement: { getAttribute: () => 'light' },
      getElementById: (id) => elements[id] || null,
    },
    console: { log() {}, warn() {}, error() {} },
    alert() {}, setTimeout() {}, clearTimeout() {}, setInterval() {}, clearInterval() {},
    location: { href: '' },
  });
  vm.runInContext(SOURCE, context);
  context.postForm = async (url, data) => { posts.push([url, { ...data }]); };
  context.setupFavoritesModal();
  context._favBindRowEvents({
    querySelectorAll: (selector) => (selector === '[data-fav-edit]' ? [editButton] : []),
  });
  return { elements, handlers, posts, context };
}

test('the node id can be changed and the original id is sent', async () => {
  const { elements, handlers, posts } = setup();
  handlers.edit();

  assert.equal(elements.fav_node_id.value, '9999');
  assert.equal(elements.fav_node_id.disabled, false);
  assert.equal(elements.fav_node_id.focused, true);
  assert.equal(elements.fav_node_id.scrolled, true);

  elements.fav_node_id.value = '3009999';
  await handlers.submit({ preventDefault() {} });
  assert.deepEqual(posts, [['api/favorites/save.php', {
    node_id: '3009999', alias: 'Echo', description: 'Test', original_node_id: '9999',
  }]]);
});

test('clearing the form goes back to adding a new favorite', async () => {
  const { elements, handlers, posts, context } = setup();
  handlers.edit();
  context.favoritesClearForm();

  elements.fav_node_id.value = '2002';
  await handlers.submit({ preventDefault() {} });
  assert.equal(posts[0][1].original_node_id, '');
});
