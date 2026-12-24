# Registro do exemplo da aula 3.5

## 2026-12-22 · o que este exemplo reaproveita

- As 40 execuções da distribuição são as da 3.4 (`../3-4-exemplo/traces/execucoes.jsonl`, 15 a 17 de dezembro de 2026): 13 casos de desenvolvimento em 3 rodadas e o `m01`. Nenhuma foi refeita. O plano previa 40 casos em Haiku; são 14 casos distintos e 40 execuções.
- Código, índices, fatias, prompts e casos vêm da 3.2, e a máscara, o rastreador e a quarta ferramenta, da 3.4, por caminho, sem cópia. Os caches da 3.2, da 3.3 e da 3.4 são só para leitura.
- Modelo, prompt `agente.v1`, marcas de cache e `max_tokens` (4.096) iguais aos da 3.4, com o aviso dentro do resultado de `contar_prazo` (a configuração das 40), para as séries serem comparáveis.

## 2026-12-22 · preços, conferidos antes de rodar

US$ por milhão de tokens, em https://platform.claude.com/docs/en/about-claude/pricing e https://docs.voyageai.com/docs/pricing, acesso em 2026-12-22:

- `claude-haiku-5-5`, prompt até 100 mil tokens: entrada 0,10; escrita de cache de 5 min 0,125; de 1 h 0,20; leitura 0,01; saída 0,50. Acima de 100 mil (com cache lido e escrito na conta), a requisição inteira a 0,50; 0,625; 1,00; 0,05; 2,50.
- `claude-sonnet-5-5`: 2,00; 2,50; 4,00; 0,10; 10,00. O `claude-sonnet-5-6`, mais novo, tem os mesmos preços; a aula usa o 5.5 porque é o que o plano fixou.
- `voyage-4`: 0,06. `rerank-3`: 0,05, sobre (tokens da consulta × documentos) + tokens dos documentos. Os primeiros 200 milhões de tokens de cada um são gratuitos por conta; aqui o custo entra a preço de tabela, porque é o que a requisição custa depois da cota.

## 2026-12-22 · lido dos traces da 3.4 antes de escrever a medição

Estes números já eram conhecidos quando os critérios abaixo foram escritos: nenhuma das 40 execuções passou de 3 chamadas ao modelo (o plano da aula imaginava 3 contra 11; **não se reproduziu**, e a abertura usa dois casos reais); o custo total vai de cerca de US$ 0,0010 a 0,0031; o reranker, que o custo da 3.4 não contava, é cerca de um quarto do total; o maior total de tokens de uma requisição é 22.847.

**Tetos, recalibrados por regra a partir das 40:** US$ por requisição: o menor múltiplo de 0,0005 que não interrompe nenhuma das 40 (0,0055), mais um passo de folga: **0,006**. Iterações: o dobro do máximo visto, **6** (eram 8). Tokens: cerca do dobro do máximo visto, **45 mil** (eram 80 mil). Tempo: 180 s, sem mudança.

## 2026-12-22 · medição combinada antes de rodar

Escrito antes de qualquer chamada paga desta aula. Se algo mudar depois de ver números, entra em seção própria.

**Séries, nesta ordem, 1 rodada cada:**

1. `teto-requisicao`: c07 com teto de US$ 0,0045 (o caso mais caro, com um teto que a simulação sem rede diz que ele não cabe). Esperado: `teto_custo`, sem resposta, gasto abaixo do teto.
2. `teto-diario`: c01 a c08 em ordem, teto por requisição de 0,006 e teto do dia de US$ 0,012. Esperado: as primeiras atendidas, as últimas recusadas sem nenhuma chamada, e o gasto do dia abaixo do limite.
3. `sonnet`: c01 a c10 (os dez primeiros, sem escolha) em `claude-sonnet-5-5`, com `effort` `medium` explícito, o nível em que o Haiku 5.5 roda por padrão. Teto por requisição: US$ 0,12.
4. `task-budget`: os 13 casos em `claude-haiku-5-5` com `task_budget` de 20.000 tokens, o mínimo aceito (beta `task-budgets-2026-03-13`).

**O que se compara.** `sonnet` contra as 3 rodadas da 3.4 nos mesmos 10 casos: acerto por `comparar.checar` da 3.2, sem mudança, e custo total médio. **Regra de decisão, fixada aqui:** a troca para Sonnet só se justifica se ele acertar pelo menos 2 casos a mais que o Haiku nos 10 (o Haiku conta como certo num caso se acertou na maioria das rodadas). `task-budget` contra as 3 rodadas nos 13 casos: chamadas, saída, parte da entrada lida do cache da 2ª chamada em diante, e custo. A documentação avisa que o marcador de contagem muda a cada requisição e não casa com o cache; a medição diz se isso aparece aqui. Com 20.000 de mínimo e casos que consomem menos que isso, não se espera que o orçamento interrompa nada.

**Custo e teto.** Estimativa: US$ 0,30 no Sonnet e 0,04 no resto. O combinado é US$ 0,50; o código para em 0,45 (`TETO_EXPERIMENTO_US`), pelo próprio `TetoDiario`, que reserva o teto de cada requisição antes de aceitá-la.

**Tokens da consulta.** O embedding da consulta não guardou o `usage` na 3.4. Um lote único com as consultas distintas das 40 mede a média por consulta, usada em todas as séries (`TOKENS_POR_CONSULTA`).

## 2026-12-22 · tokens da consulta, antes das séries

`python medir.py --tokens-consulta`: 1 requisição à Voyage, 56 consultas distintas, 1.058 tokens, média de 18,89. `TOKENS_POR_CONSULTA = 19`, cerca de US$ 0,0000011 por busca: menos de 1% do que custa o rerank dela.

## 2026-12-22 · a primeira série não parou no teto, e uma segunda foi combinada

`teto-requisicao` rodou primeiro e **não deu o esperado**: o c07 com teto de US$ 0,0045 terminou em `end_turn`, com US$ 0,00195. Desta vez o modelo fez menos buscas que nas três rodadas da 3.4, e a requisição coube. A simulação dizia o que aconteceria com as execuções gravadas, não com uma nova.

Com as séries `sonnet` e `task-budget` ainda rodando, e antes de qualquer chamada dela, fica combinada uma série a mais, a última:

5. `teto-requisicao-2`: c07 com teto de US$ 0,0035, 1 rodada. Pela simulação, esse teto para as três rodadas gravadas do c07 antes da 2ª chamada. Esperado: `teto_custo`, sem resposta, gasto abaixo de 0,0035. Se também terminar em `end_turn`, o resultado fica como está e nenhuma outra é feita.

## 2026-12-22 · execução real

`python medir.py --chamar`, em duas vezes: as séries 1 a 4 (`traces/log-chamar.txt`) e a 5 (`traces/log-chamar-2.txt`). A primeira terminou todas as chamadas e falhou depois, ao imprimir o relatório: `resumo_do_trace`, da 3.4, espera o atributo `rota.rodada`, que estas séries não gravam. A correção, em `medir.acerto`, passa a série nesse papel; nada foi chamado de novo, e a checagem de acerto não mudou.

30 requisições, 67 chamadas ao modelo, 302.770 tokens de entrada (com cache) e 29.367 de saída. Gasto somado: US$ 0,2306 (0,2206 no modelo e 0,0100 de busca a preço de tabela), abaixo da parada de 0,45. Na Voyage, 32 embeddings e 32 reranks novos, mais a requisição dos tokens das consultas, dentro da cota gratuita; o resto das buscas veio do cache.

- **`teto-requisicao`** (0,0045): esperado `teto_custo`; deu `end_turn`, US$ 0,00195. **Não reproduziu.**
- **`teto-requisicao-2`** (0,0035): `teto_custo` depois da 1ª chamada, US$ 0,00020, sem resposta e sem pagar as duas buscas pedidas. Como esperado.
- **`teto-diario`** (0,012): c01 a c05 atendidos, US$ 0,00745; c06, c07 e c08 recusados sem chamada. Como esperado.
- **`sonnet`**: 8 de 10; o Haiku, pela maioria das rodadas, 8 de 10. Os mesmos dois casos reprovam nos dois, c06 e c07 (causas na seção da revisão, abaixo). Diferença zero, abaixo dos 2 casos da regra: **a troca não se justifica**. Custo médio de US$ 0,02030 contra 0,00170 (12 vezes).
- **`task-budget`**: 9 de 13, contra 11 de 13 pela maioria das rodadas da 3.4. Falharam c02 e c10, que acertaram as três rodadas sem orçamento, além de c06 e c07. Custo médio de US$ 0,00139 contra 0,00159. Nenhuma parada pelo orçamento. Com uma rodada, a queda não se separa da variação normal.
- **Cache com task budget:** o prefixo anterior foi lido nas 16 chamadas a partir da 2ª; os tokens fora do cache passaram de 2 a 4 por chamada para 25 ou 26. É assim que o marcador da documentação aparece nesta medição.

`python medir.py` e `python medir.py --reavaliar`, sem chave e sem rede, dão a mesma saída, gravada em `saida-medir-2026-12-22.txt`.

## 2026-12-22 · depois da revisão independente

Mudanças feitas depois de ver os números, sem nenhuma chamada paga nova.

- **Reserva da busca.** Era fixa (15 mil tokens de rerank). O reranker cobra a consulta uma vez por candidata, e a ferramenta não limita a consulta: na simulação sem rede do revisor, 9.600 caracteres, a 2,5 por token, custariam US$ 0,0044 contra 0,0008 reservados, e o teto de 0,006 terminaria em 0,0068. `orcamento.pior_busca` passou a calcular pelo tamanho da consulta e das 20 maiores fatias. As séries pagas rodaram com a reserva fixa, e o replay a mantém (`medir.reserva_fixa`) para refazer os mesmos traces. Com a nova, a `teto-requisicao` pararia antes da 2ª chamada, com US$ 0,00045 gastos; nenhuma outra muda.
- **Tentativas sem usage.** O laço lançava só a tentativa que dava certo, e a busca com erro não custava nada. Agora cada tentativa perdida, do modelo ou da Voyage, entra pelo pior caso, e a seguinte só sai se outro couber. As 67 chamadas pagas saíram na primeira tentativa, e nenhuma busca falhou: os números gravados não mudam.
- **Tetos.** A tabela foi refeita com a reserva nova: 0,0035 interrompe 30 (eram 26) e 0,0040, 22 (eram 21); 0,0045 e 0,0050 continuam em 12 e 3. O menor múltiplo sem interrupção continua 0,0055, e o teto, **0,0060**.
- **c06 e c07.** A primeira versão da aula atribuía o c07 à busca. A 3.2 já dizia outra coisa, e os traces a confirmam. No c06, os dois modelos citaram as duas fatias esperadas; reprova a falta de `ler_fatia`, exigida pelo gabarito. (Na rodada 1 da 3.4, a checagem também marca as fatias como ausentes, porque lê a saída da busca cortada em 4.000 caracteres no trace. Refeita com as saídas inteiras, a checagem dá o mesmo acerto em todas as execuções, da 3.4 e desta aula.) No c07, o agente não segue a remissão do § 7º do art. 52 ao art. 46 e também não chama `ler_fatia`. Os dois vão para a 3.6, com o prompt e o gabarito. Sem a exigência no c06, seria 9 de 10 para os dois modelos, e a decisão não muda.
- **A regra de decisão era quase impossível de satisfazer.** O Haiku já tinha 8 de 10 nos dados da 3.4 quando ela foi escrita: o Sonnet só passaria com 10 de 10, inclusive c06 e c07.
- **task-budget.** O c02 falhou por não chamar `contar_prazo`; o c10, porque o art. 42 da LGPD não veio na busca.
- **Cache quente.** 38 das 40 execuções leram o prefixo na 1ª chamada. Com todas frias, a distribuição seria: média 0,00185, p50 0,00162, p95 0,00306, máximo 0,00332.
- **Log.** `traces/log-chamar.txt` teve o caminho da máquina cortado das linhas do erro.

**O que o teto ainda não garante.** A margem é a razão de 1,8 caractere por token, que nas 166 chamadas gravadas nunca ficou abaixo da real, mas chegou a 1,006 vez. Texto fora do comum (código, números, outra escrita) pode passar dela. As 20 maiores fatias foram medidas neste corpus. E o `TetoDiario` vale para uma instância num processo.
