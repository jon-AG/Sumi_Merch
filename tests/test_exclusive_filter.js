// Run with Node.js 18+: node --test tests/test_exclusive_filter.js
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');
const template = fs.readFileSync(path.join(__dirname,
  '../templates/dashboard_template.html'), 'utf8');
const start = template.indexOf('const isNew =');
const end = template.indexOf('function deltaText');
assert.ok(start >= 0 && end > start);
const context = vm.createContext({db:{last_scan:'2027-01-02T00:00:00+00:00'}});
vm.runInContext(template.slice(start,end),context);
const {matchesExclusive, matchesStatus} = context;
test('exclusive-only filter matches confirmed exclusive listings', () => {
  assert.equal(matchesExclusive({exclusive:true},true),true);
  assert.equal(matchesExclusive({exclusive:false},true),false);
  assert.equal(matchesExclusive({},true),false);
  assert.equal(matchesExclusive({exclusive:null},true),false);
  assert.equal(matchesExclusive({exclusive:'true'},true),false);
});
test('disabled filter leaves all products visible', () => {
  for(const p of [{exclusive:true},{exclusive:false},{}]) {
    assert.equal(matchesExclusive(p,false),true);
  }
});
test('can be combined with price and stock filters', () => {
  const drop = {exclusive:true,status:'in_stock',price_history:[
    {price:'20',observed_at:'2027-01-01'},{price:'15',observed_at:'2027-01-02'}]};
  const nonExclusive = {...drop,exclusive:false};
  const rise = {...drop,price_history:[{price:'15'},{price:'20'}]};
  const filtered = [drop,nonExclusive,rise].filter(p =>
    matchesStatus(p,'last_price_drop') && matchesExclusive(p,true));
  assert.deepEqual(filtered,[drop]);
  assert.equal(matchesStatus(drop,'in_stock') && matchesExclusive(drop,true),true);
  assert.equal(matchesStatus(drop,'out_of_stock') && matchesExclusive(drop,true),false);
});
test('checkbox is connected to the dashboard filter and change event', () => {
  assert.ok(template.includes('type="checkbox" id="exclusiveOnly"'));
  assert.ok(template.includes("exclusiveOnly=$('exclusiveOnly').checked"));
  assert.ok(template.includes('&& matchesExclusive(p,exclusiveOnly)'));
  assert.ok(template.includes("['search','status','sort','exclusiveOnly']"));
});
