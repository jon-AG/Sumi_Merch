// Run with Node.js 18+: node --test tests/test_price_filters.js
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');

const template = fs.readFileSync(
  path.join(__dirname, '../templates/dashboard_template.html'), 'utf8');
const start = template.indexOf('const isNew =');
const end = template.indexOf('function deltaText');
assert.ok(start >= 0 && end > start, 'Expected dashboard price filter functions');

const lastScan = '2027-01-02T00:00:00+00:00';
const earlier = '2027-01-01T00:00:00+00:00';
const context = vm.createContext({ db: { last_scan: lastScan } });
vm.runInContext(template.slice(start, end), context);
const match = context.matchesStatus;
const product = (prices, stamp = earlier, status = 'in_stock') => ({
  status,
  price_history: prices.map((price, i) => ({
    price: String(price), observed_at: i === prices.length - 1 ? stamp : earlier
  }))
});

test('latest price drop and increase include earlier scans', () => {
  const drop = product([20, 15]);
  const rise = product([15, 20]);
  assert.equal(match(drop, 'last_price_drop'), true);
  assert.equal(match(drop, 'last_price_increase'), false);
  assert.equal(match(rise, 'last_price_increase'), true);
  assert.equal(match(rise, 'last_price_drop'), false);
  assert.equal(match(drop, 'price_dropped'), false);
  assert.equal(match(rise, 'price_increased'), false);
});

test('latest change, not any historical change, determines direction', () => {
  assert.equal(match(product([20, 15, 17]), 'last_price_increase'), true);
  assert.equal(match(product([15, 20, 17]), 'last_price_drop'), true);
  assert.equal(match(product([20, 15, 17]), 'last_price_drop'), false);
});

test('this-scan filters distinguish direction and preserve original behavior', () => {
  const drop = product([20, 15], lastScan);
  const rise = product([15, 20], lastScan);
  assert.equal(match(drop, 'price_dropped'), true);
  assert.equal(match(drop, 'price_increased'), false);
  assert.equal(match(rise, 'price_increased'), true);
  assert.equal(match(rise, 'price_dropped'), false);
  assert.equal(match(drop, 'price_changed'), true);
  assert.equal(match(rise, 'price_changed'), true);
});

test('no recorded price change means no price filter match', () => {
  for (const p of [{}, product([]), product([20]), product([20, 20], lastScan)]) {
    for (const s of ['last_price_drop', 'last_price_increase', 'price_dropped',
                     'price_increased', 'price_changed']) {
      assert.equal(match(p, s), false);
    }
  }
});

test('existing stock and discovery filters still work', () => {
  const p = { ...product([20, 15], earlier, 'out_of_stock'),
    first_seen: lastScan, last_restocked: earlier };
  assert.equal(match(p, 'out_of_stock'), true);
  assert.equal(match(p, 'in_stock'), false);
  assert.equal(match(p, 'new'), true);
  assert.equal(match(p, 'restocked'), false);
  assert.equal(match(p, 'all'), true);
  assert.equal(match(p, 'last_price_drop'), true);
});

test('new dropdown values are connected to the actual filter', () => {
  for (const value of ['last_price_drop', 'last_price_increase', 'price_increased']) {
    assert.ok(template.includes('<option value="' + value + '">'));
  }
  assert.ok(template.includes('&& matchesStatus(p,status)'));
});
