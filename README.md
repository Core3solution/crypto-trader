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

## Agente de oportunidades

Agente de compras à vista, só na Binance Spot Demo. O Claude escolhe o símbolo, e o código calcula preço, tamanho, stop e alvo. Comandos (opções globais como `--json` e `--sem-rede` vêm antes do comando):

| Comando | O que faz |
|---|---|
| `python -m trader_core.agente estudar` | Mostra dólar, Selic, IPCA, regime do BTC e resumos de estudo. |
| `python -m trader_core.agente varrer` | Lista os sinais do último candle fechado. |
| `python -m trader_core.agente analisar BTCUSDT` | Monta a ficha de uma moeda. |
| `python -m trader_core.agente oportunidades` | Aplica os quatro critérios e lista o que é viável. |
| `python -m trader_core.agente propor BTCUSDT` | Avalia a proposta, sem enviar ordem. |
| `python -m trader_core.agente executar-demo BTCUSDT --confirmo-ordem-demo` | Envia a ordem à Binance Demo, só se aprovada. |
| `python -m trader_core.agente acompanhar` | Confere e fecha posições na demo. |
| `python -m trader_core.agente pausar "motivo"` | Bloqueia novas entradas. |
| `python -m trader_core.agente retomar` | Libera novas entradas. |
| `python -m trader_core.agente revisar` | Mostra os resultados a partir do diário. |

**Hoje a resposta esperada é "Nenhuma oportunidade".** A única estratégia registrada está em papel, com 0 de 30 trades exigidos. Sem essa evidência, nenhuma ordem vai à demo.

- Guia para o dono do projeto: [docs/AGENTE.md](docs/AGENTE.md)
- Plano de construção: [docs/PLANO_AGENTE.md](docs/PLANO_AGENTE.md)

Skills de terceiros (auditoria de backtest, análise de regime e checagem de dados) estão descritas em [.claude/skills/TERCEIROS.md](.claude/skills/TERCEIROS.md), com as ressalvas de cada uma.

## Rodar os testes

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

Nenhum sistema garante lucro. Este projeto existe para medir, com honestidade,
se uma estratégia tem vantagem antes de arriscar dinheiro real.
