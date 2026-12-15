(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const { t } = i18n;
  const model = window.optionPayoff;
  const today = d3.timeFormat('%Y-%m-%d')(new Date());
  const after = (n) => new Date(Date.parse(today) + n * 86400000).toISOString().slice(0, 10);
  const colors = Object.fromEntries(['A', 'B', 'C', 'D'].map((id, i) => [id, kit.series()[i]]));
  const groups = new Map();
  const date = $('date'), slider = $('days');
  const tooltip = kit.tip($('chart').parentElement);
  const fmtPrice = (value) => d3.format(value < 1 ? '.6~g' : ',.4~f')(value);
  const money = (value) => (value >= 0.005 ? '+' : '') + kit.fmtNum(value, 2);
  let active;

  function example(name) {
    const spot = $('spot').valueAsNumber;
    const scale = (percent) => +(spot * percent / 100).toPrecision(9);
    const leg = (side, type, strike, premium, term = 30) => ({
      side, type, strike: scale(strike), premium: scale(premium),
      exercise: 'american', iv: '', expiry: after(term), quantity: 1, multiplier: 100,
    });
    return {
      call: [leg('buy', 'call', 100, 3)],
      bull: [leg('buy', 'call', 95, 6), leg('sell', 'call', 105, 1)],
      bear: [leg('buy', 'put', 105, 6), leg('sell', 'put', 95, 1)],
      straddle: [leg('buy', 'call', 100, 3), leg('buy', 'put', 100, 3)],
      condor: [leg('buy', 'put', 90, 0.3), leg('sell', 'put', 95, 1),
        leg('sell', 'call', 105, 1), leg('buy', 'call', 110, 0.3)],
      calendar: [leg('sell', 'call', 100, 3), leg('buy', 'call', 100, 5.2, 90)],
    }[name];
  }

  function addLeg(values) {
    const panel = groups.get(active);
    const row = $('leg').content.firstElementChild.cloneNode(true);
    row.querySelector('[name=expiry]').min = today;
    for (const field of row.querySelectorAll('[name]')) field.value = values[field.name];
    row.querySelector('button').onclick = () => {
      row.remove();
      update();
    };
    panel.append(row);
    i18n.apply(row);
  }

  function readLeg(row) {
    return Object.fromEntries(Array.from(row.querySelectorAll('[name]'), (field) =>
      [field.name, field.type === 'number' && field.value !== '' ? field.valueAsNumber : field.value]));
  }

  function select(id) {
    active = id;
    for (const [key, panel] of groups) panel.hidden = key !== id;
    $('tabs').replaceChildren();
    for (const key of groups.keys()) {
      const button = document.createElement('button');
      button.textContent = t('portfolio', { id: key });
      button.style.setProperty('--series', colors[key]);
      button.setAttribute('aria-pressed', key === active);
      button.onclick = () => select(key);
      $('tabs').append(button);
    }
    $('legs-title').textContent = t('legs', { id });
    $('overlay-label').textContent = t('overlay', { id });
    $('cash-label').textContent = t('cash', { id });
    $('remove').hidden = groups.size === 1;
    update();
  }

  function create(legs) {
    active = Object.keys(colors).find((id) => !groups.has(id));
    const panel = document.createElement('div');
    groups.set(active, panel);
    $('portfolios').append(panel);
    legs.forEach(addLeg);
    select(active);
  }

  function validationMessage(field) {
    const { name, id, min, max } = field;
    let reason = 'required';
    if (name === 'expiry') reason = 'validExpiry';
    else if (id === 'date') reason = 'validDate';
    else if (field.value) {
      if (max) reason = 'bounds';
      else if (name === 'quantity') reason = 'integer';
      else reason = +min > 0 ? 'positive' : 'nonnegative';
    }
    const args = { field: t(name || id), reason: t(reason, { min, max }) };
    const row = field.closest('.leg');
    if (!row) return t('invalid', args);
    const [key, panel] = [...groups].find(([, panel]) => panel.contains(row));
    return t('invalidLeg', { ...args, id: key, n: [...panel.children].indexOf(row) + 1 });
  }

  function syncDates() {
    const expiries = [...document.querySelectorAll('[name=expiry]')];
    if (!expiries.every((el) => el.validity.valid)) return;
    const first = d3.min(expiries, (el) => el.value);
    // Follow the first expiry when pinned there, preserving earlier user scenarios.
    if (first !== date.max) {
      if (date.value === date.max || date.value > first) date.value = first;
      date.max = first;
    }
    slider.max = model.days(today, first);
    slider.disabled = first === today;
    if (date.validity.valid) slider.value = model.days(today, date.value);
    $('first').textContent = t('first', { days: slider.max });
    $('overlay').disabled = date.value === today;
  }

  function update() {
    tooltip.hide();
    const panel = groups.get(active);
    for (const button of panel.querySelectorAll('.delete')) button.disabled = panel.childElementCount === 1;
    for (const field of panel.querySelectorAll('[name=iv]')) field.placeholder = $('defaultIv').value;
    syncDates();
    const invalid = document.querySelector('main input:invalid');
    $('chart-date').textContent = invalid ? '' : date.value;
    $('copy').disabled = groups.size === Object.keys(colors).length || !!invalid;
    $('example').disabled = !$('spot').validity.valid;
    $('add').disabled = !$('spot').validity.valid;
    $('chart').replaceChildren();
    $('legend').replaceChildren();
    $('error').hidden = true;
    const fail = (message) => {
      $('error').textContent = message;
      $('error').hidden = false;
      for (const id of ['cash', 'spot-pnl', 'roots']) $(id).textContent = '—';
    };
    if (invalid) return fail(validationMessage(invalid));

    const scenario = { date: date.value, rate: $('rate').valueAsNumber, yieldRate: $('yield').valueAsNumber };
    const spot = $('spot').valueAsNumber;
    const defaultIv = $('defaultIv').valueAsNumber;
    const portfolios = [...groups].map(([id, panel]) => ({
      id, legs: Array.from(panel.children, readLeg), label: t('portfolio', { id }), color: colors[id],
    }));
    const selected = portfolios.find((p) => p.id === active);
    const legs = portfolios.flatMap((p) => p.legs);
    for (const leg of legs) if (leg.iv === '') leg.iv = defaultIv;
    const grid = model.prices(spot, defaultIv, Number(slider.max), legs);
    if ($('overlay').checked && date.value !== today) {
      portfolios.push({ legs: selected.legs, label: t('todayLine', { id: active }), color: 'var(--fg-muted)', dashed: true });
    }
    for (const p of portfolios) {
      Object.assign(p, model.portfolio(p.legs, p.dashed ? { ...scenario, date: today } : scenario));
      p.points = grid.map((x) => ({ x, y: p.pnl(x) }));
      if (!Number.isFinite(p.cash) || p.points.some(({ x, y }) => !Number.isFinite(x) || !Number.isFinite(y))) {
        return fail(t('numeric'));
      }
    }
    const roots = model.breakEvens(selected.points);
    $('cash').textContent = money(selected.cash);
    const atSpot = selected.pnl(spot);
    $('spot-pnl').textContent = money(atSpot);
    $('spot-pnl').className = kit.signCls(Math.abs(atSpot) < 0.005 ? 0 : atSpot);
    $('roots').textContent = roots.map(([a, b]) => a === b ? fmtPrice(a) : fmtPrice(a) + ' – ' + fmtPrice(b)).join(' / ') || '—';
    draw(portfolios, selected, roots, spot, grid);
  }

  function draw(series, selected, roots, spot, grid) {
    for (const p of series) {
      const label = d3.select('#legend').append('span');
      label.append('i').attr('class', 'line').style('border-top', '2px ' + (p.dashed ? 'dashed ' : 'solid ') + p.color);
      label.append('span').text(p.label);
    }
    const width = $('chart').clientWidth, height = $('chart').clientHeight;
    const left = 52, right = width - 18, top = 28, bottom = height - 43;
    const values = series.flatMap((p) => p.points.map((point) => point.y));
    const low = Math.min(0, d3.min(values)), high = Math.max(0, d3.max(values));
    const pad = (high - low || 1) * 0.08;
    const x = d3.scaleLinear(d3.extent(grid), [left, right]);
    const y = d3.scaleLinear([low - pad, high + pad], [bottom, top]);
    const svg = d3.select('#chart').append('svg').attr('width', width).attr('height', height);
    svg.append('g').attr('transform', 'translate(0,' + bottom + ')')
      .call(d3.axisBottom(x).ticks(Math.floor(width / 85)).tickSizeOuter(0).tickPadding(5));
    svg.append('g').attr('transform', 'translate(' + left + ',0)')
      .call(d3.axisLeft(y).ticks(6, '~s').tickSize(left - right).tickPadding(8))
      .call((g) => g.select('.domain').remove());
    svg.append('text').attr('x', (left + right) / 2).attr('y', height - 2)
      .attr('text-anchor', 'middle').text(t('price'));
    svg.append('line').attr('x1', left).attr('x2', right).attr('y1', y(0)).attr('y2', y(0)).attr('stroke', 'var(--fg-muted)');
    svg.append('line').attr('x1', x(spot)).attr('x2', x(spot)).attr('y1', top).attr('y2', bottom)
      .attr('stroke', 'var(--muted-series)').attr('stroke-dasharray', '4 4');
    svg.append('text').attr('x', x(spot)).attr('y', 16).attr('text-anchor', 'middle')
      .text(t('spotMark', { price: fmtPrice(spot) }));
    const line = d3.line().x((p) => x(p.x)).y((p) => y(p.y));
    const area = d3.area().x((p) => x(p.x)).y0(y(0)).y1((p) => y(p.y));
    svg.append('path').attr('d', area(selected.points)).attr('fill', selected.color).attr('opacity', 0.08);
    for (const p of [...series.filter((p) => p !== selected), selected]) {
      svg.append('path').attr('class', 'curve').attr('d', line(p.points)).attr('fill', 'none')
        .attr('stroke', p.color).attr('stroke-width', p === selected ? 2.8 : 1.9)
        .attr('stroke-dasharray', p.dashed ? '6 4' : null);
    }
    svg.selectAll('.root').data([...new Set(roots.flat())]).join('circle').attr('class', 'root')
      .attr('cx', x).attr('cy', y(0)).attr('r', 4).attr('stroke', selected.color)
      .attr('stroke-width', 2).attr('fill', 'var(--panel)');

    const cursor = svg.append('g').style('display', 'none');
    cursor.append('line').attr('y1', top).attr('y2', bottom).attr('stroke', 'var(--axis)');
    const dots = cursor.selectAll('circle').data(series).join('circle')
      .attr('r', 4).attr('fill', (p) => p.color).attr('stroke', 'var(--panel)');
    svg.on('pointermove pointerdown', (event) => {
      const px = Math.max(left, Math.min(right, d3.pointer(event)[0]));
      const price = x.invert(px);
      cursor.style('display', null).attr('transform', 'translate(' + px + ',0)');
      dots.attr('cy', (p) => y(p.pnl(price)));
      tooltip.show(event, [{ text: t('price') + '  ' + fmtPrice(price) },
        ...series.map((p) => ({ color: p.color, text: p.label + '  ' + money(p.pnl(price)) }))]);
    }).on('pointerleave pointercancel', () => {
      tooltip.hide();
      cursor.style('display', 'none');
    });
  }

  date.min = today;
  $('settings').oninput = (event) => {
    if (event.target === slider) date.value = after(slider.valueAsNumber);
    update();
  };
  $('today').onclick = () => { date.value = today; update(); };
  $('first').onclick = () => { date.value = date.max; update(); };
  $('portfolios').oninput = update;
  $('add').onclick = () => { addLeg(example('call')[0]); update(); };
  $('example').onchange = (event) => {
    groups.get(active).replaceChildren();
    example(event.target.value).forEach(addLeg);
    event.target.value = '';
    update();
  };
  $('copy').onclick = () => create(Array.from(groups.get(active).children, readLeg));
  $('remove').onclick = () => {
    groups.get(active).remove();
    groups.delete(active);
    select(groups.keys().next().value);
  };
  create(example('bull'));
  i18n.onChange(() => select(active));
  new ResizeObserver(update).observe($('chart'));
})();
