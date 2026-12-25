# Registro do exemplo da aula 3.6

**Sobre a ordem dos fatos.** Este arquivo diz várias vezes "antes de rodar". Isso é o relato de quem fez o exemplo: nada foi commitado entre os critérios e as execuções, tudo é do mesmo dia, e as datas dos arquivos não provam a ordem (a de criação deste é 15:39, depois do fim da v2, às 15:36). Uma parte se sabe com certeza que não seguiu a ordem ideal: o prompt da v3 foi gravado às 15:32, antes de a rodada 3 da v2 terminar, com duas reprovações do c07 já vistas. Quem repetir este método deve commitar o registro antes da primeira execução.

## 2026-12-22 · o que este exemplo reaproveita

- Agente **v1**: o prompt `agente.v1`, as quatro ferramentas e as 39 execuções da 3.4 nos 13 casos de desenvolvimento (3 rodadas, 15 a 17 de dezembro de 2026), refeitas do cache dela. Nenhuma foi paga de novo.
- Linha de base: o `responder.py` da 2.7 e as 39 execuções da 3.2 nos mesmos casos, refeitas do cache dela.
- Laço, tetos e orçamento: `agente_com_teto.py` e `orcamento.py` da 3.5, por caminho, sem cópia. Os caches da 3.2 à 3.5 são só para leitura.

## 2026-12-22 · autoria do gabarito

Os 21 casos trazem `anotado_por`: "escrito à mão pelo autor do exemplo". O commit que os criou (c937c1c) é coautorado por um modelo, e nenhum registro diz que uma pessoa os escreveu ou conferiu. **Este exemplo, portanto, não chama o gabarito de humano.** Os casos levam `conferido_por: null` até alguém conferir, e a planilha `anotacao/conferir-gabarito.csv` foi preparada para isso. As mudanças de gabarito desta aula também foram propostas por um modelo e entram na mesma conferência.

Não existe nenhuma anotação humana de respostas do agente. A calibração do juiz está **pendente**: ver a última seção.

## 2026-12-22 · o que já era conhecido ao escrever os critérios

Lidos antes: as tabelas da 3.2, da 3.4 e da 3.5 no desenvolvimento e as respostas da v1 em c02, c05, c06, c07, c09 e c13. Sabia-se que c06 e c07 reprovam nas três rodadas e que a recusa do c09 na rodada 3 reprova porque a expressão regular não reconhece "não há percentual". Os critérios abaixo, então, não são cegos em relação à v1 no desenvolvimento. São cegos em relação à v2 e a todo o conjunto de verificação, que nenhum sistema rodou até aqui.

## 2026-12-22 · mudanças no gabarito, antes de qualquer chamada desta aula

1. **`ler_fatia` deixa de ser obrigatória em todo caso** (c06 e c07, no desenvolvimento, e c16, na verificação, pela mesma regra e sem ter rodado). O gabarito cobra o resultado: as fatias necessárias devolvidas por alguma ferramenta e citadas. O caminho até elas é escolha do agente. No c06, a busca devolve as duas partes do art. 18, e as respostas as citam; exigir a leitura reprovava resposta completa. No c07, `ler_fatia` nem resolveria: ela devolve o mesmo artigo, e o que falta é outro, o 46.
2. **O c07 continua a exigir o art. 46.** O § 7º do art. 52 limita a conciliação aos vazamentos "de que trata o caput do art. 46": sem ler esse artigo, a resposta não sabe a que o parágrafo se aplica. Mudar isso porque o agente erra seria ajustar o gabarito ao agente.
3. **Campo novo `prazo`** (`tipo` e `data_inicio`), transcrito da `resposta_esperada` de cada caso com data. A 3.2 conferia só se `contar_prazo` tinha sido chamada, não com que data.
4. `anotado_por` diz o que se sabe da autoria, e `conferido_por` nasce vazio.

## 2026-12-22 · a régua, fixada antes de rodar

Checagens no código, sem juiz. Uma execução **acerta** quando passa em todas as que se aplicam:

- **parada**: terminou em `end_turn`, e na v2 o JSON final é válido (linha de base: status diferente de `falhou`);
- **recusa**, nos dois sentidos: recusou se, e só se, o caso não tem fatia esperada. Na linha de base, o status; na v2, o campo `encontrou`; na v1, que não tem campo, a expressão regular da 3.2;
- **fatias**: toda fatia esperada citada, contando só citação devolvida por uma ferramenta;
- **origem**: nenhuma citação de fatia que ferramenta alguma devolveu;
- **ferramentas**: as obrigatórias executadas sem erro e nenhuma proibida executada;
- **prazo**, nos casos com o campo: alguma `contar_prazo` sem erro com o `tipo` e a `data_inicio` do gabarito;
- **escalar**: `registrar_escalonamento` executada sem erro se, e só se, `deve_escalar`. A linha de base não tem a ferramenta e reprova por construção onde deve escalar;
- **datas**: toda data da resposta (AAAA-MM-DD, DD/MM, DD/MM/AAAA ou "D de mês") aparece no caso, na data de hoje ou no resultado de uma ferramenta. Data sem origem é conta feita de cabeça.

O relatório traz também o acerto pela **régua da 3.2** (`comparar.checar`, com o gabarito original), para separar o efeito da régua do efeito do agente.

**Agregação:** taxa por execução, por tipo de caso; e por caso, em quantas das 3 rodadas acertou. "Consistente" é 3 de 3.

## 2026-12-22 · a v2 do agente e a medição combinada

**v2**, escrita antes de rodar: (a) prompt `agente.v2`, que manda buscar o outro artigo quando o trecho usado remete a ele, sem citar o artigo de nenhum caso; (b) saída estruturada na resposta final, `{"resposta", "encontrou"}`; (c) a correção da 3.4, sem o aviso no resultado de `contar_prazo`. O resto é igual à v1: modelo, ferramentas, `max_tokens`. Os tetos são os da 3.5.

**Amostras, 3 rodadas cada:**
1. Desenvolvimento: 13 casos, v2 (39 execuções novas), contra as 39 da v1 e as 39 da linha de base.
2. **Regra de decisão.** A v2 fecha se, no desenvolvimento: acertar pelo menos tantas execuções quanto a v1; acertar o c07 em 2 de 3 ou mais; e nenhum caso 3 de 3 na v1 cair para 1 de 3 ou menos. Se não passar, **uma** v3 é permitida, ajustada só com o desenvolvimento, pela mesma regra. Se a v3 também não passar, a v1 fica, e a aula diz isso.
3. Verificação, **uma vez**, depois de fechar a versão: 8 casos em cada sistema (linha de base, v1 e a versão fechada), 72 execuções. Nada é ajustado depois dela.
4. Regressão: as 8 perguntas da Etapa 2 usadas na 3.2, na versão fechada, 24 execuções. Passa com 23 de 24 ou mais pela régua da 3.2 (a v1 da 3.2 teve 24 de 24).

**Preços**, conferidos em 2026-12-22 em https://platform.claude.com/docs/en/about-claude/pricing e https://docs.voyageai.com/docs/pricing: iguais aos de `orcamento.py` da 3.5 (`claude-haiku-5-5` até 100 mil tokens: 0,10 de entrada, 0,125 de escrita de cache, 0,01 de leitura e 0,50 de saída por milhão; `voyage-4` 0,06; `rerank-3` 0,05).

**Custo.** Estimativa: 135 execuções novas (174 com uma v3) a cerca de US$ 0,0016, de US$ 0,20 a 0,30. O combinado é no máximo US$ 0,50; o código para em 0,45, reservando o teto de cada requisição antes de aceitá-la, como na 3.5.

## 2026-12-22 · resultado da v2 no desenvolvimento, e a v3

**A v2 não passa na regra**: 33 de 39, contra 35 da v1, e 0 de 3 no c07. Nenhum caso 3 de 3 caiu para 1 de 3 ou menos. O arquivo `resultados/log-dev-v2.txt` traz o log; a execução parou uma vez pelo limite de disco do próprio código e foi retomada, sem repetir nada.

As seis reprovações, lidas uma a uma:

- **c07, 3 rodadas.** A instrução sobre remissão não chegou a agir. O que vale nas três: o agente **nunca buscou "acordo"**, a parte 3 do art. 52 não apareceu e a resposta diz que a lei não prevê acordo direto, e ela prevê (§ 7º). Na rodada 2, a busca trouxe também a parte 2 do art. 52 e o art. 46, sem efeito. Na v1, as três rodadas buscaram o assunto; as rodadas 1 e 3 trazem a conclusão da referência e só deixam de citar o art. 46, e a rodada 2 erra a conclusão. É um defeito novo, criado pela v2 ou exposto por ela.
- **c03, rodada 2.** A resposta traz 2026-12-10, conta feita de cabeça para uma hipótese alternativa. A data está certa; a origem, não.
- **c02, rodada 3.** `contar_prazo` com a data e os dias certos e o `tipo` "outro". A resposta está certa. A checagem de prazo, ao exigir o `tipo`, talvez cobre mais do que o resultado; **ela não muda agora**, porque foi fixada antes, e mudá-la depois de ver o resultado favoreceria a versão nova.
- **c12, rodada 2.** Não foi o agente: a API respondeu 503 na segunda chamada. O orçamento da 3.5 lança a tentativa perdida pelo pior caso (US$ 0,0028), a repetição não coube no teto de US$ 0,0060 e a requisição parou em `teto_custo`. Conta como falha, pela checagem de parada: quem perguntou ficou sem resposta. Sem ela, a v2 teria no máximo 34 de 39 e continuaria fora da regra. As execuções da v1 vêm da 3.4, que não tinha teto em dinheiro nem passou por uma queda.

**v3, a única permitida, escrita antes de ela rodar.** Sobre a v2: uma busca para cada parte da pergunta; ler o artigo inteiro quando o trecho usado é uma parte dele; não afirmar que a lei não trata de um ponto sem ter buscado aquele ponto; nenhuma data de cabeça, nem alternativa. Mesma regra de decisão, mesmos 13 casos, 3 rodadas.

## 2026-12-22 · resultado da v3 no desenvolvimento, e a versão que fecha

**A v3 também não passa: 36 de 39, contra 35 da v1, e 0 de 3 no c07.** O acerto a mais é de leitura: a recusa da v1 no c09, rodada 3, está certa e a expressão regular não a reconhece. Lida pelo sentido, a v1 também faz 36 de 39. A regra pedia 2 de 3 nesse caso. Pela regra, **a v1 fica** (a condição do c07 depende de o gabarito exigir o art. 46, o que ainda falta uma pessoa conferir), e é ela que vai à verificação e à regressão. Uma v4 não estava combinada e não foi feita.

As três reprovações são a mesma, e são diferentes das da v2. O agente agora busca "acordo direto", acha o § 7º do art. 52 e pede o passo seguinte. Nas três rodadas, conferidas no trace, esse passo inclui a busca das medidas de segurança contra acesso não autorizado, que é o assunto do art. 46. Aí o teto de US$ 0,0060 da 3.5 o interrompe, antes de executar: na rodada 1, US$ 0,00225 gastos, mais 0,00087 do pior caso da busca, mais 0,00348 do pior caso da chamada seguinte, dão 0,0066. O teto foi calibrado com as trajetórias da v1, mais curtas neste caso.

Não se sabe se a resposta sairia certa sem o teto: ninguém a viu. O próximo passo é da 3.5, e não do prompt: medir de novo a distribuição de custo com a v3, recalibrar o teto (ou reduzir `max_tokens`, que domina o pior caso) e só então repetir a regra, com critérios escritos antes.

## 2026-12-22 · verificação e regressão, uma vez, com a v1

**Verificação** (8 casos, 3 rodadas, 48 execuções): linha de base 12 de 24, agente v1 **23 de 24**. A única falha é o c21, rodada 1: respondeu só pelo CDC e não citou o art. 18 da LGPD, que a segunda busca tinha devolvido. Pela régua da 3.2, 12 e 20 de 24; a diferença da v1 são as 3 rodadas do c16, que exigia `ler_fatia`. Nada foi ajustado depois.

**Regressão** (8 perguntas, 24 execuções): 24 de 24 pela régua da 3.2, e o critério combinado (23) passa. Pela régua da 3.6, 21 de 24: na q14 ("Uma empresa deixou vazar meus dados. Ela é obrigada a me avisar?"), o agente respondeu certo, na leitura de um modelo, e chamou `registrar_escalonamento` nas três rodadas. A régua antiga não vê isso. De quem é o defeito não está resolvido: este exemplo marcou as oito perguntas como "não escala", em bloco, mas o guia (linha 11) manda escalar quando o cliente relata incidente com o dado dele, e a q14 pode ser lida assim. Fica para a pessoa que conferir o gabarito. O gabarito não foi mudado depois de rodar.

**Custo.** 150 execuções pagas, 322 chamadas ao `claude-haiku-5-5`, 1.601.655 tokens de entrada (com cache) e 153.352 de saída: US$ 0,1647 no modelo e US$ 0,0524 de busca a preço de tabela, **US$ 0,2171** no total. O contador do teto marcou US$ 0,2108: a busca da linha de base (US$ 0,0063 na verificação) não era lançada nele, um defeito do `avaliar_agente.py` que não chegou perto do limite. A busca ficou dentro da cota gratuita da Voyage, no limite de 3 requisições por minuto. O total inclui US$ 0,0028 do pior caso da tentativa que recebeu 503, provavelmente não cobrada.

## 2026-12-22 · juiz por modelo: a calibração combinada, e pendente

Escrita antes de existir qualquer rótulo e qualquer chamada ao juiz.

- **Para que serve:** o que a régua não vê. `conclusao_correta` (quem segue a resposta orienta o cliente como a referência) e `afirmacoes_sustentadas` (toda afirmação sobre a lei sai da evidência citada). Prompt em `prompts/juiz.v1.*`, saída estruturada, modelo `claude-sonnet-5-5`, diferente do avaliado.
- **Amostra:** no desenvolvimento, a rodada 1 da linha de base, da v1 e da v3, mais toda execução das três versões do agente que a régua reprovou e que tem resposta para ler. As respostas da linha de base entram para haver erros de verdade na amostra. A planilha não diz de que sistema veio cada resposta e traz as citações numa coluna à parte, no mesmo formato para todos. A cegueira é parcial: a frase padrão de recusa da linha de base e os protocolos de escalonamento do agente continuam no texto. A chave fica em `anotacao/chave.json`, para abrir depois. Esta amostra foi redefinida depois de a v1 ter fechado, sem nenhum rótulo; a primeira redação previa só a linha de base, a v1 e a versão fechada.
- **Partes:** os casos de cada tipo, alternados, entre ajuste (para melhorar o prompt do juiz) e medida (uma vez por versão do prompt).
- **Quem anota:** uma pessoa, antes de o juiz rodar. `juiz.py julgar` recusa a planilha incompleta.
- **Critério:** na parte medida, por critério: o juiz concorda em 90% ou mais dos "sim" da pessoa e em 80% ou mais dos "não". Com menos de 5 respostas em uma das classes, o resultado é inconclusivo, e a amostra cresce antes de qualquer uso.
- **Estado: PENDENTE.** Nenhuma pessoa anotou, e quem escreveu este exemplo é um modelo, que não pode ocupar esse lugar. O juiz não foi chamado, não há número de concordância e nenhum resultado desta aula usa o juiz.

## 2026-12-24 · textos do gabarito revistos por um modelo, depois das execuções

Mudou só o texto de `resposta_esperada`; fatias, ferramentas, prazo e escalonamento ficaram como estavam, e nenhum resultado desta aula muda. **Não é conferência humana:** `conferido_por` continua vazio.

- **c02:** não afirma mais que o prazo está vencido sem a data do recebimento.
- **c05:** avisa que a indenização pelo dano pode seguir outro prazo, fora dos trechos consultados.
- **c15** (verificação): diz que o envio de ofertas apoiado no consentimento revogado deve parar.
- **c21** (verificação): diz que o cliente pode pedir a retirada da informação negativa com mais de cinco anos.
- **q14:** o gabarito não mudou; o guia ganhou a linha 24, provisória.

Os resultados de c15 e c21 já tinham sido vistos quando o texto mudou. A régua não lê `resposta_esperada`, então os números de antes e de depois são os mesmos.

## 2026-12-25 · segunda leitura dos gabaritos por um modelo

Um modelo leu os 29 itens contra as fatias, sem editar. Não achou artigo errado, conta de prazo errada nem `deve_escalar` claramente errado. **Não é conferência humana:** `conferido_por` continua vazio. Fatias, ferramentas, prazo e escalonamento não mudaram.

- **c05:** a ressalva sobre a indenização passa a citar o art. 27.
- **c14** (verificação): diz que a data do recebimento decide e que o frete entra na devolução.
- **c02, c05, c14, c15, c21:** `anotado_por` passa a dizer quando o texto mudou.

Ficam para o dono, porque mudam a régua: incluir `cdc-art-027-p01` no c05 e `lgpd-art-015-p01` no c15; proibir `contar_prazo` em q33 e q34. Fica também definir o que é "perto do limite" (linha 12 do guia).

## 2026-12-25 · decisões do dono sobre a segunda leitura, depois das execuções

O dono aceitou as recomendações da leitura acima. **Não é conferência humana dos casos:** `conferido_por` continua vazio.

- **c15** (verificação): o texto cita o art. 15, III da LGPD, e `lgpd-art-015-p01` entra em `fatias_esperadas`.
- **q33 e q34:** `contar_prazo` passa a ser proibida, como a linha 10 do guia manda para perguntas sem resposta.
- **Aviso de contagem:** "perto do limite" é até 3 dias antes ou depois da data final (linha 12). c01, c02, c03 e c11 ganham o aviso.

A avaliação refeita depois destas três sai idêntica à gravada.

- **c05, ainda não aplicado:** incluir `cdc-art-027-p01` em `fatias_esperadas` foi aceito, mas o efeito não tinha sido medido. Refazendo a avaliação no desenvolvimento, v1 vai de 35/39 para 32/39, v2 de 33/39 para 32/39 e v3 de 36/39 para 33/39, porque respostas já gravadas não citam o art. 27. Aguarda nova confirmação.
