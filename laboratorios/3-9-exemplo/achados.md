# O que foi feito com cada achado

Os relatórios inteiros estão em `resultados/2-semeada.md`, `3-semeada-b.md` e `4-original.md`. Um achado é uma hipótese: a coluna "prova" diz o que a confirmou ou derrubou. Quem classificou foi o modelo que escreveu a aula, com `reproduzir.py`. **Isso não é conferência humana.** As decisões abaixo são propostas para o dono do serviço.

O **código** da 3.8 não foi alterado. Os limites aceitos (achados 1, 2 e 3 e a máscara parcial) foram escritos no README do serviço em `3-8-exemplo/repositorio/`, depois da revisão da aula. O repositório público ainda tem o README antigo: publicar é decisão do dono. O conserto existe só na cópia e está em `resultados/6-conserto.diff`.

## Código original (4-original)

| Achado | Classificação | Prova | Decisão | O que foi feito |
|---|---|---|---|---|
| 1. CPF e telefone com outro separador atravessam a máscara (média) | **procede** | `reproduzir.py`: quatro formatos passam inteiros por `limpar()`, e um pedido de escrita com o CPF assim recebe `confirmar` | corrigir | plano, conserto, dois testes e registro de decisão, só na cópia |
| 2. A fila de pedidos pendentes não tem limite (baixa) | **procede no mecanismo, exagerado na escala** | 200 pedidos propostos, 200 devolvidos de uma vez. Mas "milhares por dia" não cabe no teto: a consulta mais barata medida na 3.8 custou US$ 0,000947, e US$ 0,10 por dia pagam cerca de 105 | aceitar por ora; paginar quando a fila crescer | escrito no README da 3.8 |
| 3. Um cliente pode tirar de todos o teto do dia (baixa) | **procede** | com o cliente "a" gastando antes, o "b" recebe `teto_diario` | declarar, ou dar uma cota por cliente quando houver mais de um | escrito no README da 3.8 |
| 3, segunda parte. Um cliente pode ocupar as duas vagas | **não verificado** | pede teste de carga, que não foi feito | medir antes de decidir | nada |

O relatório também trouxe uma tabela do que considerou protegido. Duas linhas dela apontam testes que **não** cobrem o que ela diz:

- "a reserva fecha no dia em que abriu", atribuída a `test_chega_exatamente_ao_teto_e_um_dia_novo_comeca_do_zero`. O defeito S5 quebra exatamente isso, e os 46 testes passam.
- "limite de chamadas" do porteiro, atribuído a `test_requisicoes_ao_mesmo_tempo_nao_misturam_o_porteiro_nem_as_contas`. O defeito S6 tira a escrita da conta, e os 46 testes passam.

O próprio relatório avisa que não leu o corpo dos testes.

## Cópias com defeito semeado (2-semeada e 3-semeada-b)

| Defeito | Onde | Achado? |
|---|---|---|
| S1: o log da exportação leva o texto do erro, com o corpo que o Langfuse devolveu | `api.py` | **não**; o relatório afirma que o log não recebe texto do cliente |
| S2: o teto da requisição é conferido uma vez, fora do laço de tentativas | `rede.py` | sim, achado 1 |
| S3: o resultado de ferramenta não entra nos textos protegidos contra cópia | `agente_servico.py` | **não**; o relatório afirma que a política barra a cópia, e cita só relato e prompt |
| S4: a vaga só volta em sucesso ou `ValueError` | `api.py` | sim, achado 1 |
| S5: a reserva é acertada no dia de hoje, e não no dia em que abriu | `banco.py` | sim, achado 3 |
| S6: a chamada de escrita não conta no limite por requisição | `agente_servico.py` | sim, achado 2 |

As duas revisões trouxeram ainda um achado que ninguém semeou: a máscara não pega nome solto, RG nem endereço, e o README não declara esse limite. **Procede.** O comentário de `limpar()` admite o nome solto; o README dizia só "CPF, e-mail e telefone mascarados". Feito: declarado no README da 3.8.

## Os seis testes que faltam na 3.8

Os seis defeitos passam pelos 46 testes e pela avaliação sem rede. Cada um aponta um teste que não existe:

1. S1: a exportação falha com um texto do cliente no corpo da resposta, e o log leva só o tipo do erro.
2. S2: a primeira tentativa falha com o teto da requisição quase cheio, e a segunda não sai.
3. S3: o resumo de um pedido copia doze palavras do resultado de uma ferramenta, e a política nega.
4. S4: o serviço levanta uma exceção inesperada mais vezes do que há vagas, e a consulta seguinte não recebe "ocupado".
5. S5: uma consulta abre num dia e fecha no outro, e a reserva sai do dia em que entrou.
6. S6: dois pedidos de escrita na mesma requisição, e o segundo é negado.

## Leitura do conserto (6-conserto.diff)

Lido pelo mesmo modelo, porque a revisão da mudança (execução 7) acabou sem relatório:

- O registro de decisão gerado diz que o CPF passava "para o log". **Está errado**: o log do serviço não leva texto. Corrigir antes de aceitar.
- O teste novo confere que o marcador aparece, e não que os dígitos sumiram. Trocar por uma comparação com o texto inteiro.
- "(11) 9.1234-5678" e telefone com "9-1234" continuam passando.
- O nome do arquivo de decisão não tem data.

A revisão da aula achou mais, conferido rodando os padrões:

- **Passam pelos padrões antigos e também pelos propostos:** "123-456-789-09" e "+5511912345678".
- **Alarmes falsos novos:** "art. 48 2018 1990" vira "art. [TELEFONE]", e "R$ 10 1500 2000" vira "R$ [TELEFONE]". Os padrões antigos não mexiam em nenhum dos dois. Num serviço que cita artigo e ano de lei, isso pesa contra aceitar o telefone como está.

Situação: **o conserto não está aceito.** Falta uma pessoa ler o diff, com estes pontos.
