// Leitor da fomo para a ponte do copy trade (só leitura, só simulação).
// Rode numa aba da fomo.family JÁ LOGADA, com a ponte ligada:  python -m trader_core.copytrade ponte
// A cada ciclo lê os trades spot dos traders da lista e salva um arquivo fomo-ponte-<hora>.json
// na pasta de Downloads; a ponte lê e apaga esse arquivo. O login fica no navegador.
// Na primeira vez o Chrome pergunta se a fomo pode baixar vários arquivos: permita. Deixe a aba aberta.
// Para parar: window.__fomoPonte = false
(async () => {
  if (window.__fomoPonte) { console.log('ponte já ativa nesta aba'); return; }
  window.__fomoPonte = true;
  const TRADERS = __TRADERS__;        // preenchido a partir de config/copy_trade.json
  const POLL_SECONDS = __POLL__;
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
  const ids = {};
  for (const w of ['30d', '7d', '24h']) {
    const r = await get(`${API}/v2/leaderboard/${w}?tradeType=spot`);
    if (!r.ok) continue;
    for (const u of (await r.json()).responseObject?.leaderboard || []) if (TRADERS.includes(u.userHandle)) ids[u.userHandle] ??= u.id;
  }
  const missing = TRADERS.filter((h) => !ids[h]);
  let status = `achei ${Object.keys(ids).length} de ${TRADERS.length} traders` + (missing.length ? `; fora dos rankings: ${missing.join(', ')}` : '');
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  while (window.__fomoPonte) {
    const t0 = Date.now();
    const traders = {};
    let falhas = 0;
    for (const [handle, id] of Object.entries(ids)) {
      try {
        const r = await get(`${API}/trades?userId=${id}&orderBy=closedAt&tradeType=spot&limit=20`);
        if (!r.ok) { falhas++; continue; }
        const ro = (await r.json()).responseObject || {};
        traders[handle] = { closedCount: ro.closedCount || 0, responseObject: { activeTrades: slim(ro.activeTrades), closedTrades: slim(ro.closedTrades) } };
      } catch (e) { falhas++; }
      await sleep(800);
      window.__fomoPonteUltimo = Date.now();
    }
    if (falhas) status = (status ? status + '; ' : '') + `${falhas} leituras falharam (login expirou? recarregue a aba e rode de novo)`;
    save({ traders, status });
    status = '';
    await sleep(Math.max(5000, POLL_SECONDS * 1000 - (Date.now() - t0)));
  }
})();
