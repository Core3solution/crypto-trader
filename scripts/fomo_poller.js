// Cole no console (F12) de uma aba da fomo.family JÁ LOGADA, com a ponte rodando:
//   python -m trader_core.copytrade ponte
// Lê os trades spot dos traders da lista e manda para a ponte local. Só leitura.
// O login fica no navegador; nada sai do seu computador. Deixe a aba aberta.
(async () => {
  if (window.__fomoPonte) { console.log('ponte já ativa nesta aba'); return; }
  window.__fomoPonte = true;
  const PONTE = 'http://127.0.0.1:8765';
  const API = 'https://prod-api.fomo.family';
  const get = (u) => fetch(u, { credentials: 'include' });
  const send = (path, body) => fetch(PONTE + path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  const cfg = await (await fetch(PONTE + '/config')).json();
  const ids = {};
  for (const w of ['30d', '7d', 'all', '24h']) {
    const r = await get(`${API}/v2/leaderboard/${w}?tradeType=spot`);
    if (!r.ok) continue;
    for (const u of (await r.json()).responseObject?.leaderboard || []) if (cfg.traders.includes(u.userHandle)) ids[u.userHandle] ??= u.id;
  }
  const missing = cfg.traders.filter((h) => !ids[h]);
  await send('/status', { msg: `achei ${Object.keys(ids).length} de ${cfg.traders.length} traders` + (missing.length ? `; fora dos rankings: ${missing.join(', ')}` : '') });
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let falhas = 0;
  while (window.__fomoPonte) {
    const t0 = Date.now();
    for (const [handle, id] of Object.entries(ids)) {
      try {
        const r = await get(`${API}/trades?userId=${id}&orderBy=closedAt&tradeType=spot&limit=20`);
        if (!r.ok) { falhas++; if (falhas % 10 === 1) await send('/status', { msg: `fomo respondeu ${r.status} (login expirou? recarregue a aba e cole de novo)` }); continue; }
        falhas = 0;
        const j = await r.json();
        await send('/trades', { handle, closedCount: j.responseObject?.closedCount || 0, responseObject: j.responseObject });
      } catch (e) { console.warn('ponte fomo:', e); }
      await sleep(1500);
    }
    await sleep(Math.max(5000, cfg.poll_seconds * 1000 - (Date.now() - t0)));
  }
})();
