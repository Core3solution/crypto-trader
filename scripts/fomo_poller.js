// Leitor da fomo para a ponte do copy trade (só leitura, só simulação).
// Gere com:  python -m trader_core.copytrade script-fomo   (preenche as listas abaixo)
// Rode no console (F12) de uma aba da fomo.family JÁ LOGADA, com a ponte ligada:
//   python -m trader_core.copytrade ponte
// - Auditoria: lê TODOS os traders da lista uma vez ao ligar e depois a cada AUDIT_HOURS.
// - Sinais: lê só os APROVADOS (na última auditoria) a cada POLL_SECONDS, em paralelo
//   (o Chrome atrasa timers de abas em segundo plano, então nada de esperas por trader).
// Cada leitura vira um arquivo fomo-ponte-<hora>.json em Downloads; a ponte lê e apaga.
// O login fica no navegador. Para parar: window.__fomoPonte = false
(async () => {
  if (window.__fomoPonte) { console.log('ponte já ativa nesta aba'); return; }
  window.__fomoPonte = true;
  const TRADERS = __TRADERS__;
  const APROVADOS = __APROVADOS__;
  const POLL_SECONDS = __POLL__;
  const AUDIT_HOURS = 24;
  const API = 'https://prod-api.fomo.family';
  const get = (u) => fetch(u, { credentials: 'include', signal: AbortSignal.timeout(15000) });
  const keep = ['id', 'tokenAddress', 'networkId', 'createdAt', 'updatedAt', 'closedAt', 'sumSwapOpen', 'sumSwapClosed',
    'avgEntryPrice', 'avgExitPrice', 'displayAvgEntryPriceUsd', 'displayAvgExitPriceUsd', 'realizedPnlUsd', 'totalCostBasis',
    'sumTransferIn', 'avgTransferInPrice', 'isExternallyReceived'];
  const slim = (items) => (items || []).map((x) => ({ trade: Object.fromEntries(keep.map((k) => [k, x.trade?.[k]])) }));
  const save = (obj) => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(obj)], { type: 'application/json' }));
    a.download = `fomo-ponte-${new Date().toISOString().replace(/[:.]/g, '-')}.json`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const ids = {};
  for (const w of ['30d', '7d', '24h']) {
    const r = await get(`${API}/v2/leaderboard/${w}?tradeType=spot`);
    if (!r.ok) continue;
    for (const u of (await r.json()).responseObject?.leaderboard || []) if (TRADERS.includes(u.userHandle)) ids[u.userHandle] ??= u.id;
  }
  const missing = TRADERS.filter((h) => !ids[h]);
  window.__fomoPonteStatus = `achei ${Object.keys(ids).length} de ${TRADERS.length} traders; ${APROVADOS.length} aprovados para sinais`;
  const readMany = async (handles, batch) => {
    const traders = {}; let falhas = 0;
    for (let i = 0; i < handles.length; i += batch) {
      await Promise.all(handles.slice(i, i + batch).map(async (h) => {
        try {
          const r = await get(`${API}/trades?userId=${ids[h]}&orderBy=closedAt&tradeType=spot&limit=20`);
          if (!r.ok) { falhas++; return; }
          const ro = (await r.json()).responseObject || {};
          traders[h] = { closedCount: ro.closedCount || 0, responseObject: { activeTrades: slim(ro.activeTrades), closedTrades: slim(ro.closedTrades) } };
        } catch (e) { falhas++; }
      }));
    }
    return { traders, falhas };
  };
  let lastAudit = 0;
  let status = window.__fomoPonteStatus + (missing.length ? `; fora dos rankings: ${missing.join(', ')}` : '');
  while (window.__fomoPonte) {
    const t0 = Date.now();
    let handles = APROVADOS.filter((h) => ids[h]);
    if (Date.now() - lastAudit > AUDIT_HOURS * 3600e3) { handles = Object.keys(ids); lastAudit = Date.now(); status += (status ? '; ' : '') + 'leitura completa para auditoria'; }
    if (handles.length) {
      const { traders, falhas } = await readMany(handles, 6);
      if (falhas) status += (status ? '; ' : '') + `${falhas} leituras falharam (login expirou? recarregue a aba e rode de novo)`;
      save({ traders, status });
      status = '';
    }
    window.__fomoPonteCiclos = (window.__fomoPonteCiclos || 0) + 1;
    window.__fomoPonteUltimo = Date.now();
    await sleep(Math.max(5000, POLL_SECONDS * 1000 - (Date.now() - t0)));
  }
})();
