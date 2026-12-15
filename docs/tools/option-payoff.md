# Option Portfolio P&L

Open the [public calculator](https://invest-diy.surge.sh/option-payoff/) or [run it locally](http://localhost:8765/option-payoff/) after starting the toolbox server. The calculator runs entirely in the browser. It uses manual inputs and illustrative examples. It fetches no market data and resets on reload.

## Comparing portfolios

1. Enter spot, default annualized IV in percent, the annual risk-free rate (default 4.5%) and the annual dividend yield. The price axis adjusts automatically.
2. Edit the initial bull call spread, add or remove legs, or load a different example. New legs default to American exercise and inherit the default IV. Enter a leg IV to override it, including zero. Clear it to resume using the default. Loading an example replaces the active portfolio and scales its strikes and premiums to the current spot.
3. Use **Copy to compare** to create an independent copy. Up to four portfolios share one underlying and one valuation date. Select a portfolio to edit its legs and see its entry cash flow, P&L at the entered spot and approximate break-even prices within the chart.
4. Move the date slider from the browser's local date at page load through the earliest expiry across all portfolios. Solid lines show P&L on the selected date. The optional dashed line shows today's P&L for the active portfolio. Hover or touch the chart to inspect a scenario.

## Calculation

Each leg takes a side, call or put, exercise style, strike, entry premium per underlying unit, optional IV override, expiry date, contract count and units per contract. All legs must use the same currency. For a long position the signed unit count is contracts times multiplier. For a short position it is negative.

- Entry cash flow is the sum of minus the signed unit count times the premium.
- Portfolio P&L is the sum of signed unit counts times the difference between scenario option values and entry premiums.
- Expiring calls use the positive part of spot minus strike. Expiring puts use the positive part of strike minus spot.
- European legs use the [Black–Scholes–Merton formulas with continuous dividends](https://www.kent.ac.uk/learning/documents/slas-documents/black-scholes-merton.pdf#page=29). Time is actual calendar days divided by 365. Rates and each leg's IV are held fixed across the price grid.
- American legs use a [binomial tree with a European continuation value on the final step](https://business.columbia.edu/sites/default/files-efs/pubfiles/3979/broadie_recent_advances.pdf#page=4). At each of 160 steps the holder can take the greater of exercise value and discounted continuation value. With step length Δt and h = IV × √Δt in decimal units, the two spot multipliers are exp((r − q)Δt ± h) and the up probability is 1 / (1 + exp(h)). The price is floored at both immediate exercise and the European value. When early exercise cannot improve value, the model uses the European formula directly.

The initial half-width is spot × max(5%, 3 × default IV × √(days to first expiry / 365)), using decimal IV. The chart extends the bounds to include every strike with a buffer of 2% of spot and clips the lower end at zero. The horizontal scale stays fixed as the valuation date moves. The chart samples 600 equal intervals plus spot and strikes. Break-evens use linear interpolation across sign changes. Adjacent zero samples appear as an interval. Sampling can miss narrow features and tangencies.

The scenario assumes all legs remain open through the valuation date. It does not simulate past assignment or exercise paths. The model excludes intraday time, fees, margin and financing of premiums.

## Validation

Run `node --test tests/test_option_payoff.cjs` for European and American pricing benchmarks, mixed exercise styles, IV scaling, expiry boundaries, position sizing, calendar spreads and break-evens. With the default example at expiry, the 95/105 spread costs 500, breaks even at 100 and earns 500 at or above 105.
