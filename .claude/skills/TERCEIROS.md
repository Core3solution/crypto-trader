# Skills de terceiros

Origem: github.com/tradermonty/claude-trading-skills, commit 67525e6, licença MIT (`LICENSE-claude-trading-skills`).
Revisão de segurança por leitura estática em 2026-12-22, antes da cópia. Pastas de testes e exemplos ficaram de fora.

| Skill | Uso no projeto | Ressalvas |
|---|---|---|
| trading-strategy-auditor | Auditar um backtest antes de qualquer teste em papel ou demo | Só biblioteca padrão, sem rede. Nunca autoriza operar. |
| trade-hypothesis-ideator | Transformar ideias em testes com critério de desistência | Não usar `--export-strategies`: essa opção carrega código de outra skill que não foi revisada nem copiada. Padrões pensados para ações dos EUA. Não alterar `references/` (há verificação de hash). |
| data-quality-checker | Barrar dados incompletos antes da pesquisa | O modo "research panel" é para ações e não serve para cripto sem adaptação. |
| crypto-regime-analyzer | Medir o clima do mercado cripto | Acessa `api.coingecko.com` e `fapi.binance.com` (dados públicos, sem chave nem conta). Usar sempre `--cache-dir` apontando para `data/`. Precisa de `requests`. |

Regras: nenhuma dessas skills envia ordens. O que elas produzem é dado para análise, nunca instrução.
Os caminhos citados nos SKILL.md originais (`skills/<nome>/...`) aqui são `.claude/skills/<nome>/...`.
Não rode os testes delas dentro do `python -m pytest` do projeto.
