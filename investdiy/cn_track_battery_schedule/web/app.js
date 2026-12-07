(async function () {
  const t = i18n.t;
  const parseMonth = d3.utcParse('%Y-%m');
  const monthKey = d3.utcFormat('%Y-%m');
  const monthLabel = (date) => date.toLocaleDateString(i18n.lang, {
    year: 'numeric', month: 'short', timeZone: 'UTC',
  });
  const fmt1 = (v) => Number(v).toFixed(1).replace(/\.0$/, '');
  const valueLabel = (r) => ({ above: '>', at_least: '≥', estimate: '≈', revised_approx: '≈', approx: '≈' }[r.qualifier] || '') + r.gwh;
  const isInferred = (r) => r.attribution === 'survey_a' || r.attribution === 'citi_a';
  const provenanceLabel = (r) => t('attribution.' + (r.attribution || 'named'));
  const latestLabel = (r) => t('latest', {
    month: monthLabel(r.date),
    qualifier: isInferred(r) ? provenanceLabel(r) : t(r.qualifier || 'reported'),
  });

  function followupLabel(row) {
    return t('followup.' + row.followup_kind, { pct: row.followup_mom_pct });
  }

  function setLegend(el, items) {
    if (!items || !items.length) {
      el.hidden = true;
      el.replaceChildren();
      return;
    }
    el.hidden = false;
    el.replaceChildren(...items.map((item) => {
      const span = document.createElement('span');
      const sw = document.createElement('i');
      sw.style.background = item.color;
      if (item.dashed) {
        sw.style.border = `1px dashed ${item.stroke || item.color}`;
        sw.style.background = item.bg || item.color;
      }
      span.append(sw, item.label);
      return span;
    }));
  }

  function chartFrame(card, id, dates, maxVal) {
    const box = card.querySelector('.chart');
    kit.ready(box);
    const width = box.clientWidth;
    const height = box.clientHeight;
    const left = 40;
    const base = height - 32;
    const x = d3.scaleBand().domain(dates.map(monthKey)).range([left, width - 24]).padding(0.24);
    const y = d3.scaleLinear().domain([0, maxVal || 1]).nice(4).range([base, 20]);
    const svg = d3.select(box).append('svg').attr('width', width).attr('height', height)
      .attr('role', 'img').attr('aria-label', t('chartLabel', { series: t(id) }));
    const axis = svg.append('g').attr('transform', `translate(${left},0)`)
      .call(d3.axisLeft(y).ticks(4).tickSize(left - width + 24).tickPadding(5));
    axis.select('.domain').remove();
    const stride = Math.max(1, Math.ceil(dates.length / Math.max(1, (width - left) / 66)));
    const ticks = dates.filter((_, i) => i % stride === 0).map(monthKey);
    const bottom = svg.append('g').attr('transform', `translate(0,${base})`)
      .call(d3.axisBottom(x).tickValues(ticks).tickFormat((key) => monthLabel(parseMonth(key))).tickSizeOuter(0));
    kit.axisStyle(axis, bottom);
    const barWidth = Math.min(x.bandwidth(), 45);
    const center = (m) => x(m) + x.bandwidth() / 2;
    const tip = kit.tip(card);
    tip.hide();
    return { box, svg, x, y, base, barWidth, center, tip };
  }

  function drawSimpleBars(card, id, data, range, tooltipLines) {
    const [start, end] = range;
    const dates = d3.utcMonth.range(d3.utcMonth.ceil(start), d3.utcMonth.offset(d3.utcMonth.floor(end), 1));
    const visible = data.filter((r) => r.date >= start && r.date <= end);
    const box = card.querySelector('.chart');
    if (!visible.length) {
      kit.ready(box);
      box.textContent = t('noRange');
      return;
    }
    const { svg, x, y, base, barWidth, center, tip } = chartFrame(card, id, dates, d3.max(visible, (r) => +r.gwh));
    const bars = svg.selectAll('rect').data(visible).join('rect')
      .attr('x', (r) => center(r.month) - barWidth / 2).attr('width', barWidth)
      .attr('y', (r) => y(+r.gwh)).attr('height', (r) => Math.max(0, base - y(+r.gwh)))
      .attr('fill', (r) => (['above', 'at_least'].includes(r.qualifier) ? 'var(--panel)' : 'var(--series)'))
      .attr('stroke', 'var(--series)').attr('rx', 2)
      .attr('class', (r) => (isInferred(r) ? 'inferred' : (r.qualifier === 'approx' ? 'approx' : null)));
    bars.on('pointermove', (event, r) => tip.show(event, tooltipLines(r))).on('pointerleave', tip.hide);
    if (x.step() > 27) {
      svg.selectAll('.value').data(visible).join('text').attr('class', 'value')
        .attr('text-anchor', 'middle').attr('x', (r) => center(r.month)).attr('y', (r) => y(+r.gwh) - 5)
        .text((r) => valueLabel(r));
    }
  }

  function drawOverlayBars(card, id, totals, cvByMonth, range, tooltipLines) {
    const [start, end] = range;
    const dates = d3.utcMonth.range(d3.utcMonth.ceil(start), d3.utcMonth.offset(d3.utcMonth.floor(end), 1));
    const visible = totals.filter((r) => r.date >= start && r.date <= end);
    const box = card.querySelector('.chart');
    if (!visible.length) {
      kit.ready(box);
      box.textContent = t('noRange');
      return;
    }
    const { svg, x, y, base, barWidth, center, tip } = chartFrame(card, id, dates, d3.max(visible, (r) => +r.gwh));
    const groups = svg.selectAll('.bar-group').data(visible).join('g').attr('class', 'bar-group');
    groups.append('rect')
      .attr('x', (r) => center(r.month) - barWidth / 2).attr('width', barWidth)
      .attr('y', (r) => y(+r.gwh)).attr('height', (r) => Math.max(0, base - y(+r.gwh)))
      .attr('fill', 'var(--series)').attr('fill-opacity', 0.45).attr('stroke', 'var(--series)').attr('rx', 2);
    groups.filter((r) => cvByMonth.has(r.month)).append('rect')
      .attr('x', (r) => center(r.month) - barWidth / 2).attr('width', barWidth)
      .attr('y', (r) => y(+cvByMonth.get(r.month).gwh))
      .attr('height', (r) => Math.max(0, base - y(+cvByMonth.get(r.month).gwh)))
      .attr('fill', 'var(--series-alt)').attr('stroke', 'var(--series-alt)').attr('rx', 2)
      .attr('class', (r) => (cvByMonth.get(r.month).qualifier === 'approx' ? 'approx' : null));
    groups.on('pointermove', (event, r) => tip.show(event, tooltipLines(r, cvByMonth.get(r.month))))
      .on('pointerleave', tip.hide);
    if (x.step() > 27) {
      svg.selectAll('.value').data(visible).join('text').attr('class', 'value')
        .attr('text-anchor', 'middle').attr('x', (r) => center(r.month)).attr('y', (r) => y(+r.gwh) - 5)
        .text((r) => valueLabel(r));
    }
  }

  function drawChemistryBars(card, id, data, range, tooltipLines) {
    const [start, end] = range;
    const dates = d3.utcMonth.range(d3.utcMonth.ceil(start), d3.utcMonth.offset(d3.utcMonth.floor(end), 1));
    const visible = data.filter((r) => r.date >= start && r.date <= end && r.lfp_gwh && r.ncm_gwh);
    const box = card.querySelector('.chart');
    if (!visible.length) {
      kit.ready(box);
      box.textContent = t('noRange');
      return;
    }
    const { svg, x, y, base, barWidth, center, tip } = chartFrame(card, id, dates, d3.max(visible, (r) => +r.gwh));
    const groups = svg.selectAll('.chem-group').data(visible).join('g').attr('class', 'chem-group');
    groups.each(function (r) {
      const g = d3.select(this);
      const lfp = +r.lfp_gwh;
      const ncm = +r.ncm_gwh;
      const other = Math.max(0, +r.gwh - lfp - ncm);
      const bx = center(r.month) - barWidth / 2;
      const segments = [
        { y0: 0, y1: lfp, color: 'var(--s4)' },
        { y0: lfp, y1: lfp + ncm, color: 'var(--s2)' },
      ];
      if (other > 0.05) segments.push({ y0: lfp + ncm, y1: +r.gwh, color: 'var(--muted-series)' });
      for (const seg of segments) {
        g.append('rect')
          .attr('x', bx).attr('width', barWidth)
          .attr('y', y(seg.y1)).attr('height', Math.max(0, y(seg.y0) - y(seg.y1)))
          .attr('fill', seg.color);
      }
    });
    groups.on('pointermove', (event, r) => tip.show(event, tooltipLines(r))).on('pointerleave', tip.hide);
    if (x.step() > 27) {
      svg.selectAll('.value').data(visible).join('text').attr('class', 'value')
        .attr('text-anchor', 'middle').attr('x', (r) => center(r.month)).attr('y', (r) => y(+r.gwh) - 5)
        .text((r) => valueLabel(r));
    }
  }

  function cloneCard(container, cls, options) {
    const card = document.querySelector('#series-card').content.firstElementChild.cloneNode(true);
    card.classList.add(cls);
    const control = card.querySelector('.series-view');
    const select = control.querySelector('select');
    if (options && options.length) {
      for (const opt of options) {
        const el = document.createElement('option');
        el.value = opt.value;
        el.dataset.i18n = opt.key;
        el.textContent = t(opt.key);
        select.append(el);
      }
      for (const item of control.querySelectorAll('[data-i18n]')) item.textContent = t(item.dataset.i18n);
    } else {
      control.remove();
    }
    container.append(card);
    return { card, select: options && options.length ? select : null };
  }

  function appendScheduleRecord(cell, r) {
    cell.append(valueLabel(r) + ' GWh');
    if (r.series === 'catl') {
      const attribution = document.createElement('small');
      attribution.className = 'attribution';
      attribution.textContent = provenanceLabel(r);
      cell.append(attribution);
    }
    if (r.previous_plan_gwh) {
      const prior = document.createElement('span');
      prior.className = 'previous';
      prior.textContent = t('earlier', { value: r.previous_plan_gwh });
      cell.append(prior);
    }
    const link = document.createElement('a');
    link.href = r.url;
    link.target = '_blank';
    link.rel = 'noopener';
    link.className = 'source';
    link.textContent = t('source.' + r.source) + ' · ' + r.as_of;
    cell.append(link);
    if (r.lfp_gwh) {
      const split = document.createElement('span');
      split.className = 'previous';
      split.textContent = t(r.prior_lfp_gwh ? 'chemistry' : 'chemistrySplit', {
        prior: r.prior_lfp_gwh, lfp: r.lfp_gwh, ncm: r.ncm_gwh,
      });
      cell.append(split);
    }
    if (r.followup_kind) {
      const update = document.createElement('a');
      update.className = 'followup';
      update.href = r.followup_url;
      update.target = '_blank';
      update.rel = 'noopener';
      update.textContent = r.followup_as_of + ' · ' + followupLabel(r);
      cell.append(update);
    }
  }

  function appendActualRecord(cell, r, extraNotes) {
    cell.append(valueLabel(r) + ' GWh');
    for (const noteText of extraNotes) {
      const span = document.createElement('span');
      span.className = 'previous';
      span.textContent = noteText;
      cell.append(span);
    }
    const link = document.createElement('a');
    link.href = r.url;
    link.target = '_blank';
    link.rel = 'noopener';
    link.className = 'source';
    link.textContent = t('source.' + r.source) + ' · ' + r.as_of;
    cell.append(link);
  }

  const status = document.querySelector('#status');
  try {
    const [scheduleRows, actualRows] = await Promise.all([
      kit.csv('data/monthly.csv'),
      kit.csv('data/actuals.csv'),
    ]);
    scheduleRows.forEach((r) => { r.date = parseMonth(r.month); });
    actualRows.forEach((r) => { r.date = parseMonth(r.month); });

    const priority = { named: 0, survey_a: 1, citi_a: 2 };
    scheduleRows.sort((a, b) => a.date - b.date || (priority[a.attribution] || 0) - (priority[b.attribution] || 0));
    actualRows.sort((a, b) => a.date - b.date);

    const min = parseMonth('2025-01');
    const today = new Date();
    const shanghaiMonth = new Intl.DateTimeFormat('sv-SE', {
      year: 'numeric', month: '2-digit', timeZone: 'Asia/Shanghai',
    }).format(today);
    const scheduleMax = d3.max([parseMonth(shanghaiMonth), d3.max(scheduleRows, (r) => r.date)]);
    const actualMax = d3.max(actualRows, (r) => r.date) || parseMonth(shanghaiMonth);
    const scheduleMonths = d3.utcMonth.range(min, d3.utcMonth.offset(scheduleMax, 1)).map(monthKey);
    const actualMonths = d3.utcMonth.range(min, d3.utcMonth.offset(actualMax, 1)).map(monthKey);

    const schedByMonth = d3.group(scheduleRows, (r) => r.month, (r) => r.series);
    const actualBySeries = d3.group(actualRows, (r) => r.series);
    const actualMap = new Map();
    for (const r of actualRows) {
      if (!actualMap.has(r.series)) actualMap.set(r.series, new Map());
      actualMap.get(r.series).set(r.month, r);
    }
    const getActual = (seriesId, month) => actualMap.get(seriesId)?.get(month);

    const asof = d3.max([
      d3.max(scheduleRows, (r) => r.as_of),
      d3.max(actualRows, (r) => r.as_of),
    ]);

    // ---- Section 1: Production plans ----
    const schedHost = document.querySelector('#schedule-charts');
    for (const id of ['mainland', 'catl']) {
      const combined = scheduleMonths.map((month) => schedByMonth.get(month)?.get(id)?.[0]).filter(Boolean);
      const catlOpts = id === 'catl' ? [
        { value: '', key: 'viewCombined' },
        ...(['survey_a', 'citi_a'].filter((attr) => scheduleRows.some((r) => r.attribution === attr))
          .map((attr) => ({ value: attr, key: 'attribution.' + attr }))),
      ] : null;
      const { card, select } = cloneCard(schedHost, id, catlOpts);
      const render = () => {
        if (select) {
          for (const opt of select.options) opt.textContent = t(opt.dataset.i18n);
          card.querySelector('.series-view span').textContent = t('viewLabel');
        }
        const data = select && select.value
          ? scheduleRows.filter((r) => r.series === id && r.attribution === select.value)
          : combined;
        const inferredCount = data.filter(isInferred).length;
        const latest = data[data.length - 1];
        card.querySelector('h2').textContent = t(id);
        card.querySelector('strong').textContent = latest ? valueLabel(latest) : '—';
        card.querySelector('.headline-sub').textContent = '';
        card.querySelector('.latest').textContent = latest ? latestLabel(latest) : '';
        card.querySelector('.coverage').textContent = t(id === 'catl' ? 'catlCoverage' : 'coverage', {
          first: monthKey(min), last: monthKey(scheduleMax), count: data.length,
          total: scheduleMonths.length, named: data.length - inferredCount, inferred: inferredCount,
        });
        card.querySelector('.scope').textContent = t('scope.' + id);
        drawSimpleBars(card, id, data, picker.get(), (r) => [
          { text: latestLabel(r) },
          { text: valueLabel(r) + ' GWh' },
          { text: t('source.' + r.source) + ' · ' + r.as_of },
          ...(r.followup_kind ? [{ text: r.followup_as_of + ' · ' + followupLabel(r) }] : []),
        ]);
      };
      if (select) select.addEventListener('change', render);
      const picker = kit.rangePicker(card.querySelector('.picker'), { min, max: scheduleMax, initial: 'all', onChange: render });
      kit.onRedraw(render);
      render();
    }

    // ---- Helper for CABIA Sales cards (power_sales / storage_sales) ----
    function buildSalesCard(host, salesId, exportId) {
      const { card, select } = cloneCard(host, salesId, [
        { value: 'total', key: 'view.salesTotal' },
        { value: 'domestic', key: 'view.salesDomestic' },
      ]);
      const rawSales = actualBySeries.get(salesId) || [];
      const derivedDomestic = rawSales.map((r) => {
        const exp = getActual(exportId, r.month);
        if (!exp) return null;
        const val = +(Number(r.gwh) - Number(exp.gwh)).toFixed(1);
        return { ...r, gwh: fmt1(val), _total: r.gwh, _export: exp.gwh, _derived: true };
      }).filter(Boolean);

      const render = () => {
        for (const opt of select.options) opt.textContent = t(opt.dataset.i18n);
        card.querySelector('.series-view span').textContent = t('viewLabel');
        const domestic = select.value === 'domestic';
        const data = domestic ? derivedDomestic : rawSales;
        const latest = data[data.length - 1];
        card.querySelector('h2').textContent = t(salesId);
        card.querySelector('strong').textContent = latest ? valueLabel(latest) : '—';
        if (latest) {
          const exp = getActual(exportId, latest.month);
          const sub = !domestic && exp
            ? t('domesticDerivedNote', { value: fmt1(Number(latest.gwh) - Number(exp.gwh)) })
            : '';
          card.querySelector('.headline-sub').textContent = sub;
          card.querySelector('.latest').textContent = t('latest', {
            month: monthLabel(latest.date),
            qualifier: domestic ? t('derivedDomestic') : t(latest.qualifier),
          });
        }
        card.querySelector('.coverage').textContent = t('coverage', {
          first: monthKey(min), last: monthKey(actualMax), count: data.length, total: actualMonths.length,
        });
        card.querySelector('.scope').textContent = t('scope.' + salesId);
        drawSimpleBars(card, salesId, data, picker.get(), (r) => {
          const exp = getActual(exportId, r.month);
          const lines = [
            { text: monthLabel(r.date) + ' · ' + (domestic ? t('derivedDomestic') : t(salesId)) },
            { text: (domestic ? fmt1(r.gwh) : valueLabel(r)) + ' GWh' },
          ];
          if (domestic) {
            lines.push({ text: `${t('view.salesTotal')}: ${r._total} GWh · ${t(exportId)}: ${r._export} GWh` });
          } else if (exp) {
            lines.push({ text: t('domesticDerivedNote', { value: fmt1(Number(r.gwh) - Number(exp.gwh)) }) });
          }
          lines.push({ text: t('source.' + r.source) + ' · ' + r.as_of });
          return lines;
        });
      };
      select.addEventListener('change', render);
      const picker = kit.rangePicker(card.querySelector('.picker'), { min, max: actualMax, initial: 'all', onChange: render });
      kit.onRedraw(render);
      render();
    }

    // ---- Section 2: Power batteries ----
    const powerHost = document.querySelector('#power-charts');
    buildSalesCard(powerHost, 'power_sales', 'power_export');

    // Power installations (total + commercial vehicles + chemistry split)
    {
      const { card, select } = cloneCard(powerHost, 'power_install', [
        { value: 'cv_overlay', key: 'view.installCv' },
        { value: 'chemistry', key: 'view.installChem' },
        { value: 'cv_only', key: 'view.installCvOnly' },
      ]);
      const totals = actualBySeries.get('power_install') || [];
      const cvRows = actualBySeries.get('power_install_cv') || [];
      const cvByMonth = actualMap.get('power_install_cv') || new Map();
      const legendEl = card.querySelector('.legend');

      const render = () => {
        for (const opt of select.options) opt.textContent = t(opt.dataset.i18n);
        card.querySelector('.series-view span').textContent = t('viewLabel');
        const mode = select.value;
        card.querySelector('h2').textContent = t(mode === 'cv_only' ? 'power_install_cv' : 'power_install');
        if (mode === 'cv_only') {
          const latest = cvRows[cvRows.length - 1];
          card.querySelector('strong').textContent = latest ? valueLabel(latest) : '—';
          const tot = latest ? getActual('power_install', latest.month) : null;
          card.querySelector('.headline-sub').textContent = latest && tot
            ? t('cvShare', { cv: valueLabel(latest), share: ((+latest.gwh / +tot.gwh) * 100).toFixed(1) })
            : '';
          card.querySelector('.latest').textContent = latest ? latestLabel(latest) : '';
          setLegend(legendEl, []);
          card.querySelector('.coverage').textContent = t('coverage', {
            first: monthKey(min), last: monthKey(actualMax), count: cvRows.length, total: actualMonths.length,
          });
          card.querySelector('.scope').textContent = t('scope.power_install');
          drawSimpleBars(card, 'power_install_cv', cvRows, picker.get(), (r) => {
            const total = getActual('power_install', r.month);
            return [
              { text: latestLabel(r) },
              { text: valueLabel(r) + ' GWh' },
              ...(total ? [{ text: t('cvShare', { cv: valueLabel(r), share: ((+r.gwh / +total.gwh) * 100).toFixed(1) }) }] : []),
              { text: t('source.' + r.source) + ' · ' + r.as_of },
            ];
          });
        } else if (mode === 'chemistry') {
          const latest = totals[totals.length - 1];
          card.querySelector('strong').textContent = latest ? valueLabel(latest) : '—';
          card.querySelector('.headline-sub').textContent = latest && latest.lfp_gwh
            ? t('chemistrySplit', { lfp: latest.lfp_gwh, ncm: latest.ncm_gwh })
            : '';
          card.querySelector('.latest').textContent = latest ? latestLabel(latest) : '';
          setLegend(legendEl, [
            { color: 'var(--s4)', label: t('legend.lfp') },
            { color: 'var(--s2)', label: t('legend.ncm') },
          ]);
          card.querySelector('.coverage').textContent = t('coverage', {
            first: monthKey(min), last: monthKey(actualMax), count: totals.length, total: actualMonths.length,
          });
          card.querySelector('.scope').textContent = t('scope.power_install');
          drawChemistryBars(card, 'power_install', totals, picker.get(), (r) => [
            { text: latestLabel(r) },
            { text: valueLabel(r) + ' GWh' },
            { text: t('chemistrySplit', { lfp: r.lfp_gwh, ncm: r.ncm_gwh }), color: 'var(--s4)' },
            { text: t('source.' + r.source) + ' · ' + r.as_of },
          ]);
        } else {
          const latest = totals[totals.length - 1];
          const latestCv = latest ? cvByMonth.get(latest.month) : null;
          card.querySelector('strong').textContent = latest ? valueLabel(latest) : '—';
          card.querySelector('.headline-sub').textContent = latest && latestCv
            ? t('cvShare', { cv: valueLabel(latestCv), share: ((+latestCv.gwh / +latest.gwh) * 100).toFixed(1) })
            : '';
          card.querySelector('.latest').textContent = latest ? latestLabel(latest) : '';
          setLegend(legendEl, [
            { color: 'color-mix(in srgb, var(--s4) 55%, var(--panel))', label: t('legend.totalInstall') },
            { color: 'var(--s2)', label: t('legend.cvInstall') },
          ]);
          card.querySelector('.coverage').textContent = t('coverageDual', {
            first: monthKey(min), last: monthKey(actualMax),
            count: totals.length, cvCount: cvRows.length, total: actualMonths.length,
          });
          card.querySelector('.scope').textContent = t('scope.power_install');
          drawOverlayBars(card, 'power_install', totals, cvByMonth, picker.get(), (r, cv) => [
            { text: latestLabel(r) },
            { text: `${t('legend.totalInstall')}: ${valueLabel(r)} GWh`, color: 'var(--s4)' },
            ...(r.lfp_gwh ? [{ text: t('chemistrySplit', { lfp: r.lfp_gwh, ncm: r.ncm_gwh }) }] : []),
            ...(cv ? [{
              text: t('cvShare', { cv: valueLabel(cv), share: ((+cv.gwh / +r.gwh) * 100).toFixed(1) }),
              color: 'var(--s2)',
            }] : []),
            { text: t('source.' + r.source) + ' · ' + r.as_of },
          ]);
        }
      };
      select.addEventListener('change', render);
      const picker = kit.rangePicker(card.querySelector('.picker'), { min, max: actualMax, initial: 'all', onChange: render });
      kit.onRedraw(render);
      render();
    }

    // Power exports (total + chemistry split)
    {
      const { card, select } = cloneCard(powerHost, 'power_export', [
        { value: 'total', key: 'view.exportTotal' },
        { value: 'chemistry', key: 'view.exportChem' },
      ]);
      const data = actualBySeries.get('power_export') || [];
      const legendEl = card.querySelector('.legend');
      const render = () => {
        for (const opt of select.options) opt.textContent = t(opt.dataset.i18n);
        card.querySelector('.series-view span').textContent = t('viewLabel');
        const chem = select.value === 'chemistry';
        const latest = data[data.length - 1];
        const latestSales = latest ? getActual('power_sales', latest.month) : null;
        card.querySelector('h2').textContent = t('power_export');
        card.querySelector('strong').textContent = latest ? valueLabel(latest) : '—';
        card.querySelector('.headline-sub').textContent = latest && latestSales
          ? t('exportShare', { share: ((+latest.gwh / +latestSales.gwh) * 100).toFixed(1) })
          : '';
        card.querySelector('.latest').textContent = latest ? latestLabel(latest) : '';
        setLegend(legendEl, chem ? [
          { color: 'var(--s4)', label: t('legend.lfp') },
          { color: 'var(--s2)', label: t('legend.ncm') },
        ] : []);
        card.querySelector('.coverage').textContent = t('coverage', {
          first: monthKey(min), last: monthKey(actualMax), count: data.length, total: actualMonths.length,
        });
        card.querySelector('.scope').textContent = t('scope.power_export');
        const tipFn = (r) => {
          const sales = getActual('power_sales', r.month);
          return [
            { text: latestLabel(r) },
            { text: valueLabel(r) + ' GWh' },
            ...(r.lfp_gwh ? [{ text: t('chemistrySplit', { lfp: r.lfp_gwh, ncm: r.ncm_gwh }) }] : []),
            ...(sales ? [{ text: t('exportShare', { share: ((+r.gwh / +sales.gwh) * 100).toFixed(1) }) }] : []),
            { text: t('source.' + r.source) + ' · ' + r.as_of },
          ];
        };
        if (chem) drawChemistryBars(card, 'power_export', data, picker.get(), tipFn);
        else drawSimpleBars(card, 'power_export', data, picker.get(), tipFn);
      };
      select.addEventListener('change', render);
      const picker = kit.rangePicker(card.querySelector('.picker'), { min, max: actualMax, initial: 'all', onChange: render });
      kit.onRedraw(render);
      render();
    }

    // ---- Section 3: Energy storage ----
    const storageHost = document.querySelector('#storage-charts');
    buildSalesCard(storageHost, 'storage_sales', 'storage_export');

    // Domestic energy storage installations (CNESA)
    {
      const { card } = cloneCard(storageHost, 'storage_install', null);
      const data = actualBySeries.get('storage_install') || [];
      const render = () => {
        const latest = data[data.length - 1];
        card.querySelector('h2').textContent = t('storage_install');
        card.querySelector('strong').textContent = latest ? valueLabel(latest) : '—';
        card.querySelector('.headline-sub').textContent = latest && latest.gw
          ? t('storageSub', { gw: latest.gw, hours: (+latest.gwh / +latest.gw).toFixed(2) })
          : '';
        card.querySelector('.latest').textContent = latest ? latestLabel(latest) : '';
        card.querySelector('.coverage').textContent = t('coverage', {
          first: monthKey(min), last: monthKey(actualMax), count: data.length, total: actualMonths.length,
        });
        card.querySelector('.scope').textContent = t('scope.storage_install');
        drawSimpleBars(card, 'storage_install', data, picker.get(), (r) => [
          { text: latestLabel(r) },
          { text: `${r.gwh} GWh` + (r.gw ? ` / ${r.gw} GW` : '') },
          ...(r.gw ? [{ text: t('storageSub', { gw: r.gw, hours: (+r.gwh / +r.gw).toFixed(2) }) }] : []),
          { text: t('source.' + r.source) + ' · ' + r.as_of },
        ]);
      };
      const picker = kit.rangePicker(card.querySelector('.picker'), { min, max: actualMax, initial: 'all', onChange: render });
      kit.onRedraw(render);
      render();
    }

    // Energy storage exports (CABIA)
    {
      const { card } = cloneCard(storageHost, 'storage_export', null);
      const data = actualBySeries.get('storage_export') || [];
      const render = () => {
        const latest = data[data.length - 1];
        const latestSales = latest ? getActual('storage_sales', latest.month) : null;
        card.querySelector('h2').textContent = t('storage_export');
        card.querySelector('strong').textContent = latest ? valueLabel(latest) : '—';
        card.querySelector('.headline-sub').textContent = latest && latestSales
          ? t('exportShare', { share: ((+latest.gwh / +latestSales.gwh) * 100).toFixed(1) })
          : '';
        card.querySelector('.latest').textContent = latest ? latestLabel(latest) : '';
        card.querySelector('.coverage').textContent = t('coverage', {
          first: monthKey(min), last: monthKey(actualMax), count: data.length, total: actualMonths.length,
        });
        card.querySelector('.scope').textContent = t('scope.storage_export');
        drawSimpleBars(card, 'storage_export', data, picker.get(), (r) => {
          const sales = getActual('storage_sales', r.month);
          return [
            { text: latestLabel(r) },
            { text: valueLabel(r) + ' GWh' },
            ...(sales ? [{ text: t('exportShare', { share: ((+r.gwh / +sales.gwh) * 100).toFixed(1) }) }] : []),
            { text: t('source.' + r.source) + ' · ' + r.as_of },
          ];
        });
      };
      const picker = kit.rangePicker(card.querySelector('.picker'), { min, max: actualMax, initial: 'all', onChange: render });
      kit.onRedraw(render);
      render();
    }

    // ---- Section 4: Tabbed Monthly Records Table ----
    let activeTab = 'schedule';
    const tabButtons = [...document.querySelectorAll('#history-tabs button')];

    function renderHistory() {
      document.querySelector('#asof').textContent = t('sourceDate', { date: asof });
      const head = document.querySelector('#history-head');
      const body = document.querySelector('#rows');
      head.replaceChildren();
      body.replaceChildren();

      const headerRow = head.insertRow();
      const cols = activeTab === 'schedule'
        ? ['month', 'mainland', 'catl']
        : activeTab === 'power'
          ? ['month', 'power_sales', 'power_install', 'power_install_cv', 'power_export']
          : ['month', 'storage_sales', 'storage_install', 'storage_export'];
      for (const key of cols) {
        const th = document.createElement('th');
        th.scope = 'col';
        th.textContent = t(key);
        headerRow.append(th);
      }

      const listMonths = (activeTab === 'schedule' ? scheduleMonths : actualMonths).slice().reverse();
      for (const month of listMonths) {
        const tr = body.insertRow();
        tr.insertCell().textContent = month;
        if (activeTab === 'schedule') {
          for (const id of ['mainland', 'catl']) {
            const cell = tr.insertCell();
            const records = schedByMonth.get(month)?.get(id) || [];
            if (!records.length) { cell.textContent = '—'; continue; }
            for (const row of records) {
              const div = document.createElement('div');
              div.className = 'record';
              appendScheduleRecord(div, row);
              cell.append(div);
            }
          }
        } else if (activeTab === 'power') {
          const pSales = getActual('power_sales', month);
          const pInst = getActual('power_install', month);
          const pCv = getActual('power_install_cv', month);
          const pExp = getActual('power_export', month);
          const entries = [
            [pSales, pSales && pExp ? [t('domesticDerivedNote', { value: fmt1(+pSales.gwh - +pExp.gwh) })] : []],
            [pInst, pInst && pInst.lfp_gwh ? [t('chemistrySplit', { lfp: pInst.lfp_gwh, ncm: pInst.ncm_gwh })] : []],
            [pCv, pCv && pInst ? [t('cvShare', { cv: valueLabel(pCv), share: ((+pCv.gwh / +pInst.gwh) * 100).toFixed(1) })] : []],
            [pExp, [
              ...(pExp && pExp.lfp_gwh ? [t('chemistrySplit', { lfp: pExp.lfp_gwh, ncm: pExp.ncm_gwh })] : []),
              ...(pExp && pSales ? [t('exportShare', { share: ((+pExp.gwh / +pSales.gwh) * 100).toFixed(1) })] : []),
            ]],
          ];
          for (const [rec, notes] of entries) {
            const cell = tr.insertCell();
            if (!rec) { cell.textContent = '—'; continue; }
            appendActualRecord(cell, rec, notes);
          }
        } else {
          const sSales = getActual('storage_sales', month);
          const sInst = getActual('storage_install', month);
          const sExp = getActual('storage_export', month);
          const entries = [
            [sSales, sSales && sExp ? [t('domesticDerivedNote', { value: fmt1(+sSales.gwh - +sExp.gwh) })] : []],
            [sInst, sInst && sInst.gw ? [t('storageSub', { gw: sInst.gw, hours: (+sInst.gwh / +sInst.gw).toFixed(2) })] : []],
            [sExp, sExp && sSales ? [t('exportShare', { share: ((+sExp.gwh / +sSales.gwh) * 100).toFixed(1) })] : []],
          ];
          for (const [rec, notes] of entries) {
            const cell = tr.insertCell();
            if (!rec) { cell.textContent = '—'; continue; }
            appendActualRecord(cell, rec, notes);
          }
        }
      }
    }

    for (const btn of tabButtons) {
      btn.addEventListener('click', () => {
        activeTab = btn.dataset.tab;
        for (const b of tabButtons) b.setAttribute('aria-pressed', String(b === btn));
        renderHistory();
      });
    }

    kit.sectionNav(document.querySelector('#secnav'));
    renderHistory();
    i18n.onChange(renderHistory);
    kit.downloadLinks();
    status.hidden = true;
  } catch (error) {
    console.error(error);
    status.dataset.i18n = 'failed';
    status.textContent = t('failed');
  }
})();
