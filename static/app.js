(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function cssVar(name, fallback) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }

  const SECTOR_COLORS = {
    major: '#f3b64a', l1: '#5b8def', l2: '#a78bfa', defi: '#18c98d',
    meme: '#ff5b6e', ai: '#38bdf8', gamefi: '#f472b6', depin: '#2dd4bf',
    rwa: '#facc15', exchange: '#fb923c', payment: '#94a3b8',
    oracle: '#818cf8', modular: '#e879f9', nft: '#ec4899', stocks: '#38bdf8', alt: '#8496ad',
    cn_company: '#f3b64a',
  };

  const MAJOR_DEFS = [
    ['BTC', '比特币'], ['ETH', '以太坊'], ['ZEC', 'Zcash'], ['SOL', 'Solana'],
    ['XRP', 'XRP'], ['BNB', 'BNB'], ['DOGE', '狗狗币'], ['ADA', 'Cardano'],
    ['AVAX', 'Avalanche'], ['LINK', 'Chainlink'],
  ];
  const STOCK_GROUPS = [
    { key: 'CN', label: '国内公司', sub: '中国 / 香港 / 台湾', countries: ['CN', 'HK', 'TW'] },
    { key: 'US', label: '美国公司', sub: '美股 / ADR', countries: ['US'] },
    { key: 'JP', label: '日本公司', sub: '日股 / ADR', countries: ['JP'] },
    { key: 'KR', label: '韩国公司', sub: '韩股 / ADR', countries: ['KR'] },
    { key: 'EU', label: '欧洲公司', sub: '荷兰 / 德国 / 英国 / 瑞士 / 芬兰', countries: ['NL', 'DE', 'GB', 'CH', 'FI'] },
    { key: 'FOREIGN', label: '加拿大 / 新加坡 / 澳洲', sub: '其他海外市场', countries: ['CA', 'SG', 'AU', 'OTHER'] },
  ];

  function stockGroupKey(s) {
    if (s.region === 'CN' || ['CN', 'HK', 'TW'].includes(s.country)) return 'CN';
    if (s.country === 'US') return 'US';
    if (s.country === 'JP') return 'JP';
    if (s.country === 'KR') return 'KR';
    if (['NL', 'DE', 'GB', 'CH', 'FI'].includes(s.country)) return 'EU';
    return 'FOREIGN';
  }

  const state = {
    data: null,
    detail: null,
    selected: null,
    tab: 'radar',
    filter: 'all',
    sector: '',
    search: '',
    sort: 'signal',
    radarPage: 1,
    alertFilter: 'all',
    planFilter: 'all',
    stockCountry: 'all',
    stockSector: 'all',
    marketPage: 1,
    marketQ: '',
    marketKind: 'all',
    marketSort: 'vol',
    marketData: null,
    marketFetching: false,
    lastMarketFetch: 0,
    perfData: null,
    perfFetching: false,
    lastPerfFetch: 0,
    priceAlerts: [],
    priceEvents: [],
    seenPriceEvents: new Set(),
    priceInitialized: false,
    sound: localStorage.getItem('radar_sound') === '1',
    lastAlertId: 0,
    nextScanAt: 0,
    lastMetaUpdated: 0,
    noteClosed: false,
    fetching: false,
    detailTimer: null,
    settings: null,
    chartHover: null,
    audioCtx: null,
  };

  const els = {};

  const THEMES = ['classic', 'ocean', 'emerald', 'violet', 'amber'];

  function applyTheme(theme) {
    const name = THEMES.includes(theme) ? theme : 'classic';
    document.documentElement.dataset.theme = name;
    localStorage.setItem('radar_theme', name);
    if (els.themeSwatches) {
      $$('#themeSwatches [data-theme]').forEach((btn) => {
        btn.classList.toggle('active', btn.dataset.theme === name);
      });
    }
  }

  document.addEventListener('DOMContentLoaded', init);

  async function init() {
    cacheEls();
    bindEvents();
    const initialTheme = new URLSearchParams(location.search).get('theme');
    applyTheme(initialTheme || localStorage.getItem('radar_theme') || 'classic');
    applySoundButton();
    updateClock();
    setInterval(updateClock, 1000);
    setInterval(tickCountdown, 1000);
    await loadSettings();
    await fetchState();
    setInterval(fetchState, 8000);
    const params = new URLSearchParams(location.search);
    const deep = params.get('symbol');
    const tab = params.get('tab');
    if (tab && ['radar', 'stocks', 'market', 'plans', 'perf', 'price', 'alerts', 'events', 'sectors', 'help'].includes(tab)) setTab(tab);
    if (params.get('settings') === '1') setTimeout(openSettings, 500);
    if (params.get('themepop') === '1') setTimeout(() => els.themePop.classList.add('show'), 600);
    if (params.get('majors') === '1') setTimeout(() => {
      els.majorDrop.hidden = false;
      els.btcToggle.setAttribute('aria-expanded', 'true');
    }, 700);
    if (deep) setTimeout(() => openDrawer(deep.toUpperCase()), 700);
    if (params.get('price')) setTimeout(() => openPriceModal(params.get('price'), 0), 700);
  }

  function cacheEls() {
    els.sourceLabel = $('#sourceLabel');
    els.livePill = $('#livePill');
    els.sourceNote = $('#sourceNote');
    els.sourceNoteText = $('#sourceNoteText');
    els.clock = $('#clock');
    els.scanBar = $('#scanBar');
    els.statPump = $('#statPump');
    els.statDump = $('#statDump');
    els.statSudden = $('#statSudden');
    els.statTracked = $('#statTracked');
    els.statPumpSub = $('#statPumpSub');
    els.statDumpSub = $('#statDumpSub');
    els.statUniverse = $('#statUniverse');
    els.btcPrice = $('#btcPrice');
    els.btcChg = $('#btcChg');
    els.btcR15 = $('#btcR15');
    els.btcR1h = $('#btcR1h');
    els.btcToggle = $('#btcToggle');
    els.majorDrop = $('#majorDrop');
    els.majorDropGrid = $('#majorDropGrid');
    els.majorDropClose = $('#majorDropClose');
    els.breadthText = $('#breadthText');
    els.breadthFill = $('#breadthFill');
    els.breadthUp = $('#breadthUp');
    els.breadthDown = $('#breadthDown');
    els.hotSector = $('#hotSector');
    els.coldSector = $('#coldSector');
    els.nextScan = $('#nextScan');
    els.signalBody = $('#signalBody');
    els.radarPager = $('#radarPager');
    els.tableSummary = $('#tableSummary');
    els.radarEmpty = $('#radarEmpty');
    els.alertList = $('#alertList');
    els.alertEmpty = $('#alertEmpty');
    els.majorVolGrid = $('#majorVolGrid');
    els.alertBadge = $('#alertBadge');
    els.eventsUp = $('#eventsUp');
    els.eventsDown = $('#eventsDown');
    els.sectorBars = $('#sectorBars');
    els.sectorGrid = $('#sectorGrid');
    els.sectorSelect = $('#sectorSelect');
    els.searchInput = $('#searchInput');
    els.sortSelect = $('#sortSelect');
    els.radarToolbar = $('#radarToolbar');
    els.planGrid = $('#planGrid');
    els.planEmpty = $('#planEmpty');
    els.planConfig = $('#planConfig');
    els.majorGrid = $('#majorGrid');
    els.companyBlock = $('#companyBlock');
    els.companyBoard = $('#companyBoard');
    els.companyCount = $('#companyCount');
    els.indexGrid = $('#indexGrid');
    els.stockSections = $('#stockSections');
    els.stockEmpty = $('#stockEmpty');
    els.stockSummary = $('#stockSummary');
    els.marketBody = $('#marketBody');
    els.marketSummary = $('#marketSummary');
    els.marketPager = $('#marketPager');
    els.marketEmpty = $('#marketEmpty');
    els.marketSearch = $('#marketSearch');
    els.marketSort = $('#marketSort');
    els.marketKind = $('#marketKind');
    els.perfTotal = $('#perfTotal');
    els.perfResolved = $('#perfResolved');
    els.perfWinRate = $('#perfWinRate');
    els.perfAvg = $('#perfAvg');
    els.perfPf = $('#perfPf');
    els.perfOpen = $('#perfOpen');
    els.perfSummary = $('#perfSummary');
    els.perfScore = $('#perfScore');
    els.perfDirection = $('#perfDirection');
    els.perfSector = $('#perfSector');
    els.perfTier = $('#perfTier');
    els.perfRecent = $('#perfRecent');
    els.perfEmpty = $('#perfEmpty');
    els.priceBadge = $('#priceBadge');
    els.priceSummary = $('#priceSummary');
    els.priceList = $('#priceList');
    els.priceEmpty = $('#priceEmpty');
    els.priceCreateBtn = $('#priceCreateBtn');
    els.priceNotifyBtn = $('#priceNotifyBtn');
    els.priceMask = $('#priceMask');
    els.priceForm = $('#priceForm');
    els.priceSymbol = $('#priceSymbol');
    els.priceTarget = $('#priceTarget');
    els.priceCondition = $('#priceCondition');
    els.priceNote = $('#priceNote');
    els.priceHint = $('#priceHint');
    els.priceCurrent = $('#priceCurrent');
    els.priceDistance = $('#priceDistance');
    els.priceModalClose = $('#priceModalClose');
    els.priceCancel = $('#priceCancel');
    els.priceSubmit = $('#priceSubmit');
    els.themeBtn = $('#themeBtn');
    els.themePop = $('#themePop');
    els.themeSwatches = $('#themeSwatches');
    els.drawer = $('#drawer');
    els.drawerMask = $('#drawerMask');
    els.drawerContent = $('#drawerContent');
    els.settingsMask = $('#settingsMask');
    els.settingsHint = $('#settingsHint');
    els.toast = $('#toast');
    els.footerSource = $('#footerSource');
  }

  function bindEvents() {
    $('#refreshBtn').addEventListener('click', triggerRefresh);
    $('#soundBtn').addEventListener('click', toggleSound);
    $('#settingsBtn').addEventListener('click', openSettings);
    $('#settingsClose').addEventListener('click', closeSettings);
    $('#settingsCancel').addEventListener('click', closeSettings);
    $('#settingsForm').addEventListener('submit', saveSettings);
    $('#drawerClose').addEventListener('click', closeDrawer);
    els.drawerMask.addEventListener('click', closeDrawer);
    $('#noteClose').addEventListener('click', () => {
      state.noteClosed = true;
      els.sourceNote.style.display = 'none';
    });
    const setMajorDrop = (open) => {
      els.majorDrop.hidden = !open;
      els.btcToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    };
    els.btcToggle.addEventListener('click', () => setMajorDrop(els.majorDrop.hidden));
    els.btcToggle.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        setMajorDrop(els.majorDrop.hidden);
      }
    });
    els.majorDropClose.addEventListener('click', () => setMajorDrop(false));
    els.majorDropGrid.addEventListener('click', (e) => {
      const card = e.target.closest('[data-symbol]');
      if (card) openDrawer(card.dataset.symbol);
    });
    els.priceCreateBtn.addEventListener('click', () => openPriceModal('', 0));
    els.priceNotifyBtn.addEventListener('click', requestNotifyPermission);
    els.priceModalClose.addEventListener('click', closePriceModal);
    els.priceCancel.addEventListener('click', closePriceModal);
    els.priceMask.addEventListener('click', (e) => {
      if (e.target === els.priceMask) closePriceModal();
    });
    els.priceForm.addEventListener('submit', submitPriceAlert);
    els.priceSymbol.addEventListener('input', updatePriceModalMeta);
    els.priceTarget.addEventListener('input', updatePriceModalMeta);
    els.priceList.addEventListener('click', onPriceListClick);
    els.drawerContent.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-price-alert]');
      if (!btn) return;
      openPriceModal(btn.dataset.priceAlert, Number(btn.dataset.priceCurrent || 0));
    });
    $('#tabs').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-tab]');
      if (btn) setTab(btn.dataset.tab);
    });
    $('#filterChips').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-filter]');
      if (!btn) return;
      state.filter = btn.dataset.filter;
      state.radarPage = 1;
      $$('#filterChips .chip').forEach((b) => b.classList.toggle('active', b === btn));
      renderTable();
    });
    els.sectorSelect.addEventListener('change', () => {
      state.sector = els.sectorSelect.value;
      state.radarPage = 1;
      renderTable();
    });
    els.sortSelect.addEventListener('change', () => {
      state.sort = els.sortSelect.value;
      state.radarPage = 1;
      renderTable();
    });
    let searchTimer = null;
    els.searchInput.addEventListener('input', () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.search = els.searchInput.value.trim().toUpperCase();
        state.radarPage = 1;
        renderTable();
      }, 140);
    });
    els.signalBody.addEventListener('click', (e) => {
      const tr = e.target.closest('tr[data-symbol]');
      if (tr) openDrawer(tr.dataset.symbol);
    });
    els.radarPager.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-rpage]');
      if (!btn || btn.disabled) return;
      state.radarPage = Number(btn.dataset.rpage);
      renderTable();
      document.querySelector('.table-card')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    els.alertList.addEventListener('click', (e) => {
      const item = e.target.closest('[data-symbol]');
      if (item) openDrawer(item.dataset.symbol);
    });
    els.majorVolGrid.addEventListener('click', (e) => {
      const card = e.target.closest('[data-symbol]');
      if (card) openDrawer(card.dataset.symbol);
    });
    els.eventsUp.addEventListener('click', eventRowClick);
    els.eventsDown.addEventListener('click', eventRowClick);
    $('#alertFilter').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-af]');
      if (!btn) return;
      state.alertFilter = btn.dataset.af;
      $$('#alertFilter button').forEach((b) => b.classList.toggle('active', b === btn));
      renderAlerts();
    });
    $('#planFilter').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-pf]');
      if (!btn) return;
      state.planFilter = btn.dataset.pf;
      $$('#planFilter button').forEach((b) => b.classList.toggle('active', b === btn));
      renderPlans();
    });
    $('#countryFilter').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-country]');
      if (!btn) return;
      state.stockCountry = btn.dataset.country;
      $$('#countryFilter button').forEach((b) => b.classList.toggle('active', b === btn));
      renderStocks();
    });
    $('#stockSectorFilter').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-ssector]');
      if (!btn) return;
      state.stockSector = btn.dataset.ssector;
      $$('#stockSectorFilter button').forEach((b) => b.classList.toggle('active', b === btn));
      renderStocks();
    });
    els.marketBody.addEventListener('click', (e) => {
      const row = e.target.closest('[data-symbol]');
      if (row) openDrawer(row.dataset.symbol);
    });
    els.marketKind.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-mkind]');
      if (!btn) return;
      state.marketKind = btn.dataset.mkind;
      $$('#marketKind button').forEach((b) => b.classList.toggle('active', b === btn));
      fetchMarket(1);
    });
    els.marketSort.addEventListener('change', () => {
      state.marketSort = els.marketSort.value;
      fetchMarket(1);
    });
    els.marketPager.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-page]');
      if (!btn || btn.disabled) return;
      fetchMarket(Number(btn.dataset.page));
    });
    let marketTimer = null;
    els.marketSearch.addEventListener('input', () => {
      clearTimeout(marketTimer);
      marketTimer = setTimeout(() => {
        state.marketQ = els.marketSearch.value.trim();
        fetchMarket(1);
      }, 180);
    });

    els.themeBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      els.themePop.classList.toggle('show');
    });
    els.themeSwatches.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-theme]');
      if (!btn) return;
      applyTheme(btn.dataset.theme);
      els.themePop.classList.remove('show');
    });
    document.addEventListener('click', (e) => {
      if (!els.themePop.contains(e.target) && e.target !== els.themeBtn) {
        els.themePop.classList.remove('show');
      }
    });
    els.majorGrid.addEventListener('click', (e) => {
      const card = e.target.closest('[data-symbol]');
      if (card) openDrawer(card.dataset.symbol);
    });
    els.stockSections.addEventListener('click', (e) => {
      const card = e.target.closest('[data-symbol]');
      if (card) openDrawer(card.dataset.symbol);
    });
    els.companyBoard.addEventListener('click', (e) => {
      const card = e.target.closest('[data-symbol]');
      if (card) openDrawer(card.dataset.symbol);
    });
    els.planGrid.addEventListener('click', (e) => {
      const card = e.target.closest('[data-symbol]');
      if (card) openDrawer(card.dataset.symbol);
    });
    els.sectorGrid.addEventListener('click', (e) => {
      const card = e.target.closest('[data-sector]');
      if (!card) return;
      const key = card.dataset.sector;
      state.filter = 'all';
      state.sector = key;
      state.radarPage = 1;
      els.sectorSelect.value = key;
      $$('#filterChips .chip').forEach((b) => b.classList.toggle('active', b.dataset.filter === 'all'));
      setTab('radar');
      renderTable();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        if (els.settingsMask.classList.contains('show')) closeSettings();
        else closeDrawer();
      }
    });
    els.settingsMask.addEventListener('click', (e) => {
      if (e.target === els.settingsMask) closeSettings();
    });
    document.addEventListener('click', unlockAudio, { once: true });
  }

  function eventRowClick(e) {
    const row = e.target.closest('[data-symbol]');
    if (row) openDrawer(row.dataset.symbol);
  }

  // ------------------------------------------------------------ data fetch
  async function fetchState() {
    if (state.fetching) return;
    state.fetching = true;
    try {
      const res = await fetch('/api/state', { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      applyState(data);
      setConnected(true);
      if (state.tab === 'market' && Date.now() - state.lastMarketFetch > 15000) {
        fetchMarket(state.marketPage);
      }
      if (state.tab === 'perf' && Date.now() - state.lastPerfFetch > 30000) {
        fetchPerformance();
      }
    } catch (err) {
      setConnected(false);
      if (!state.data) {
        els.tableSummary.textContent = '无法连接后端，正在重试…';
      }
      console.warn('state fetch failed', err);
    } finally {
      state.fetching = false;
    }
  }

  function applyState(data) {
    state.data = data;
    const meta = data.meta || {};
    if (meta.updated && meta.updated !== state.lastMetaUpdated) {
      state.lastMetaUpdated = meta.updated;
      state.nextScanAt = Date.now() + Math.max(0, (meta.next_scan_in || 0) * 1000);
    }
    renderSource(meta);
    renderSummary(meta);
    renderMarket(meta);
    renderSectorOptions(data.sectors || []);
    renderTable();
    renderStocks();
    renderPlans();
    renderAlerts();
    renderEvents(data.day_events || {});
    renderSectors(data.sectors || []);
    state.priceAlerts = data.price_alerts || [];
    state.priceEvents = data.price_alert_events || [];
    renderPriceAlerts();
    checkPriceEvents(state.priceEvents);
    renderBadge(meta);
    renderScan(meta);
    checkNewAlerts(data.alerts || []);
    if (state.selected) {
      // keep the drawer fresh without waiting for its own timer
      refreshDetail(true);
    }
  }

  function setConnected(ok) {
    if (ok) return;
    els.sourceNote.style.display = 'flex';
    els.sourceNote.classList.remove('ok');
    els.sourceNoteText.textContent = '后端连接中断，正在重试… 若持续出现，请检查程序是否仍在运行。';
    els.livePill.classList.add('warn');
  }

  function checkNewAlerts(alerts) {
    if (!alerts.length) return;
    const maxId = Math.max(...alerts.map((a) => Number(a.id) || 0));
    if (state.lastAlertId && maxId > state.lastAlertId) {
      const newest = alerts.find((a) => Number(a.id) === maxId);
      if (newest && state.sound) beep();
    }
    state.lastAlertId = Math.max(state.lastAlertId, maxId);
  }

  // ------------------------------------------------------------ rendering
  function renderSource(meta) {
    const label = meta.source_label || '—';
    const isOkx = meta.source === 'okx';
    const health = meta.source_health || 'ok';
    const age = Number(meta.ticker_age || 0);
    const down = health === 'down' || age > 180;
    const delayed = health !== 'ok' || age > 60;
    const direct = !meta.proxy;
    els.sourceLabel.textContent = down
      ? `${label} · 延迟 ${age}s`
      : (isOkx ? `${label} 原生行情` : direct ? `${label} 直连` : `${label} 行情`);
    els.livePill.classList.toggle('warn', (!isOkx && !direct) || delayed || health === 'degraded');
    els.livePill.classList.toggle('down', down);
    els.footerSource.textContent = `数据源：${label}${direct ? '（直连）' : ''}${delayed ? ` · 延迟 ${age}s` : ''}`;
    if (!state.noteClosed) {
      els.sourceNote.style.display = 'flex';
      els.sourceNote.classList.toggle('ok', (isOkx || direct) && !delayed);
      if (down) {
        els.sourceNoteText.textContent =
          `行情源 ${label} 已 ${age} 秒没有更新，正在自动重试/切换；当前页面数据可能已过期，请勿据此下单。`;
      } else if (delayed) {
        els.sourceNoteText.textContent =
          `行情源 ${label} 延迟 ${age} 秒，正在恢复；信号可能滞后。`;
      } else if (isOkx) {
        els.sourceNoteText.textContent = 'OKX 原生行情已连接 · 现货 + USDT 永续合约监控中 · 仅使用公开行情，不涉及账户与下单';
      } else if (!meta.proxy) {
        els.sourceNoteText.textContent =
          `直连模式（无需代理）· 当前使用 ${label} 公开行情；OKX 通常需要代理，不需要 OKX 时保持代理留空即可。`;
      } else {
        els.sourceNoteText.textContent =
          `OKX 直连不可用，已自动切换 ${label} 公开行情（币种与 OKX 高度重合）；在设置中填入代理并重启，即可优先接入 OKX 原生行情。`;
      }
      const failovers = meta.failovers || [];
      if (failovers.length) {
        const last = failovers[0];
        els.sourceNoteText.textContent += ` 最近自动切换：${last.from} → ${last.to}（${last.reason}）。`;
      }
    }
    if (meta.scanning) {
      els.tableSummary.textContent = `正在扫描 ${meta.progress || 0}/${meta.total || 0} 个币种…`;
    }
  }

  function renderSummary(meta) {
    const c = meta.counts || {};
    els.statPump.textContent = c.pump ?? '–';
    els.statDump.textContent = c.dump ?? '–';
    els.statSudden.textContent = meta.sudden ?? '–';
    els.statTracked.textContent = meta.tracked ?? '–';
    els.statPumpSub.textContent = `监控池 ${meta.tracked || 0} 个币种`;
    els.statDumpSub.textContent = `观察区 ${c.watch || 0} 个 · 等待确认`;
    els.statUniverse.textContent = `全市场 ${fmtInt(meta.universe)} 个 USDT 交易对`;
  }

  function renderMarket(meta) {
    const m = meta.market || {};
    const btc = m.btc || {};
    const b = m.breadth || {};
    els.btcPrice.textContent = fmtPrice(btc.price);
    setPct(els.btcChg, btc.chg24);
    els.btcR15.textContent = fmtPct(btc.r15, 2, true);
    els.btcR1h.textContent = fmtPct(btc.r1h, 2, true);
    els.btcR15.className = Number(btc.r15) >= 0 ? 'up' : 'down';
    els.btcR1h.className = Number(btc.r1h) >= 0 ? 'up' : 'down';
    els.breadthText.textContent = `${b.pct_up ?? 50}% 上涨`;
    els.breadthFill.style.width = `${Math.max(2, Math.min(100, Number(b.pct_up) || 50))}%`;
    els.breadthUp.textContent = fmtInt(b.up);
    els.breadthDown.textContent = fmtInt(b.down);
    const hot = m.hot_sector, cold = m.cold_sector;
    els.hotSector.textContent = hot ? `${hot.label} ${fmtPct(hot.avg_chg24)}` : '–';
    els.coldSector.textContent = cold ? `${cold.label} ${fmtPct(cold.avg_chg24)}` : '–';
    els.hotSector.className = hot && Number(hot.avg_chg24) >= 0 ? 'up' : 'down';
    els.coldSector.className = cold && Number(cold.avg_chg24) >= 0 ? 'up' : 'down';
    tickCountdown();
  }

  function renderSectorOptions(sectors) {
    const current = els.sectorSelect.value;
    const options = ['<option value="">全部类型</option>'];
    sectors.forEach((s) => {
      options.push(`<option value="${escAttr(s.key)}">${esc(s.label)} · ${s.count}</option>`);
    });
    els.sectorSelect.innerHTML = options.join('');
    els.sectorSelect.value = current;
  }

  function renderTable() {
    const data = state.data;
    if (!data) return;
    const meta = data.meta || {};
    let signals = (data.signals || []).slice();
    const q = state.search;

    signals = signals.filter((s) => {
      if (state.filter === 'pump' && s.direction !== 'pump') return false;
      if (state.filter === 'dump' && s.direction !== 'dump') return false;
      if (state.filter === 'watch' && s.direction !== 'watch') return false;
      if (state.filter === 'meme' && s.sector !== 'meme') return false;
      if (state.filter === 'stock' && s.asset_class !== 'stock') return false;
      if (state.filter === 'cn' && !(s.region === 'CN' || s.company_region === 'CN')) return false;
      if (state.filter === 'new' && !(s.age_days != null && s.age_days <= 30) && !(s.tags || []).includes('新币')) return false;
      if (state.filter === 'micro' && !['micro', 'small'].includes(s.tier)) return false;
      if (state.sector && s.sector !== state.sector) return false;
      if (q) {
        const hay = `${s.base} ${s.symbol} ${s.sector_label} ${(s.tags || []).join(' ')}`.toUpperCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    signals.sort((a, b) => {
      if (state.sort === 'signal') {
        const pa = dirPriority(a.direction) * 1000 + Number(a.score || 0);
        const pb = dirPriority(b.direction) * 1000 + Number(b.score || 0);
        return pb - pa;
      }
      const key = state.sort;
      return Number(b[key] || 0) - Number(a[key] || 0);
    });

    const c = meta.counts || {};
    const total = signals.length;
    const pageSize = 100;
    const pages = Math.max(1, Math.ceil(total / pageSize));
    state.radarPage = Math.min(Math.max(1, state.radarPage || 1), pages);
    const page = state.radarPage;
    const start = (page - 1) * pageSize;
    const pageSignals = signals.slice(start, start + pageSize);
    els.tableSummary.textContent = `${total} 个结果 · 拉升 ${c.pump || 0} · 下砸 ${c.dump || 0} · 观察 ${c.watch || 0} · 数据 ${fmtTime(meta.updated)} · 第 ${page}/${pages} 页`;
    els.radarEmpty.hidden = total > 0;

    const rows = pageSignals.map((s) => rowHtml(s)).join('');
    els.signalBody.innerHTML = rows;
    $$('#signalBody .spark').forEach((canvas) => {
      const sym = canvas.dataset.symbol;
      const sig = pageSignals.find((x) => x.symbol === sym);
      if (sig) drawSpark(canvas, sig.spark || [], directionTone(sig.direction));
    });
    renderRadarPager(total, page, pages, pageSize);
  }

  function renderRadarPager(total, page, pages, pageSize) {
    if (!els.radarPager) return;
    if (pages <= 1) {
      els.radarPager.innerHTML = `<span>共 ${total} 个结果 · 每页 ${pageSize}</span>`;
      return;
    }
    let startPage = Math.max(1, page - 2);
    let endPage = Math.min(pages, startPage + 4);
    startPage = Math.max(1, endPage - 4);
    let html = `<button data-rpage="${page - 1}" ${page <= 1 ? 'disabled' : ''}>‹</button>`;
    for (let i = startPage; i <= endPage; i++) {
      html += `<button data-rpage="${i}" class="${i === page ? 'active' : ''}">${i}</button>`;
    }
    html += `<button data-rpage="${page + 1}" ${page >= pages ? 'disabled' : ''}>›</button>`;
    html += `<span>第 ${page} / ${pages} 页 · 共 ${total} 个 · 每页 ${pageSize}</span>`;
    els.radarPager.innerHTML = html;
  }

  function rowHtml(s) {
    const dir = s.direction || 'neutral';
    const sigClass = `sig-${dir}`;
    const sigIcon = dir === 'pump' ? '▲' : dir === 'dump' ? '▼' : dir === 'watch' ? '●' : '—';
    const sigLabel = dir === 'pump' ? '拉升' : dir === 'dump' ? '下砸' : dir === 'watch' ? '观察' : '中性';
    const score = Number(s.score || 0);
    const exp = Number(s.expected || 0);
    const expTone = dir === 'pump' ? 'up' : dir === 'dump' ? 'down' : Number(s.bias || '') === 'up' ? 'up' : 'down';
    const expArrow = dir === 'pump' ? '↑' : dir === 'dump' ? '↓' : '↕';
    const tags = (s.tags || []).filter((t) => ![s.region_label, s.country_label, s.stock_sector_label, s.company_label].filter(Boolean).includes(t)).slice(0, 1).map((t) => {
      const cls = /强|波动/.test(t) ? 'hot' : /弱|超跌|低流/.test(t) ? 'cold' : '';
      return `<span class="mini-tag ${cls}">${esc(t)}</span>`;
    }).join('');
    const reasons = (s.reasons || []).slice(0, 1);
    const reasonHtml = reasons.length
      ? reasons.map((r) => `<span class="${/风险|超买|超卖|追高/.test(r.text) ? 'warn' : ''}">${esc(r.text)}</span>`).join('')
      : '<span>动量与量能暂未形成共振</span>';
    const volRatio = Number(s.vol_ratio || 0);
    const volWidth = Math.min(100, Math.max(3, volRatio * 16));
    const isStock = s.asset_class === 'stock';
    const isCnCompany = !isStock && !!(s.company_label || s.company_region === 'CN');
    const tierText = isStock
      ? `${s.stock_sector_label || '其他'}`
      : (isCnCompany
        ? `${s.sector_label || '中国公司币'} · ${s.rank ? `${s.tier_label || ''} · #${s.rank}` : (s.tier_label || '')}`
        : (s.rank ? `${s.tier_label || ''} · #${s.rank}` : `${s.tier_label || ''}`));
    const typeClass = isStock
      ? (s.region === 'CN' ? 'cn_stock' : 'foreign_stock')
      : (isCnCompany ? 'cn_company' : (s.sector || 'alt'));
    const typeLabel = isStock
      ? `${s.region_label || '海外'} · ${s.country_label || '股票'}`
      : (isCnCompany ? (s.company_label || '中国公司') : (s.sector_label || '山寨/其他'));
    return `<tr data-symbol="${escAttr(s.symbol)}">
      <td><div class="sym">
        <div class="sym-line"><span class="sym-base">${esc(s.base)}</span><span class="sym-quote">/USDT</span></div>
        <div class="sym-tags">${tags}</div>
      </div></td>
      <td><div class="type-cell">
        <span class="sector-chip sector-${escAttr(typeClass)}">${esc(typeLabel)}</span>
        <span class="tier">${esc(tierText)}</span>
      </div></td>
      <td class="num price">${fmtPrice(s.price)}</td>
      <td class="pct ${Number(s.chg24) >= 0 ? 'up' : 'down'}">${fmtPct(s.chg24)}</td>
      <td class="pct ${Number(s.r15) >= 0 ? 'up' : 'down'}">${fmtPct(s.r15)}</td>
      <td class="pct ${Number(s.r1h) >= 0 ? 'up' : 'down'}">${fmtPct(s.r1h)}</td>
      <td><div class="vol-cell"><b>${volRatio ? volRatio.toFixed(1) + '×' : '—'}</b><div class="vol-bar"><i style="width:${volWidth}%"></i></div></div></td>
      <td><span class="sig ${sigClass}">${sigIcon} ${sigLabel}</span></td>
      <td><span class="plan-tag ${planAction(s)}">${esc(planLabel(s))}</span></td>
      <td><div class="strength" style="--accent:${scoreColor(dir)}"><div class="strength-bar"><i style="width:${Math.min(100, Math.max(2, score))}%"></i></div><b>${score ? score.toFixed(0) : '—'}</b></div></td>
      <td><span class="exp ${expTone}">${expArrow} ${exp ? exp.toFixed(1) + '%' : '—'}</span></td>
      <td class="reason-cell">${reasonHtml}</td>
      <td><canvas class="spark" width="86" height="26" data-symbol="${escAttr(s.symbol)}"></canvas></td>
    </tr>`;
  }

  function planAction(s) {
    return (s.plan && s.plan.action) || 'wait';
  }

  function planLabel(s) {
    return (s.plan && s.plan.action_label) || '观望';
  }

  function renderPlans() {
    if (!state.data) return;
    const settings = (state.data.meta && state.data.meta.settings) || {};
    const equity = Number(settings.account_equity || 0);
    els.planConfig.textContent = equity > 0
      ? `账户 $${fmtInt(equity)} · 单笔风险 ${Number(settings.risk_pct || 1).toFixed(1)}% · 永续杠杆 ${Number(settings.leverage || 1).toFixed(0)}x`
      : '未设置账户资金 · 在设置里填写后显示仓位';

    const qrank = { A: 0, B: 1, C: 2 };
    let plans = (state.data.signals || []).filter((s) => s.plan);
    const isActionable = (p) => p.action === 'long' || p.action === 'short';
    plans.sort((a, b) => {
      const aa = isActionable(a.plan) ? 0 : 1;
      const bb = isActionable(b.plan) ? 0 : 1;
      if (aa !== bb) return aa - bb;
      const qa = qrank[a.plan.quality] ?? 3;
      const qb = qrank[b.plan.quality] ?? 3;
      if (qa !== qb) return qa - qb;
      return (Number(b.plan.rr1) || 0) - (Number(a.plan.rr1) || 0) || Number(b.score || 0) - Number(a.score || 0);
    });

    if (state.planFilter === 'long') {
      plans = plans.filter((s) => s.plan.action === 'long' || (s.plan.action === 'wait' && s.plan.side === 'long'));
    } else if (state.planFilter === 'short') {
      plans = plans.filter((s) => s.plan.action === 'short' || (s.plan.action === 'wait' && s.plan.side === 'short'));
    } else if (state.planFilter === 'wait') {
      plans = plans.filter((s) => ['wait', 'avoid'].includes(s.plan.action) && s.plan.side === 'none');
    }

    const actionableCount = plans.filter((s) => isActionable(s.plan)).length;
    const conditionalCount = plans.filter((s) => s.plan.conditional).length;
    const visible = plans.slice(0, actionableCount > 0 ? 30 : 12);
    els.planEmpty.hidden = visible.length > 0;
    els.planGrid.innerHTML = visible.map(planCardHtml).join('');
    const note = document.querySelector('#tab-plans .tag-note');
    if (note) {
      note.textContent = `${plans.length} 个计划 · 可执行 ${actionableCount} 个 · 条件单 ${conditionalCount} 个 · 仅供参考`;
    }
  }

  function planCardHtml(s) {
    const p = s.plan || {};
    const action = p.action || 'wait';
    const quality = p.quality || 'C';
    const short = p.side === 'short';
    const avoid = action === 'avoid';
    const entryLabel = avoid ? '减仓区' : (p.conditional ? '触发区' : '入场区间');
    const stopLabel = avoid ? '失效/止损' : '止损';
    const tpLabel = avoid ? '下行参考' : 'TP1';
    const tp2Label = avoid ? '下行参考 2' : 'TP2';
    const entry = p.entry_low && p.entry_high
      ? `${fmtPrice(p.entry_low)} – ${fmtPrice(p.entry_high)}`
      : '—';
    const stop = p.stop ? fmtPrice(p.stop) : '—';
    const tp1 = p.tp1 ? fmtPrice(p.tp1) : '—';
    const tp2 = p.tp2 ? fmtPrice(p.tp2) : '—';
    const stopCls = (short || avoid) ? 'up' : 'down';
    const tpCls = (short || avoid) ? 'down' : 'up';
    const stats = [];
    if (p.rr1) stats.push(`盈亏比 <b>${Number(p.rr1).toFixed(1)}</b>`);
    if (p.stop_pct && !avoid) stats.push(`止损 <b>${Number(p.stop_pct).toFixed(1)}%</b>`);
    if (p.position_usdt) stats.push(`${p.conditional ? '触发后仓位' : '仓位'} <b>${fmtMoney(p.position_usdt)}</b>`);
    if (p.margin_usdt && p.config && p.config.market === 'swap') stats.push(`保证金 <b>${fmtMoney(p.margin_usdt)}</b>`);
    const statsHtml = stats.join('') || (avoid ? '<span>仅用于减仓 / 风控</span>' : '<span>等待触发后再评估仓位</span>');
    const notes = (p.notes || []).slice(0, 2).join(' · ');
    return `<article class="plan-card ${escAttr(action)}" data-symbol="${escAttr(s.symbol)}">
      <div class="plan-card-top">
        <div class="plan-sym"><b>${esc(s.base)}</b><span>/USDT</span>${s.market_label === '永续' ? '<i>永续</i>' : ''}</div>
        <span class="plan-tag ${escAttr(action)}">${esc(p.action_label || '观望')}</span>
      </div>
      <div class="plan-sub">${esc(s.sector_label || '')} · ${esc(s.tier_label || '')} · 强度 ${Number(s.score || 0).toFixed(0)}</div>
      <div class="plan-setup">${esc(p.setup || '等待确认')}<span class="quality ${escAttr(quality)}">${esc(quality)}</span></div>
      <div class="plan-entry"><span>${entryLabel}</span><b>${entry}</b></div>
      <div class="plan-levels">
        <div><span>${stopLabel}</span><b class="${stopCls}">${stop}</b></div>
        <div><span>${tpLabel}</span><b class="${tpCls}">${tp1}</b></div>
        <div><span>${tp2Label}</span><b class="${tpCls}">${tp2}</b></div>
      </div>
      <div class="plan-stats">${statsHtml}</div>
      <div class="plan-trigger">${esc(p.trigger || '')}</div>
      ${notes ? `<div class="plan-notes">${esc(notes)}</div>` : ''}
    </article>`;
  }

  function fmtMoney(v) {
    const n = Number(v);
    if (!isFinite(n) || n <= 0) return '—';
    if (n >= 1e9) return '$' + (n / 1e9).toFixed(2) + 'B';
    if (n >= 1e6) return '$' + (n / 1e6).toFixed(2) + 'M';
    if (n >= 1000) return '$' + n.toLocaleString('en-US', { maximumFractionDigits: 0 });
    return '$' + n.toFixed(2);
  }

  function planDetailHtml(s) {
    const p = s.plan;
    if (!p) return '';
    const action = p.action || 'wait';
    const short = p.side === 'short';
    const avoid = action === 'avoid';
    const entryLabel = avoid ? '减仓区' : (p.conditional ? '触发区' : '入场区间');
    const stopLabel = avoid ? '失效/止损' : '止损';
    const tpLabel = avoid ? '下行参考' : 'TP1';
    const tp2Label = avoid ? '下行参考 2' : 'TP2';
    const entry = p.entry_low && p.entry_high
      ? `${fmtPrice(p.entry_low)} – ${fmtPrice(p.entry_high)}`
      : '—';
    const stop = p.stop ? fmtPrice(p.stop) : '—';
    const tp1 = p.tp1 ? fmtPrice(p.tp1) : '—';
    const tp2 = p.tp2 ? fmtPrice(p.tp2) : '—';
    const stopCls = (short || avoid) ? 'up' : 'down';
    const tpCls = (short || avoid) ? 'down' : 'up';
    const sizeParts = [];
    if (p.position_usdt) sizeParts.push(`<span>${p.conditional ? '触发后仓位' : '建议仓位'} <b>${fmtMoney(p.position_usdt)}</b></span>`);
    if (p.margin_usdt && p.config && p.config.market === 'swap') sizeParts.push(`<span>保证金 <b>${fmtMoney(p.margin_usdt)}</b></span>`);
    if (p.risk_amount) sizeParts.push(`<span>单笔风险 <b>${fmtMoney(p.risk_amount)}</b></span>`);
    if (p.stop_pct && !avoid) sizeParts.push(`<span>止损距离 <b>${Number(p.stop_pct).toFixed(1)}%</b></span>`);
    if (p.rr2) sizeParts.push(`<span>TP2 盈亏比 <b>${Number(p.rr2).toFixed(1)}</b></span>`);
    const size = sizeParts.length
      ? sizeParts.join('')
      : (avoid ? '<span>仅用于减仓 / 风控</span>' : '<span>等待触发后再评估仓位</span>');
    const notes = (p.notes || []).map((n) => `<li>${esc(n)}</li>`).join('');
    return `<div class="plan-box ${escAttr(action)}">
      <div class="plan-box-head"><h4>合理下单点位</h4><span class="quality ${escAttr(p.quality || 'C')}">${esc(p.quality || 'C')} 级</span></div>
      <div class="plan-box-setup">${esc(p.setup || '等待确认')} · ${esc(p.order_type || '不下单')}</div>
      <div class="plan-box-grid">
        <div><span>${entryLabel}</span><b>${entry}</b></div>
        <div><span>${stopLabel}</span><b class="${stopCls}">${stop}</b></div>
        <div><span>${tpLabel}</span><b class="${tpCls}">${tp1}</b></div>
        <div><span>${tp2Label}</span><b class="${tpCls}">${tp2}</b></div>
      </div>
      <div class="plan-box-size">${size}</div>
      <div class="plan-box-trigger"><b>触发：</b>${esc(p.trigger || '')}<br><b>失效：</b>${esc(p.invalidation || '')}</div>
      ${notes ? `<ul class="plan-box-notes">${notes}</ul>` : ''}
      <div class="plan-box-warn">参考计划，不构成投资建议；请按实时盘口、资金费率和自身风险承受能力调整。</div>
    </div>`;
  }

  function renderMajorVol() {
    if (!els.majorVolGrid && !els.majorDropGrid) return;
    const signals = (state.data && state.data.signals) || [];
    const map = new Map(signals.map((s) => [s.base, s]));
    const cards = MAJOR_DEFS.map(([base, name]) => {
      const s = map.get(base);
      if (!s) {
        return `<div class="major-vol-card"><div class="major-vol-top"><b>${base}</b><span>${name}</span></div><div class="major-vol-foot">等待数据…</div></div>`;
      }
      const r1 = Number(s.r1 || 0);
      const r5 = Number(s.r5 || 0);
      const r15 = Number(s.r15 || 0);
      const r1h = Number(s.r1h || 0);
      const hot = Math.abs(r5) >= 0.5 || Math.abs(r15) >= 1.0;
      const dir = s.direction || 'neutral';
      const dirLabel = dir === 'pump' ? '拉升' : dir === 'dump' ? '下砸' : dir === 'watch' ? '观察' : '中性';
      const tone = (v) => Number(v) >= 0 ? 'up' : 'down';
      return `<article class="major-vol-card${hot ? ' hot' : ''}" data-symbol="${escAttr(s.symbol)}">
        <div class="major-vol-top"><b>${esc(base)}</b><span>${esc(name)}</span><span class="sig sig-${escAttr(dir)}">${dirLabel}</span></div>
        <div class="major-vol-price">${fmtPrice(s.price)}<span class="${tone(s.chg24)}">${fmtPct(s.chg24)}</span></div>
        <div class="major-vol-moves">
          <span>1m<b class="${tone(r1)}">${fmtPct(r1)}</b></span>
          <span>5m<b class="${tone(r5)}">${fmtPct(r5)}</b></span>
          <span>15m<b class="${tone(r15)}">${fmtPct(r15)}</b></span>
          <span>1h<b class="${tone(r1h)}">${fmtPct(r1h)}</b></span>
        </div>
        <div class="major-vol-foot"><span>量比 ${s.vol_ratio ? Number(s.vol_ratio).toFixed(1) + '×' : '—'}</span><span>强度 <b>${Number(s.score || 0).toFixed(0)}</b></span></div>
      </article>`;
    }).join('');
    if (els.majorVolGrid) els.majorVolGrid.innerHTML = cards;
    if (els.majorDropGrid) els.majorDropGrid.innerHTML = cards;
  }

  function normalizePriceSymbol(raw) {
    let s = String(raw || '').trim().toUpperCase().replace(/_/g, '-');
    if (!s) return '';
    if (!s.includes('-')) s += '-USDT';
    return s;
  }

  function findPriceSignal(symbol) {
    const signals = (state.data && state.data.signals) || [];
    const norm = normalizePriceSymbol(symbol);
    return signals.find((s) => s.symbol === norm)
      || signals.find((s) => s.base === String(symbol || '').toUpperCase())
      || null;
  }

  function updatePriceModalMeta() {
    if (!els.priceCurrent) return;
    const info = findPriceSignal(els.priceSymbol.value);
    const current = info ? Number(info.price || 0) : 0;
    els.priceCurrent.textContent = current > 0 ? fmtPrice(current) : '—';
    els.priceTarget.placeholder = current > 0 ? `当前 ${fmtPrice(current)}` : '输入目标价';
    const target = Number(els.priceTarget.value || 0);
    if (current > 0 && target > 0) {
      const dist = (target / current - 1) * 100;
      els.priceDistance.textContent = `距目标 ${fmtPct(dist)}`;
      els.priceDistance.className = dist >= 0 ? 'up' : 'down';
    } else {
      els.priceDistance.textContent = '';
      els.priceDistance.className = '';
    }
  }

  function openPriceModal(symbol, current) {
    els.priceForm.reset();
    els.priceSymbol.value = symbol || '';
    els.priceTarget.value = '';
    els.priceCondition.value = 'above';
    els.priceNote.value = '';
    els.priceHint.textContent = '';
    els.priceMask.classList.add('show');
    updatePriceModalMeta();
    setTimeout(() => {
      if (!symbol) els.priceSymbol.focus();
      else els.priceTarget.focus();
    }, 80);
  }

  function closePriceModal() {
    els.priceMask.classList.remove('show');
    els.priceHint.textContent = '';
  }

  async function requestNotifyPermission() {
    if (!('Notification' in window)) {
      toast('当前浏览器不支持桌面通知，仍会使用页面提示音');
      return;
    }
    if (Notification.permission === 'granted') {
      updateNotifyButton();
      toast('桌面通知已开启');
      return;
    }
    if (Notification.permission === 'denied') {
      updateNotifyButton();
      toast('桌面通知已被浏览器拒绝，请在站点权限中重新允许');
      return;
    }
    try {
      await Notification.requestPermission();
    } catch (_) {}
    updateNotifyButton();
    toast(Notification.permission === 'granted' ? '桌面通知已开启' : '未开启桌面通知，将只显示页内提醒');
  }

  function updateNotifyButton() {
    if (!els.priceNotifyBtn) return;
    const supported = 'Notification' in window;
    if (!supported) {
      els.priceNotifyBtn.textContent = '不支持桌面通知';
      return;
    }
    if (Notification.permission === 'granted') {
      els.priceNotifyBtn.textContent = '桌面通知已开启';
      els.priceNotifyBtn.classList.add('ok');
    } else {
      els.priceNotifyBtn.textContent = '开启桌面通知';
      els.priceNotifyBtn.classList.remove('ok');
    }
  }

  async function submitPriceAlert(e) {
    e.preventDefault();
    const symbol = els.priceSymbol.value.trim();
    const target = Number(els.priceTarget.value);
    const condition = els.priceCondition.value;
    const note = els.priceNote.value.trim();
    if (!symbol || !target || target <= 0) {
      els.priceHint.textContent = '请填写标的和有效目标价';
      return;
    }
    els.priceHint.textContent = '保存中…';
    els.priceSubmit.disabled = true;
    try {
      const res = await fetch('/api/price-alerts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbol, target, condition, note }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) throw new Error(data.error || '创建失败');
      closePriceModal();
      toast(`已添加提醒：${symbol.toUpperCase()} ${condition === 'above' ? '≥' : '≤'} ${fmtPrice(target)}`);
      if ('Notification' in window && Notification.permission === 'default') {
        requestNotifyPermission();
      }
      await fetchState();
    } catch (err) {
      els.priceHint.textContent = err.message || '创建失败';
    } finally {
      els.priceSubmit.disabled = false;
    }
  }

  async function onPriceListClick(e) {
    const btn = e.target.closest('[data-pa-action]');
    if (!btn) return;
    const id = Number(btn.dataset.paId);
    const action = btn.dataset.paAction;
    if (action === 'delete' && !confirm('删除这条价格提醒？')) return;
    try {
      const res = await fetch(`/api/price-alerts/${action}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) throw new Error(data.error || '操作失败');
      await fetchState();
    } catch (err) {
      toast(err.message || '操作失败');
    }
  }

  function renderPriceAlerts() {
    if (!els.priceList) return;
    const alerts = state.priceAlerts || [];
    const active = alerts.filter((a) => a.status === 'active').length;
    const triggered = alerts.filter((a) => a.status === 'triggered').length;
    const paused = alerts.filter((a) => a.status === 'paused').length;
    const unresolved = active + triggered;
    els.priceBadge.textContent = unresolved;
    els.priceBadge.style.display = unresolved ? 'inline-grid' : 'none';
    els.priceSummary.textContent = `监控中 ${active} · 已触发 ${triggered} · 已暂停 ${paused} · 共 ${alerts.length} 条`;
    els.priceEmpty.hidden = alerts.length > 0;
    updateNotifyButton();
    if (!alerts.length) {
      els.priceList.innerHTML = '';
      return;
    }
    const sorted = alerts.slice().sort((a, b) => {
      const rank = { triggered: 0, active: 1, paused: 2 };
      return (rank[a.status] ?? 3) - (rank[b.status] ?? 3) || Number(b.created_ts || 0) - Number(a.created_ts || 0);
    });
    els.priceList.innerHTML = sorted.map((a) => {
      const isTriggered = a.status === 'triggered';
      const isPaused = a.status === 'paused';
      const cls = isTriggered ? 'triggered' : isPaused ? 'paused' : 'active';
      const cond = a.condition === 'above' ? '≥' : '≤';
      const current = a.current ? fmtPrice(a.current) : '—';
      const dist = a.distance_pct == null ? '—' : fmtPct(a.distance_pct);
      const distCls = a.distance_pct == null ? '' : (Number(a.distance_pct) >= 0 ? 'up' : 'down');
      const stamp = a.triggered_ts ? `${fmtDateShort(a.triggered_ts)} ${fmtClock(a.triggered_ts)}` : '';
      const actions = isTriggered
        ? `<button class="mini-btn" data-pa-action="reset" data-pa-id="${a.id}">重新监控</button>`
        : isPaused
          ? `<button class="mini-btn" data-pa-action="toggle" data-pa-id="${a.id}">恢复</button>`
          : `<button class="mini-btn" data-pa-action="toggle" data-pa-id="${a.id}">暂停</button>`;
      return `<article class="price-card ${cls}">
        <div class="price-card-main">
          <div class="price-card-top">
            <b>${esc(a.base || a.symbol)}</b><span>${esc(a.symbol)}</span>
            <span class="price-status ${cls}">${esc(a.status_label)}</span>
          </div>
          <div class="price-card-target">${isTriggered ? '已在' : '目标'} <strong>${cond} ${fmtPrice(a.target)}</strong> ${isTriggered ? `触发，成交价 ${fmtPrice(a.triggered_price)}` : ''}</div>
          <div class="price-card-sub">现价 ${current} · 距目标 <b class="${distCls}">${dist}</b>${stamp ? ` · ${stamp}` : ''}${a.note ? ` · ${esc(a.note)}` : ''}</div>
        </div>
        <div class="price-card-actions">
          ${actions}
          <button class="mini-btn danger" data-pa-action="delete" data-pa-id="${a.id}">删除</button>
        </div>
      </article>`;
    }).join('');
  }

  function checkPriceEvents(events) {
    if (!state.priceInitialized) {
      (events || []).forEach((e) => state.seenPriceEvents.add(`${e.id}:${e.ts}`));
      state.priceInitialized = true;
      return;
    }
    for (const e of events || []) {
      const key = `${e.id}:${e.ts}`;
      if (state.seenPriceEvents.has(key)) continue;
      state.seenPriceEvents.add(key);
      notifyPriceEvent(e);
    }
  }

  function notifyPriceEvent(e) {
    const side = e.condition === 'above' ? '突破' : '跌破';
    const msg = `${e.base || e.symbol} ${side} ${fmtPrice(e.target)}，现价 ${fmtPrice(e.price)}`;
    toast(`🔔 价格提醒：${msg}`);
    beep();
    try {
      if ('Notification' in window && Notification.permission === 'granted') {
        const n = new Notification(`价格提醒 · ${e.base || e.symbol}`, {
          body: `${msg}${e.note ? '\n' + e.note : ''}`,
          tag: `price-${e.id}`,
        });
        setTimeout(() => n.close(), 12000);
      }
    } catch (_) {}
  }

  function renderAlerts() {
    renderMajorVol();
    const alerts = (state.data && state.data.alerts) || [];
    const warmup = Number((state.data && state.data.meta && state.data.meta.alert_warmup) || 0);
    let list = alerts.slice().sort((a, b) => Number(b.ts || 0) - Number(a.ts || 0)).filter((a) => {
      if (state.alertFilter === 'up') return ['pump', 'melt', 'signal_pump'].includes(a.kind);
      if (state.alertFilter === 'down') return ['dump', 'crash', 'signal_dump'].includes(a.kind);
      return true;
    });
    list = list.slice(0, 40);
    const warm = warmup > 0
      ? `<div class="alert-warmup">异动监控预热中 · 还需约 ${Math.ceil(warmup / 60)} 分钟才有完整 5 分钟对比历史</div>`
      : '';
    els.alertEmpty.hidden = list.length > 0 || warmup > 0;
    els.alertList.innerHTML = warm + list.map((a) => {
      const tone = alertTone(a.kind);
      const isUp = tone === 'up';
      const r5 = Number(a.r5 || 0);
      const mult = a.vol_mult;
      const time = fmtClock(a.ts);
      const date = fmtDateShort(a.ts);
      return `<div class="alert-item" data-symbol="${escAttr(a.symbol)}" style="--tone:${toneColor(tone)};--tone-soft:${toneSoft(tone)}">
        <div class="alert-time"><b>${time}</b>${date}</div>
        <div class="alert-main">
          <div class="alert-line">
            <span class="alert-sym">${esc(a.base || a.symbol)}</span>
            <span class="alert-kind">${esc(a.kind_label || a.kind)}</span>
            <span class="tier">${esc(a.sector_label || '')}${a.tier_label ? ' · ' + esc(a.tier_label) : ''}${a.market_label === '永续' ? ' · 永续' : ''}${a.count > 1 ? ' · ×' + a.count : ''}</span>
          </div>
          <div class="alert-note">${esc(a.note || '')}</div>
        </div>
        <div class="alert-metrics">
          <div><span>5m</span><b class="${isUp ? 'up' : 'down'}">${fmtPct(r5, 2, true)}</b></div>
          <div><span>量能</span><b class="warn">${mult ? Number(mult).toFixed(1) + '×' : '—'}</b></div>
        </div>
      </div>`;
    }).join('');
  }

  function renderEvents(events) {
    const up = events.up || [];
    const down = events.down || [];
    els.eventsUp.innerHTML = up.length
      ? up.map((e, i) => eventHtml(e, i, 'up')).join('')
      : '<div class="empty"><p>暂无拉升异动</p><span>监控池内过去 24h 没有 ≥3% 的 5m 脉冲</span></div>';
    els.eventsDown.innerHTML = down.length
      ? down.map((e, i) => eventHtml(e, i, 'down')).join('')
      : '<div class="empty"><p>暂无下砸异动</p><span>监控池内过去 24h 没有 ≤-3% 的 5m 脉冲</span></div>';
  }

  function eventHtml(e, i, tone) {
    const color = tone === 'up' ? 'up' : 'down';
    const sign = tone === 'up' ? '+' : '';
    return `<div class="event-row" data-symbol="${escAttr(e.symbol)}">
      <div class="event-rank">${String(i + 1).padStart(2, '0')}</div>
      <div>
        <div class="event-sym">${esc(e.base)} <span class="sym-quote">/USDT</span></div>
        <div class="event-meta"><span class="sector-chip sector-${escAttr(e.sector || 'alt')}">${esc(e.sector_label || '')}</span><span>${esc(e.tier_label || '')}</span><span>${fmtClock(e.ts)}</span></div>
      </div>
      <div class="event-move ${color}">${sign}${Number(e.move).toFixed(2)}%</div>
      <div class="event-vol">${e.vol_mult ? Number(e.vol_mult).toFixed(1) + '× 量' : ''}</div>
    </div>`;
  }

  function renderSectors(sectors) {
    if (!sectors.length) {
      els.sectorBars.innerHTML = '<div class="empty"><p>板块数据准备中</p></div>';
      els.sectorGrid.innerHTML = '';
      return;
    }
    const byChange = sectors.slice().sort((a, b) => Number(b.avg_chg24) - Number(a.avg_chg24));
    const maxAbs = Math.max(1, ...byChange.map((s) => Math.abs(Number(s.avg_chg24) || 0)));
    els.sectorBars.innerHTML = byChange.slice(0, 12).map((s) => {
      const v = Number(s.avg_chg24) || 0;
      const w = Math.max(3, Math.abs(v) / maxAbs * 100);
      return `<div class="sector-bar-row">
        <div class="name">${esc(s.label)}</div>
        <div class="sector-bar-track"><i class="${v < 0 ? 'neg' : ''}" style="width:${w}%"></i></div>
        <div class="val ${v >= 0 ? 'up' : 'down'}">${fmtPct(v)}</div>
      </div>`;
    }).join('');

    els.sectorGrid.innerHTML = sectors.slice().sort((a, b) => Number(b.avg_chg24) - Number(a.avg_chg24)).map((s) => {
      const color = SECTOR_COLORS[s.key] || SECTOR_COLORS.alt;
      return `<article class="sector-card" data-sector="${escAttr(s.key)}" style="--sector-color:${color}">
        <h3>${esc(s.label)}<span>${s.count} 个</span></h3>
        <div class="sector-stats">
          <div>均值 <b class="${Number(s.avg_chg24) >= 0 ? 'up' : 'down'}">${fmtPct(s.avg_chg24)}</b></div>
          <div>拉升 <b class="up">${s.pump || 0}</b></div>
          <div>下砸 <b class="down">${s.dump || 0}</b></div>
        </div>
        <div class="sector-foot"><span>平均强度 <b>${Number(s.avg_score || 0).toFixed(0)}</b></span><span>代表 <b>${esc((s.top && s.top.base) || '—')}</b></span></div>
      </article>`;
    }).join('');
  }

  function dedupeStocks(stocks) {
    const byBase = new Map(stocks.map((s) => [s.base, s]));
    return stocks.filter((s) => {
      if (!s.base.startsWith('X')) return true;
      const plain = byBase.get(s.base.slice(1));
      if (!plain || plain.stock_name !== s.stock_name) return true;
      const a = Number(s.price) || 0;
      const b = Number(plain.price) || 0;
      const diff = Math.abs(a - b) / Math.max(b, 1e-12);
      return diff > 0.02; // keep only if it is a materially different product
    });
  }

  function renderStocks() {
    if (!state.data) return;
    const signals = state.data.signals || [];
    const stocks = dedupeStocks(signals.filter((s) => s.asset_class === 'stock'));
    const majorMap = new Map(signals.filter((s) => s.base).map((s) => [s.base, s]));
    const companySeen = new Set();
    const companyCoins = [];
    signals
      .filter((s) => s.asset_class === 'crypto' && (s.company_label || s.company_region === 'CN'))
      .sort((a, b) => Number(b.vol24 || 0) - Number(a.vol24 || 0))
      .forEach((s) => {
        if (companySeen.has(s.base)) return;
        companySeen.add(s.base);
        companyCoins.push(s);
      });

    const groupCounts = STOCK_GROUPS
      .map((g) => ({ label: g.label, count: stocks.filter((s) => stockGroupKey(s) === g.key).length }))
      .filter((x) => x.count > 0)
      .map((x) => `${x.label} ${x.count}`)
      .join(' / ');
    els.stockSummary.textContent =
      `${stocks.length} 个股票标的 · ${groupCounts} · ${companyCoins.length} 个国内公司币 · ${MAJOR_DEFS.filter(([b]) => majorMap.has(b)).length} 个主流币`;

    renderIndices(state.data.indices || []);

    els.majorGrid.innerHTML = MAJOR_DEFS.map(([base, name]) => {
      const s = majorMap.get(base);
      return s ? majorCardHtml(s, name) : '';
    }).join('');

    const showCompanies = companyCoins.length > 0 && (state.stockCountry === 'all' || state.stockCountry === 'CN');
    els.companyBlock.hidden = !showCompanies;
    if (showCompanies) {
      els.companyCount.textContent = `${companyCoins.length} 个 · 中国公司发行/关联 · 不归入山寨`;
      els.companyBoard.innerHTML = companyCoins.map(companyCardHtml).join('');
    }

    let visibleStocks = stocks.filter((s) => {
      if (state.stockCountry !== 'all' && stockGroupKey(s) !== state.stockCountry) return false;
      if (state.stockSector !== 'all' && s.stock_sector !== state.stockSector) return false;
      return true;
    });
    visibleStocks.sort((a, b) => Number(b.score || 0) - Number(a.score || 0) || Number(b.vol24 || 0) - Number(a.vol24 || 0));

    const groups = (state.stockCountry === 'all'
      ? STOCK_GROUPS
      : STOCK_GROUPS.filter((g) => g.key === state.stockCountry))
      .filter((g) => g.key !== 'FOREIGN' || state.stockCountry === 'FOREIGN' || stocks.some((s) => stockGroupKey(s) === 'FOREIGN'));
    els.stockSections.innerHTML = groups.map((group) => {
      const items = visibleStocks.filter((s) => stockGroupKey(s) === group.key);
      const allOfGroup = stocks.filter((s) => stockGroupKey(s) === group.key);
      const avg = allOfGroup.length
        ? allOfGroup.reduce((acc, s) => acc + Number(s.chg24 || 0), 0) / allOfGroup.length
        : 0;
      const countryBits = group.countries
        .map((c) => {
          const n = allOfGroup.filter((s) => s.country === c).length;
          return n ? `${({
            CN: '中国', HK: '中国香港', TW: '中国台湾', US: '美国', JP: '日本',
            KR: '韩国', NL: '荷兰', DE: '德国', GB: '英国', CH: '瑞士',
            CA: '加拿大', FI: '芬兰', SG: '新加坡', AU: '澳大利亚', OTHER: '其他',
          })[c] || c} ${n}` : '';
        })
        .filter(Boolean)
        .join(' · ');
      if (!items.length) {
        return `<section class="stock-section">
          <div class="stock-section-head"><h3>${group.label}</h3><span>${countryBits || group.sub}</span><span>${allOfGroup.length} 个标的</span></div>
          <div class="stock-empty">当前筛选下没有${group.label}标的${allOfGroup.length ? '（换个行业筛选试试）' : '（数据源暂未提供该市场股票）'}</div>
        </section>`;
      }
      return `<section class="stock-section">
        <div class="stock-section-head">
          <h3>${group.label}</h3>
          <span>${countryBits || group.sub}</span>
          <span>${items.length} 个标的</span>
          <span>市场均值 <b class="${avg >= 0 ? 'up' : 'down'}">${fmtPct(avg)}</b></span>
        </div>
        <div class="stock-grid">${items.map(stockCardHtml).join('')}</div>
      </section>`;
    }).join('');

    els.stockEmpty.hidden = stocks.length > 0 || majorMap.size > 0;
  }

  function renderIndices(items) {
    if (!items || !items.length) {
      els.indexGrid.innerHTML = '<div class="stock-empty">指数行情暂不可用</div>';
      return;
    }
    els.indexGrid.innerHTML = items.map((x) => {
      const price = Number(x.price);
      const change = Number(x.change);
      const pct = Number(x.pct);
      const sign = change >= 0 ? '+' : '';
      return `<div class="index-card">
        <div class="index-top">
          <span class="country-chip country-${escAttr(x.country || 'OTHER')}">${esc(x.country_label || '')}</span>
          <b>${esc(x.name || '')}</b>
        </div>
        <div class="index-price">${price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</div>
        <div class="index-change ${change >= 0 ? 'up' : 'down'}">${sign}${change.toFixed(2)} (${fmtPct(pct)})</div>
      </div>`;
    }).join('');
  }

  function majorCardHtml(s, name) {    const dir = s.direction || 'neutral';
    const icon = dir === 'pump' ? '▲' : dir === 'dump' ? '▼' : dir === 'watch' ? '●' : '—';
    const label = dir === 'pump' ? '拉升' : dir === 'dump' ? '下砸' : dir === 'watch' ? '观察' : '中性';
    const plan = s.plan ? s.plan.action_label : '—';
    return `<article class="major-card" data-symbol="${escAttr(s.symbol)}">
      <div class="major-top"><b>${esc(s.base)}</b><span>${esc(name)}</span><span class="sig sig-${dir}">${icon} ${label}</span></div>
      <div class="major-price">${fmtPrice(s.price)}</div>
      <div class="major-stats">
        <span>24h <b class="${Number(s.chg24) >= 0 ? 'up' : 'down'}">${fmtPct(s.chg24)}</b></span>
        <span>1h <b class="${Number(s.r1h) >= 0 ? 'up' : 'down'}">${fmtPct(s.r1h)}</b></span>
        <span>强度 <b>${Number(s.score || 0).toFixed(0)}</b></span>
      </div>
      <div class="major-plan">计划 <b>${esc(plan)}</b></div>
    </article>`;
  }

  function stockCardHtml(s) {
    const dir = s.direction || 'neutral';
    const icon = dir === 'pump' ? '▲' : dir === 'dump' ? '▼' : dir === 'watch' ? '●' : '—';
    const label = dir === 'pump' ? '拉升' : dir === 'dump' ? '下砸' : dir === 'watch' ? '观察' : '中性';
    const plan = s.plan ? s.plan.action_label : '—';
    const name = s.stock_name || '';
    return `<article class="stock-card" data-symbol="${escAttr(s.symbol)}">
      <div class="stock-card-top">
        <div class="stock-title"><b>${esc(s.base)}</b><span>${esc(name)}</span></div>
        <span class="sig sig-${dir}">${icon} ${label}</span>
      </div>
      <div class="stock-tags">
        <span class="region-chip region-${escAttr(s.region || 'FOREIGN')}">${esc(s.region_label || '海外')}</span>
        <span class="country-chip country-${escAttr(s.country || 'OTHER')}">${esc(s.country_label || '其他')}</span>
        <span class="stock-sector-chip stock-sector-${escAttr(s.stock_sector || 'other')}">${esc(s.stock_sector_label || '其他')}</span>
        ${s.market_label === '永续' ? '<span class="mini-tag">永续</span>' : '<span class="mini-tag">现货</span>'}
      </div>
      <div class="stock-price-row">
        <b>${fmtPrice(s.price)}</b>
        <span class="${Number(s.chg24) >= 0 ? 'up' : 'down'}">${fmtPct(s.chg24)}</span>
        <span class="${Number(s.r1h) >= 0 ? 'up' : 'down'}">1h ${fmtPct(s.r1h)}</span>
      </div>
      <div class="stock-foot">
        <span>强度 <b>${Number(s.score || 0).toFixed(0)}</b></span>
        <span>计划 <b>${esc(plan)}</b></span>
        <span>24h量 <b>$${fmtVol(s.vol24)}</b></span>
      </div>
    </article>`;
  }

  function companyCardHtml(s) {
    const dir = s.direction || 'neutral';
    const icon = dir === 'pump' ? '▲' : dir === 'dump' ? '▼' : dir === 'watch' ? '●' : '—';
    const label = dir === 'pump' ? '拉升' : dir === 'dump' ? '下砸' : dir === 'watch' ? '观察' : '中性';
    const plan = s.plan ? s.plan.action_label : '—';
    return `<article class="stock-card company-card" data-symbol="${escAttr(s.symbol)}">
      <div class="stock-card-top">
        <div class="stock-title"><b>${esc(s.base)}</b><span>${esc(s.company || s.company_label || '')}</span></div>
        <span class="sig sig-${dir}">${icon} ${label}</span>
      </div>
      <div class="stock-tags">
        <span class="region-chip region-CN">国内</span>
        <span class="sector-chip sector-cn_company">${esc(s.company_label || '中国公司')}</span>
        <span class="stock-sector-chip stock-sector-${escAttr(s.sector || 'other')}">${esc(s.sector_label || '')}</span>
        ${s.market_label === '永续' ? '<span class="mini-tag">永续</span>' : '<span class="mini-tag">现货</span>'}
      </div>
      <div class="stock-price-row">
        <b>${fmtPrice(s.price)}</b>
        <span class="${Number(s.chg24) >= 0 ? 'up' : 'down'}">${fmtPct(s.chg24)}</span>
        <span class="${Number(s.r1h) >= 0 ? 'up' : 'down'}">1h ${fmtPct(s.r1h)}</span>
      </div>
      <div class="stock-foot">
        <span>强度 <b>${Number(s.score || 0).toFixed(0)}</b></span>
        <span>计划 <b>${esc(plan)}</b></span>
        <span>24h量 <b>$${fmtVol(s.vol24)}</b></span>
      </div>
    </article>`;
  }

  async function fetchPerformance() {
    if (state.perfFetching) return;
    state.perfFetching = true;
    try {
      const res = await fetch('/api/performance?days=7', { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      state.perfData = await res.json();
      state.lastPerfFetch = Date.now();
      renderPerformance();
    } catch (err) {
      els.perfSummary.textContent = '信号验证数据加载失败';
    } finally {
      state.perfFetching = false;
    }
  }

  function renderPerformance() {
    const data = state.perfData;
    if (!data) return;
    const s = data.summary || {};
    els.perfSummary.textContent = `近 ${data.since_days || 7} 天 · 共 ${s.total || 0} 个信号 · 已结算 ${s.resolved || 0} · 进行中 ${s.open || 0}`;
    els.perfTotal.textContent = s.total ?? 0;
    els.perfResolved.textContent = s.resolved ?? 0;
    els.perfOpen.textContent = s.open ?? 0;
    els.perfWinRate.textContent = s.win_rate == null ? '—' : `${s.win_rate}%`;
    els.perfWinRate.className = s.win_rate == null ? '' : s.win_rate >= 50 ? 'up' : 'down';
    els.perfAvg.textContent = s.avg_ret_2h == null ? '—' : fmtPct(s.avg_ret_2h);
    els.perfAvg.className = s.avg_ret_2h == null ? '' : Number(s.avg_ret_2h) >= 0 ? 'up' : 'down';
    els.perfPf.textContent = s.profit_factor == null ? '—' : Number(s.profit_factor).toFixed(2);

    const head = (labels) => `<div class="perf-row head">${labels.map((x) => `<span>${x}</span>`).join('')}</div>`;
    const groupTable = (items) => {
      if (!items || !items.length) return '<div class="perf-note">暂无数据</div>';
      const rows = items.map((x) => {
        const rate = x.win_rate;
        const rateCls = rate == null ? '' : rate >= 50 ? 'up' : 'down';
        const retCls = x.avg_ret_2h == null ? '' : Number(x.avg_ret_2h) >= 0 ? 'up' : 'down';
        return `<div class="perf-row">
          <span>${esc(x.label || x.key)}</span>
          <b>${x.total}</b>
          <span class="perf-rate"><i style="width:${rate == null ? 0 : Math.max(2, Math.min(100, rate))}%"></i><b class="${rateCls}">${rate == null ? '—' : rate + '%'}</b></span>
          <b class="${retCls}">${x.avg_ret_2h == null ? '—' : fmtPct(x.avg_ret_2h)}</b>
          <b>${x.avg_mfe == null ? '—' : Number(x.avg_mfe).toFixed(1) + '%'}</b>
        </div>`;
      }).join('');
      return head(['分组', '样本', '胜率', '平均 2h', '平均 MFE']) + rows;
    };
    els.perfScore.innerHTML = groupTable(data.by_score || []);
    els.perfDirection.innerHTML = groupTable(data.by_direction || []);
    els.perfSector.innerHTML = groupTable(data.by_sector || []);
    els.perfTier.innerHTML = groupTable(data.by_tier || []);

    const recent = data.recent || [];
    if (!recent.length) {
      els.perfRecent.innerHTML = '<div class="perf-note">还没有结算记录；信号会在 1–2 小时后回填。</div>';
    } else {
      const statusLabel = { win: '止盈', loss: '止损', expired: '到期', open: '进行中' };
      const rows = recent.map((r) => {
        const dir = r.direction === 'pump' ? '拉升' : '下砸';
        const ret = r.ret_2h;
        return `<div class="perf-row">
          <span>${esc(r.symbol || '')}</span>
          <span class="sig sig-${r.direction === 'pump' ? 'pump' : 'dump'}">${dir}</span>
          <b>${Number(r.score || 0).toFixed(0)}</b>
          <span class="perf-status ${escAttr(r.status || 'open')}">${statusLabel[r.status] || r.status}</span>
          <b class="${ret == null ? '' : Number(ret) >= 0 ? 'up' : 'down'}">${ret == null ? '—' : fmtPct(ret)}</b>
          <b>${r.mae == null ? '—' : Number(r.mae).toFixed(1) + '%'}</b>
        </div>`;
      }).join('');
      els.perfRecent.innerHTML = head(['标的', '方向', '分数', '状态', '2h 收益', 'MAE']) + rows;
    }
    els.perfEmpty.hidden = (s.total || 0) > 0;
  }

  async function fetchMarket(page = 1, silent = false) {
    if (state.marketFetching) return;
    state.marketFetching = true;
    try {
      const params = new URLSearchParams({
        page: String(page),
        size: '50',
        q: state.marketQ,
        kind: state.marketKind,
        sort: state.marketSort,
      });
      const res = await fetch('/api/market?' + params.toString(), { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      state.marketData = data;
      state.marketPage = data.page || 1;
      state.lastMarketFetch = Date.now();
      renderMarketTable();
    } catch (err) {
      if (!silent && els.marketSummary) els.marketSummary.textContent = '全市场行情加载失败，请稍后重试';
    } finally {
      state.marketFetching = false;
    }
  }

  function renderMarketTable() {
    const data = state.marketData;
    if (!data) return;
    const c = data.counts || {};
    els.marketSummary.textContent =
      `共 ${data.total} 个标的 · 股票 ${c.stock || 0} · 币种 ${c.crypto || 0} · 国内公司 ${c.cn || 0} · 商品 ${c.commodity || 0} · 第 ${data.page}/${data.pages} 页`;
    els.marketEmpty.hidden = (data.items || []).length > 0;
    els.marketBody.innerHTML = (data.items || []).map(marketRowHtml).join('');
    const pages = data.pages || 1;
    const page = data.page || 1;
    if (pages <= 1) {
      els.marketPager.innerHTML = `<span>共 ${data.total} 个标的</span>`;
      return;
    }
    let start = Math.max(1, page - 2);
    let end = Math.min(pages, start + 4);
    start = Math.max(1, end - 4);
    let html = `<button data-page="${page - 1}" ${page <= 1 ? 'disabled' : ''}>‹</button>`;
    for (let i = start; i <= end; i++) {
      html += `<button data-page="${i}" class="${i === page ? 'active' : ''}">${i}</button>`;
    }
    html += `<button data-page="${page + 1}" ${page >= pages ? 'disabled' : ''}>›</button>`;
    html += `<span>第 ${page} / ${pages} 页</span>`;
    els.marketPager.innerHTML = html;
  }

  function marketRowHtml(m) {
    const stock = m.asset_class === 'stock';
    const dir = m.direction || 'unscanned';
    const unscanned = dir === 'unscanned';
    const icon = dir === 'pump' ? '▲' : dir === 'dump' ? '▼' : dir === 'watch' ? '●' : '—';
    const label = dir === 'pump' ? '拉升' : dir === 'dump' ? '下砸' : dir === 'watch' ? '观察' : '中性';
    const cnCompany = !stock && !!(m.company_label || m.company_region === 'CN');
    const typeLabel = stock
      ? `${m.region_label || '海外'} · ${m.country_label || '股票'}`
      : (cnCompany ? (m.company_label || '中国公司') : (m.sector_label || '山寨/其他'));
    const typeClass = stock
      ? (m.region === 'CN' ? 'cn_stock' : 'foreign_stock')
      : (cnCompany ? 'cn_company' : (m.sector || 'alt'));
    const sub = stock
      ? (m.stock_sector_label || '')
      : (cnCompany ? `${m.sector_label || ''} · ${m.tier_label || ''}` : (m.tier_label || ''));
    const sig = unscanned
      ? '<span class="sig sig-neutral">未深度扫描</span>'
      : `<span class="sig sig-${dir}">${icon} ${label}</span>`;
    const score = m.score == null ? '—' : Number(m.score).toFixed(0);
    const plan = m.plan_label
      ? `<span class="plan-tag ${escAttr(m.plan_action || 'wait')}">${esc(m.plan_label)}</span>`
      : '<span class="plan-tag avoid">—</span>';
    return `<tr data-symbol="${escAttr(m.symbol)}">
      <td><div class="sym">
        <div class="sym-line"><span class="sym-base">${esc(m.base)}</span><span class="sym-quote">/USDT</span></div>
        ${(stock || m.company_label) && m.name ? `<div class="market-name">${esc(m.name)}</div>` : ''}
      </div></td>
      <td><div class="type-cell">
        <span class="sector-chip sector-${escAttr(typeClass)}">${esc(typeLabel)}</span>
        <span class="tier">${esc(sub)}</span>
      </div></td>
      <td><span class="mini-tag">${esc(m.market_label || '')}</span></td>
      <td class="num price">${fmtPrice(m.price)}</td>
      <td class="pct ${Number(m.chg24) >= 0 ? 'up' : 'down'}">${fmtPct(m.chg24)}</td>
      <td class="num">${fmtMoney(m.vol24)}</td>
      <td>${sig}</td>
      <td>${plan}</td>
      <td><div class="strength" style="--accent:${scoreColor(dir)}"><div class="strength-bar"><i style="width:${m.score == null ? 0 : Math.min(100, Math.max(2, Number(m.score)))}%"></i></div><b>${score}</b></div></td>
    </tr>`;
  }

  function renderBadge(meta) {    const n = Number(meta.sudden || 0);
    els.alertBadge.textContent = n;
    els.alertBadge.style.display = n ? 'inline-grid' : 'none';
  }

  function renderScan(meta) {
    if (meta.scanning) {
      const pct = meta.total ? Math.min(100, (meta.progress / meta.total) * 100) : 0;
      els.scanBar.style.width = `${pct}%`;
      els.scanBar.style.opacity = '1';
    } else {
      els.scanBar.style.width = '100%';
      els.scanBar.style.opacity = '0';
    }
  }

  // ------------------------------------------------------------ drawer
  async function openDrawer(symbol) {
    state.selected = symbol;
    state.chartHover = null;
    els.drawer.classList.add('show');
    els.drawerMask.classList.add('show');
    els.drawer.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    els.drawerContent.innerHTML = '<div class="drawer-loading">加载 K 线与信号拆解…</div>';
    await fetchDetail();
    clearInterval(state.detailTimer);
    state.detailTimer = setInterval(() => refreshDetail(true), 9000);
    try {
      history.replaceState(null, '', `?symbol=${encodeURIComponent(symbol)}`);
    } catch (_) { /* file:// or sandbox */ }
  }

  function closeDrawer() {
    state.selected = null;
    state.detail = null;
    state.chartHover = null;
    els.drawer.classList.remove('show');
    els.drawerMask.classList.remove('show');
    els.drawer.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    clearInterval(state.detailTimer);
    state.detailTimer = null;
    try {
      history.replaceState(null, '', location.pathname);
    } catch (_) { /* ignore */ }
  }

  async function fetchDetail() {
    if (!state.selected) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 15000);
    try {
      const res = await fetch(`/api/coin/${encodeURIComponent(state.selected)}`, { cache: 'no-store', signal: ctrl.signal });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      state.detail = data;
      renderDetail(data);
    } catch (err) {
      const reason = err && err.name === 'AbortError' ? '请求超时' : String(err);
      const local = (state.data?.signals || []).find((s) => s.symbol === state.selected);
      if (local) {
        // The quote/signal is already in /api/state; keep the drawer useful
        // even when the detail/candle request fails transiently.
        renderDetail({
          signal: local,
          chart: { candles: [], ema9: [], ema21: [] },
          quote: { symbol: local.symbol, base: local.base, price: local.price, chg24: local.chg24, vol24: local.vol24 },
          message: `K 线接口暂时不可用（${reason}），已显示报价和信号；稍后会自动重试。`,
        });
      } else {
        els.drawerContent.innerHTML =
          `<div class="drawer-loading">无法加载该币种详情<br><span class="dim">${esc(reason)}</span><br><button class="btn" id="detailRetry" type="button">重试</button></div>`;
        const retry = $('#detailRetry');
        if (retry) retry.addEventListener('click', () => fetchDetail());
      }
    } finally {
      clearTimeout(timer);
    }
  }

  async function refreshDetail(silent) {
    if (!state.selected || !silent) return;
    try {
      const res = await fetch(`/api/coin/${encodeURIComponent(state.selected)}`, { cache: 'no-store' });
      if (!res.ok) return;
      const data = await res.json();
      state.detail = data;
      const scroll = els.drawerContent.scrollTop;
      renderDetail(data);
      els.drawerContent.scrollTop = scroll;
    } catch (_) { /* keep old detail */ }
  }

  function renderDetail(data) {
    const s = data.signal;
    const chart = data.chart || { candles: [] };
    const quote = data.quote;
    const notice = data.message ? `<div class="drawer-notice">${esc(data.message)}</div>` : '';
    if (!s) {
      const quoteHtml = quote
        ? `<div class="drawer-sub">
            <div class="kv"><span>最新价</span><b>${fmtPrice(quote.price)}</b></div>
            <div class="kv"><span>24h</span><b class="${Number(quote.chg24) >= 0 ? 'up' : 'down'}">${fmtPct(quote.chg24)}</b></div>
            <div class="kv"><span>24h 成交额</span><b>$${fmtVol(quote.vol24)}</b></div>
            <div class="kv"><span>市场</span><b>${esc(quote.market_label || '')}</b></div>
          </div>`
        : '';
      els.drawerContent.innerHTML = `<div class="drawer-loading">该币种暂无信号<br><span class="dim">可能已退出监控池，但最新报价和 K 线仍可查看</span></div>${quoteHtml}${notice}`;
      if (chart.candles && chart.candles.length) {
        els.drawerContent.innerHTML += `<div class="chart-card"><div class="chart-wrap"><canvas id="detailChart"></canvas><div class="chart-tip" id="chartTip"></div></div></div>`;
        drawChart($('#detailChart'), chart, null);
      }
      return;
    }
    const dir = s.direction || 'neutral';
    const dirClass = dir === 'pump' ? 'pump' : dir === 'dump' ? 'dump' : 'watch';
    const score = Number(s.score || 0);
    const pump = Number(s.pump || 0);
    const dump = Number(s.dump || 0);
    const levels = s.levels || {};
    const tags = (s.tags || [])
      .filter((t) => ![s.region_label, s.country_label, s.stock_sector_label, s.company_label].filter(Boolean).includes(t))
      .map((t) => `<span class="mini-tag">${esc(t)}</span>`).join('');
    const rankText = s.rank ? `#${s.rank}` : (s.mcap ? `$${fmtVol(s.mcap)}` : '—');
    const ageText = s.age_days != null ? `${Math.round(s.age_days)} 天` : '未知';
    const reasons = (s.reasons || []).map((r) => `<div class="reason-item ${escAttr(r.sentiment || 'info')}"><i></i><span>${esc(r.text)}</span></div>`).join('');
    const parts = (s.parts || []).map((p) => {
      const max = Number(p.max) || 1;
      const val = Number(p.value) || 0;
      return `<div class="bd-row"><span>${esc(p.label)}</span><div class="bd-track"><i style="width:${Math.min(100, val / max * 100)}%"></i></div><b>${val.toFixed(0)}</b></div>`;
    }).join('');
    const penalties = (s.penalties || []).map((p) => `<div class="penalty">⚠ ${esc(p.text)}</div>`).join('');
    const upHtml = dir === 'dump' ? `
      <div class="scen best"><span>下探目标 T2</span><b>${fmtPrice(levels.target2)}</b></div>
      <div class="scen mid"><span>第一目标 T1</span><b>${fmtPrice(levels.target1)}</b></div>
      <div class="scen worst"><span>失效位（反抽）</span><b>${fmtPrice(levels.invalidation)}</b></div>`
      : dir === 'pump' ? `
      <div class="scen best"><span>上探目标 T2</span><b>${fmtPrice(levels.target2)}</b></div>
      <div class="scen mid"><span>第一目标 T1</span><b>${fmtPrice(levels.target1)}</b></div>
      <div class="scen worst"><span>失效位（跌破）</span><b>${fmtPrice(levels.invalidation)}</b></div>`
      : `
      <div class="scen best"><span>上沿参考</span><b>${fmtPrice(levels.target1)}</b></div>
      <div class="scen mid"><span>现价</span><b>${fmtPrice(s.price)}</b></div>
      <div class="scen worst"><span>下沿参考</span><b>${fmtPrice(levels.target2)}</b></div>`;
    const tradeUrl = `https://www.gate.io/trade/${encodeURIComponent(s.base)}_USDT`;
    const chartLegend = `<span><i class="dot" style="background:var(--chart-ema9)"></i>EMA9</span><span><i class="dot" style="background:var(--chart-ema21)"></i>EMA21</span><span>红涨绿跌</span>`;
    const hasChart = (chart.candles || []).length > 0;

    els.drawerContent.innerHTML = `
      <div class="drawer-hero">
        <div>
          <div class="drawer-sym"><h2>${esc(s.base)}</h2><span>/USDT</span></div>
          <div class="drawer-tags">
            ${s.region_label ? `<span class="region-chip region-${escAttr(s.region || 'FOREIGN')}">${esc(s.region_label)}${s.country_label ? ' · ' + esc(s.country_label) : ''}</span>` : ''}
            ${s.company_label ? `<span class="sector-chip sector-cn_company">${esc(s.company_label)}</span>` : ''}
            <span class="sector-chip sector-${escAttr(s.sector || 'alt')}">${esc(s.sector_label || '山寨/其他')}</span>
            <span class="mini-tag">${esc(s.tier_label || '')}</span>
            ${tags}
          </div>
        </div>
        <div class="drawer-price">
          <div class="big">${fmtPrice(s.price)}</div>
          <div class="chg ${Number(s.chg24) >= 0 ? 'up' : 'down'}">24h ${fmtPct(s.chg24)}</div>
        </div>
      </div>

      ${notice}

      <div class="drawer-sub">
        <div class="kv"><span>24h 成交额</span><b>$${fmtVol(s.vol24)}</b></div>
        <div class="kv"><span>量比</span><b>${s.vol_ratio ? Number(s.vol_ratio).toFixed(1) + '×' : '—'}</b></div>
        <div class="kv"><span>RSI(14)</span><b>${s.rsi != null ? Number(s.rsi).toFixed(1) : '—'}</b></div>
        <div class="kv"><span>5m 波动率</span><b>${s.atr_pct != null ? Number(s.atr_pct).toFixed(2) + '%' : '—'}</b></div>
        <div class="kv"><span>市值排名</span><b>${esc(rankText)}</b></div>
        <div class="kv"><span>上市时间</span><b>${esc(ageText)}</b></div>
        <div class="kv"><span>24h 高 / 低</span><b>${fmtPrice(s.high24)} / ${fmtPrice(s.low24)}</b></div>
        <div class="kv"><span>趋势</span><b>${esc(s.trend || '—')}</b></div>
      </div>

      <div class="signal-box ${dirClass}">
        <div class="signal-head">
          <span class="sig sig-${dir}">${dir === 'pump' ? '▲' : dir === 'dump' ? '▼' : '●'} ${esc(s.signal_label || s.direction_label)}</span>
          <div class="signal-score">${score.toFixed(0)}<small>/100 强度</small></div>
        </div>
        <div class="dual">
          <div class="dual-item"><span>拉升倾向 <b class="up">${pump.toFixed(0)}</b></span><div class="dual-bar up"><i style="width:${pump}%"></i></div></div>
          <div class="dual-item"><span>下砸倾向 <b class="down">${dump.toFixed(0)}</b></span><div class="dual-bar down"><i style="width:${dump}%"></i></div></div>
        </div>
        <p class="signal-narrative">${esc(s.narrative || '')}</p>
      </div>

      ${planDetailHtml(s)}

      <div class="price-alert-cta">
        <button class="btn ghost" type="button" data-price-alert="${escAttr(s.symbol)}" data-price-current="${escAttr(s.price)}">◉ 标记价格提醒</button>
        <span>到达目标价时提醒我，可在「价格提醒」页管理</span>
      </div>

      ${hasChart ? `
      <div class="chart-card">
        <div class="chart-head"><span>5m K 线 · 最近 24 小时</span><div class="legend">${chartLegend}</div></div>
        <div class="chart-wrap"><canvas id="detailChart"></canvas><div class="chart-tip" id="chartTip"></div></div>
      </div>` : ''}

      <div class="scenario">
        <h4 class="section-h">未来 1–2 小时推演 <span class="muted">预计波动 ±${Number(s.expected || 0).toFixed(1)}% · 风险 ${esc(s.risk || '—')}</span></h4>
        <div class="scenario-grid">${upHtml}</div>
        <div class="scen-note">${dir === 'dump'
          ? `若价格重新站上 ${fmtPrice(levels.invalidation)}，下砸逻辑失效；目标位只是波动区间参考，不是保证。`
          : dir === 'pump'
            ? `若价格跌破 ${fmtPrice(levels.invalidation)}，拉升逻辑失效；目标位只是波动区间参考，不是保证。`
            : `方向尚未确认，等待放量突破 ${fmtPrice(s.hh20)} 或跌破 ${fmtPrice(s.ll20)}。`}</div>
      </div>

      <div class="reasons">
        <h4 class="section-h">判断依据</h4>
        ${reasons || '<div class="reason-item"><i></i><span>暂无足够特征</span></div>'}
      </div>

      <div class="breakdown">
        <h4 class="section-h">信号拆解 <span class="muted">${esc(s.direction_label)}得分构成</span></h4>
        ${parts}
        ${penalties}
      </div>

      <div class="risk-line">
        <span class="risk-pill">风险 ${esc(s.risk || '—')}</span>
        <span>周期 ${esc(s.horizon || '1–2 小时')}</span>
        <span>更新 ${fmtClock(s.updated)}</span>
        <a href="${tradeUrl}" target="_blank" rel="noopener" style="margin-left:auto">在 Gate 查看 ↗</a>
      </div>
      <div class="drawer-disclaimer">${esc(data.disclaimer || '')}</div>
    `;

    const canvas = $('#detailChart');
    if (canvas) {
      drawChart(canvas, chart, null);
      canvas.addEventListener('mousemove', (e) => {
        const rect = canvas.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const idx = chartIndexAt(canvas, chart, x);
        state.chartHover = idx;
        drawChart(canvas, chart, idx);
        showChartTip(canvas, chart, idx, e.clientX - rect.left);
      });
      canvas.addEventListener('mouseleave', () => {
        state.chartHover = null;
        const tip = $('#chartTip');
        if (tip) tip.style.display = 'none';
        drawChart(canvas, chart, null);
      });
    }
  }

  // ------------------------------------------------------------ charts
  function drawSpark(canvas, values, tone) {
    if (!values || values.length < 2) return;
    const dpr = window.devicePixelRatio || 1;
    const w = 86, h = 26;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    canvas.style.width = w + 'px';
    canvas.style.height = h + 'px';
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;
    const color = tone === 'down' ? '#18c98d' : tone === 'up' ? '#ff5b6e' : cssVar('--blue', '#5b8def');
    const pts = values.map((v, i) => [2 + i * (w - 4) / (values.length - 1), h - 3 - ((v - min) / span) * (h - 6)]);
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, hexA(color, 0.28));
    grad.addColorStop(1, hexA(color, 0));
    ctx.beginPath();
    ctx.moveTo(pts[0][0], h);
    pts.forEach((p) => ctx.lineTo(p[0], p[1]));
    ctx.lineTo(pts[pts.length - 1][0], h);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.beginPath();
    pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]));
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.3;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(pts[pts.length - 1][0], pts[pts.length - 1][1], 1.7, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
  }

  function drawChart(canvas, chart, hoverIdx) {
    const candles = chart.candles || [];
    if (!candles.length) {
      const ctx = canvas.getContext('2d');
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      return;
    }
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(280, rect.width || 520);
    const h = 280;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    canvas.style.width = w + 'px';
    canvas.style.height = h + 'px';
    canvas._chart = chart;
    canvas._layout = null;
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const padL = 8, padR = 66, padT = 10, padB = 22;
    const volH = 44, gap = 8;
    const priceH = h - padT - padB - volH - gap;
    const plotW = w - padL - padR;
    const n = candles.length;
    const step = plotW / n;
    let min = Infinity, max = -Infinity;
    for (const c of candles) {
      if (c[3] < min) min = c[3];
      if (c[2] > max) max = c[2];
    }
    for (const arr of [chart.ema9, chart.ema21]) {
      if (!arr) continue;
      for (const v of arr) {
        if (v == null) continue;
        if (v < min) min = v;
        if (v > max) max = v;
      }
    }
    const span = max - min || 1;
    min -= span * 0.04;
    max += span * 0.04;
    const y = (v) => padT + (max - v) / (max - min) * priceH;
    const maxVol = Math.max(...candles.map((c) => c[5] || 0), 1);
    const volY = padT + priceH + gap;

    // grid
    ctx.font = '9px "Cascadia Mono", Consolas, monospace';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    for (let i = 0; i <= 4; i++) {
      const gy = padT + priceH * i / 4;
      ctx.strokeStyle = 'rgba(255,255,255,.055)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(padL, gy);
      ctx.lineTo(padL + plotW, gy);
      ctx.stroke();
      const val = max - (max - min) * i / 4;
      ctx.fillStyle = '#5d6d83';
      ctx.fillText(fmtPrice(val), padL + plotW + 6, gy);
    }

    // candles
    const bodyW = Math.max(1.2, Math.min(7, step * 0.62));
    candles.forEach((c, i) => {
      const x = padL + step * (i + 0.5);
      const up = c[4] >= c[1];
      const col = up ? '#ff5b6e' : '#18c98d';
      const yO = y(c[1]), yC = y(c[4]), yH = y(c[2]), yL = y(c[3]);
      ctx.strokeStyle = col;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x, yH);
      ctx.lineTo(x, yL);
      ctx.stroke();
      ctx.fillStyle = col;
      const top = Math.min(yO, yC);
      const bh = Math.max(1, Math.abs(yC - yO));
      ctx.fillRect(x - bodyW / 2, top, bodyW, bh);
      // volume
      const vh = (c[5] || 0) / maxVol * volH;
      ctx.fillStyle = up ? 'rgba(255,91,110,.45)' : 'rgba(24,201,141,.42)';
      ctx.fillRect(x - bodyW / 2, volY + volH - vh, bodyW, vh);
    });

    // EMA
    drawLine(ctx, chart.ema9 || [], cssVar('--chart-ema9', '#f3b64a'), padL, step, y);
    drawLine(ctx, chart.ema21 || [], cssVar('--chart-ema21', '#5b8def'), padL, step, y);

    // last price
    const last = candles[candles.length - 1];
    const lastY = y(last[4]);
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = 'rgba(255,255,255,.28)';
    ctx.beginPath();
    ctx.moveTo(padL, lastY);
    ctx.lineTo(padL + plotW, lastY);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = '#0b131e';
    ctx.strokeStyle = 'rgba(255,255,255,.35)';
    roundRect(ctx, padL + plotW + 3, lastY - 8, padR - 8, 16, 3);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#dfe9f6';
    ctx.font = '9px "Cascadia Mono", Consolas, monospace';
    ctx.fillText(fmtPrice(last[4]), padL + plotW + 6, lastY + 1);

    // time labels
    const labels = Math.min(4, n);
    ctx.fillStyle = '#5d6d83';
    ctx.font = '9px "Segoe UI", "Microsoft YaHei", sans-serif';
    for (let i = 0; i < labels; i++) {
      const idx = Math.floor((n - 1) * i / Math.max(1, labels - 1));
      const x = padL + step * (idx + 0.5);
      const label = fmtClockShort(candles[idx][0]);
      ctx.textAlign = i === 0 ? 'left' : i === labels - 1 ? 'right' : 'center';
      ctx.fillText(label, x, h - 7);
    }
    ctx.textAlign = 'left';

    canvas._layout = { padL, step, n, y, volY, volH };
    if (hoverIdx != null && hoverIdx >= 0 && hoverIdx < n) {
      const c = candles[hoverIdx];
      const x = padL + step * (hoverIdx + 0.5);
      ctx.strokeStyle = 'rgba(255,255,255,.22)';
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(x, padT);
      ctx.lineTo(x, h - padB);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.arc(x, y(c[4]), 3, 0, Math.PI * 2);
      ctx.fillStyle = c[4] >= c[1] ? '#ff5b6e' : '#18c98d';
      ctx.fill();
    }
    return { padL, step, n };
  }

  function chartIndexAt(canvas, chart, x) {
    const layout = canvas._layout;
    if (!layout) return null;
    const idx = Math.floor((x - layout.padL) / layout.step);
    return Math.max(0, Math.min(layout.n - 1, idx));
  }

  function showChartTip(canvas, chart, idx, x) {
    const tip = $('#chartTip');
    if (!tip || idx == null) return;
    const c = chart.candles[idx];
    const prev = idx > 0 ? chart.candles[idx - 1] : c;
    const chg = (c[4] / c[1] - 1) * 100;
    tip.innerHTML = `${fmtDateShort(c[0])} ${fmtClock(c[0])}<br>O ${fmtPrice(c[1])}　H ${fmtPrice(c[2])}<br>L ${fmtPrice(c[3])}　C ${fmtPrice(c[4])}<br>涨跌 <span style="color:${chg >= 0 ? '#ff5b6e' : '#18c98d'}">${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%</span>　量 $${fmtVol(c[5])}`;
    tip.style.display = 'block';
    const w = tip.offsetWidth || 150;
    const rect = canvas.getBoundingClientRect();
    let left = x + 12;
    if (left + w > rect.width - 8) left = x - w - 12;
    tip.style.left = Math.max(4, left) + 'px';
    tip.style.top = '18px';
  }

  function drawLine(ctx, values, color, padL, step, y) {
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    let started = false;
    values.forEach((v, i) => {
      if (v == null) return;
      const x = padL + step * (i + 0.5);
      if (!started) { ctx.moveTo(x, y(v)); started = true; }
      else ctx.lineTo(x, y(v));
    });
    ctx.stroke();
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  // ------------------------------------------------------------ settings
  async function loadSettings() {
    try {
      const res = await fetch('/api/settings', { cache: 'no-store' });
      if (!res.ok) return;
      state.settings = await res.json();
      fillSettingsForm(state.settings);
    } catch (err) {
      console.warn('settings load failed', err);
    }
  }

  function fillSettingsForm(s) {
    const form = $('#settingsForm');
    if (!form || !s) return;
    for (const key of ['source', 'proxy', 'min_quote_volume', 'max_pairs', 'scan_interval', 'signal_threshold', 'alert_move_5m', 'alert_vol_mult', 'account_equity', 'risk_pct', 'leverage']) {
      const input = form.elements[key];
      if (input) input.value = s[key] ?? '';
    }
    const sound = form.elements['sound'];
    if (sound) sound.checked = !!s.sound;
  }

  function openSettings() {
    if (state.settings) fillSettingsForm(state.settings);
    els.settingsHint.textContent = '';
    els.settingsMask.classList.add('show');
    document.body.style.overflow = 'hidden';
  }

  function closeSettings() {
    els.settingsMask.classList.remove('show');
    document.body.style.overflow = state.selected ? 'hidden' : '';
  }

  async function saveSettings(e) {
    e.preventDefault();
    const form = e.target;
    const payload = {
      source: form.elements['source'].value,
      proxy: form.elements['proxy'].value.trim(),
      min_quote_volume: Number(form.elements['min_quote_volume'].value || 0),
      max_pairs: Number(form.elements['max_pairs'].value || 120),
      scan_interval: Number(form.elements['scan_interval'].value || 75),
      signal_threshold: Number(form.elements['signal_threshold'].value || 55),
      alert_move_5m: Number(form.elements['alert_move_5m'].value || 2),
      alert_vol_mult: Number(form.elements['alert_vol_mult'].value || 3),
      account_equity: Number(form.elements['account_equity'].value || 0),
      risk_pct: Number(form.elements['risk_pct'].value || 1),
      leverage: Number(form.elements['leverage'].value || 1),
      sound: form.elements['sound'].checked,
    };
    try {
      const res = await fetch('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || '保存失败');
      state.settings = { ...(state.settings || {}), ...payload };
      state.sound = !!payload.sound;
      localStorage.setItem('radar_sound', state.sound ? '1' : '0');
      applySoundButton();
      toast(data.restart_needed ? '设置已保存 · 数据源/代理变更需重启程序生效' : '设置已保存');
      if (data.restart_needed) els.settingsHint.textContent = '数据源或代理已变更，请重启程序。';
      else closeSettings();
      // Recompute plans with the new account/risk parameters.
      fetch('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
      setTimeout(fetchState, 1200);
    } catch (err) {
      toast('保存失败：' + err.message);
    }
  }

  function toggleSound() {
    state.sound = !state.sound;
    localStorage.setItem('radar_sound', state.sound ? '1' : '0');
    applySoundButton();
    unlockAudio();
    if (state.sound) beep();
    toast(state.sound ? '声音提醒已开启' : '声音提醒已关闭');
  }

  function applySoundButton() {
    const btn = $('#soundBtn');
    if (!btn) return;
    btn.classList.toggle('active', state.sound);
    btn.title = state.sound ? '声音提醒：开' : '声音提醒：关';
  }

  function unlockAudio() {
    if (!state.audioCtx) {
      try {
        state.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      } catch (_) { return; }
    }
    if (state.audioCtx.state === 'suspended') state.audioCtx.resume();
  }

  function beep() {
    if (!state.sound) return;
    try {
      unlockAudio();
      const ctx = state.audioCtx;
      if (!ctx) return;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(880, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(660, ctx.currentTime + 0.12);
      gain.gain.setValueAtTime(0.0001, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.06, ctx.currentTime + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.16);
      osc.connect(gain).connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.17);
    } catch (_) { /* ignore */ }
  }

  // ------------------------------------------------------------ misc
  async function triggerRefresh() {
    try {
      await fetch('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      toast('已触发扫描');
      setTimeout(fetchState, 800);
    } catch (_) {
      toast('触发失败，请稍后重试');
    }
  }

  function setTab(tab) {
    state.tab = tab;
    $$('#tabs .tab').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
    $$('.tab-panel').forEach((p) => p.classList.toggle('active', p.id === `tab-${tab}`));
    els.radarToolbar.style.display = tab === 'radar' ? 'flex' : 'none';
    if (tab === 'alerts') renderAlerts();
    if (tab === 'stocks') renderStocks();
    if (tab === 'market') fetchMarket(state.marketPage || 1);
    if (tab === 'plans') renderPlans();
    if (tab === 'perf') fetchPerformance();
    if (tab === 'price') renderPriceAlerts();
    if (tab === 'events') renderEvents((state.data && state.data.day_events) || {});
    if (tab === 'sectors') renderSectors((state.data && state.data.sectors) || []);
  }

  function updateClock() {
    if (!els.clock) return;
    const now = new Date();
    els.clock.textContent = now.toLocaleTimeString('zh-CN', { hour12: false });
  }

  function tickCountdown() {
    if (!els.nextScan) return;
    if (state.data && state.data.meta && state.data.meta.scanning) {
      els.nextScan.textContent = '扫描中';
      return;
    }
    if (!state.nextScanAt) {
      els.nextScan.textContent = '—';
      return;
    }
    const left = Math.max(0, Math.round((state.nextScanAt - Date.now()) / 1000));
    els.nextScan.textContent = left + 's';
  }

  function toast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.add('show');
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => els.toast.classList.remove('show'), 2400);
  }

  function dirPriority(d) {
    if (d === 'pump' || d === 'dump') return 3;
    if (d === 'watch') return 2;
    return 1;
  }

  function directionTone(d) {
    return d === 'pump' ? 'up' : d === 'dump' ? 'down' : 'flat';
  }

  function scoreColor(d) {
    return d === 'pump' ? '#ff5b6e' : d === 'dump' ? '#18c98d' : d === 'watch' ? '#f3b64a' : cssVar('--blue', '#5b8def');
  }

  function alertTone(kind) {
    if (['pump', 'melt', 'signal_pump'].includes(kind)) return 'up';
    if (['dump', 'crash', 'signal_dump'].includes(kind)) return 'down';
    return 'warn';
  }

  function toneColor(tone) {
    return tone === 'up' ? '#ff5b6e' : tone === 'down' ? '#18c98d' : '#f3b64a';
  }

  function toneSoft(tone) {
    return tone === 'up' ? 'rgba(255,91,110,.12)' : tone === 'down' ? 'rgba(24,201,141,.12)' : 'rgba(243,182,74,.12)';
  }

  function setPct(el, v) {
    const n = Number(v);
    el.textContent = fmtPct(n);
    el.className = 'pct ' + (n >= 0 ? 'up' : 'down');
  }

  function fmtPrice(v) {
    if (v == null || v === '' || isNaN(Number(v))) return '–';
    const n = Number(v);
    if (n >= 10000) return n.toLocaleString('en-US', { maximumFractionDigits: 0 });
    if (n >= 1000) return n.toLocaleString('en-US', { maximumFractionDigits: 1 });
    if (n >= 100) return n.toFixed(2);
    if (n >= 1) return n.toFixed(3);
    if (n >= 0.01) return n.toFixed(5);
    if (n >= 0.000001) return n.toFixed(7).replace(/0+$/, '').replace(/\.$/, '');
    return n.toExponential(2);
  }

  function fmtPct(v, digits = 2, signed = false) {
    const n = Number(v);
    if (!isFinite(n)) return '–';
    if (!signed && n === 0) return '0.00%';
    return `${n > 0 ? '+' : ''}${n.toFixed(digits)}%`;
  }

  function fmtVol(v) {
    const n = Number(v);
    if (!isFinite(n) || n <= 0) return '—';
    if (n >= 1e9) return (n / 1e9).toFixed(2) + 'B';
    if (n >= 1e6) return (n / 1e6).toFixed(2) + 'M';
    if (n >= 1e3) return (n / 1e3).toFixed(1) + 'K';
    return n.toFixed(0);
  }

  function fmtInt(v) {
    const n = Number(v);
    if (!isFinite(n)) return '—';
    return n.toLocaleString('en-US');
  }

  function fmtTime(ts) {
    if (!ts) return '—';
    return new Date(Number(ts) * 1000).toLocaleTimeString('zh-CN', { hour12: false });
  }

  function fmtClock(ts) {
    if (!ts) return '—';
    return new Date(Number(ts) * 1000).toLocaleTimeString('zh-CN', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
  }

  function fmtClockShort(ts) {
    if (!ts) return '';
    return new Date(Number(ts) * 1000).toLocaleTimeString('zh-CN', { hour12: false, hour: '2-digit', minute: '2-digit' });
  }

  function fmtDateShort(ts) {
    if (!ts) return '';
    return new Date(Number(ts) * 1000).toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit' });
  }

  function hexA(hex, alpha) {
    const h = hex.replace('#', '');
    const r = parseInt(h.substring(0, 2), 16);
    const g = parseInt(h.substring(2, 4), 16);
    const b = parseInt(h.substring(4, 6), 16);
    return `rgba(${r},${g},${b},${alpha})`;
  }

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function escAttr(s) {
    return esc(s).replace(/`/g, '&#96;');
  }
})();
