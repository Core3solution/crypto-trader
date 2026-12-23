# Guia do agente de oportunidades

Este guia é para o dono do projeto. Não é preciso saber programar.

## O que o agente faz

- Reúne o contexto do mercado: dólar, Selic, IPCA, tendência do Bitcoin e os seus resumos de estudo.
- Procura sinais de compra nas moedas cadastradas, com regras fixas.
- Calcula sozinho o tamanho da compra, o stop (preço de saída na perda) e o alvo (preço de saída no ganho).
- Confere cada proposta contra os limites de risco do capital de teste de R$ 500.
- Envia ordens de simulação à Binance Demo, somente quando você pedir.
- Guarda tudo em um diário e ajuda a revisar os resultados.

## Travas tiradas do estudo de padrões

Só apertam o agente. Os limites de risco e a estratégia em papel continuam iguais.

- **Custo por moeda (slippage por lado):** grandes (BTC, ETH, SOL, XRP, BNB) 0,05%; médias (ADA, AVAX, LINK, LTC, TRX) 0,15%; pequenas e memes 0,50%. Vale o maior entre esse número e o dos limites.
- **Stop mínimo:** sinal com stop a menos de 1,5 ATR é barrado, porque o ruído normal do preço o atinge.
- **Não compre:** moeda recém-listada; fora das grandes, com o Bitcoin abaixo da média de 50 dias, depois de queda forte ou com pico de volume em queda.
- **Ordem mínima:** com R$ 500, em geral só as grandes passam do mínimo de 5 USDT.

Ficaram de fora os filtros de fluxo das moedas grandes (contratos em aberto, venda líquida e compra agressora), porque o agente não coleta esses dados.

## O que o agente não faz

- Não usa dinheiro real. O código recusa qualquer endereço que não seja a Binance Demo.
- Não opera venda a descoberto, futuros ou alavancagem.
- Não saca dinheiro.
- Não cria estratégias novas nem muda os limites sozinho.
- Não opera sozinho. Ele não envia ordem sem um pedido seu.
- Não promete lucro.

## Como pedir as coisas

Você conversa com o Claude em linguagem normal. O Claude escolhe o comando. A coluna da direita mostra o que ele roda por trás.

| Você pergunta ou pede | O que acontece | Comando (`python -m trader_core.agente ...`) |
|---|---|---|
| "Como está o cenário hoje?" | Mostra o contexto do mercado. | `estudar` |
| "Apareceu algum sinal?" | Procura sinais no último dia fechado. | `varrer` |
| "O que você acha do Bitcoin agora?" | Mostra a ficha da moeda. | `analisar BTCUSDT` |
| "Quais são as oportunidades de hoje?" | Lista o que passou nos quatro critérios. | `oportunidades` |
| "Monta a proposta para o Ethereum." | Avalia a proposta, sem enviar ordem. Anota no diário só quando há sinal. | `propor ETHUSDT` |
| "Pode enviar a ordem demo de Ethereum." | Refaz todas as contas e envia, se aprovado. | `executar-demo ETHUSDT --confirmo-ordem-demo` |
| "Como estão minhas posições?" | Confere e fecha o que bateu stop, alvo ou prazo. | `acompanhar` |
| "Pare de abrir operações." | Liga a trava de pausa. | `pausar "motivo"` |
| "Pode voltar a operar." | Desliga a trava. | `retomar` |
| "Como foram os resultados?" | Faz a revisão a partir do diário. Pode começar em uma data. | `revisar [--desde AAAA-MM-DD]` |

Há duas opções extras, escritas antes do comando. `--json` devolve a resposta em formato para programas. `--sem-rede` usa só os dados já salvos no computador, que podem estar velhos; não vale para `executar-demo` nem `acompanhar`.

Nenhum comando aceita preço, quantidade, stop, alvo ou cotação do dólar. O código calcula tudo. Isso evita erro de digitação e decisão por impulso.

O capital de R$ 500 é convertido em dólar uma única vez, quando a conta de teste é iniciada, com a cotação do Banco Central. Se ela não estiver disponível, ou vier fora da faixa de R$ 3 a R$ 10, o agente usa R$ 5,50 e avisa.

Só uma execução por vez fala com a corretora. Se já houver outra em andamento, `executar-demo` não envia nada e avisa. O `acompanhar` espera até 60 segundos pela outra e, se ela não terminar, avisa para rodar de novo.

Uma rotina simples por dia, depois das 21:00 (horário de Brasília): contexto, sinais e oportunidades. Se houver posição aberta, peça também o acompanhamento. O stop e o alvo ficam registrados na própria Binance Demo. A saída por prazo só acontece quando o acompanhamento é rodado. Se faltarem os candles da moeda, ele avisa que não conseguiu avaliar o prazo.

## Os quatro critérios

Uma proposta precisa passar por todos, nesta ordem.

1. **A estratégia já provou que funciona?** Precisa estar marcada como aprovada e ter pelo menos 30 trades, ganho médio positivo, fator de lucro de 1,3 ou mais e queda máxima abaixo de 15%. Fator de lucro é o total ganho dividido pelo total perdido.
2. **A conta fecha?** A chance de acerto, combinada com quanto se ganha e quanto se perde, precisa dar resultado positivo.
3. **É uma entrada nova?** Não pode haver posição aberta na mesma moeda, e o mesmo sinal não é operado duas vezes.
4. **Cabe nos limites de risco?** Perda máxima, caixa reservado, tamanho, custos e volume. A queda das outras posições abertas também conta, pelo preço atual delas. Os valores estão em [RISCO_E_MONITORAMENTO.md](RISCO_E_MONITORAMENTO.md).

## Por que hoje a resposta esperada é "nenhuma oportunidade"

Existe só uma estratégia registrada. Ela compra quando o preço rompe a máxima recente com volume, e só com o Bitcoin em tendência de alta. Ela está **em papel**, ou seja, sendo anotada sem enviar ordens. O registro mostra **0 de 30 trades**. Por isso ela para no primeiro critério.

A evidência conta **só as compras**. A simulação em papel também anota vendas a descoberto, mas a conta à vista não faz esse tipo de operação. Então esses trades não entram na contagem.

"Nenhuma oportunidade" não é defeito. É o sistema se recusando a arriscar sem prova.

## O que precisa acontecer para a primeira ordem demo sair

1. A simulação em papel precisa juntar pelo menos 30 trades de compra. Ela é atualizada uma vez por dia com `python -m trader_core.paper`. Isso pode demorar bastante.
2. Esses trades precisam mostrar ganho médio positivo, fator de lucro de 1,3 ou mais e queda máxima abaixo de 15%.
3. Os números precisam ser anotados em `config/estrategias.json`, incluindo a taxa de acerto, e o status precisa passar para `aprovada`. Não há comando para isso. É uma edição manual, revisada e decidida por você. O Claude não libera isso por conta própria.
4. Precisa surgir um sinal de compra válido no último dia fechado.
5. A proposta precisa passar nos critérios 2, 3 e 4.
6. O computador precisa estar configurado (veja a lista abaixo) e a trava de pausa precisa estar desligada.
7. Você precisa pedir o envio, de forma clara, na conversa.

Se os números não passarem, não há ordem. Essa também é uma conclusão válida. Mudar a estratégia reinicia a contagem.

## Onde ficam o diário e a trava

- **Diário:** `journal/agente.sqlite`. Guarda propostas, trades e eventos. Não apague: é dele que saem o saldo simulado e a revisão. Depois de enviar ordens à demo, apagar o diário é ainda pior, porque o agente deixa de acompanhar as posições que ficaram abertas na corretora. O arquivo `journal/agente.sqlite.lock.sqlite`, ao lado, só serve para impedir duas execuções ao mesmo tempo.
- **Trava:** `journal/PAUSADO`. Enquanto esse arquivo existir, nenhuma compra nova é aberta. As saídas continuam funcionando. Para desligar, peça "pode voltar a operar".

## O que só pode ser testado no seu computador

A Binance bloqueia o ambiente na nuvem (erro HTTP 451). Estes pontos só podem ser conferidos no seu PC:

1. Colocar a chave da Binance Demo no arquivo `.env`, seguindo [BINANCE_DEMO_SETUP.md](BINANCE_DEMO_SETUP.md). Nunca cole a chave no chat.
2. Rodar `python -m trader_core.broker ping`, que testa a conexão sem enviar ordem.
3. Confirmar que a Binance Demo aceita a OCO. OCO é o par de ordens de proteção: quando o stop ou o alvo executa, o outro é cancelado.

Se uma ordem der erro e não ficar claro se ela chegou, peça o acompanhamento antes de tentar de novo.

## Dinheiro real

O agente de hoje não opera dinheiro real. Os critérios para pensar nisso não mudam:

- pelo menos 100 trades na conta demo;
- ganho médio positivo e fator de lucro de 1,3 ou mais, já descontadas as taxas;
- queda máxima abaixo de 15%;
- resultado ao vivo coerente com o teste no passado;
- nenhuma violação dos limites.

Mesmo cumprindo tudo isso, a mudança só acontece com uma decisão explícita sua. Resultado passado não garante resultado futuro.
