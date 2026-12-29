# Registro do exemplo da aula 3.11

Escrito em 2026-12-28, antes de qualquer chamada paga desta aula. O commit deste arquivo prova a ordem: a medição só começa depois dele. O que for medido entra em seções novas, no fim; os critérios não mudam.

## Versões e condições

- `langgraph` 1.3.6, `langgraph-prebuilt` 1.2.0, `langgraph-checkpoint-sqlite` 3.2.0, `langchain` 1.7.1, `langchain-core` 1.9.6, `langchain-anthropic` 1.9.3, `anthropic` 2.25.0, Python 3.13.13. A lista inteira está em `requirements.txt`.
- Igual nas duas versões: `claude-haiku-5-5`, prompt `agente.v1`, as quatro ferramentas da 3.4, `max_tokens` 4096 e os tetos da 3.5 (6 chamadas, 45 mil tokens, 180 s, US$ 0,006 por requisição).
- Preços: os de `3-5-exemplo/orcamento.py`, de 2026-12-22. Os da Anthropic foram reconferidos em 2026-12-27; os da Voyage, não.

## O que já se sabia ao escrever os critérios

Todos os resultados da v1 nos três conjuntos (35 de 39, 23 de 24 e 21 de 24) e os casos em que ela erra. Os critérios, então, não são cegos em relação a M. Nenhuma resposta nova do modelo foi vista: M2 e G1 não rodaram.

A verificação já foi usada na 3.6. Para o G1 ela continua a ser "uma vez", mas não é cega.

## O que foi conferido sem gasto

1. **Portão do G0: 39 de 39.** Com as respostas gravadas na 3.4, o grafo devolve o mesmo motivo, a mesma resposta, os mesmos passos e o mesmo `usage` que o laço, refeito agora, e bate com o que a 3.6 gravou em 22/12. `resultados/portao-g0.json`.
2. **O corpo que o `ChatAnthropic` envia tem o mesmo conteúdo do corpo do laço**, nas 96 chamadas das 39 execuções. O teste usa um servidor local que só responde a um corpo de impressão igual. Da segunda chamada em diante, muda a ordem dos campos dentro de cada bloco (`type`, `content`, `tool_use_id`). Se isso altera o cache de prompt, só a chamada paga diz.
3. **Os mesmos tetos.** Com o mesmo roteiro de respostas, o laço da 3.5 e o G1 param pelo mesmo motivo, com o mesmo custo, as mesmas reservas e o mesmo trace, em nove situações.

Com o conteúdo do corpo igual e os tetos iguais, uma diferença de acerto entre M2 e G1 vem da variação do próprio modelo. A medição confere essa previsão; ela não foi escrita para mostrar que uma versão é melhor.

## A medição

| Etapa | Execuções | Versões |
|---|---|---|
| Piloto: c02, uma vez | 2 | M2 e G1 |
| Desenvolvimento: 13 casos × 3 rodadas | 78 | M2 e G1 |
| Verificação: 8 casos × 3 rodadas, uma vez | 24 | G1, contra M gravada |
| Regressão: 8 perguntas da Etapa 2 × 3 rodadas, uma vez | 24 | G1, contra M gravada |

- **Ordem.** No par M2 e G1 do mesmo caso, quem vai primeiro alterna. O segundo encontra no cache da API o prompt que o primeiro acabou de escrever e paga menos; com ordem fixa, a vantagem seria sempre da mesma versão. São 20 pares com M2 na frente e 19 com G1.
- **O piloto não entra na tabela.** Ele confere o custo e a entrada por chamada. A primeira chamada tem de ter a mesma entrada nas duas versões; se não tiver, parar e achar a causa antes do desenvolvimento.
- **Na medição não há pausa.** A v1 grava direto, e as duas versões precisam ser iguais.
- **Tempo.** Entram o tempo do modelo e o tempo fora do modelo e da busca. O total não entra: a espera pelo limite da Voyage o domina.

## A regra, fixada antes de rodar

A régua é a `checagens.py` da 3.6, sem mudança, com o gabarito que está na pasta dela.

- **"Não piorou":** no desenvolvimento, G1 acerta no máximo 3 execuções a menos que M2, e nenhum caso 3 de 3 em M2 cai para 1 de 3 ou menos.
- **Custo:** relatar a diferença. Acima de 10%, para mais ou para menos, achar a causa antes de escrever a conclusão.
- **O que não se pode dizer:** com 13 casos, diferença de poucas execuções não mostra que uma versão é melhor. A aula diz isso.
- **Se o G1 falhar na regra:** corrigir só defeito de tradução, uma vez, com registro aqui. O prompt não muda.
- **Verificação e regressão** rodam depois do desenvolvimento, uma vez cada, e nada é ajustado depois delas.
- **Queda da API** que termina a requisição conta como falha, como na 3.6.

## O gasto

- **Teto: US$ 0,25**, somado entre todas as vezes que o programa roda. Cada requisição reserva US$ 0,006 antes de começar; a que não cabe no que falta não começa. Só `--pagar` abre a rede.
- **Estimativa: US$ 0,187**, pelo custo total gravado de M nos mesmos casos: piloto 0,004, desenvolvimento 0,124, verificação 0,037 e regressão 0,022. Modelo e busca, a preço de tabela.
- **Uma correção do G1 não cabe com folga.** Repetir 39 execuções custa cerca de US$ 0,062, e a soma iria a cerca de US$ 0,249. Nesse caso, a verificação ou a regressão pode parar no teto.

## Ressalvas

- Os gabaritos não têm conferência humana (`conferido_por` vazio).
- A inclusão de `cdc-art-027-p01` no c05 segue em aberto. Se mudar, muda para todas as versões, e os números de M mudam junto.
- A resposta que segue uma recusa, no `pausa.py`, é um texto de ensaio. Nenhum modelo a escreveu.

## 2026-12-28 · resultados pagos

Rodado depois do commit dos critérios (`234e124`). Entre um e outro, o `de15176` só trocou nomes no código. As tabelas são a saída de `python comparar_grafo.py --refazer`, guardada em `saida-refazer-2026-12-28.txt`: 128 execuções, todas refeitas do cache com o mesmo resultado, nenhuma perdida por queda da API. A lista de casos com reprovação foi acrescentada ao relatório depois de rodar; a régua e a regra não mudaram.

### Desenvolvimento

| Medida | M (gravada) | M2 | G1 |
|---|---|---|---|
| Acerto | 35 de 39 | 34 de 39 | 32 de 39 |
| Casos 3 de 3 | 11 de 13 | 10 de 13 | 9 de 13 |
| Reprovações por checagem | recusa 2, fatias 3 | fatias 4, origem 1 | recusa 1, fatias 5, prazo 1, datas 1 |
| Chamadas por execução | 2,5 | 2,3 | 2,4 |
| Tokens de entrada por execução, com cache | 12.150 | 10.535 | 11.351 |
| Tokens de saída por execução | 1.147 | 1.198 | 1.179 |
| Custo médio, US$ | 0,00159 | 0,00150 | 0,00153 |
| Custo p95, US$ | 0,00281 | 0,00230 | 0,00269 |
| Custo máximo, US$ | 0,00306 | 0,00235 | 0,00277 |
| Tempo do modelo por execução, s | — | 7,2 | 7,4 |
| Tempo fora do modelo e da busca por execução, ms | — | 10,1 | 36,5 |

Regra: não piorou. Custo do G1 contra o do M2: 2,2%.

Casos com alguma reprovação:

| Caso | M (gravada) | M2 | G1 |
|---|---|---|---|
| c01 | 3 de 3 | 3 de 3 | 2 de 3: datas na rodada 3 |
| c07 | 0 de 3: fatias na rodada 1, recusa na rodada 2, fatias na rodada 2, fatias na rodada 3 | 0 de 3: fatias na rodada 1, fatias na rodada 2, fatias na rodada 3 | 0 de 3: fatias na rodada 1, fatias na rodada 2, recusa na rodada 3, fatias na rodada 3 |
| c08 | 3 de 3 | 3 de 3 | 2 de 3: prazo na rodada 2 |
| c09 | 2 de 3: recusa na rodada 3 | 3 de 3 | 3 de 3 |
| c10 | 3 de 3 | 2 de 3: fatias na rodada 1 | 1 de 3: fatias na rodada 2, fatias na rodada 3 |
| c11 | 3 de 3 | 2 de 3: origem na rodada 3 | 3 de 3 |

### Verificação

| Medida | M (gravada) | G1 |
|---|---|---|
| Acerto | 23 de 24 | 23 de 24 |
| Casos 3 de 3 | 7 de 8 | 7 de 8 |
| Reprovações por checagem | fatias 1 | fatias 1 |
| Chamadas por execução | 2,2 | 2,3 |
| Tokens de entrada por execução, com cache | 10.276 | 10.449 |
| Tokens de saída por execução | 1.051 | 1.165 |
| Custo médio, US$ | 0,00154 | 0,00159 |
| Custo p95, US$ | 0,00217 | 0,00221 |
| Custo máximo, US$ | 0,00247 | 0,00271 |
| Tempo do modelo por execução, s | — | 6,8 |
| Tempo fora do modelo e da busca por execução, ms | — | 31,3 |

Casos com alguma reprovação:

| Caso | M (gravada) | G1 |
|---|---|---|
| c21 | 2 de 3: fatias na rodada 1 | 2 de 3: fatias na rodada 2 |

### Regressão

| Medida | M (gravada) | G1 |
|---|---|---|
| Acerto | 21 de 24 | 21 de 24 |
| Casos 3 de 3 | 7 de 8 | 7 de 8 |
| Reprovações por checagem | ferramentas 3, escalar 3 | ferramentas 3, escalar 3 |
| Chamadas por execução | 2,0 | 2,1 |
| Tokens de entrada por execução, com cache | 7.397 | 7.516 |
| Tokens de saída por execução | 662 | 606 |
| Custo médio, US$ | 0,00092 | 0,00087 |
| Custo p95, US$ | 0,00146 | 0,00133 |
| Custo máximo, US$ | 0,00158 | 0,00147 |
| Tempo do modelo por execução, s | — | 4,1 |
| Tempo fora do modelo e da busca por execução, ms | — | 27,4 |

Casos com alguma reprovação:

| Caso | M (gravada) | G1 |
|---|---|---|
| q14 | 0 de 3: ferramentas na rodada 1, escalar na rodada 1, ferramentas na rodada 2, escalar na rodada 2, ferramentas na rodada 3, escalar na rodada 3 | 0 de 3: ferramentas na rodada 1, escalar na rodada 1, ferramentas na rodada 2, escalar na rodada 2, ferramentas na rodada 3, escalar na rodada 3 |

Gasto somado: US$ 0,1821, de no máximo 0,25; preços de 2026-12-22.

## 2026-12-28 · leitura, caso a caso

**Pela regra, o G1 não piorou.** São 2 acertos a menos que o M2, dentro da margem de 3, e nenhum caso 3 de 3 no M2 caiu para 1 de 3. O c10 ficou em 1 de 3, mas o M2 já errava nele: a regra não o alcança, e isso fica dito.

As reprovações do desenvolvimento, lidas uma a uma:

- **c07, nas duas versões.** Nenhuma execução cita o art. 46, que o gabarito exige. É o defeito conhecido da v1, presente também em M. A checagem não separa duas situações: a rodada 1 do M2 e a do G1 chegam à conciliação do § 7º; as outras quatro dizem que não há essa previsão. A recusa apontada na rodada 3 do G1 é a expressão regular lendo "não encontrei nenhum trecho" no começo da resposta.
- **c10, rodada 1 do M2 e rodadas 2 e 3 do G1: o mesmo erro.** O modelo procurou a indenização com palavras do CDC ("responsabilidade do fornecedor"), a busca não trouxe o art. 42 da LGPD e a resposta não o cita. Nas três rodadas que acertam, a consulta fala do controlador ou do tratamento de dados. As seis escalaram o caso, como deviam.
- **c08, rodada 2 do G1.** `contar_prazo` com a data e os dias certos e o `tipo` "outro". A data da resposta está certa. É a mesma severidade da régua que a 3.6 registrou.
- **c01, rodada 3 do G1.** A resposta diz "vencido desde 2026-12-11", conta feita de cabeça. A data está certa; a origem, não.
- **c11, rodada 3 do M2.** Cita `cdc-art-040-p02`, que nenhuma ferramenta devolveu naquela execução.

**O que explica os dois acertos de diferença.** Fora do c07, o G1 tem quatro reprovações (c10 duas vezes, c08 e c01) e o M2 tem duas (c10 e c11). Todas nascem no que o modelo escreveu: a consulta, o `tipo`, uma data, uma citação. Nenhuma vem de parada por teto nem de erro de ferramenta. O corpo da chamada tem o mesmo conteúdo nas duas versões. A leitura mais simples é variação do modelo, e M contra M2 dá uma ideia dela: com o laço à mão nas duas, os casos c09, c10 e c11 também mudaram de resultado. É leitura, não prova.

## O que a aula não pode afirmar

- **Que o laço à mão acerta mais, ou que as duas versões são equivalentes.** São 13 casos e 3 rodadas. "Não piorou" é o resultado de uma regra com margem de 3 execuções, e não uma prova de igualdade.
- **Que o grafo piora o c10.** São 2 de 3 contra 1 de 3, com o mesmo erro nas duas versões.
- **Que a biblioteca custa 2,2% a mais.** O corpo tem o mesmo conteúdo; o que varia é quantas chamadas e quanto texto o modelo decidiu fazer.
- **Que a verificação e a regressão confirmam a igualdade.** O G1 rodou contra gravações de outro dia, sem M2 ao lado, em 8 casos cada. No c21, a rodada que falha nem é a mesma.
- **Que o q14 é defeito do agente.** M e G1 escalam nas 3 rodadas, e se ele deve escalar é uma dúvida aberta do gabarito desde a 3.6.
- **Que o LangGraph é mais lento, sem qualificar.** O tempo fora do modelo e da busca é maior no G1, mas são milissegundos perto de segundos de modelo. Foi medido numa máquina só, e o G1 monta e compila o grafo a cada requisição.
- **Que as novas tentativas funcionaram na API real.** Não houve queda; elas só foram exercitadas com o servidor local.
- **Que a pausa foi medida com o modelo.** Ela rodou só com respostas gravadas.

Linhas de código mantidas pela equipe: `[X]`, não medido.
