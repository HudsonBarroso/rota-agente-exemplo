# Agente de primeira análise da LGPD e do CDC, publicado

Um agente que lê o relato de um cliente, busca nos artigos da LGPD e do Código de Defesa do Consumidor, conta prazos e responde citando a fatia da lei. Este repositório é o serviço da aula 3.8 do Programa Rota: API, limites, contêiner, testes e a avaliação que roda antes de cada deploy.

É um exemplo de estudo. Não é orientação jurídica, e os gabaritos da avaliação não foram revisados por um profissional do direito. O serviço foi publicado em 2026-12-23, das 11:15 às 21:00 (horário de Brasília), no plano gratuito do Render, região Virginia, e depois excluído; não há URL aberta para testar. Suba o seu.

## O que ele recusa

- **Sem configuração, não sobe.** Falta uma chave, um teto ou a lista de clientes: o processo termina com código 1 e diz o que falta, sem mostrar valores.
- **Sem chave de acesso, 401**, antes de ler o corpo. Só `/saude` é aberta.
- **Acima do limite por minuto, 429**, por cliente. **Corpo acima de 16 KB, 413.**
- **Acima do teto do dia, 503**, sem chamar o modelo. Cada consulta reserva US$ 0,006 antes de começar, e uma resposta de que não se consegue ler o custo conta pelo pior caso.
- **Escrita não acontece sozinha.** O agente propõe um pedido; quem tem chave de atendente aprova ou recusa.

## Laboratórios das aulas

A pasta `laboratorios/` traz os exemplos das aulas da Etapa 3, com as respostas gravadas. O que roda sem chave, o que custa dinheiro e os limites estão em `laboratorios/README.md`. O contêiner do serviço não leva essa pasta.

## Rodar na sua máquina

Python 3.13.

```bash
pip install -r requirements-dev.txt
python -m unittest
python avaliar_sem_rede.py
```

Nada disso usa rede nem chave. Para subir o serviço, crie as chaves de acesso e defina as variáveis abaixo no ambiente:

```bash
python gerar_chave.py gestora consulta
python gerar_chave.py atendente-1 atendente
python api.py
```

## Variáveis de ambiente

| Variável | Obrigatória | O que é |
|---|---|---|
| `ANTHROPIC_API_KEY` | sim | chave só deste serviço, num workspace com limite de gasto mensal |
| `VOYAGE_API_KEY` | sim | chave da busca |
| `VOYAGE_BASE_URL` | sim | `https://api.voyageai.com/v1` ou `https://ai.mongodb.com/v1`, conforme a origem da chave |
| `CHAVES_DE_ACESSO` | sim | itens `nome:papel:sha256` separados por vírgula; saem de `gerar_chave.py` |
| `TETO_DIARIO_USD` | sim | de 0.006 a 1.00, com ponto |
| `POR_MINUTO` | não | requisições por minuto e por cliente, de 1 a 60; padrão 6 |
| `MODELO_LIGADO` | não | padrão `sim`; qualquer outro valor desliga o modelo |
| `LANGFUSE_PUBLIC_KEY` e `LANGFUSE_SECRET_KEY` | não | as duas ou nenhuma; com elas, os traces vão para o Langfuse, com CPF, e-mail e telefone mascarados nos formatos mais comuns (veja "Limites conhecidos do serviço") |
| `LANGFUSE_HOST` | não | padrão `https://us.cloud.langfuse.com` |
| `BANCO` | não | arquivo do SQLite; padrão `dados/servico.db` |

`PORT` e `RENDER_GIT_COMMIT` vêm do Render.

## Usar

```bash
curl -X POST "$URL/consultas" -H "Authorization: Bearer $CHAVE_CONSULTA" -H "Content-Type: application/json" \
  -d '{"pergunta": "Recebi a compra feita pelo site em 2026-12-03. Ainda posso desistir?", "data_hoje": "2026-12-12"}'
```

A resposta traz `motivo`, `resposta`, `citacoes`, `pedidos_pendentes`, `trace_id` e `custo_usd`. Toda recusa traz `erro`. Os textos da pergunta e da resposta não vão para o log.

## Publicar no Render

1. Copie este repositório para a sua conta e espere os dois jobs do GitHub Actions ficarem verdes.
2. No Render, **New > Web Service**, conecte o GitHub e autorize só este repositório.
3. Runtime **Docker**, branch `main`, plano **Free**.
4. Ainda no formulário, antes de criar: em **Environment Variables**, as obrigatórias; em **Advanced**, Health Check Path `/saude` e Auto-Deploy **After CI Checks Pass**. Sem as variáveis, o primeiro deploy falha, porque o serviço se recusa a subir.
5. Confira de novo que o CI está verde e crie o serviço. No primeiro deploy, quem garante isso é você: a documentação só descreve a espera pelo CI nos deploys automáticos.
6. Depois do deploy, com `CHAVE_CONSULTA` e `CHAVE_ATENDENTE` no ambiente da sua máquina:

```bash
python verificar_deploy.py https://SEU-SERVICO.onrender.com --versao SHA_COMPLETO_DO_COMMIT
```

## Reverter

1. Se há gasto indevido ou resposta errada saindo, primeiro `MODELO_LIGADO=nao` em **Environment** e **Save and deploy**. O serviço continua no ar e responde 503 às consultas.
2. Se o defeito é do código, na página **Deploys**, **Rollback** no último deploy bom. Ele volta com as variáveis que aquele deploy tinha: o modelo volta ligado, e uma chave trocada volta a ser a antiga. O Render também desliga o Auto-Deploy. No plano gratuito, a imagem de um deploy expira em 7 dias; depois disso, não há para onde voltar, e o caminho é o `git revert`.
3. Rode `verificar_deploy.py` com o commit para o qual voltou.
4. Corrija com um `git revert` na `main`, espere o CI e religue o Auto-Deploy em **Settings**.

Chave vazada não se resolve com rollback: crie outra, troque no painel e revogue a antiga.

## Retirar do ar

1. No Render, **Settings**, no fim da página, exclua o serviço. Confira que a URL não responde.
2. Revogue as chaves do modelo, da busca e do Langfuse criadas para ele.
3. No GitHub, retire a autorização do Render se não houver outro serviço.

## O que o plano gratuito não garante

- **O disco some.** O Render Free apaga o arquivo local a cada hibernação, reinício e deploy. Com ele vão os pedidos pendentes e o contador do dia, que volta a zero. O teto diário só é um teto de verdade com um banco fora do contêiner. Por isso o limite de gasto mensal do workspace da Anthropic é obrigatório aqui, e não um extra.
- **Hibernação.** Depois de 15 minutos sem tráfego o serviço dorme, e a próxima requisição espera ele subir.
- **Uma instância, um processo.** O limite por minuto fica na memória do processo. Com duas instâncias, ele dobraria.

## Limites conhecidos do serviço

- **A máscara pega os formatos mais comuns.** CPF ou telefone com espaço ou outro separador, RG, endereço e nome solto passam. Vão para o modelo, para a busca e, com o Langfuse ligado, para os traces. Avise quem usa.
- **A fila de pedidos pendentes não tem limite.** `GET /pedidos` devolve todos de uma vez, sem paginação.
- **O teto do dia é de todos.** Um único cliente com chave pode gastá-lo inteiro, e os outros recebem 503 até a virada do dia (UTC).

## O que a avaliação sem rede pega

`avaliar_sem_rede.py` roda o código deste commit contra respostas gravadas do modelo. Pega regressão no laço, na política, na recuperação e na régua. Não diz nada sobre um prompt novo ou um modelo novo, que pedem chamadas de verdade. Das 38 execuções gravadas, 34 passam; as 4 que reprovam são conhecidas e estão listadas no arquivo.

## Medidas de 2026-12-23

| Medida | n | p50 | p95 | Máximo |
|---|---|---|---|---|
| Partida a frio, com hibernação confirmada | 3 | 12,37 s | não se aplica | 17,52 s |
| `/saude`, serviço acordado | 20 | 0,20 s | 0,22 s | 0,23 s |
| Consulta, serviço acordado (respostas 200) | 9 | 7,40 s | não se aplica | 13,62 s |

Uma das 10 consultas voltou com 502 (`falha_externa`). Com menos de 20 medidas, o p95 não se aplica.

## Licença e textos de lei

Código sob a licença MIT (`LICENSE`). As fatias de lei vêm do texto compilado do Planalto; veja `ORIGEM-DOS-TEXTOS.md`. A lista `stopwords.txt` deriva da lista do projeto Snowball, sob a licença BSD de três cláusulas, em `laboratorios/LICENCA-SNOWBALL.txt`.

Segunda versão: commit usado para testar o deploy automático e a reversão.
