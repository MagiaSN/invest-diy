const { test } = require('node:test');
const assert = require('node:assert/strict');
const { days, priceFunction, portfolio, prices, breakEvens } = require('../investdiy/option_payoff/web/model.js');

const today = { date: '2026-01-01', rate: 5, yieldRate: 0 };
const call = {
  type: 'call', side: 'buy', strike: 100, premium: 3, iv: 20, exercise: 'european',
  expiry: '2027-01-01', quantity: 1, multiplier: 100,
};
const put = { ...call, type: 'put' };
const expiry = { ...today, date: call.expiry };
const close = (x, y) => assert.ok(Math.abs(x - y) < 1e-8, `${x} != ${y}`);

test('one-year European call and put, with and without a dividend yield', () => {
  close(priceFunction(call, today)(100), 10.4505835722);
  close(priceFunction(put, today)(100), 5.5735260223);
  const dividend = { ...today, yieldRate: 2 };
  close(priceFunction(call, dividend)(100), 9.2270055082);
  close(priceFunction(put, dividend)(100), 6.3300806275);
  for (const s of [0, 40, 100, 150, 300]) {
    close(priceFunction(call, dividend)(s) - priceFunction(put, dividend)(s),
      s * Math.exp(-0.02) - 100 * Math.exp(-0.05));
  }
});

test('zero IV discounts deterministic cash flows and time zero uses intrinsic value', () => {
  close(priceFunction({ ...call, iv: 0 }, today)(100), 100 - 100 * Math.exp(-0.05));
  close(priceFunction({ ...put, iv: 0 }, today)(50), 100 * Math.exp(-0.05) - 50);
  assert.equal(priceFunction(call, expiry)(110), 10);
  assert.equal(priceFunction(put, expiry)(90), 10);
  assert.equal(priceFunction(put, expiry)(115), 0);
  assert.equal(priceFunction(call, expiry)(0), 0);
});

test('side, contracts and multiplier scale premiums and payoffs per leg', () => {
  const position = portfolio([{ ...put, side: 'sell', quantity: 2, multiplier: 10000 }], expiry);
  assert.equal(position.cash, 60000);
  assert.equal(position.pnl(105), 60000);
  assert.equal(position.pnl(95), -40000);
  const spread = portfolio([{ ...call, strike: 95, premium: 6 },
    { ...call, side: 'sell', strike: 105, premium: 1 }], expiry);
  assert.equal(spread.cash, -500);
  assert.deepEqual([90, 100, 110].map(spread.pnl), [-500, 0, 500]);
});

test('a calendar spread retains the far leg value at first expiry', () => {
  const near = { ...call, side: 'sell', expiry: today.date, premium: 1 };
  const legs = [near, call];
  close(portfolio(legs, today).pnl(100), (10.4505835722 - 2) * 100);
  assert.throws(() => portfolio(legs, expiry), /expiry/);
  assert.equal(days('2028-02-28', '2028-03-01'), 2);
});

test('American exercise is the default and captures the early exercise premium', () => {
  const americanPut = priceFunction({ ...put, exercise: undefined }, today);
  assert.ok(Math.abs(americanPut(100) - 6.0904) < 0.01);
  assert.ok(americanPut(100) > priceFunction(put, today)(100));
  close(americanPut(60), 40);
  close(americanPut(0), 100);
  const americanCall = { ...call, exercise: 'american' };
  close(priceFunction(americanCall, today)(100), priceFunction(call, today)(100));
  const highDividend = { ...today, yieldRate: 10 };
  close(priceFunction(americanCall, highDividend)(200), 100);
  assert.ok(priceFunction(call, highDividend)(200) < 100);
});

test('American puts handle zero and tiny IV, negative rates and expiry', () => {
  const american = { ...put, exercise: 'american' };
  for (const iv of [0, 0.000001]) close(priceFunction({ ...american, iv }, today)(50), 50);
  const negative = { ...today, rate: -2 };
  close(priceFunction(american, negative)(80), priceFunction(put, negative)(80));
  for (const spot of [0, 80, 100, 120]) {
    close(priceFunction(american, expiry)(spot), priceFunction(put, expiry)(spot));
  }
});

test('a mixed portfolio isolates the exercise premium before expiry', () => {
  const legs = [{ ...put, exercise: 'american' }, { ...put, side: 'sell' }];
  const mixed = portfolio(legs, today);
  close(mixed.cash, 0);
  assert.ok(Math.abs(mixed.pnl(100) - 51.69) < 1);
  close(portfolio(legs, expiry).pnl(100), 0);
});

test('the price axis scales with IV and time, with strike coverage and a minimum width', () => {
  const grid = prices(100, 20, 365, [call]);
  close(grid[0], 40);
  close(grid.at(-1), 160);
  close(prices(100, 10, 365, [call]).at(-1), 130);
  close(prices(100, 20, 365 / 4, [call]).at(-1), 130);
  close(prices(100, 0, 30, [call]).at(-1), 105);
  const wide = prices(100, 20, 0, [{ strike: 10 }, { strike: 250 }]);
  assert.ok(wide[0] < 10 && wide.at(-1) > 250);
  assert.ok(wide.includes(10) && wide.includes(250));
});

test('sampling preserves closely spaced strikes, clips negative prices, and finds both straddle roots', () => {
  const grid = prices(100, 130, 365, [call, put, { ...put, strike: 100.005 }]);
  assert.equal(grid[0], 0);
  assert.ok(grid.includes(100.005));
  const { pnl } = portfolio([call, put], expiry);
  assert.deepEqual(breakEvens(grid.map((x) => ({ x, y: pnl(x) }))), [[94, 94], [106, 106]]);
});

test('flat, tangent and offsetting positions have well-defined break-even intervals', () => {
  const roots = (legs) => {
    const { pnl } = portfolio(legs, expiry);
    return breakEvens(prices(100, 0, 0, legs).map((x) => ({ x, y: pnl(x) })));
  };
  assert.deepEqual(roots([{ ...call, premium: 0 }]), [[95, 100]]);
  assert.deepEqual(roots([call, { ...call, side: 'sell' }]), [[95, 105]]);
  assert.deepEqual(roots([{ ...call, premium: 0 }, { ...put, premium: 0 }]), [[100, 100]]);
  assert.deepEqual(roots([{ ...call, premium: 30 }]), []);
});
