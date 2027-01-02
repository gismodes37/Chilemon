/**
 * EchoLink modal: what it sends and what it shows.
 *
 *   node --test tests/js/echolink.test.js
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const SOURCE = fs.readFileSync(
  path.join(__dirname, '..', '..', 'public', 'assets', 'js', 'echolink.js'), 'utf8'
);

function setup(status, postResult) {
  const elements = {};
  const posts = [];
  const element = () => {
    const handlers = {};
    const hidden = new Set();
    return {
      value: '', textContent: '', className: '', disabled: false, handlers, hidden,
      addEventListener(type, fn) { handlers[type] = fn; },
      classList: { toggle(name, on) { if (on) hidden.add(name); else hidden.delete(name); } },
    };
  };
  const context = vm.createContext({
    document: { getElementById: (id) => (elements[id] ||= element()) },
    getJson: async () => ({ ...status }),
    postForm: async (url, data) => {
      posts.push([url, { ...data }]);
      if (postResult instanceof Error) throw postResult;
      return postResult;
    },
  });
  vm.runInContext(SOURCE, context);
  return { elements, posts };
}

const ACCOUNT = {
  call: 'CA2ABC-L', node: '123456', name: 'Juan', qth: 'Chile', email: 'a@b.cl', has_password: true, loaded: true,
};

test('opening shows the account and keeps the password optional', async () => {
  const { elements } = setup(ACCOUNT);
  elements['echolink-pwd'] = { value: 'typed before' };
  await elements.echolinkModal.handlers['show.bs.modal']();
  assert.equal(elements['echolink-call'].value, 'CA2ABC-L');
  assert.equal(elements['echolink-pwd'].value, '');
  assert.equal(elements['echolink-pwd'].required, false);
  assert.equal(elements['echolink-state'].textContent, 'Activo');
  assert.equal(elements['echolink-disable'].hidden.has('d-none'), false);
});

test('a first setup requires the password', async () => {
  const { elements } = setup({ has_password: false, loaded: false });
  await elements.echolinkModal.handlers['show.bs.modal']();
  assert.equal(elements['echolink-pwd'].required, true);
  assert.equal(elements['echolink-disable'].hidden.has('d-none'), true);
});

test('an account waiting for a restart can still be disabled', async () => {
  const { elements } = setup({ ...ACCOUNT, enabled: true, loaded: false });
  await elements.echolinkModal.handlers['show.bs.modal']();
  assert.match(elements['echolink-state'].textContent, /reiniciar/);
  assert.equal(elements['echolink-disable'].hidden.has('d-none'), false);
});

test('saving strips accents except from the password', async () => {
  const { elements, posts } = setup(ACCOUNT, { restart_needed: false });
  await elements.echolinkModal.handlers['show.bs.modal']();
  elements['echolink-qth'].value = ' Copiapó, Ñuñoa ';
  elements['echolink-pwd'].value = 'clavé';
  await elements['echolink-form'].handlers.submit({ preventDefault() {} });
  assert.deepEqual(posts, [['api/echolink.php', {
    action: 'save', pwd: 'clavé', call: 'CA2ABC-L', node: '123456', name: 'Juan', qth: 'Copiapo, Nunoa', email: 'a@b.cl',
  }]]);
  assert.match(elements['echolink-message'].className, /alert-success/);
});

test('a pending restart and an error are both shown', async () => {
  const pending = setup(ACCOUNT, { restart_needed: true });
  await pending.elements['echolink-disable']?.handlers.click();
  assert.match(pending.elements['echolink-message'].textContent, /systemctl restart asterisk/);

  const failed = setup(ACCOUNT, new Error('clave inválida'));
  await failed.elements['echolink-form'].handlers.submit({ preventDefault() {} });
  assert.equal(failed.elements['echolink-message'].textContent, 'clave inválida');
  assert.equal(failed.elements['echolink-save'].disabled, false);
});
