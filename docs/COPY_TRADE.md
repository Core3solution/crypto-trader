# Copy trade dos traders da fomo (somente papel)

> **Atualização 17/12/2026, rota em uso: ponte da fomo.** A fomo esconde as carteiras reais
> (os endereços do perfil e dos trades não existem na Solana; conferido no Solscan), então
> não dá para vigiar os traders pela blockchain. Por decisão do Gustavo, os sinais vêm da
> própria API de trades da fomo, lida na aba logada dele:
>
> 1. `python -m trader_core.copytrade ponte` (servidor local em 127.0.0.1:8765).
> 2. `python -m trader_core.copytrade script-fomo` imprime o leitor com a lista de traders;
>    cole no console (F12) de uma aba da fomo.family logada. Deixe a aba aberta. Na primeira
>    vez o Chrome pergunta se a fomo pode baixar vários arquivos: permita.
> 3. Ao ligar e depois a cada 24 h a aba lê todos os traders de `fomo.traders` (auditoria);
>    a cada 60 s lê só os aprovados na última auditoria (sinais). Quando surgir um aprovado
>    novo, gere e cole o leitor de novo. Cada leitura vira `fomo-ponte-*.json` em Downloads;
>    a ponte lê e apaga esses arquivos. (A CSP da
>    fomo bloqueia conexão da aba com 127.0.0.1, e isso não é contornado.) Na primeira leitura do dia a ponte audita os trades fechados que a
>    fomo mostra (só os 20 mais recentes; regras em `fomo.audit`, inclusive mediana de hold até
>    72 h). Compra nova de trader aprovado vira posição nos livros sombra e gate; venda do
>    líder fecha. Resultado em `journal/copy/ULTIMO.md` e `journal/copy/AUDITORIA_FOMO.md`.
>
> O login da fomo fica só no navegador (a fomo renova sozinha) e nunca é salvo em arquivo.
> Limitações: só funciona com a aba aberta; atraso de até ~1-2 min; auditoria com no máximo
> 20 trades por trader. A rota on-chain abaixo continua no código para carteiras públicas.


O fomo.family não tem API nem cópia automática. Ele serve só para **descobrir** traders.
Tudo o mais é feito por este projeto, com dados públicos da blockchain, e **nenhuma ordem
é enviada**: não existe chave privada de carteira Solana no projeto.

## Fluxo

1. **Descobrir** (Playwright, no seu computador, com o seu login):
   ```bash
   python -m pip install playwright && python -m playwright install chromium
   python -m trader_core.copytrade.fomo --aplicar
   ```
   Abre um Chromium com perfil próprio (`.fomo-profile/`, fora do Git). Você entra na fomo
   (Google ou Apple) nessa janela, abre o ranking e aperta Enter no terminal. O script rola o
   ranking, abre os 20 primeiros perfis e pega o endereço Solana completo: a tela da fomo
   mostra o endereço mascarado, então ele lê das respostas da API que a própria página
   carrega. Lista em `journal/copy/fomo_candidatos.json`; com `--aplicar` entra em
   `config/copy_trade.json`. Se não achar nada, ele salva `journal/copy/fomo_ranking.html`
   para eu ajustar. Também dá para pôr endereços à mão:
   ```json
   "wallets": [{"address": "ENDEREÇO_SOLANA", "label": "fomo @apelido", "added": "2026-12-17"}]
   ```
   Lista atual (17/12/2026): 27 carteiras do ranking **spot** de 30 dias da fomo (top 40),
   sem robôs óbvios (mais de 3.000 trades/mês) e sem quem quase não opera (menos de 20).
   Atenção: o campo `address` do perfil da fomo NÃO é a carteira que negocia. O endereço
   certo é o `userAddress` dos trades spot (rede Solana) de cada trader, e o ranking
   "both" mistura perps da Hyperliquid, que não dá para copiar on-chain. O PnL da fomo é só
   a triagem; quem decide é a auditoria abaixo.
2. **Auditar** (`python -m trader_core.copytrade auditar`): lê os últimos 90 dias de swaps
   da carteira direto da blockchain e reconstrói cada trade (da compra até zerar a posição).
   Aprova só quem tem pelo menos 20 trades fechados, lucro líquido, profit factor ≥ 1,5,
   acerto ≥ 40%, segura a posição por 10 min ou mais em mediana (mais rápido que isso não dá
   para copiar) e não depende de um único trade para mais de 50% do lucro.
   Resultado em `journal/copy/AUDITORIA.md`.
3. **Vigiar** (`python -m trader_core.copytrade vigiar`): a cada 30 s olha as carteiras
   aprovadas. Quando uma compra, em poucos segundos o robô:
   - pega preço, liquidez, idade e volume do token na DexScreener;
   - checa na blockchain se a autoridade de mint e de freeze foram revogadas e quanto as
     10 maiores carteiras detêm (filtros de `config/limits.json` → `dex_meme_filters`);
   - mede quanto o preço já subiu desde o fill do líder (mais de 15%: chegou tarde);
   - passa a ordem no risk gate (`trader_core.risk.check_order`), com os mesmos limites de
     sempre: R$ 2,50 de risco, no máximo 1 meme aberta, perda diária R$ 15 etc.
   A posição fecha quando o líder vende, no stop de 7% ou depois de 72 h.
4. **Relatório**: `journal/copy/ULTIMO.md` é reescrito a cada ciclo.

## Dois livros

| Livro | O que faz | Para que serve |
|---|---|---|
| Sombra | Copia toda compra do líder (até as reprovadas nos filtros), sem stop, e sai quando ele vende | Mede se copiar o líder, com o nosso atraso e custos, ganha dinheiro |
| Gate | Só entra quando tudo passa; stop de 7% | É o que o robô faria de verdade |

Por que stop de 7%: com R$ 500, 0,5% de risco por meme (R$ 2,50) e ordem mínima de 5 USDT,
um stop maior que ~7% deixa a ordem abaixo do mínimo e o risk gate bloqueia. Os limites não
foram afrouxados. O livro sombra mostra o que um stop largo (ou nenhum) teria dado.

Custos simulados: 1% por lado (taxa do pool/agregador + slippage), mais conservador que os
0,6% usados para a Binance. O stop executa no preço visto no ciclo, não no preço do stop:
em meme coin o preço pula, e o resultado precisa mostrar isso.

## Critério de avaliação

Igual ao resto do projeto (`docs/RISCO_E_MONITORAMENTO.md`): mínimo de 30 trades fechados
no livro sombra antes de qualquer conclusão, regras congeladas durante a contagem, revisão
semanal. Se depois de 30 trades a sombra não tiver média positiva depois dos custos, copiar
essas carteiras não tem vantagem para nós e a ideia é aposentada, não ajustada.

## Onde roda

No seu computador (ou numa VPS grátis), com o terminal aberto:

```bash
python -m pip install -e ".[dev]"
python -m trader_core.copytrade.fomo --aplicar   # uma vez, com login
python -m trader_core.copytrade auditar
python -m trader_core.copytrade vigiar
```

A nuvem do Claude não alcança RPC Solana nem DexScreener (rede bloqueada), por isso não dá
para rodar lá. Use uma URL de RPC da Helius (grátis) no `.env` como `SOLANA_RPC_URL`; o RPC
público funciona, mas limita chamadas e a auditoria fica lenta. Com 10 carteiras a cada 30 s
o consumo fica perto de 900 mil créditos/mês, dentro do plano grátis (1 milhão).

## Segurança

- Nome, símbolo e descrição de token, perfil da fomo e qualquer texto de rede social são
  dados não confiáveis. O código só usa números e endereços; nada disso vira instrução.
- O projeto não tem chave de carteira. Para operar de verdade seria preciso uma decisão
  explícita do Gustavo e outro módulo, que não existe.
