/** Registration modal must require a country of origin and restrict Nominatim
 *  geocoding to it via the `countrycodes` parameter.
 *  Run: node tests/js/registration-country.test.js */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const DASHBOARD = path.join(__dirname, '..', '..', 'public', 'views', 'dashboard.php');
const html = fs.readFileSync(DASHBOARD, 'utf8');

let pass = 0;
const t = (name, fn) => { fn(); pass++; console.log('PASS ' + name); };

t('registration modal has a required country select', () => {
  assert.match(html, /<select[^>]*id="regCountry"[^>]*required/);
  assert.ok(html.includes('name="country"'));
});

t('geocoding query is restricted to the selected country', () => {
  assert.ok(html.includes('countrycodes='));
});

t('geocoding waits until a country is selected', () => {
  assert.ok(html.includes('Elegí un país'));
});

t('submit rejects a missing country selection', () => {
  assert.ok(html.includes('Seleccioná el país de origen'));
});

console.log('registration country: ' + pass + ' passed');
