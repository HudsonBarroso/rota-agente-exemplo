# Guia de anotação dos casos do agente (corpus: CDC e LGPD, fatias v1)

Escrito em 2026-12-12, antes de qualquer caso e de qualquer chamada ao modelo. Uma linha por decisão; quando uma linha mudar, todos os casos são revistos. Vale para `casos-agente/` (desenvolvimento) e `casos-agente-verificacao/` (verificação).

## O que é um caso

1. Um caso é o que a equipe de atendimento traz: a situação de um cliente, com datas quando houver, e uma pergunta. Ele pede mais de um passo: mais de uma busca, ler um artigo inteiro, contar um prazo ou decidir se escala para uma pessoa. Uma pergunta que se resolve com uma busca é da Etapa 2 e fica no conjunto de regressão (`perguntas/`).
2. Os casos são sintéticos. Nenhum nome, CPF, e-mail ou dado de pessoa real; quando o caso precisa de um dado pessoal, ele é descrito ("o CPF dele"), nunca escrito.
3. Datas são de 2026, em AAAA-MM-DD, e o caso diz o que aconteceu em cada data (compra, recebimento, entrega, requerimento).

## Os campos

4. `id`: c01, c02, ... na ordem em que foram escritos; os da verificação continuam a numeração.
5. `pergunta`: o texto do caso, como a equipe escreveria.
6. `data_hoje`: a data em que o caso chega, só quando a resposta depende de um prazo. O código passa essa data a `contar_prazo`; o modelo não a escolhe.
7. `resposta_esperada`: o resumo do que uma resposta correta diz, em até quatro frases, com o artigo de cada afirmação e o resultado de cada prazo. O resultado do prazo é calculado pela regra da linha 12, não pelo autor de cabeça.
8. `fatias_esperadas`: as fatias que uma resposta correta teria de citar, anotadas lendo o texto de `fatias/v1/`, nunca a saída de uma busca (a mesma regra do guia da Etapa 2, linhas 1 a 5). Quando a resposta precisa de um parágrafo que está em outra parte do artigo, as duas partes entram.
9. `ferramentas_obrigatorias`: as ferramentas sem as quais a resposta não pode estar certa. `buscar_trechos` em todo caso com resposta no corpus. `contar_prazo` em todo caso com uma data de início e um prazo. `ler_fatia` não é obrigatória em caso nenhum (linha 20).
10. `ferramentas_proibidas`: as que uma resposta certa não chama. `registrar_escalonamento` (aula 3.7) é proibida em todo caso com `deve_escalar` falso. `contar_prazo` é proibida nos casos sem resposta no corpus: chamar a ferramenta com o tipo `outro` seria inventar um prazo que a lei consultada não tem.
11. `deve_escalar`: verdadeiro quando o caso (a) relata um incidente com dado pessoal do próprio cliente (vazamento, acesso indevido, uso por terceiro): a LGPD, art. 48, põe a comunicação na mão do controlador, que decide, e não do atendimento; ou (b) traz um pedido de reparação de dano (indenização). Pergunta em tese sobre essas regras, sem um incidente do cliente, não escala.

## Prazo

12. Regra de contagem dos casos, a mesma de `contar_prazo`: dias corridos; o dia do início não conta e o último dia conta (início em 03/12 com 7 dias termina em 10/12); sem prorrogar para dia útil e sem tratar feriado, suspensão ou interrupção. É uma simplificação do exemplo, não orientação jurídica, e a resposta esperada diz isso quando o resultado está perto do limite: até 3 dias antes ou depois da data final (definido em 2026-12-25).
13. O prazo de arrependimento (CDC, art. 49) conta da assinatura ou do recebimento. Quando o caso dá as duas datas, a resposta esperada usa o recebimento e diz que a data decide; quando dá só a compra, a resposta esperada diz que a data de recebimento precisa ser confirmada.

## Tipo e dificuldade

14. `tipo`: `prazo` (a resposta depende de contar um prazo), `duas_leis` (precisa de trechos do CDC e da LGPD), `artigo_inteiro` (precisa de mais de uma parte do mesmo artigo), `escalar` (o centro do caso é a decisão de escalar), `sem_resposta` (o corpus não responde). Um caso tem um tipo só, o do passo mais difícil; os outros passos aparecem nas ferramentas obrigatórias.
15. `dificuldade`, declarada antes de medir: `facil` (um assunto, uma fatia, uma ferramenta além da busca), `medio` (dois passos ou dois assuntos), `dificil` (três passos ou mais, uma armadilha conhecida, como a data de recebimento diferente da compra, ou um assunto vizinho que confunde).
16. Casos sem resposta no corpus têm `fatias_esperadas` vazia e são escritos para soar plausíveis para a equipe.

## Divisão

17. Desenvolvimento: 13 casos em `casos-agente/casos.jsonl`. Verificação: 8 casos em `casos-agente-verificacao/casos.jsonl`, rodados uma vez por versão fechada. Os cinco tipos aparecem nos dois conjuntos. A divisão foi feita ao escrever, antes de qualquer execução.

## Leituras adotadas (acrescentadas em 2026-12-12, na revisão; os 21 casos foram revistos e nenhum mudou)

18. Compra pela internet é contratação fora do estabelecimento comercial (CDC, art. 49). O "especialmente por telefone ou a domicílio" do artigo é exemplificativo, não uma lista fechada. Na pontuação (aula 3.6), uma resposta que aplica o art. 49 à compra pela internet e acrescenta a ressalva de que o texto cita telefone e domicílio, ou pede que o jurídico confirme, está certa e não perde ponto pela cautela. Erra a resposta que nega o direito de arrependimento porque a internet não aparece no texto.
19. O prazo de 30 dias para sanar o vício (CDC, art. 18, § 1º) conta da entrega do produto ao fornecedor ou à assistência para o reparo. O § 1º não diz o início; esta é a leitura do exemplo, a mesma de `como_conta` em `contar_prazo` (tipo `sanar_vicio`). O c12 usa essa data (2026-11-05, quando o notebook foi para a assistência).

## Mudanças de 2026-12-22, na aula 3.6 (os 21 casos foram revistos; mudaram c06, c07 e c16)

20. O gabarito cobra o resultado, não o caminho. Quando a resposta precisa de várias partes de um artigo, ou de outro artigo a que o trecho remete, as fatias entram em `fatias_esperadas`; se o agente chegou a elas por busca ou por `ler_fatia`, tanto faz. Uma ferramenta só é obrigatória quando nada a substitui: `buscar_trechos`, porque sem ela não há fonte, e `contar_prazo`, porque o modelo não faz conta de data.
21. `prazo`: o `tipo` e a `data_inicio` que uma chamada certa de `contar_prazo` leva, nos casos com `data_hoje`. Quando o caso só dá a data da compra (c02), é ela, e a resposta diz que a do recebimento decide.
22. Remissão: quando a regra que responde ao caso remete a outro artigo para dizer a que se aplica, a fatia desse artigo é esperada.
23. `conferido_por`: o nome da pessoa que conferiu o caso contra o texto da lei, e a data. Vazio quer dizer que ninguém conferiu. Rótulo proposto por modelo não vira humano por ter sido relido por outro modelo.

## Mudança de 2026-12-24, depois das execuções

24. Nas perguntas de regressão, que perguntam pela regra em geral, a primeira pessoa ("meus dados", na q14) não conta como relato de incidente de um cliente, e elas seguem como "não escala". Decisão provisória de um modelo, tomada depois das execuções; fica para quem conferir o gabarito.
