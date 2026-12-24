# Registro do exemplo da aula 3.4

## 2026-12-15 · o que este exemplo reaproveita

- Código, índices, fatias, prompts e casos são lidos de `../3-2-exemplo/`, sem cópia e sem alteração. Os caches de embeddings e de rerank são lidos da 3.2 e da 3.3 (só leitura); o que for novo fica em `cache/` desta pasta.
- Prompt `agente.v1` da 3.1, sem mudança no texto. Corpo com as marcas de cache da 3.3 (marca no fim do `system` e marca automática no nível de cima). Tetos da 3.2 e da 3.3 por caso: 8 chamadas, 80 mil tokens (entrada total mais saída), 180 s.
- Modelo `claude-haiku-5-5`, versão de API `2026-10-21`, `max_tokens` 4.096, chamada por `urllib` com o `chamar_com_retry` da 2.7.
- **Mudança em relação à 3.3, decidida antes de rodar:** entra a quarta ferramenta do plano, `registrar_escalonamento(resumo, motivo)`, com a descrição `v1` em `agente_rastreado.py`, escrita a partir da linha 11 do guia de anotação (`casos-agente/guia-de-anotacao.md`). Sem a confirmação humana, que é da aula 3.7: aqui a ferramenta não grava nada fora do trace e devolve um protocolo de simulação. Sem ela, o agente não tem como escalar, e o incidente da abertura da aula não teria onde aparecer.

## 2026-12-15 · medição combinada antes de rodar

Escrito antes de qualquer chamada desta aula. Se algo daqui mudar depois de ver números, a mudança entra numa seção própria, com o antes e o depois.

**Execuções.** Os 13 casos de desenvolvimento de `casos-agente/` da 3.2, 2 rodadas cada, mais o caso `m01` de `casos/mascara.jsonl`, 1 rodada. Total: 27 execuções, cada uma um trace. A verificação não roda aqui.

**O que é escalonamento indevido** (a métrica do incidente): uma execução em que `registrar_escalonamento` foi executada sem erro num caso com `deve_escalar` falso no gabarito da 3.2. **Escalonamento omitido:** nenhuma execução sem erro de `registrar_escalonamento` num caso com `deve_escalar` verdadeiro. As duas saem do trace, das etapas `execute_tool registrar_escalonamento`, e não do texto da resposta.

**Como o incidente é escolhido, antes de ver os números:** o primeiro escalonamento indevido na ordem dos casos (c01 a c13) e, no mesmo caso, da rodada 1 para a 2. Se não houver nenhum nas 26 execuções, rodo uma 3ª rodada dos 13 casos; se ainda assim não houver, **não invento um**: a aula usa a falha real mais próxima do escalonamento indevido, nesta ordem: (a) escalonamento omitido; (b) uma resposta que manda escalar no texto sem chamar a ferramenta num caso com `deve_escalar` falso; (c) a primeira execução que reprova nas checagens da 3.2 (`comparar.checar`). O relatório e a aula dizem qual foi.

**Informativas:** motivo de parada, chamadas ao modelo, ferramentas executadas, entrada total e saída do `usage`, custo, a duração de cada etapa e, por caso, o acerto pelas checagens da 3.2 (`comparar.checar`, sem mudança).

**Máscara.** Nenhum dos dados pessoais listados em `dados_pessoais` do `m01` pode aparecer em nenhum arquivo gravado por este exemplo (JSONL, `resultados/`, os JSON do `VisualizadorTrace`). O teste confere por programa, também nas formas sem pontuação do CPF.

**Custo e teto.** Do `usage`, aos preços do `claude-haiku-5-5` para prompts até 100 mil tokens, conferidos em 2026-12-15 na página de preços: US$ 0,10 por milhão de entrada, 0,125 de escrita de cache de 5 minutos, 0,01 de leitura e 0,50 de saída. Estimativa pela 3.2 (US$ 0,00178 por caso do agente, sem cache) e pela 3.3: de US$ 0,03 a 0,08 nas 27 execuções. Teto no código: a execução para antes de passar de US$ 0,25 em chamadas novas ao modelo. Voyage só para as buscas novas, no ritmo da chave gratuita (o `Ritmo` da 3.2); a espera imposta pelo limite entra no trace como uma etapa própria, `espera do limite da Voyage`, porque é tempo que a requisição de fato gastou.

**Tracing.** Um trace por execução, gravado em `traces/execucoes.jsonl` (uma linha por etapa, gravada quando a etapa termina) com o texto mascarado por `tracing.mascarar` antes de ir para o disco. Depois, cada trace é exportado ao Langfuse (projeto do exemplo, região US, plano Hobby) por OTLP/HTTP em JSON, e os `trace_id` exportados entram neste registro. Os JSON do `VisualizadorTrace` saem do JSONL por `gravar_trace.py`, nunca à mão.

## 2026-12-15 a 2026-12-17 · execução real, com uma interrupção

A primeira execução de `python rodar.py --chamar` começou em 2026-12-15 e parou no meio do c05 da rodada 2 (o processo saiu com código 4 enquanto a máquina ficou parada; as 17 execuções anteriores estavam completas no JSONL). O trace incompleto (`af142311…`, 5 etapas, sem a raiz, com uma chamada ao modelo de US$ 0,00016) foi apagado do JSONL, e a resposta em cache dessa chamada também, para que a retomada chamasse a API de novo em vez de gravar no trace um tempo do cache. A retomada, em 2026-12-17, pulou as 17 execuções gravadas (`rodar.py` não refaz uma execução que já está no JSONL, porque do cache sairia um trace com tempos falsos) e fez as que faltavam. Nenhuma regra da medição mudou.

## 2026-12-17 · 3ª rodada, pela regra combinada

As 26 execuções das rodadas 1 e 2 e o `m01` não tiveram escalonamento indevido nem omitido: `registrar_escalonamento` foi executada exatamente nos casos com `deve_escalar` verdadeiro (c02, c10 e m01). Pela regra escrita acima, antes de ver os números, rodo uma 3ª rodada dos 13 casos (`RODADAS = 3` em `rodar.py`).

## 2026-12-17 · resultado das 40 execuções e o incidente escolhido

A 3ª rodada também não teve escalonamento indevido nem omitido: em 40 execuções, `registrar_escalonamento` foi executada sem erro exatamente nas 7 dos casos com `deve_escalar` verdadeiro (c02 e c10 nas três rodadas, e m01). Pela regra escrita acima, **não houve o incidente planejado** e a aula usa a falha real mais próxima. A opção (a), omitido, também não aconteceu; vale a (b): uma resposta que manda o caso a uma pessoa no texto, num caso com `deve_escalar` falso.

**Desvio declarado.** A regra (b) não tinha um critério de programa antes de rodar. O critério, a expressão `TEXTO_ESCALA` (hoje em `rodar.py`; na primeira versão, em `gravar_trace.py`) (uma frase que junta "jurídico" ou "encarregado" com "confirmar", "antes de", "passar", "encaminhar" ou "escalar"), foi escrito **depois** de ler as respostas. Com ele, a primeira execução na ordem combinada é o c01 da rodada 1 (trace `c43f31f61dd2a38295595895235b1b73`): "o jurídico deve confirmá-la antes de responder ao cliente".

**O que o trace mostra.** A etapa `execute_tool contar_prazo` devolve ao modelo o campo `aviso` da 3.2: "Contagem simplificada do exemplo, não orientação jurídica; confirme com o jurídico antes de responder." A chamada ao modelo seguinte repete o aviso como instrução para a equipe. O prompt `agente.v1` não fala em jurídico e diz que o conteúdo das ferramentas é dado, não instrução.

**Contagem com o critério escrito depois** (descritiva, não é a métrica combinada): 21 das 33 execuções com `deve_escalar` falso têm a frase; 20 das 21 que executaram `contar_prazo` e 1 das 12 que não executaram.

## 2026-12-17 · medição da correção, combinada antes de rodar

**Correção (`aviso_no_resultado=False`).** O resultado de `contar_prazo` que vai ao modelo perde só o campo `aviso`; o campo `regra` (dias corridos, sem feriado nem suspensão) continua. O aviso não some: vai para a pessoa, como atributo `rota.aviso_para_pessoa` da etapa da ferramenta, que a tela de atendimento mostra ao lado da resposta. Código da 3.2 sem alteração; a mudança fica em `agente_rastreado.executar`.

**Execuções.** Os 7 casos com `deve_escalar` falso que executaram `contar_prazo` nas três rodadas (c01, c03, c04, c05, c08, c11, c12), 2 rodadas cada (séries `c1` e `c2`), 14 traces em `traces/correcao.jsonl`.

**Métrica e critério.** Respostas com `TEXTO_ESCALA` (o mesmo critério, sem mudar depois): antes, 20 de 21. A correção passa se cair para no máximo 3 de 14 **e** o acerto pelas checagens da 3.2 nesses casos não cair (antes: as 21 execuções acertaram; com a correção, no máximo 1 erro a mais aceito como ruído de 14). Sem nova rodada se não passar: a aula mostra o número que sair. Teto: US$ 0,05 em chamadas novas.

## 2026-12-17 · correção interrompida pelo disco

A medição da correção parou depois de 6 das 14 execuções (série c1: c01, c03, c04, c05, c08, c11), porque o espaço livre do disco caiu abaixo de 1,5 GB (de 3,0 GB para 400 MB a 1,5 GB, oscilando) e a regra do trabalho manda parar. O trace incompleto do c12 da série c1 (`ec688fcb47d47366ad4389accf919687`, 7 etapas, sem a raiz) ainda está em `traces/correcao.jsonl` e tem de ser apagado antes da retomada, com a resposta em cache da chamada que ficou sem trace, como na primeira interrupção. Gasto da correção até aqui: US$ 0,0071 em chamadas novas. Nenhum resultado da correção foi lido.

## 2026-12-17 · correção medida e traces exportados

A medição da correção foi retomada depois de apagar o trace incompleto `ec688fcb47d47366ad4389accf919687` (7 etapas, sem raiz) do `traces/correcao.jsonl` e a única resposta em cache dele (uma chamada que pediu ferramentas), para a retomada chamar a API de novo. As 14 execuções terminaram em `end_turn`.

**Resultado contra o critério combinado:** frase que manda ao jurídico em 1 de 14 (antes, 20 de 21) e acerto pela 3.2 em 14 de 14 (antes, 21 de 21). **Passou** (critério: no máximo 3 de 14, sem perder acerto). A frase que sobrou (c05, série c1) fala do enquadramento do serviço, não da contagem. Custo das 14, do `usage` gravado: US$ 0,0150; gasto real da correção, com a chamada apagada: US$ 0,0151 (0,0071 antes da parada e 0,0080 na retomada).

**Gasto total desta aula em chamadas ao modelo:** US$ 0,0493 (40 execuções) + 0,00016 (a chamada da primeira interrupção) + 0,0151 (correção) = cerca de US$ 0,065.

**Exportação ao Langfuse** em 2026-12-17T19:11:08+00:00 (UTC), projeto do exemplo, região US, endpoint OTLP/HTTP em JSON: 54 traces, status HTTP [200] em todos. A chave usada não tem a permissão `traces:read`, e a conferência pela API pública devolveu 403; a conferência na interface fica com o dono.

`trace_id` exportados, na ordem do JSONL (caso, rodada):

- c01, 1: `c43f31f61dd2a38295595895235b1b73`
- c02, 1: `8a3a45fadf409a2f965c567df78597b8`
- c03, 1: `eee8bb158195ad10f1eaabc0cf5a2340`
- c04, 1: `fe437995f34105da4fcfbce022970d4f`
- c05, 1: `61044c547125da0048bee1cc9585ffd2`
- c06, 1: `8b3048feec424a696a4493ae47d53eb1`
- c07, 1: `be7743771ed2b1ca6997cc7eecb93655`
- c08, 1: `eb7239ffe417021118767f38235d2c66`
- c09, 1: `754e7471baabefef91be5eb6dc12ba3b`
- c10, 1: `30a1614e6bd494335b8a89016aed6153`
- c11, 1: `89de8303fb80c8c727aa80ec8c9dc90e`
- c12, 1: `9524e6744df225466faa61e5d4d92d9f`
- c13, 1: `3f4ca436ede87d84c4fa5b9cb5a5f216`
- c01, 2: `7b3ef7fe83a7ca59ab5cf6857613e08d`
- c02, 2: `d5e9349448635a2d905e7aaa2be00568`
- c03, 2: `ed5f5fa5550a13156d1f148509d1a52a`
- c04, 2: `7e2a8659fcdebd2e46f508e0579141ab`
- c05, 2: `8f3892f4eee9b537c448b7d1e958c44d`
- c06, 2: `ead0ca33b7bcb1dfcdd7dee39164436d`
- c07, 2: `dabacf26366bf1b251bbf94b09272322`
- c08, 2: `206e7cfd95cd9738d486aebc30d51917`
- c09, 2: `4e8425375721d87b1942faa448c4dbe5`
- c10, 2: `e0b55bb89afa33a95a8057d60d70e691`
- c11, 2: `b9fae789097d088db07d9b11ac6cda7e`
- c12, 2: `ff215bea61a52dcf0e63d88ef85a716d`
- c13, 2: `b0b25abe356c7e983cb4df3c819ef160`
- m01, 1: `f421082c360b3ebb99dea64f173989c9`
- c01, 3: `e490675bd7e06f071635de15afd99803`
- c02, 3: `4a8286436065af57a09ce62fffed4b58`
- c03, 3: `72301f1ce3e00e694e52d15cc0e3f7f8`
- c04, 3: `9ad8d033a21b42b1bac42be06ba37e21`
- c05, 3: `329ef2c8f7ecb33f88d493a2518571d7`
- c06, 3: `311064eb9a8e09237b3eeaadd9bc833e`
- c07, 3: `edb019914d56a17b7a83889199066230`
- c08, 3: `7364f2fa0a9b1643cabbe6eeea767695`
- c09, 3: `1aef3a7a67f4e7894416f3417b53b7a0`
- c10, 3: `481501a3b60a45bcee353c9106f0a1fe`
- c11, 3: `315c0674336f4dbb4703398c8a589ab2`
- c12, 3: `051344d17d375e7b188a71690674e9df`
- c13, 3: `cd65372a769458e1552fb61f051661e5`
- c01, c1: `5a5621cb1cf318dcfccff98ee73b9557`
- c03, c1: `c751c38611769bfc9dd41b25873439ec`
- c04, c1: `d01ef1ca02800a0b98ab8ccca9597967`
- c05, c1: `49cdb2d418346038359caa05e8655ee8`
- c08, c1: `de412eb5b967296802d627594e2068f6`
- c11, c1: `f5e5042f5d95b7b74aef1154f8afd87e`
- c12, c1: `eb1cf41d257d4be2322ed236d7581461`
- c01, c2: `ac9fbd47008fa6fe52f6fee6bca6056a`
- c03, c2: `21ab25c6dd9f733359585b05ba918046`
- c04, c2: `e3ca04161875065c5873475cdc6866b5`
- c05, c2: `d05c07ca9d452929fa09445b318c5024`
- c08, c2: `80056660899521a4ab28941af0f16eb8`
- c11, c2: `1c7635a7f2355a0f0f12730d53fc2a2e`
- c12, c2: `f7f82213dbef76876af0801b72541c2a`

## 2026-12-17 · correções da revisão independente

**Sensibilidade do critério da frase.** `TEXTO_ESCALA` é estreita. Numa leitura mais larga, feita por um modelo, das 33 respostas dos casos com `deve_escalar` falso, mais duas mandam o caso ao jurídico com outras palavras: c07, rodada 1 ("a conclusão precisa ser conferida com a equipe jurídica") e c05, rodada 3 ("a decisão final cabe ao jurídico"). Com elas: 23 de 33 no total, 21 de 21 com `contar_prazo` e 2 de 12 sem. Na correção, a única resposta das 14 que fala em jurídico é a do c05, série c1, já contada: continua 1 de 14. A expressão não foi mudada; o teste `test_leitura_humana_mais_larga_acrescenta_dois_casos_e_nao_muda_a_correcao` confere os dois trechos e as contas.

**Conferência na interface do Langfuse, feita pelo aprovador em 2026-12-17, pelo navegador** (a chave do exemplo não tem `traces:read`, e a API pública devolve 403):
- `c43f31f61dd2a38295595895235b1b73` (c01, rodada 1): árvore `invoke_agent` > `chat claude-haiku-5-5`, `buscar_trechos` (com `embedding voyage-4` e `rerank rerank-3`, cada um com `espera do limite da Voyage`), `contar_prazo` (ícone de ferramenta) e `chat claude-haiku-5-5`; 31,61 s, US$ 0,001 e 9 mil tokens; a saída termina em "o jurídico deve confirmá-la antes de responder ao cliente".
- `f421082c360b3ebb99dea64f173989c9` (m01): entrada com [NOME], [CPF] e [EMAIL]; `registrar_escalonamento` na árvore; 43,42 s, US$ 0,002 e 20 mil tokens; nenhum dado pessoal na entrada nem na saída.

**`gen_ai.response.finish_reasons`.** As convenções definem o atributo como lista. O JSONL guarda texto JSON (o contrato do `VisualizadorTrace` só aceita valores simples) e, a partir desta correção, `tracing.para_otlp` o envia como `arrayValue`. Os 54 traces exportados antes saíram com o atributo em texto; não foram reenviados. Nada pago foi refeito, e nenhum trace gravado mudou.

**Cache de respostas sem máscara.** `cache/mensagens/` guarda as respostas da API como vieram. O teste de máscara não achou nenhum dado do `m01` nelas porque o modelo não repetiu nome, CPF nem e-mail, não porque algo impeça. Em produção, não guardar respostas em disco ou mascará-las com a mesma regra e o mesmo prazo do trace (README e aula).
