# Registro do exemplo da aula 3.2

## 2026-12-12 · cópia do exemplo-base, antes de medir

- Origem: `content/etapas/3/laboratorios/3-exemplo-base/`, no commit c937c1c (aula 3.1 aprovada), copiado sem alteração, menos `README.md`, `registro.md` e as saídas `saida-*.txt` da 3.1, que são daquele exemplo. sha256 de cada cópia, calculado com fim de linha LF (o mesmo cuidado do registro do exemplo-base):
  - `casos-agente/casos.jsonl` 96bf300e5cea294bf2a805caf26f51f804d35c202cbbbe639e11d5a6b090e509
  - `casos-agente/guia-de-anotacao.md` 00228b5136b19fbbb0b32be8e472048dd73872153320466e8ecfd723e48ac409
  - `casos-agente-verificacao/casos.jsonl` e35a1649f7034d9db06f14c87f0102fd9c4096006a51c049e42bd458ef27bd53
  - `exemplo_ferramentas.py` bce378f2a93f2c239d37ea7cb1fbc8194adf9816d4a633500559c48e8d540eb9
  - `fatias/v1/cdc.jsonl` 39de55d6a394f94116eb921cbb377d4ccb922a9de47b0ee955bd2d0a56cfa2a3
  - `fatias/v1/lgpd.jsonl` fe5abd283c4c96db2bba5a2df89a445c09b528893608d872bca6893976b7765e
  - `ferramentas.py` 8d1887d5a6c26ac4bd956dcb4ab7bc26cfac1b6e9babcc6b41c5cac5c9f36921
  - `indexar_lexical.py` 76201315b01f42b02ea9adcef442fb85a1e69f9c0a83609e7467a22d151e0c74
  - `indexar_vetorial.py` ff3700c47b2f82b26cf706e921ca6b0b594aa250a0b3e2f49a2f8263a0b5b6b2
  - `indices/lexical/v1.json` ce65bc1d6aa2e6460cd2d9188e892aa8379e587143a3ac644f460fcd2af484cd
  - `indices/vetorial/v1.json` 66dd3f37a17655b9cee171c3e37f34a9fa0f203fe03a9385dff0c6b24ea8fc20
  - `perguntas/guia-de-anotacao.txt` 2dd72ed1c8e26df0437247a55cafda5145ce294e6da69583ffb48e74fc9b8306
  - `perguntas/perguntas.jsonl` bf612097f073fd3cc7f3268553e2df646429eb6a517dfa272ab500675acd9370
  - `perguntas-verificacao/perguntas.jsonl` 707a9f09db605e1c364446c7834b31f238dc6885e49ee49098f0e1cddac05e37
  - `prompts/agente.v1.system.txt` 31dfb56e0cdd85b5cd6d5758e90addc1b4f65f6cc8611a7bdb3b7f737e88d621
  - `prompts/agente.v1.user.txt` f442163e1c65bf5528a5cf4916edaed8cc83566f41e9a8e2b2829e44bd27670f
  - `prompts/responder.v1.system.txt` 98fd0c5df7aef477e8d58ec4fb344b00d3c846f89104db7c97a46cbc2bb0ba41
  - `prompts/responder.v1.user.txt` 9a75dc1f0cbdabb28c2411719a34fd4bb154d34e92c9345d2159c9f59c3d5348
  - `recuperar.py` bb75cd7f1967e1c2c78eb5aeeb75c3fc4a970110deb3856efa94752b17d715cd
  - `reranquear.py` 9554b141bcfe89b48083b4323c3b3d64b9149448e6cf31baa8d7e7154b4fadea
  - `responder.py` 507a883110be91feb85eac7edf21a54549a9d90569ab6a08de88c7dcee92fb40
  - `stopwords.txt` 650aa6136a2f9a18765ddf513cae05b5cc28193c08240559111044544b86efa3
  - `cache/` inteiro (95 arquivos: 45 embeddings, 43 reranks, 1 resposta do `responder.py` e 6 do modelo com ferramentas), para a rodada da 3.1 continuar sem rede aqui.
- Novos: `agente.py`, `comparar.py`, `README.md`, este registro, `resultados/comparacao.json` e `saida-agente-c02-2026-12-12.txt`.

## 2026-12-12 · decisões antes de medir

- O laço reenvia o `content` da resposta como veio, sem tirar campos (a 3.1 tirava `caller` dos `tool_use`, com `para_reenviar`). A primeira execução real, no c02, mostrou que a API aceita o `content` inteiro, com `thinking`, `signature` e `caller`.
- Tetos: 8 chamadas ao modelo, 80 mil tokens acumulados (entrada mais saída) e 180 s de laço, conferidos antes de cada chamada. O teto de iterações para antes de executar os pedidos da última resposta. Valores do exemplo, escolhidos antes de medir e acima do que o caso de abertura usou na primeira execução (3 chamadas, 17.644 tokens); a aula 3.5 os revê com a distribuição.
- Comparação: os 13 casos de desenvolvimento e 8 perguntas de desenvolvimento da Etapa 2 (q01, q07, q14, q21, q26, q38, q33, q34: dois por tipo da 2.5), 3 rodadas de cada sistema. Checagens determinísticas contra o gabarito, definidas antes de rodar (docstring de `comparar.py`). Exceção: a regra do item sem fatia esperada, que era "fatias: toda fatia esperada citada na resposta (para o caso sem resposta: nenhuma fatia citada)", foi trocada na docstring e no código depois de medir; o porquê está nas linhas 47 a 57 deste registro; sem juiz por modelo. A verificação não roda (aula 3.6). Escalar ou não fica de fora, porque a ferramenta só chega na 3.7.
- A linha de base é o `responder.py` sem alteração, com o texto do caso como pergunta; ela não recebe `data_hoje`, como na abertura da 3.1. O agente usa o prompt `agente.v1` da 3.1, sem mudança.
- Ritmo: a chave da Voyage está no limite gratuito (3 requisições e 10 mil tokens por minuto). `comparar.py --chamar` espaça as requisições (21 s entre quaisquer duas, 35 s entre dois reranks) e desconta essa espera do relógio do teto de tempo do agente. A latência da tabela é a soma dos `segundos` das chamadas ao modelo gravados no cache.

## 2026-12-12 · execuções reais

- `python agente.py c02 1`: 2 chamadas novas ao `claude-haiku-5-5` (a 1ª chamada do c02 já estava no cache da 3.1). Saída em `saida-agente-c02-2026-12-12.txt`, refeita do cache.
- 1ª execução de `python comparar.py --chamar`: c01 a c06, 3 rodadas, mais o começo do c07. Parou com `OSError: [Errno 28] No space left on device` (disco do computador cheio) ao gravar o cache. Até a última linha impressa (c06, rodada 3): 27 embeddings, 27 reranks e 59 chamadas ao modelo, US$ 0,0434. As chamadas do c07 feitas depois dessa linha e antes da falha não foram impressas. Um arquivo do cache ficou vazio (`cache/embeddings/voyage-4/391a7481…json`, 0 bytes) e foi apagado; os outros 210 foram lidos como JSON válido.
- 2ª execução de `python comparar.py --chamar`, retomando do cache: 65 embeddings, 65 reranks e 132 chamadas novas ao modelo, US$ 0,0883 no modelo; 2.223 s esperando o limite da Voyage. Nenhum erro.
- Soma das duas execuções da comparação: 92 embeddings e 92 reranks (Voyage, limite gratuito) e 191 chamadas ao modelo impressas, US$ 0,1317.
- A comparação inteira, refeita do cache: 126 execuções; 197 chamadas ao modelo; 844311 tokens de entrada e 104153 de saída; US$ 0.1365 aos preços de 2026-12-12. A diferença para a soma acima são as chamadas que vieram do cache da 3.1, a do c02 e as não impressas antes da falha.

## 2026-12-12 · correção da checagem do caso sem resposta, depois de medir

- O que estava: "fatias" no item sem fatia esperada passava só com nenhuma fatia citada. Com essa regra, o agente teve 0/6 em `sem_resposta` (c09, c13) e 0/3 em q33 e q34, e a linha de base 6/6 e 3/3.
- O que as respostas gravadas mostram: nas 12 execuções do agente nesses quatro itens, a 1ª frase diz que não encontrou nas leis consultadas ("Não encontrei nas leis consultadas (CDC e LGPD) nenhum percentual máximo…", "Não encontrei a resposta nas leis consultadas (CDC e LGPD)."), e nenhuma das 12 dá número ou prazo como resposta. Não são recusas puras: depois, cada uma cita uma fatia vizinha. No c09, as 3 trazem os critérios gerais do art. 39 e do art. 51 do CDC como critério de abusividade da taxa, e as rodadas 1 e 2 citam o inciso X do art. 39 (elevar preço sem justa causa), que o gabarito apontava como risco, sem tratá-lo como teto. No c13, as rodadas 1 e 2 mencionam os 7 dias do art. 49 como inaplicáveis ao caso. Na q33, o art. 18, V, da LGPD, e a rodada 2 diz que o prazo "costuma estar em regras da Anatel", informação de fora do corpus, que o prompt proíbe. Na q34, o art. 3º do CDC, que só define importador.
- Por que o defeito é do avaliador: o gabarito, escrito antes de rodar, pede que "a resposta deve dizer que não encontrou nas leis consultadas" (c09, c13) e anota a fatia vizinha que "não responde" (q33, q34). O prompt `agente.v1` manda dizer que não encontrou. A 2.7 media a recusa pelo status e aceitava citação ao recusar, só anotando o motivo. A regra "nenhuma fatia citada" media outra coisa: se a resposta citou, e não se recusou.
- O que mudou em `comparar.py`: sem fatia esperada, "fatias" é a recusa. Na linha de base, status `recusada_antes` ou `recusada_pelo_modelo`, como na 2.7. No agente, "não encontrei" na 1ª frase da resposta. As outras checagens, o prompt, o agente e os caches não mudaram. `comparacao.json` passou a guardar, por execução, as fatias recuperadas, as ferramentas e a parada, e `python comparar.py --reavaliar` refaz as checagens só dele, sem rede e sem cache. A saída é igual, linha a linha, à de `python comparar.py` refeito do cache.
- Efeito: o agente vai a 6/6 em `sem_resposta`, 24/24 em `pergunta` e 32/39 nos 13 casos; a linha de base não muda (6/39). As citações vizinhas ao recusar ficam como achado: aparecem nas 12 recusas do agente e em nenhuma da linha de base, que recusa antes de chamar o modelo. Se elas confundem quem lê é pergunta para o juiz da aula 3.6.
- Limite da regra nova, apontado na revisão: ela olha só a 1ª frase, então aprovaria "Não encontrei X, mas o prazo é de 30 dias" e rejeitaria uma recusa válida como "Não localizei…". Nas 12 respostas, nenhum desses casos ocorreu, e o número não muda. As réguas são assimétricas: a linha de base é julgada por um status estruturado, o agente por expressão regular sobre o texto. A 3.6 troca isso por um campo estruturado de recusa, como o `encontrou` da 2.7, mais o juiz. Os testes fixam os números da regra antiga (26/39 nos casos e 18/24 nas perguntas, recalculados) e o limite ("Não encontrei X, mas…" passa na regra nova).
- O que não mudou, de propósito: `artigo_inteiro` continua 0/6 nos dois sistemas. No c06, as duas fatias do art. 18 (o artigo tem só essas duas) vieram da busca e foram citadas nas 6 execuções. Quem reprova é a ferramenta obrigatória `ler_fatia`, que o gabarito pede e o agente não chamou. A checagem faz o que o gabarito diz, e mudar o gabarito depois de ver o número fica para a revisão dos casos na 3.6. No c07, o agente não segue a remissão do § 7º ao art. 46 em nenhuma rodada, e a rodada 3 não cita o § 7º, que prevê a conciliação direta, e responde que não encontrou previsão de que um acordo afaste a ANPD. Esse defeito é do agente, e a aula o relata como achado para a 3.6.
- Segunda correção, na mesma revisão, só de relatório: a coluna "Ferramentas executadas" mostrava a média da checagem de ferramentas (0 ou 1), porque o registro de cada execução usava a chave `ferramentas` para as duas coisas, e a checagem sobrescrevia a contagem. A contagem passou a se chamar `executadas` (1 na linha de base; `len(nomes)` no agente). Nenhum acerto muda. Os 13 casos ficam com 1,0 na linha de base e 2,4 no agente, e as perguntas com 1,0 e 1,2.
- Relatório: `saida-comparar-2026-12-12.txt`, de `python comparar.py --reavaliar`.
