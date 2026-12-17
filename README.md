# crypto-trader

Automação de análise e trade de cripto e meme coins. **Simulação primeiro**:
tudo roda na Binance Spot Demo até cumprir os critérios de
`docs/RISCO_E_MONITORAMENTO.md`.

- Método portado do [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill)
  (scanner → entrada → saída → time machine → tamanho → risk gate → corretora).
- Skills técnicas selecionadas do [ECC](https://github.com/affaan-m/ECC).
- Corretora via [ccxt](https://github.com/ccxt/ccxt) (Binance Demo; Bybit Demo como plano B).
- Meme coins de DEX: paper trading próprio com dados da DexScreener e cotações da Jupiter.
- Copy trade: carteiras descobertas no fomo.family, auditadas on-chain antes de seguir.
- Serviços gratuitos usados: `docs/INFRA.md`.

## Estado

- [x] Fase 0: limites de risco (`config/limits.json`) e risk gate testado (`trader_core/risk.py`)
- [x] Fase 0: conector Binance Demo, só leitura (`python -m trader_core.broker ping`)
- [x] Fase 0: skills do ECC em `.claude/skills/`, referência do day-trader-skill em `vendor/`
- [x] Fase 1: coleta de candles e backtest com taxas e risk gate (`docs/BACKTEST.md`)
- [ ] Fase 1: rodar com dados reais da Binance e registrar o resultado
- [ ] Fase 2: port das skills para cripto
- [ ] Fase 3: estratégias
- [ ] Fase 4: simulação ao vivo (≥ 100 trades)
- [ ] Fase 5: revisão de código e métricas

## Rodar os testes

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

Nenhum sistema garante lucro. Este projeto existe para medir, com honestidade,
se uma estratégia tem vantagem antes de arriscar dinheiro real.
