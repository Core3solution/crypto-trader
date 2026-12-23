# Criar a chave de API da Binance Demo

Você faz estes passos no seu computador. A chave **nunca** é colada no chat
nem enviada para o Git.

1. Entre na sua conta em binance.com (se ainda não tem, crie e conclua a
   verificação de identidade; o modo Demo usa o login da conta normal).
2. Abra **demo.binance.com** (ou, no site, o menu de Trading > Demo Trading).
   Você verá um saldo fictício. Não precisa mexer nele: o sistema limita a
   operação aos R$ 500 do `config/limits.json`.
3. No Demo, clique no avatar > **API Management** > **Create API**.
4. Escolha a chave gerada pelo sistema (HMAC). Dê um nome, ex.: `crypto-trader-demo`.
5. Permissões: marque **Enable Spot & Margin Trading** (só leitura + spot).
   **Não** marque saque (Withdrawals) nem futuros.
6. Se a tela oferecer restrição por IP, coloque o IP do computador que vai
   rodar o sistema.
7. Copie a API Key e a Secret Key (a Secret só aparece uma vez).
8. Na pasta do projeto, copie `.env.example` para `.env` e cole as duas
   chaves ali. O `.env` está no `.gitignore` e não sobe para o GitHub.

Para testar a conexão:

```bash
python -m pip install -e .
python -m trader_core.broker ping            # hora do servidor, pares USDT e saldo demo; não envia ordem
python -m trader_core.broker quote PEPE/USDT # preço, spread e volume 24h
```

Endpoints usados (documentação oficial):
https://developers.binance.com/docs/binance-spot-api-docs/demo-mode/general-info

## Depois de criar a chave

Estes passos rodam no seu computador, depois de preencher o `.env`:

```bash
python -m trader_core.broker ping                # confirma a conexão; não envia ordem
python -m trader_core.agente estudar             # panorama macro e resumos de estudo
python -m trader_core.agente varrer              # sinais no último candle fechado
python -m trader_core.agente oportunidades       # o que passa nos quatro critérios
```

Atenção:

- A Binance Demo recusa acesso a partir da nuvem (HTTP 451). Por isso, ordens na demo só rodam no seu PC.
- A chave é digitada só por você, no arquivo `.env`. Nunca cole a chave no chat.
- A chave não pode ter permissão de saque.
