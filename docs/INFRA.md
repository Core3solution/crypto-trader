# Infraestrutura gratuita escolhida

| Serviço | Uso | Plano gratuito | Fonte |
|---|---|---|---|
| Binance Spot Demo | Corretora simulada (majors e meme coins listadas) | Grátis, saldo resetável | https://developers.binance.com/docs/binance-spot-api-docs/demo-mode/general-info |
| ccxt (Python) | Cliente da corretora | Open source (MIT) | https://github.com/ccxt/ccxt |
| DexScreener API | Pares, liquidez, tokens em alta (DEX) | Sem chave; alguns endpoints 60 req/min | https://docs.dexscreener.com/api/reference |
| Jupiter API (`api.jup.ag`) | Cotação real de swap em Solana para o paper trading (e teste de honeypot: cota compra e venda) | Free: 1 req/s com chave; 0,5 req/s sem chave | https://developers.jup.ag/docs/portal/plans.md |
| Helius (RPC Solana) | Websocket para vigiar as carteiras do copy trade e histórico on-chain para auditoria | Free: 1M créditos/mês, 10 req/s RPC, websocket padrão incluído | https://www.helius.dev/docs/billing/plans |
| fomo.family | Descoberta de traders (ranking) | App gratuito; sem API oficial | https://fomo.family/ |

Limites a respeitar no copy trade: com 1 req/s na Jupiter, a checagem rápida
precisa de no máximo 2 cotações por sinal (compra e venda de volta); com
websocket padrão da Helius, vigiar até ~20 carteiras por `logsSubscribe`.
