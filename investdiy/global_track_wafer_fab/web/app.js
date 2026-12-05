/* Interactive Global Advanced-Node Wafer Fab Tracker dashboard. */
(() => {
  const $ = (id) => document.getElementById(id);
  const t = (key, vars) => i18n.t(key, vars);
  const zh = () => i18n.lang === 'zh';
  const el = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  };

  const SEG_COLORS = {
    logic: 'var(--s1)',
    dram: 'var(--s2)',
    nand: 'var(--s4)',
    mixed: 'var(--s3)',
  };
  const STATUS_COLORS = {
    operating: 'var(--down)',
    ramping: 'var(--s4)',
    construction: 'var(--s2)',
    planned: 'var(--s3)',
    delayed: 'var(--up)',
  };
  const LITHO_COLORS = {
    high_na_euv: 'var(--s5)',
    euv: 'var(--s1)',
    duv: 'var(--s7)',
  };

  const SEG_ORDER = ['logic', 'dram', 'nand', 'mixed'];
  const STATUS_ORDER = ['operating', 'ramping', 'construction', 'planned', 'delayed'];
  const LITHO_ORDER = ['high_na_euv', 'euv', 'duv'];

  // Regional zoom presets: [centerLon, centerLat, zoomK]
  const PRESETS = [
    { key: 'world', center: null, k: 1 },
    { key: 'eastasia', center: [122.5, 31.5], k: 4.1 },
    { key: 'taiwan', center: [120.9, 23.8], k: 14 },
    { key: 'korea', center: [127.3, 36.9], k: 14 },
    { key: 'japan', center: [137.0, 37.5], k: 7.5 },
    { key: 'usa', center: [-99.0, 38.5], k: 3.4 },
    { key: 'europe', center: [10.0, 48.0], k: 4.2 },
  ];

  const TABLE_COLS = [
    { key: 'name', num: false },
    { key: 'company', num: false },
    { key: 'region', num: false },
    { key: 'segment', num: false },
    { key: 'leading_node', num: false },
    { key: 'lithography', num: false },
    { key: 'status', num: false },
    { key: 'capacity_wpm', num: true },
    { key: 'start_year', num: true },
  ];

  let fabs = [];
  let summary = null;
  let world = null;

  let selectedId = null;
  let colorMode = 'segment';   // 'segment' | 'status' | 'litho'
  let activePreset = 'world';
  let regionScope = 'all';     // 'all' | 'active'
  let sortCol = 'capacity_wpm';
  let sortDir = 'desc';

  let mapSvg = null;
  let mapZoom = null;
  let mapProjection = null;
  let mapMarkers = null;
  let mapRadiusFn = null;
  let mapWidth = 800;
  let mapHeight = 440;
  let zoomState = d3.zoomIdentity;
  const MIN_ZOOM = 1;
  const MAX_ZOOM = 24;

  const fabName = (r) => (zh() ? r.name_zh : r.name_en);
  const compName = (r) => (zh() ? r.company_zh : r.company_en);
  const regName = (r) => (zh() ? r.region_zh : r.region_en);
  const cityName = (r) => (zh() ? r.city_zh : r.city_en);
  const nodesText = (r) => (zh() ? r.nodes_zh : r.nodes_en);
  const capNote = (r) => (zh() ? r.capacity_note_zh : r.capacity_note_en);
  const prodText = (r) => (zh() ? r.products_zh : r.products_en);
  const fabNote = (r) => (zh() ? r.note_zh : r.note_en);

  function fmtWpm(v) {
    if (!Number.isFinite(v) || v <= 0) return t('basis.undisclosed');
    if (zh()) {
      if (v >= 10000) return t('unit.wpmWan', { v: d3.format(',.1f')(v / 10000).replace(/\.0$/, '') });
      return t('unit.wpmExact', { v: d3.format(',')(v) });
    }
    if (v >= 1000) return t('unit.wpmWan', { v: d3.format(',.1f')(v / 1000).replace(/\.0$/, '') });
    return t('unit.wpmExact', { v: d3.format(',')(v) });
  }

  function colorFor(r) {
    if (colorMode === 'status') return STATUS_COLORS[r.status] || 'var(--fg-muted)';
    if (colorMode === 'litho') return LITHO_COLORS[r.lithography] || 'var(--fg-muted)';
    return SEG_COLORS[r.segment] || 'var(--fg-muted)';
  }

  function activeFilters() {
    return {
      q: $('f-search').value.trim().toLocaleLowerCase(),
      seg: $('f-segment').value,
      comp: $('f-company').value,
      reg: $('f-region').value,
      status: $('f-status').value,
      litho: $('f-litho').value,
    };
  }

  function hasFilters() {
    const f = activeFilters();
    return Boolean(f.q || f.seg || f.comp || f.reg || f.status || f.litho);
  }

  function filteredFabs() {
    const f = activeFilters();
    return fabs.filter((r) => {
      if (f.seg && r.segment !== f.seg) return false;
      if (f.comp && r.company !== f.comp) return false;
      if (f.reg && r.region !== f.reg) return false;
      if (f.status && r.status !== f.status) return false;
      if (f.litho && r.lithography !== f.litho) return false;
      if (f.q) {
        const hay = [
          r.name_en, r.name_zh, r.company, r.company_en, r.company_zh,
          r.region, r.region_en, r.region_zh, r.city_en, r.city_zh,
          r.leading_node, r.nodes_en, r.nodes_zh, r.products_en, r.products_zh,
          t(`seg.${r.segment}`), t(`status.${r.status}`), t(`litho.${r.lithography}`),
        ].join(' ').toLocaleLowerCase();
        if (!hay.includes(f.q)) return false;
      }
      return true;
    });
  }

  function populateSelects() {
    const keep = {
      seg: $('f-segment').value,
      comp: $('f-company').value,
      reg: $('f-region').value,
      status: $('f-status').value,
      litho: $('f-litho').value,
    };
    const opt = (val, label) => { const o = el('option', label); o.value = val; return o; };

    $('f-search').placeholder = t('filter.searchPlaceholder');
    $('f-segment').replaceChildren(
      opt('', t('filter.all')),
      ...SEG_ORDER.map((k) => opt(k, t(`seg.${k}`))),
    );
    const companies = [...new Map(fabs.map((r) => [r.company, compName(r)])).entries()]
      .sort((a, b) => a[1].localeCompare(b[1], zh() ? 'zh-CN' : 'en'));
    $('f-company').replaceChildren(
      opt('', t('filter.all')),
      ...companies.map(([k, v]) => opt(k, v)),
    );
    const regions = [...new Map(fabs.map((r) => [r.region, regName(r)])).entries()]
      .sort((a, b) => a[1].localeCompare(b[1], zh() ? 'zh-CN' : 'en'));
    $('f-region').replaceChildren(
      opt('', t('filter.all')),
      ...regions.map(([k, v]) => opt(k, v)),
    );
    $('f-status').replaceChildren(
      opt('', t('filter.all')),
      ...STATUS_ORDER.map((k) => opt(k, t(`status.${k}`))),
    );
    $('f-litho').replaceChildren(
      opt('', t('filter.all')),
      ...LITHO_ORDER.map((k) => opt(k, t(`litho.${k}`))),
    );

    $('f-segment').value = keep.seg;
    $('f-company').value = keep.comp;
    $('f-region').value = keep.reg;
    $('f-status').value = keep.status;
    $('f-litho').value = keep.litho;
  }

  function renderSegmentedControls() {
    $('region-presets').replaceChildren(...PRESETS.map((p) => {
      const b = el('button', t(`preset.${p.key}`));
      b.type = 'button';
      b.setAttribute('aria-pressed', String(activePreset === p.key));
      b.onclick = () => applyPreset(p.key, true);
      return b;
    }));

    const modes = [
      { key: 'segment', label: 'colorBy.segment' },
      { key: 'status', label: 'colorBy.status' },
      { key: 'litho', label: 'colorBy.litho' },
    ];
    $('color-mode').replaceChildren(...modes.map((m) => {
      const b = el('button', t(m.label));
      b.type = 'button';
      b.setAttribute('aria-pressed', String(colorMode === m.key));
      b.onclick = () => {
        colorMode = m.key;
        renderSegmentedControls();
        drawMap();
      };
      return b;
    }));

    const scopes = [
      { key: 'all', label: 'breakdown.scopeAll' },
      { key: 'active', label: 'breakdown.scopeActive' },
    ];
    $('region-scope').replaceChildren(...scopes.map((s) => {
      const b = el('button', t(s.label));
      b.type = 'button';
      b.setAttribute('aria-pressed', String(regionScope === s.key));
      b.onclick = () => {
        regionScope = s.key;
        renderSegmentedControls();
        drawRegionChart();
      };
      return b;
    }));
  }

  function renderKpis(rows) {
    const active = rows.filter((r) => r.status === 'operating' || r.status === 'ramping').length;
    const pipeline = rows.length - active;
    const logic = rows.filter((r) => r.segment === 'logic').length;
    const dram = rows.filter((r) => r.segment === 'dram').length;
    const nand = rows.filter((r) => r.segment === 'nand').length;
    const mixed = rows.filter((r) => r.segment === 'mixed').length;
    const memory = dram + nand + mixed;
    const euv = rows.filter((r) => r.lithography === 'euv' || r.lithography === 'high_na_euv').length;
    const highna = rows.filter((r) => r.lithography === 'high_na_euv').length;
    const duv = rows.length - euv;
    const knownRows = rows.filter((r) => Number.isFinite(r.capacity_wpm));
    const knownSum = d3.sum(knownRows, (r) => r.capacity_wpm);

    const cards = [
      {
        accent: 'var(--s1)',
        label: t('kpi.total'),
        value: String(rows.length),
        sub: hasFilters()
          ? `${t('kpi.totalFiltered', { shown: rows.length, all: fabs.length })} · ${t('kpi.totalSub', { active, pipeline })}`
          : t('kpi.totalSub', { active, pipeline }),
      },
      {
        accent: 'var(--s2)',
        label: t('kpi.mix'),
        value: t('kpi.mixVal', { logic, memory }),
        sub: t('kpi.mixSub', { logic, dram, nand, mixed }),
      },
      {
        accent: 'var(--s5)',
        label: t('kpi.euv'),
        value: `${euv} / ${rows.length}`,
        sub: t('kpi.euvSub', { highna, duv }),
      },
      {
        accent: 'var(--s4)',
        label: t('kpi.capacity'),
        value: knownRows.length ? fmtWpm(knownSum) : '—',
        sub: knownRows.length
          ? t('kpi.capacitySub', { known: knownRows.length, total: rows.length })
          : t('kpi.capacityNone'),
      },
    ];

    $('kpis').replaceChildren(...cards.map((c) => {
      const box = el('div', null, 'kpi');
      box.style.setProperty('--kpi-accent', c.accent);
      box.append(
        el('span', c.label, 'kpi-label'),
        el('strong', c.value, 'kpi-value'),
        el('span', c.sub, 'kpi-sub'),
      );
      return box;
    }));
  }

  function presetTransform(key) {
    const preset = PRESETS.find((p) => p.key === key);
    if (!preset || !preset.center || !mapProjection) return d3.zoomIdentity;
    const [cx, cy] = mapProjection(preset.center);
    return d3.zoomIdentity
      .translate(mapWidth / 2 - preset.k * cx, mapHeight / 2 - preset.k * cy)
      .scale(preset.k);
  }

  function applyPreset(key, animate = false) {
    activePreset = key;
    renderSegmentedControls();
    if (!mapSvg || !mapZoom) return;
    const tr = presetTransform(key);
    zoomState = tr;
    if (animate) mapSvg.transition().duration(420).call(mapZoom.transform, tr);
    else mapSvg.call(mapZoom.transform, tr);
  }

  function syncZoomHud(k) {
    const lvl = $('map-zoom-level');
    if (lvl) lvl.textContent = `${k.toFixed(1)}×`;
    $('map-in').disabled = k >= MAX_ZOOM - 0.05;
    $('map-out').disabled = k <= MIN_ZOOM + 0.05;
    $('map-reset').disabled = k <= MIN_ZOOM + 0.05 && Math.abs(zoomState.x) < 1 && Math.abs(zoomState.y) < 1;
  }

  function focusFab(r) {
    if (!r || !mapSvg || !mapZoom || !mapProjection) return;
    const [cx, cy] = mapProjection([r.longitude, r.latitude]);
    const k = Math.max(zoomState.k, 10);
    const tr = d3.zoomIdentity
      .translate(mapWidth / 2 - k * cx, mapHeight / 2 - k * cy)
      .scale(k);
    activePreset = null;
    renderSegmentedControls();
    mapSvg.transition().duration(450).call(mapZoom.transform, tr);
  }

  function syncSelectionRing() {
    if (!mapMarkers || !mapRadiusFn) return;
    mapMarkers.selectAll('circle.fab-selection').remove();
    mapMarkers.filter((r) => r.id === selectedId)
      .append('circle')
      .attr('class', 'fab-selection')
      .attr('r', (r) => mapRadiusFn(r) + 4)
      .attr('fill', 'none')
      .attr('stroke', 'var(--fg)')
      .attr('stroke-width', 1.8);
  }

  function drawMap() {
    const box = $('fab-map');
    const rows = filteredFabs();
    $('fab-count').textContent = t('filter.count', { shown: rows.length, total: fabs.length });
    $('reset-filters').hidden = !hasFilters();

    if (!world) return;
    mapWidth = Math.max(280, box.clientWidth);
    mapHeight = Math.max(300, Math.min(480, Math.round(mapWidth * 0.54)));
    box.replaceChildren();

    mapProjection = d3.geoNaturalEarth1().fitExtent(
      [[10, 10], [mapWidth - 10, mapHeight - 10]],
      { type: 'Sphere' },
    );
    const path = d3.geoPath(mapProjection);

    mapSvg = d3.select(box).append('svg')
      .attr('viewBox', `0 0 ${mapWidth} ${mapHeight}`)
      .attr('width', '100%')
      .attr('role', 'img')
      .attr('aria-label', t('map.aria'));

    const g = mapSvg.append('g');
    g.append('path').datum({ type: 'Sphere' }).attr('d', path).attr('class', 'map-ocean');
    g.selectAll('path.country').data(world.features).join('path')
      .attr('class', 'country').attr('d', path);

    // Subtle island dot for Singapore (omitted in 110m Natural Earth land polygons).
    const sg = mapProjection([103.8198, 1.3521]);
    if (sg) {
      g.append('circle').attr('cx', sg[0]).attr('cy', sg[1]).attr('r', 1.6)
        .attr('fill', 'var(--axis)').attr('pointer-events', 'none');
    }

    const sizeScale = d3.scaleSqrt([0, 260000], [0, 21]);
    const radius = (r) => (Number.isFinite(r.capacity_wpm) ? Math.max(4.5, sizeScale(r.capacity_wpm)) : 7.5);
    mapRadiusFn = radius;

    // Draw larger circles first so smaller nearby sites stay clickable on top.
    const ordered = [...rows].sort((a, b) => {
      const ra = Number.isFinite(a.capacity_wpm) ? a.capacity_wpm : 15000;
      const rb = Number.isFinite(b.capacity_wpm) ? b.capacity_wpm : 15000;
      return rb - ra;
    });

    const tooltip = kit.tip($('map-section'));
    tooltip.hide();

    const markers = g.selectAll('g.fab-point').data(ordered, (d) => d.id).join('g')
      .attr('class', 'fab-point')
      .attr('data-fab', (r) => r.id)
      .attr('transform', (r) => `translate(${mapProjection([r.longitude, r.latitude])})`)
      .on('click', (event, r) => {
        event.stopPropagation();
        selectFab(r.id);
      })
      .on('dblclick', (event, r) => {
        event.stopPropagation();
        selectFab(r.id, { focus: true });
      })
      .on('pointerenter', (event, r) => {
        tooltip.show(event, [
          { text: `${fabName(r)} (${compName(r)})` },
          { color: colorFor(r), text: `${t(`seg.${r.segment}`)} · ${t(`status.${r.status}`)} · ${t(`litho.${r.lithography}`)}` },
          { text: `${cityName(r)}, ${regName(r)} · ${r.leading_node}` },
          { text: `${t('detail.capacity')}: ${fmtWpm(r.capacity_wpm)} (${t(`basis.${r.capacity_basis}`)})` },
        ]);
      })
      .on('pointermove', (event, r) => {
        tooltip.show(event, [
          { text: `${fabName(r)} (${compName(r)})` },
          { color: colorFor(r), text: `${t(`seg.${r.segment}`)} · ${t(`status.${r.status}`)} · ${t(`litho.${r.lithography}`)}` },
          { text: `${cityName(r)}, ${regName(r)} · ${r.leading_node}` },
          { text: `${t('detail.capacity')}: ${fmtWpm(r.capacity_wpm)} (${t(`basis.${r.capacity_basis}`)})` },
        ]);
      })
      .on('pointerleave', () => tooltip.hide());

    markers.append('circle')
      .attr('r', (r) => Math.max(10, radius(r)))
      .attr('fill', 'transparent');

    markers.filter((r) => Number.isFinite(r.capacity_wpm))
      .append('circle')
      .attr('class', 'fab-bubble')
      .attr('r', radius)
      .attr('fill', (r) => colorFor(r))
      .attr('fill-opacity', 0.72)
      .attr('stroke', (r) => colorFor(r))
      .attr('stroke-width', 1.3);

    const unknown = markers.filter((r) => !Number.isFinite(r.capacity_wpm));
    unknown.append('circle')
      .attr('class', 'fab-unknown-ring')
      .attr('r', radius)
      .attr('fill', 'var(--panel)')
      .attr('fill-opacity', 0.88)
      .attr('stroke', (r) => colorFor(r))
      .attr('stroke-width', 1.4)
      .attr('stroke-dasharray', '2.5 2');
    unknown.append('text')
      .attr('class', 'fab-unknown-text')
      .attr('text-anchor', 'middle')
      .attr('dy', '0.35em')
      .attr('fill', (r) => colorFor(r))
      .text('?');

    mapMarkers = markers;
    syncSelectionRing();

    const labels = markers.append('text')
      .attr('class', 'map-label')
      .attr('x', (r) => radius(r) + 5)
      .attr('y', 3)
      .text((r) => fabName(r));

    const syncLabelVisibility = (k) => {
      const show = $('map-labels').checked || k >= 4.5;
      labels.style('display', show ? null : 'none');
    };

    mapZoom = d3.zoom()
      .scaleExtent([MIN_ZOOM, MAX_ZOOM])
      .translateExtent([[0, 0], [mapWidth, mapHeight]])
      .extent([[0, 0], [mapWidth, mapHeight]])
      .on('zoom', (event) => {
        zoomState = event.transform;
        g.attr('transform', zoomState);
        markers.attr('transform', (r) => `translate(${mapProjection([r.longitude, r.latitude])}) scale(${1 / zoomState.k})`);
        syncLabelVisibility(zoomState.k);
        syncZoomHud(zoomState.k);
        if (event.sourceEvent && activePreset !== null) {
          activePreset = null;
          renderSegmentedControls();
        }
      });

    mapSvg.call(mapZoom).call(mapZoom.transform, zoomState);
    syncLabelVisibility(zoomState.k);
    syncZoomHud(zoomState.k);

    drawMapLegends(sizeScale);
  }

  function drawMapLegends(sizeScale) {
    const colorHost = $('map-color-legend');
    let entries;
    if (colorMode === 'status') {
      entries = STATUS_ORDER.map((k) => [t(`status.${k}`), STATUS_COLORS[k]]);
    } else if (colorMode === 'litho') {
      entries = LITHO_ORDER.map((k) => [t(`litho.${k}`), LITHO_COLORS[k]]);
    } else {
      entries = SEG_ORDER.map((k) => [t(`seg.${k}`), SEG_COLORS[k]]);
    }
    colorHost.replaceChildren(...entries.map(([label, color]) => {
      const span = el('span');
      const sw = el('i');
      sw.style.background = color;
      span.append(sw, label);
      return span;
    }));

    const sizeHost = $('map-size-legend');
    sizeHost.replaceChildren(el('span', t('map.sizeLegend')));
    for (const val of [25000, 100000, 250000]) {
      const item = el('span');
      const r = sizeScale(val);
      const d = Math.ceil(r * 2 + 4);
      const s = d3.select(item).append('svg').attr('width', d).attr('height', d).attr('aria-hidden', 'true');
      s.append('circle').attr('cx', d / 2).attr('cy', d / 2).attr('r', r)
        .attr('fill', 'var(--s1)').attr('fill-opacity', 0.45).attr('stroke', 'var(--s1)').attr('stroke-width', 1);
      item.append(el('span', fmtWpm(val)));
      sizeHost.append(item);
    }
    const unkItem = el('span');
    const us = d3.select(unkItem).append('svg').attr('width', 20).attr('height', 20).attr('aria-hidden', 'true');
    us.append('circle').attr('cx', 10).attr('cy', 10).attr('r', 7.5)
      .attr('fill', 'var(--panel)').attr('stroke', 'var(--fg-muted)').attr('stroke-width', 1.3).attr('stroke-dasharray', '2.5 2');
    us.append('text').attr('x', 10).attr('y', 10).attr('text-anchor', 'middle').attr('dy', '0.35em')
      .attr('font-size', 10).attr('font-weight', 700).attr('fill', 'var(--fg-muted)').text('?');
    unkItem.append(el('span', t('map.unknownBubble')));
    sizeHost.append(unkItem);
  }

  function drawDetail() {
    const host = $('fab-detail');
    const r = fabs.find((item) => item.id === selectedId);
    host.replaceChildren();
    if (!r) {
      const empty = el('div', null, 'detail-empty');
      empty.append(el('h3', t('detail.emptyTitle')), el('p', t('detail.emptyBody'), 'note'));
      host.append(empty);
      return;
    }

    const head = el('div', null, 'detail-head');
    const titleWrap = el('div');
    titleWrap.append(
      el('h3', fabName(r)),
      el('p', `${compName(r)} · ${cityName(r)}, ${regName(r)}`, 'detail-sub'),
    );
    const locateBtn = el('button', t('detail.locate'), 'detail-locate-btn');
    locateBtn.type = 'button';
    locateBtn.onclick = () => focusFab(r);
    head.append(titleWrap, locateBtn);
    host.append(head);

    const badges = el('div', null, 'badge-row');
    const segB = el('span', t(`seg.${r.segment}`), 'badge');
    segB.style.color = SEG_COLORS[r.segment];
    const stB = el('span', t(`status.${r.status}`), 'badge');
    stB.style.color = STATUS_COLORS[r.status];
    const liB = el('span', t(`litho.${r.lithography}`), 'badge');
    liB.style.color = LITHO_COLORS[r.lithography];
    badges.append(segB, stB, liB);
    host.append(badges);

    const dl = el('dl');
    const rows = [
      ['detail.leadingNode', r.leading_node],
      ['detail.nodes', nodesText(r)],
      ['detail.wafer', t('detail.waferVal', { mm: r.wafer_mm })],
      ['detail.capacity', Number.isFinite(r.capacity_wpm) ? fmtWpm(r.capacity_wpm) : t('detail.undisclosed')],
      ['detail.capacityBasis', `${t(`basis.${r.capacity_basis}`)} — ${capNote(r)}`],
      ['detail.startYear', Number.isFinite(r.start_year) ? t('detail.yearVal', { y: r.start_year }) : '—'],
    ];
    if (Number.isFinite(r.investment_usd_bn)) {
      rows.push(['detail.investment', t('detail.invVal', { v: r.investment_usd_bn })]);
    }
    rows.push(
      ['detail.products', prodText(r)],
      ['detail.coords', `${r.latitude.toFixed(3)}, ${r.longitude.toFixed(3)}`],
      ['detail.asof', r.as_of],
    );
    for (const [k, v] of rows) {
      dl.append(el('dt', t(k)), el('dd', v || '—'));
    }
    host.append(dl);

    host.append(el('p', fabNote(r), 'detail-note'));

    if (r.sourcesList.length) {
      const srcWrap = el('div', null, 'detail-sources');
      srcWrap.append(el('span', t('detail.sources'), 'unit'));
      r.sourcesList.forEach((url, idx) => {
        let label = `#${idx + 1}`;
        try { label = new URL(url).hostname.replace(/^www\./, ''); } catch (e) { /* keep fallback */ }
        const a = el('a', label);
        a.href = url;
        a.target = '_blank';
        a.rel = 'noopener';
        srcWrap.append(a);
      });
      host.append(srcWrap);
    }
  }

  function drawRegionChart() {
    const box = $('region-chart');
    const source = regionScope === 'active'
      ? fabs.filter((r) => r.status === 'operating' || r.status === 'ramping')
      : fabs;

    const grouped = d3.rollups(source, (items) => {
      const known = items.filter((i) => Number.isFinite(i.capacity_wpm));
      return {
        region: items[0].region,
        label: regName(items[0]),
        total: items.length,
        logic: items.filter((i) => i.segment === 'logic').length,
        dram: items.filter((i) => i.segment === 'dram').length,
        nand: items.filter((i) => i.segment === 'nand').length,
        mixed: items.filter((i) => i.segment === 'mixed').length,
        euv: items.filter((i) => i.lithography === 'euv' || i.lithography === 'high_na_euv').length,
        knownCap: d3.sum(known, (i) => i.capacity_wpm),
        knownCount: known.length,
      };
    }, (r) => r.region).map(([, v]) => v).sort((a, b) => b.total - a.total || a.label.localeCompare(b.label));

    $('region-legend').replaceChildren(...SEG_ORDER.map((k) => {
      const s = el('span');
      const sw = el('i');
      sw.style.background = SEG_COLORS[k];
      s.append(sw, t(`seg.${k}`));
      return s;
    }));

    kit.ready(box);
    if (!grouped.length) { kit.fail(box, t('table.empty')); return; }

    const W = Math.max(260, box.clientWidth);
    const rowH = 30;
    const m = { l: zh() ? 76 : 102, r: 34, t: 8, b: 22 };
    const H = m.t + m.b + grouped.length * rowH;

    const x = d3.scaleLinear([0, d3.max(grouped, (d) => d.total) || 1], [m.l, W - m.r]).nice();
    const y = d3.scaleBand(grouped.map((d) => d.region), [m.t, H - m.b]).padding(0.28);

    const svg = d3.select(box).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%');
    const ax = svg.append('g').attr('transform', `translate(0,${H - m.b})`)
      .call(d3.axisBottom(x).ticks(Math.min(6, d3.max(grouped, (d) => d.total))).tickFormat(d3.format('d')).tickSize(-(H - m.t - m.b)));
    ax.select('.domain').remove();
    kit.axisStyle(ax);

    const tip = kit.tip($('region-card'));
    tip.hide();

    const rowG = svg.selectAll('g.bar-row').data(grouped).join('g')
      .attr('class', 'bar-row')
      .on('click', (_, d) => {
        $('f-region').value = $('f-region').value === d.region ? '' : d.region;
        onFilterChange();
        $('map-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
      })
      .on('pointermove', (event, d) => {
        const lines = [
          { text: d.label },
          { text: t('breakdown.tipFabs', { n: d.total, euv: d.euv }) },
        ];
        for (const k of SEG_ORDER) {
          if (d[k]) lines.push({ color: SEG_COLORS[k], text: `${t(`seg.${k}`)}: ${d[k]}` });
        }
        lines.push({
          text: d.knownCount
            ? t('breakdown.tipCap', { cap: fmtWpm(d.knownCap), k: d.knownCount, n: d.total })
            : t('breakdown.tipCapNone'),
        });
        tip.show(event, lines);
      })
      .on('pointerleave', () => tip.hide());

    rowG.append('text')
      .attr('class', 'bar-label')
      .attr('x', m.l - 8)
      .attr('y', (d) => y(d.region) + y.bandwidth() / 2)
      .attr('text-anchor', 'end')
      .attr('dy', '0.35em')
      .text((d) => d.label);

    rowG.each(function (d) {
      let acc = 0;
      const g = d3.select(this);
      for (const k of SEG_ORDER) {
        if (!d[k]) continue;
        g.append('rect')
          .attr('x', x(acc))
          .attr('y', y(d.region))
          .attr('width', Math.max(2, x(acc + d[k]) - x(acc)))
          .attr('height', y.bandwidth())
          .attr('rx', 2)
          .attr('fill', SEG_COLORS[k]);
        acc += d[k];
      }
    });

    rowG.append('text')
      .attr('class', 'bar-total')
      .attr('x', (d) => x(d.total) + 6)
      .attr('y', (d) => y(d.region) + y.bandwidth() / 2)
      .attr('dy', '0.35em')
      .text((d) => d.total);
  }

  function drawCompanyChart() {
    const box = $('company-chart');
    const grouped = d3.rollups(fabs, (items) => {
      const known = items.filter((i) => Number.isFinite(i.capacity_wpm));
      const active = items.filter((i) => i.status === 'operating' || i.status === 'ramping').length;
      return {
        company: items[0].company,
        label: compName(items[0]),
        total: items.length,
        active,
        pipeline: items.length - active,
        euv: items.filter((i) => i.lithography === 'euv' || i.lithography === 'high_na_euv').length,
        knownCap: d3.sum(known, (i) => i.capacity_wpm),
        knownCount: known.length,
      };
    }, (r) => r.company).map(([, v]) => v).sort((a, b) => b.total - a.total || a.label.localeCompare(b.label));

    $('company-legend').replaceChildren(
      ...[['breakdown.activeGroup', 'var(--down)'], ['breakdown.pipelineGroup', 'var(--s2)']].map(([key, color]) => {
        const s = el('span');
        const sw = el('i');
        sw.style.background = color;
        s.append(sw, t(key));
        return s;
      }),
    );

    kit.ready(box);
    if (!grouped.length) { kit.fail(box, t('table.empty')); return; }

    const W = Math.max(260, box.clientWidth);
    const rowH = 28;
    const m = { l: zh() ? 86 : 126, r: 34, t: 8, b: 22 };
    const H = m.t + m.b + grouped.length * rowH;

    const x = d3.scaleLinear([0, d3.max(grouped, (d) => d.total) || 1], [m.l, W - m.r]).nice();
    const y = d3.scaleBand(grouped.map((d) => d.company), [m.t, H - m.b]).padding(0.28);

    const svg = d3.select(box).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%');
    const ax = svg.append('g').attr('transform', `translate(0,${H - m.b})`)
      .call(d3.axisBottom(x).ticks(Math.min(6, d3.max(grouped, (d) => d.total))).tickFormat(d3.format('d')).tickSize(-(H - m.t - m.b)));
    ax.select('.domain').remove();
    kit.axisStyle(ax);

    const tip = kit.tip($('company-card'));
    tip.hide();

    const rowG = svg.selectAll('g.bar-row').data(grouped).join('g')
      .attr('class', 'bar-row')
      .on('click', (_, d) => {
        $('f-company').value = $('f-company').value === d.company ? '' : d.company;
        onFilterChange();
        $('map-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
      })
      .on('pointermove', (event, d) => {
        tip.show(event, [
          { text: d.label },
          { text: t('breakdown.tipFabs', { n: d.total, euv: d.euv }) },
          { color: 'var(--down)', text: `${t('breakdown.activeGroup')}: ${d.active}` },
          { color: 'var(--s2)', text: `${t('breakdown.pipelineGroup')}: ${d.pipeline}` },
          {
            text: d.knownCount
              ? t('breakdown.tipCap', { cap: fmtWpm(d.knownCap), k: d.knownCount, n: d.total })
              : t('breakdown.tipCapNone'),
          },
        ]);
      })
      .on('pointerleave', () => tip.hide());

    rowG.append('text')
      .attr('class', 'bar-label')
      .attr('x', m.l - 8)
      .attr('y', (d) => y(d.company) + y.bandwidth() / 2)
      .attr('text-anchor', 'end')
      .attr('dy', '0.35em')
      .text((d) => d.label);

    rowG.each(function (d) {
      const g = d3.select(this);
      if (d.active) {
        g.append('rect')
          .attr('x', x(0))
          .attr('y', y(d.company))
          .attr('width', Math.max(2, x(d.active) - x(0)))
          .attr('height', y.bandwidth())
          .attr('rx', 2)
          .attr('fill', 'var(--down)');
      }
      if (d.pipeline) {
        g.append('rect')
          .attr('x', x(d.active))
          .attr('y', y(d.company))
          .attr('width', Math.max(2, x(d.active + d.pipeline) - x(d.active)))
          .attr('height', y.bandwidth())
          .attr('rx', 2)
          .attr('fill', 'var(--s2)');
      }
    });

    rowG.append('text')
      .attr('class', 'bar-total')
      .attr('x', (d) => x(d.total) + 6)
      .attr('y', (d) => y(d.company) + y.bandwidth() / 2)
      .attr('dy', '0.35em')
      .text((d) => d.total);
  }

  function sortValue(r, key) {
    if (key === 'name') return fabName(r);
    if (key === 'company') return compName(r);
    if (key === 'region') return `${regName(r)} ${cityName(r)}`;
    if (key === 'segment') return t(`seg.${r.segment}`);
    if (key === 'lithography') return LITHO_ORDER.indexOf(r.lithography);
    if (key === 'status') return STATUS_ORDER.indexOf(r.status);
    if (key === 'capacity_wpm') return Number.isFinite(r.capacity_wpm) ? r.capacity_wpm : -1;
    if (key === 'start_year') return Number.isFinite(r.start_year) ? r.start_year : 9999;
    return r[key] || '';
  }

  function drawTable() {
    $('fab-thead').replaceChildren(...TABLE_COLS.map((c) => {
      const th = el('th', null, c.num ? 'num' : '');
      if (sortCol === c.key) th.setAttribute('aria-sort', sortDir === 'asc' ? 'ascending' : 'descending');
      const btn = el('button', t(`table.col.${c.key}`));
      btn.type = 'button';
      btn.onclick = () => {
        if (sortCol === c.key) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
        else { sortCol = c.key; sortDir = c.num ? 'desc' : 'asc'; }
        drawTable();
      };
      th.append(btn);
      return th;
    }));

    const rows = filteredFabs().sort((a, b) => {
      const va = sortValue(a, sortCol);
      const vb = sortValue(b, sortCol);
      let cmp;
      if (typeof va === 'number' && typeof vb === 'number') cmp = va - vb;
      else cmp = String(va).localeCompare(String(vb), zh() ? 'zh-CN' : 'en');
      if (cmp === 0) cmp = fabName(a).localeCompare(fabName(b), zh() ? 'zh-CN' : 'en');
      return sortDir === 'asc' ? cmp : -cmp;
    });

    const tbody = $('fab-tbody');
    if (!rows.length) {
      const tr = el('tr');
      const td = el('td', t('table.empty'));
      td.colSpan = TABLE_COLS.length;
      tr.append(td);
      tbody.replaceChildren(tr);
      return;
    }

    tbody.replaceChildren(...rows.map((r) => {
      const tr = el('tr', null, r.id === selectedId ? 'selected' : '');
      tr.onclick = () => {
        selectFab(r.id, { focus: true });
        $('map-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
      };

      const nameTd = el('td');
      const btn = el('button', fabName(r), 'fab-link-btn');
      btn.type = 'button';
      nameTd.append(btn);

      const regTd = el('td', regName(r));
      regTd.append(el('span', cityName(r), 'sub-cell'));

      const segTd = el('td');
      const segChip = el('span', null, 'dot-chip');
      const segDot = el('i');
      segDot.style.background = SEG_COLORS[r.segment];
      segChip.append(segDot, t(`seg.${r.segment}`));
      segTd.append(segChip);

      const stTd = el('td');
      const stChip = el('span', null, 'dot-chip');
      const stDot = el('i');
      stDot.style.background = STATUS_COLORS[r.status];
      stChip.append(stDot, t(`status.${r.status}`));
      stTd.append(stChip);

      const capTd = el('td', Number.isFinite(r.capacity_wpm) ? fmtWpm(r.capacity_wpm) : '—', 'num');
      capTd.append(el('span', t(`basis.${r.capacity_basis}`), 'sub-cell'));

      const yrTd = el('td', Number.isFinite(r.start_year) ? String(r.start_year) : '—', 'num');

      tr.append(
        nameTd,
        el('td', compName(r)),
        regTd,
        segTd,
        el('td', r.leading_node),
        el('td', t(`litho.${r.lithography}`)),
        stTd,
        capTd,
        yrTd,
      );
      return tr;
    }));
  }

  function selectFab(id, { focus = false } = {}) {
    selectedId = id;
    drawDetail();
    syncSelectionRing();
    drawTable();
    if (focus) {
      const r = fabs.find((item) => item.id === id);
      if (r) focusFab(r);
    }
  }

  function onFilterChange() {
    const rows = filteredFabs();
    if (selectedId && !rows.some((r) => r.id === selectedId)) {
      selectedId = rows[0]?.id || null;
    }
    renderKpis(rows);
    drawMap();
    drawDetail();
    drawTable();
  }

  function renderAll() {
    populateSelects();
    renderSegmentedControls();
    if (summary?.as_of) {
      $('asof-label').textContent = t('common.asof', { d: summary.as_of });
    }
    const rows = filteredFabs();
    renderKpis(rows);
    drawMap();
    drawDetail();
    drawRegionChart();
    drawCompanyChart();
    drawTable();
  }

  // Wire static controls
  $('f-search').addEventListener('input', onFilterChange);
  ['f-segment', 'f-company', 'f-region', 'f-status', 'f-litho'].forEach((id) => {
    $(id).addEventListener('change', onFilterChange);
  });
  $('reset-filters').onclick = () => {
    $('f-search').value = '';
    ['f-segment', 'f-company', 'f-region', 'f-status', 'f-litho'].forEach((id) => { $(id).value = ''; });
    onFilterChange();
  };
  $('map-labels').onchange = () => drawMap();
  $('map-in').onclick = () => {
    if (!mapSvg || !mapZoom) return;
    activePreset = null;
    renderSegmentedControls();
    mapSvg.transition().duration(240).call(mapZoom.scaleBy, 1.6);
  };
  $('map-out').onclick = () => {
    if (!mapSvg || !mapZoom) return;
    activePreset = null;
    renderSegmentedControls();
    mapSvg.transition().duration(240).call(mapZoom.scaleBy, 1 / 1.6);
  };
  $('map-reset').onclick = () => applyPreset('world', true);

  kit.sectionNav($('secnav'));
  kit.downloadLinks('data/');

  Promise.all([
    kit.csv('data/fabs.csv'),
    kit.csv('data/summary.csv'),
    fetch('/static/vendor/world-countries-110m.json').then((r) => {
      if (!r.ok) throw new Error(`Map HTTP ${r.status}`);
      return r.json();
    }),
  ]).then(([fabRows, sumRows, geo]) => {
    fabs = fabRows.map((r) => {
      let sourcesList = [];
      try { sourcesList = JSON.parse(r.sources || '[]'); } catch (e) { sourcesList = []; }
      return {
        ...r,
        latitude: kit.num(r.latitude),
        longitude: kit.num(r.longitude),
        wafer_mm: kit.num(r.wafer_mm),
        capacity_wpm: kit.num(r.capacity_wpm),
        start_year: kit.num(r.start_year),
        investment_usd_bn: kit.num(r.investment_usd_bn),
        sourcesList,
      };
    });
    if (!fabs.length) throw new Error('Empty fabs.csv');
    summary = sumRows[0] || { as_of: fabs[0].as_of };
    world = geo;
    selectedId = 'tsmc-fab18';
    if (summary.as_of) kit.markStale($('stale-notice'), summary.as_of, 180);
    renderAll();
    kit.onRedraw(renderAll);
  }).catch((err) => {
    console.error(err);
    const fail = () => {
      kit.fail($('fab-map'), t('common.failed'));
      kit.fail($('region-chart'), t('common.failed'));
      kit.fail($('company-chart'), t('common.failed'));
    };
    fail();
    i18n.onChange(fail);
  });
})();
