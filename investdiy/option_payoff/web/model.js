/* Option scenarios. Dates are calendar days, rates and IV are percentages. */
(function (root) {
  'use strict';

  const days = (from, to) => (Date.parse(to) - Date.parse(from)) / 86400000;

  // Integrate the normal density using the series for Phi(x) / phi(x)
  // after subtracting the constant 1/2 from Phi.
  function cdf(x) {
    if (Math.abs(x) >= 8) return x < 0 ? 0 : 1;
    let term = x, sum = x;
    for (let i = 3; i < 201; i += 2) {
      term *= x * x / i;
      sum += term;
      if (Math.abs(term) < 1e-16 * Math.abs(sum) || term === 0) break;
    }
    return 0.5 + sum * Math.exp(-x * x / 2) / Math.sqrt(2 * Math.PI);
  }

  function european(direction, strike, sigma, time, r, q) {
    const discountedStrike = strike * Math.exp(-r * time);
    const carry = Math.exp(-q * time);
    const vol = sigma * Math.sqrt(time);
    return (spot) => {
      const underlying = spot * carry;
      if (vol === 0 || spot === 0) return Math.max(0, direction * (underlying - discountedStrike));
      const d1 = Math.log(underlying / discountedStrike) / vol + vol / 2;
      const d2 = d1 - vol;
      return Math.max(0, direction * (underlying * cdf(direction * d1) - discountedStrike * cdf(direction * d2)));
    };
  }

  function priceFunction({ type, strike, iv, expiry, exercise = 'american' }, { date, rate, yieldRate }) {
    const time = days(date, expiry) / 365;
    if (!(time >= 0)) throw new RangeError('expiry');
    const direction = type === 'call' ? 1 : -1;
    const sigma = iv / 100, r = rate / 100, q = yieldRate / 100;
    const hold = european(direction, strike, sigma, time, r, q);
    const noEarlyExercise = type === 'call' ? q <= 0 && r >= 0 : r <= 0 && q >= 0;
    if (time === 0 || exercise === 'european' || noEarlyExercise) return hold;

    // Center the branches on forward growth. Their probability stays valid
    // even for tiny IV, with p*exp(h) + (1-p)*exp(-h) = 1.
    const steps = 160, dt = time / steps, h = sigma * Math.sqrt(dt);
    const discount = Math.exp(-r * dt);
    const up = discount / (1 + Math.exp(h)), down = discount - up;
    const growth = (r - q) * dt;
    const lastStep = european(direction, strike, sigma, dt, r, q);
    const factors = Float64Array.from({ length: steps }, (_, j) => Math.exp((2 * j - steps + 1) * h));
    const drift = Float64Array.from({ length: steps }, (_, i) => Math.exp(i * growth + (steps - 1 - i) * h));
    const values = new Float64Array(steps);
    return (spot) => {
      // Smooth the last step using the European continuation value.
      for (let j = 0; j < steps; j++) {
        const s = spot * drift[steps - 1] * factors[j];
        values[j] = Math.max(direction * (s - strike), lastStep(s));
      }
      for (let i = steps - 2; i >= 0; i--) {
        const base = spot * drift[i];
        for (let j = 0; j <= i; j++) {
          const intrinsic = direction * (base * factors[j] - strike);
          values[j] = Math.max(intrinsic, down * values[j] + up * values[j + 1]);
        }
      }
      return Math.max(values[0], hold(spot), direction * (spot - strike));
    };
  }

  function portfolio(legs, scenario) {
    const positions = legs.map((leg) => ({
      units: (leg.side === 'buy' ? 1 : -1) * leg.quantity * leg.multiplier,
      premium: leg.premium,
      price: priceFunction(leg, scenario),
    }));
    const cash = positions.reduce((sum, p) => sum - p.units * p.premium, 0);
    const pnl = (spot) => positions.reduce((sum, p) => sum + p.units * (p.price(spot) - p.premium), 0);
    return { cash, pnl };
  }

  function prices(spot, iv, horizonDays, legs) {
    // Keep the same scale as the valuation date slides. Include every strike
    // with padding even at zero IV or on the expiry date.
    const width = spot * Math.max(0.05, 3 * iv / 100 * Math.sqrt(horizonDays / 365));
    let low = spot - width, high = spot + width;
    for (const { strike } of legs) {
      low = Math.min(low, strike - spot * 0.02);
      high = Math.max(high, strike + spot * 0.02);
    }
    low = Math.max(0, low);
    const grid = new Set([low, high, spot]);
    for (let i = 1; i < 600; i++) grid.add(low + (high - low) * i / 600);
    // Preserve even narrow spreads and exact intrinsic-value corners.
    for (const { strike } of legs) grid.add(strike);
    return [...grid].sort((a, b) => a - b);
  }

  // Interpolate sign changes and collapse contiguous zero samples to intervals.
  function breakEvens(points) {
    const roots = [];
    const zero = (p) => Math.abs(p.y) < 1e-9;
    for (let i = 0; i < points.length; i++) {
      const a = points[i], b = points[i + 1];
      if (zero(a)) {
        while (points[i + 1] && zero(points[i + 1])) i++;
        roots.push([a.x, points[i].x]);
      } else if (b && !zero(b) && Math.sign(a.y) !== Math.sign(b.y)) {
        const x = a.x + (b.x - a.x) * (-a.y / (b.y - a.y));
        roots.push([x, x]);
      }
    }
    return roots;
  }

  const api = { days, priceFunction, portfolio, prices, breakEvens };
  if (typeof module !== 'undefined') module.exports = api;
  else root.optionPayoff = api;
})(globalThis);
