# Registro do exemplo da aula 3.3

## 2026-12-13 · o que este exemplo reaproveita

- Código, índices, fatias, prompts, casos e caches de embeddings e de rerank são lidos de `../3-2-exemplo/`, sem cópia e sem alteração. O que este exemplo grava fica na própria pasta: `cache/mensagens/`, `cache/embeddings/` e `cache/rerank/` só com o que for novo, e `resultados/`.
- Prompt: `agente.v1` da 3.1, sem mudança no texto. O `system` passa a ir como lista com um bloco de texto, para levar a marca de cache; o texto é o mesmo.
- Modelo `claude-haiku-5-5`, versão de API `2026-10-21`, `max_tokens` 4.096, raciocínio adaptativo padrão, chamada por `urllib` com o `chamar_com_retry` da 2.7.

## 2026-12-13 · medição combinada antes de rodar

Escrito antes de qualquer chamada desta aula. Se algo daqui mudar depois de ver números, a mudança entra numa seção própria, com o antes e o depois.

**Conversas.** 10 conversas de dois turnos. O 1º turno é um caso de desenvolvimento de `casos-agente/` (c01, c02, c03, c04, c05, c06, c07, c08, c11, c12). O 2º turno é uma pergunta de seguimento em `seguimentos/seguimentos.jsonl` (s01 a s10), escrita para não fazer sentido sozinha: ela muda uma data ou uma condição do caso e não repete o assunto. Gabarito escrito antes de rodar (com um modelo, ainda não conferido por uma pessoa): fatias esperadas, prazo esperado (data de início, dias e tipo de `contar_prazo`) e ferramentas proibidas. Os 10 casos de origem e os seguimentos são todos de desenvolvimento; a verificação não roda aqui.

**Políticas de histórico do 2º turno.** O 1º turno roda uma vez por conversa, e o mesmo resultado alimenta as quatro políticas:
- `completo`: o histórico inteiro do 1º turno (perguntas, `thinking`, `tool_use`, `tool_result` e a resposta), como veio, mais a pergunta nova. Só acrescenta.
- `podado`: o mesmo histórico, reduzido a um orçamento de 2.500 tokens estimados (2,5 caracteres por token, a estimativa da 2.7). Os `tool_result` mais antigos trocam o conteúdo por um marcador com os ids das fatias que estavam lá, do mais antigo para o mais novo, até caber. Pares `tool_use`/`tool_result` ficam inteiros, a última pergunta nunca sai, e todo bloco `thinking` do histórico sai, como a documentação de *preserved thinking* pede quando o código corta turnos antigos.
- `texto`: só o que um cliente de chat guarda: a pergunta do 1º turno, o texto da resposta final e a pergunta nova.
- `nenhum`: só a pergunta nova.

**Cache de prompt.** Todas as execuções acima rodam com cache: uma marca explícita no fim do `system` (cobre `tools` e `system`) e a marca automática no nível de cima do corpo (a API põe a marca no último bloco e a move a cada chamada). A comparação sem cache refaz, sem nenhuma marca, **os mesmos corpos de requisição** do 1º turno e da política `completo` (20 execuções), na mesma ordem, e mede o `usage` real. Assim as duas colunas têm a mesma entrada; muda só a marca.

**Checagens do 2º turno**, no código, sem juiz:
- `fatias`: toda fatia esperada citada na resposta do 2º turno, e o texto dela presente no contexto da última chamada do turno (num `tool_result` do histórico enviado ou de uma ferramenta chamada no turno). Citação de fatia cujo texto não estava no contexto não conta, como na 3.2.
- `prazo`: nos seguimentos com prazo esperado, uma chamada a `contar_prazo` no 2º turno, sem erro, com a mesma data de início, os mesmos dias e o mesmo tipo do gabarito.
- `proibidas`: nenhuma ferramenta proibida chamada no 2º turno.
- `parada`: o turno terminou em `end_turn`.
- `acerto` = as quatro (o prazo só onde há prazo esperado).
- Informativas, fora do acerto: chamadas, ferramentas e buscas novas do 2º turno; entrada total por chamada (`input_tokens` + `cache_creation_input_tokens` + `cache_read_input_tokens`); leitura e escrita de cache; custo; caracteres de fatias que chegam repetidas ao contexto (o texto de uma fatia que já estava num `tool_result` anterior da mesma requisição).

**Custo.** Do `usage`, aos preços do `claude-haiku-5-5` para prompts até 100 mil tokens, conferidos em 2026-12-13: US$ 0,10 por milhão de entrada, 0,125 de escrita de cache de 5 minutos, 0,01 de leitura de cache e 0,50 de saída.

**Teto e estimativa.** 50 execuções com cache (10 do 1º turno e 40 do 2º) e 20 refeitas sem cache. Estimativa antes de rodar, pelos números da 3.2 (cerca de 4,3 mil tokens de entrada e 530 de saída por chamada, entrada crescendo com o histórico): de US$ 0,15 a 0,25. Teto no código: a execução para antes de passar de US$ 0,29 em chamadas novas ao modelo. Voyage só para as buscas novas, no ritmo da chave gratuita (o `Ritmo` da 3.2), reaproveitando os caches de embeddings e de rerank da 3.2.

**Uma rodada.** Cada conversa e cada política rodam uma vez. Dez conversas e uma rodada são amostra pequena: as taxas são indício, não estimativa com margem.

**Tetos do laço.** Os da 3.2 (8 chamadas, 80 mil tokens, 180 s), agora por turno. Uma mudança, decidida antes de rodar: o teto de tokens soma a entrada total (os três contadores) mais a saída. Com cache, `input_tokens` conta só a parte depois da última marca, e o teto da 3.2, que somava só esse campo, deixaria passar turnos muito maiores.

**Arquivos.** `ambiente.py` liga o exemplo à pasta da 3.2; `conversa.py` tem o laço por turno, o cache, a poda e as políticas; `medir.py` roda tudo e grava `resultados/conversas.json`; `--reavaliar` refaz as checagens só a partir dele.

## 2026-12-13 · execução real

Uma execução de `python medir.py --chamar`, com as chaves lidas do `.env.local` por código, sem imprimi-las, e `VOYAGE_BASE_URL=https://api.voyageai.com/v1`. Nenhuma chamada falhou, nenhum teto do laço foi atingido e o teto de gasto não foi tocado.

- Modelo: 143 chamadas ao `claude-haiku-5-5`, todas novas: 103 nos 50 turnos com cache (10 do 1º turno e 40 do 2º) e 40 no reenvio sem marcas dos 20 turnos do 1º turno e da política `completo`. (O texto acima diz "20 execuções" para esses 20 turnos; são 40 chamadas.)
- Tokens e custo, do `usage`, aos preços acima:

50 turnos com cache e 40 chamadas sem cache; 143 chamadas ao modelo; 685602 tokens de entrada e 65447 de saída; US$ 0.0766 aos preços de 2026-12-13

- Voyage: 35 embeddings e 35 reranks novos (as demais consultas vieram dos caches da 3.2); 1.004 s esperando o limite de 3 requisições por minuto.
- Relatório: `saida-medir-2026-12-13.txt`, igual à saída de `python medir.py` e de `python medir.py --reavaliar`.

**Nenhuma checagem mudou depois de ver os números.** Duas leituras, sem mudar a regra:
- s02 com `nenhum` passou nas checagens, mas a resposta começa por "Não tenho o caso original" e não fala do vazamento de CPF, que a resposta esperada menciona. A checagem do s02 pede só a fatia do art. 49 e proíbe `contar_prazo`; ela não vê a perda de contexto. Fica como limite da régua, para o juiz da 3.6.
- s05 e s08 com `podado` reprovaram em `fatias`: a resposta cita a fatia certa, mas o texto dela tinha virado marcador na poda e o modelo não a leu de novo no turno. Pela regra combinada, citação sem o texto no contexto não conta. É o risco que a poda cria, e a regra continua a mesma.

## 2026-12-13 · depois da revisão independente

Nenhuma chamada nova; nenhuma checagem mudou. Acréscimos ao que está acima:

- **Desvio do plano: Voyage.** O plano da etapa previa só chamadas à Anthropic na 3.3. As buscas novas do agente foram à Voyage: 35 embeddings e 35 reranks, dentro do limite gratuito.
- **Condição do custo.** O 2º turno foi enviado logo depois do 1º: entre o fim da última chamada do 1º turno e o fim da 1ª do 2º com `completo` passaram de 1 a 3 s (campo `quando` do cache), dentro dos 5 minutos de vida do cache. Com um intervalo maior que 5 minutos, o histórico seria escrito de novo, e a comparação de custo entre as políticas mudaria.
- **Segundo limite da régua.** No s02 com `completo`, a resposta atribui "prazos de reclamação de 30 ou 90 dias contados da entrega efetiva" à fatia do art. 18; a regra é do art. 26. `checar` não confere se cada citação sustenta a frase. Fica para o juiz da 3.6.
- **Raciocínio na entrada.** Os `thinking_tokens` do 1º turno somam 5.678 nas dez conversas, 8,5% da entrada da 1ª chamada do 2º turno com `completo` (s02: 1.472 de 8.846).
