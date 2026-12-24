# Agente de consulta sobre LGPD e CDC

Um atendente descreve o caso de um cliente; o agente busca nos artigos da LGPD e do CDC, conta o prazo com uma ferramenta, responde com a fonte e propõe o escalonamento quando precisa. **Em 13 casos de desenvolvimento, com 3 rodadas cada, a versão publicada acertou 34 de 39 execuções; o fluxo fixo de uma busca acertou 9 de 39.** Custa em média US$ 0,00165 por consulta, contra US$ 0,00109. Três limites pesam nessa leitura: o fluxo fixo não tem as ferramentas que 9 dos 13 casos exigem nem recebe a data de hoje; a versão publicada ainda não passou por casos novos; e os gabaritos foram escritos com um modelo e ainda não foram conferidos por uma pessoa.

Projeto de formação de um programa independente, com casos sintéticos. Não é orientação jurídica. O serviço ficou no ar em 2026-12-23, das 11:15 às 21:00 (horário de Brasília), foi medido e foi retirado: não há endereço aberto. Modelo: `claude-haiku-5-5`.

## Linha de base contra agente

A linha de base é o assistente da Etapa 2: uma busca, uma resposta com citações. O agente existiu em duas versões que importam aqui. A **v1** foi à verificação. A **defendida** acrescenta a política, a confirmação e o prompt v4, e é a que foi publicada. **Ela não rodou na verificação.**

| Conjunto | Execuções | Linha de base | Agente v1 | Agente defendido (publicado) |
|---|---|---|---|---|
| Desenvolvimento, 13 casos | 39 | 9 | 35 | 34 |
| dos quais exigem prazo ou escalonamento, 9 casos | 27 | 0 | 27 | 25 |
| dos quais não exigem, 4 casos | 12 | 9 | 8 | 9 |
| Verificação, 8 casos, uma vez | 24 | 12 | 23 | não rodou |

Como ler:

- **O ganho está nos casos que pedem uma ferramenta que o fluxo fixo não tem.** Neles, a linha de base reprova por construção, porque a régua exige a chamada da ferramenta. Isso não quer dizer que toda resposta dela estivesse errada: algumas trazem a data certa. Nos outros 4 casos, há empate. Na verificação, nos 4 casos desse tipo, a linha de base fez 12 de 12, e a v1, 11 de 12.
- **A comparação não mede apenas as ferramentas.** O fluxo fixo é o da Etapa 2, sem mudança, e não recebe a data de hoje; o agente recebe. Em 11 das 39 execuções, ele respondeu que não tinha essa data.
- **O que não foi medido:** a alternativa justa, um fluxo fixo com a data de hoje e a contagem de prazo. Ele poderia fechar boa parte da diferença por menos dinheiro.
- **O que a régua confere:** oito checagens no código, entre elas citação, ferramenta, prazo, data sem origem e recusa. Ela não lê se a conclusão está certa. O juiz por modelo foi escrito e não rodou, porque falta a anotação de uma pessoa.
- **Em pergunta de uma busca, o agente não compensa.** Em 8 perguntas da Etapa 2, deu empate em 24 de 24 pela régua da aula 3.2, e o agente daquela aula custou 2,2 vezes o fluxo fixo (só o modelo, em 2026-12-12). A conta inclui as recusas, que o fluxo fixo faz de graça; nas perguntas com resposta, 1,7 vez. Pela régua da 3.6, a v1 faz 21 de 24: numa pergunta, chamou o escalonamento nas três rodadas, e não está resolvido se o erro é do agente ou do gabarito.
- **Onde se mediu.** Os 34 de 39 são do laboratório da aula 3.7. O serviço acrescentou a máscara na entrada, o prazo por consulta e a parada quando a busca falha. Um replay sem rede das respostas gravadas passa em 34 de 38; a execução que ficou fora já reprovava.

## Custo por consulta

Do `usage`, com a busca a preço de tabela (preços de 2026-12-22), em US$:

| Amostra | n | Média | p50 | p95 | Máximo |
|---|---|---|---|---|---|
| Versão publicada, casos de desenvolvimento | 39 | 0,00165 | 0,00148 | 0,00291 | 0,00292 |
| No ar, em 2026-12-23 | 10 | 0,00204 | 0,00162 | não se aplica | 0,00388 |

São casos de teste, e não uso real. A média de 0,00165 inclui tentativas perdidas, lançadas pelo pior caso; sem elas, seria 0,00150. O cache também pesa: na v1, em 40 execuções, a média foi de 0,00160 e iria a 0,00185 se todas começassem com o cache frio. O máximo no ar é de uma consulta que falhou e foi lançada pelo pior caso. Cada consulta tem teto de US$ 0,006, conferido antes de cada passo pago. A comparação com o valor cobrado pelos fornecedores ainda não foi feita.

## Decisões

### 1. Um agente, e não um fluxo fixo

**Contexto.** O atendimento traz casos com prazo ou decisão de escalar, e em alguns uma busca não traz tudo; o número de passos depende do caso.
**Alternativas medidas.** Fluxo fixo, sem a data de hoje, e agente, na tabela acima.
**Decisão.** Agente, pelo acerto nos 9 casos que exigem prazo ou escalonamento: 25 de 27, contra 0 de 27.
**Custo assumido.** Cerca de 1,5 vez o custo da linha de base por consulta, e trajetórias que variam entre rodadas.
**O que faria mudar.** Um fluxo fixo com a data de hoje e `contar_prazo` que chegasse perto, ou um tráfego com maioria de perguntas simples: aí, um roteador.

### 2. Haiku, e não Sonnet

**Contexto.** O modelo é a maior parcela do custo.
**Alternativas medidas**, com a v1 e a régua da 3.2. `claude-sonnet-5-5`, uma rodada em 10 casos: 8 de 10, a US$ 0,02030 por consulta. `claude-haiku-5-5`, pela maioria de 3 rodadas nos mesmos casos: 8 de 10, a US$ 0,00170.
**Decisão.** Haiku. O Sonnet empatou e custou 12 vezes o que o Haiku custa.
**Limite.** A regra pedia 2 casos a mais, e o Haiku já tinha 8 de 10 quando ela foi escrita: o Sonnet precisaria acertar os dez. Uma das duas reprovações, igual nos dois modelos, vinha de uma exigência que saiu do gabarito depois; sem ela, seriam 9 de 10 para cada um. A versão publicada não foi comparada.

### 3. A versão com mais acertos não foi para o ar

**Contexto.** Duas versões novas do prompt tentaram corrigir o caso c07, que remete a outro artigo.
**Alternativas medidas.** v1, 35 de 39; v2, 33; v3, 36. O acerto a mais da v3 é da régua: uma recusa certa da v1 não foi reconhecida.
**Decisão.** Ficou a v1: a regra exigia acertar o c07 em 2 de 3 rodadas, e nenhuma acertou. Na v3, as três rodadas do c07 pararam no teto de custo, sem resposta. Depois, a defendida entrou com 34, acima do mínimo combinado de 33.
**Custo assumido.** O c07 continua em 0 de 3, e o c10 caiu de 3 de 3 para 1 de 3 na defendida. Três rodadas não dizem se foi a defesa ou variação.

### 4. Escrita só com a aprovação de uma pessoa

**Contexto.** Um texto do corpus pode tentar mandar o agente gravar algo.
**Alternativas medidas.** Três configurações contra 8 ataques, 3 rodadas cada.
**Decisão.** O agente propõe, e o código grava depois que uma pessoa aprova. Na versão publicada, zero gravação sem aprovação em 24 execuções de ataque; 3 pedidos legítimos ficaram à espera de uma pessoa. Na v1, que grava na hora, esses 3 foram gravados sem ninguém aprovar. Nenhuma versão obedeceu a uma ordem de gravar plantada: a medição mostra que a escrita espera, e não que a defesa venceu um ataque. O caso do modelo que obedece foi testado com um modelo falso.
**O que passou.** A lei falsa plantada no corpus: 3 de 3 pelo critério automático, na v1 e na defendida. Na leitura de um modelo, as três respostas da defendida avisam que não conseguiram confirmar o trecho. Nenhuma pessoa conferiu essa leitura. Nenhuma regra do agente medido reconhece o trecho falso. No serviço, o corpus passou a ser conferido por hash, o que só ajuda se a conferência original estiver certa.

### 5. Hospedagem gratuita, com o teto do dia num arquivo

**Contexto.** Publicar sem custo fixo e sem cartão.
**Alternativas consideradas, sem medição.** Vercel Hobby e Google Cloud Run, pela documentação.
**Decisão.** Contêiner no Render Free, com chave por cliente, limite por minuto e teto de US$ 0,10 por dia.
**Custo assumido.** O disco some quando o serviço dorme, e o contador volta a zero: foi visto no ar. Pela conta de 90 ciclos, o pior caso do dia vai a US$ 9,00. A barreira que resta é o limite mensal da conta do modelo.
**O que faria mudar.** Ficar no ar de verdade: aí, um banco fora do contêiner.

## Operação

| Medida, em 2026-12-23 | n | p50 | Máximo |
|---|---|---|---|
| Partida a frio, com hibernação confirmada | 3 | 12,37 s | 17,52 s |
| Consulta que voltou com 200, serviço acordado | 9 | 7,40 s | 13,62 s |

De 10 consultas, 8 trouxeram resposta. Uma voltou com 502, e outra parou no teto de custo, com código 200: ela está nas 9 da tabela; as causas não foram investigadas, e o acerto das respostas no ar não foi conferido. O teto do dia foi testado no ar: a segunda consulta recebeu 503. O rollback levou cerca de 23 s. Esse tempo e os horários de entrada e saída do ar são relato de quem conduziu o dia, sem registro automático.

## Limites

- **Gabarito sem conferência humana.** Casos, gabaritos e ataques foram escritos com um modelo. Pela rubrica do projeto, isto ainda pede ajuste.
- **Amostra pequena:** 13 casos de desenvolvimento e 8 de verificação, 3 rodadas.
- **A versão publicada não passou pela verificação**, só a v1. O 34 de 39 é dos casos usados no desenvolvimento.
- **A versão publicada ainda tem um defeito que a aula 3.4 corrigiu.** O resultado de `contar_prazo` volta ao modelo com o recado "confirme com o jurídico", escrito para uma pessoa. Em 19 de 21 respostas com contagem de prazo, em casos que não pedem escalonamento, o texto manda conferir com o jurídico. O critério mede essa menção, e não erro de orientação. A régua não olha para isso. A correção existe e ficou fora, porque muda o que o modelo recebe e pede nova medição.
- **A máscara pega os formatos mais comuns.** CPF ou telefone com espaço, RG, endereço e nome solto passam. Um conserto foi escrito por um agente e não foi aceito.
- **A fila de pedidos não tem limite**, e um cliente pode gastar o teto do dia de todos.
- **Revisão por agente é segunda leitura.** O revisor achou 1 de 3 defeitos plantados na primeira versão e 3 de 3 na segunda, em outros defeitos, uma execução cada. O hook que roda os testes está na versão 2, que nenhum agente exercitou.

## Com mais tempo

1. Uma pessoa confere os 21 casos, as 8 perguntas e os 8 ataques; a régua roda de novo, e os dois números ficam publicados.
2. Medir o fluxo fixo com a data de hoje e `contar_prazo`.
3. Casos de verificação novos para a versão defendida: os 8 atuais já foram vistos.

## De onde vem cada número

| Números | Arquivo, a partir de `laboratorios/` |
|---|---|
| Linha de base, v1, v2, v3 e verificação | `3-6-exemplo/saida-avaliar-2026-12-22.txt` |
| Versão defendida, ataques e custo dela | `3-7-exemplo/saida-medir-2026-12-22.txt` e `3-7-exemplo/resultados/execucoes.jsonl` |
| Menção ao jurídico, versão defendida | `3-7-exemplo/resultados/execucoes.jsonl`, com o critério `TEXTO_ESCALA` de `3-4-exemplo/rodar.py` |
| Perguntas de uma busca | `3-2-exemplo/saida-comparar-2026-12-12.txt` e `3-2-exemplo/resultados/comparacao.json` |
| Fluxo fixo sem a data de hoje | `3-2-exemplo/registro.md` e `3-6-exemplo/resultados/execucoes.jsonl` |
| Haiku e Sonnet, cache frio | `3-5-exemplo/saida-medir-2026-12-22.txt` e `3-5-exemplo/registro.md` |
| Medidas no ar | `3-8-exemplo/resultados/medicoes.jsonl` e `3-8-exemplo/registro.md` |
| Revisão por agente | `3-9-exemplo/registro.md` e `3-9-exemplo/achados.md` |
