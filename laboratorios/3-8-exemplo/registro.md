# Registro do exemplo da aula 3.8

## 2026-12-22 · decisões

- **Publicar, medir, registrar e derrubar no mesmo dia** (decisão do dono, plano, seção 8, item 3). A URL não fica no ar; a aula não promete um endereço para testar, e os números entram com a data. O repositório público do exemplo permanece.
- **Serviço criado à mão no painel, sem Blueprint (`render.yaml`).** A documentação avisa que um recurso gerido por Blueprint é recriado na sincronização seguinte depois de excluído, o que atrapalha derrubar no mesmo dia.
- **Janela deslizante no exemplo.** O balde de fichas é o exercício; usá-lo aqui entregaria a solução.
- **SQLite dentro do contêiner**, com escrita condicional. O plano gratuito apaga o disco; a aula diz o que isso faz com o teto. Conta: 15 min parado mais cerca de 1 min para voltar dá até 90 ciclos por dia; 90 × US$ 0,10 = US$ 9,00. O ciclo real é mais longo, porque gastar também leva tempo, então a conta erra para cima; ainda assim não é limite, porque a plataforma pode reiniciar a qualquer momento. A barreira que não some é o limite mensal do workspace.
- **Máscara na porta** antes do modelo e da busca, o que fecha a pendência da 3.7. Nome solto passa.
- **Falha da busca encerra a consulta** (502), em vez de deixar o modelo responder sem fonte.
- **Prazo de 120 s por consulta**, abaixo dos 180 s da 3.5: ali a maior parte era espera por limite da conta, e ninguém aguardava na tela.
- **Na dúvida, a reserva fica.** Custo ilegível entra pelo pior caso e a consulta termina com 502; erro inesperado no nosso código retém a reserva inteira. A primeira versão devolvia a sobra, e a revisão mostrou 20 chamadas pagas com o contador em zero.
- **Quem decide vem da chave.** O corpo da decisão não aceita nome.
- **`responder.py` reduzido no repositório público.** O original traz `validar_citacoes`, que é exercício da Etapa 2. Um teste confere que as quatro peças mantidas são iguais.

## 2026-12-22 · fase 1, o que foi verificado aqui

- 46 testes do serviço e das rotas (TestClient, rede falsa), nesta pasta e na pasta gerada por `montar_repositorio.py`.
- Avaliação sem rede: 34 de 38 execuções passam. As 4 reprovações (c07 r2 e r3, c10 r2 e r3) são as da 3.7. A c07 r1 ficou fora: parou por um 429 da busca, e não há resposta final gravada.
- Nas 38 execuções gravadas, o serviço manda ao modelo o mesmo que a versão defendida da 3.7 em cada volta e devolve a mesma resposta (`scripts/testes/test_aula_3_8.py`).
- `verificar_deploy.py` e `medir_deploy.py` contra um servidor local com modelo e busca falsos. Os tempos dessa rodada não valem como medida.
- **Não verificado:** construção da imagem (Docker fechado), o fluxo do GitHub Actions, o Render e qualquer chamada paga. Gasto da fase 1: zero.

Os gabaritos dos casos e as leituras da 3.6 e da 3.7 ainda não foram conferidos por uma pessoa.

## Critérios escritos antes da fase 2

1. CI verde no commit publicado, antes de criar o serviço.
2. `verificar_deploy.py` sem falhas depois do primeiro deploy, do segundo e do rollback.
3. Com `TETO_DIARIO_USD=0.006`, a primeira consulta responde e a segunda recebe 503 com `teto_diario`.
4. Latência fria só conta com hibernação confirmada: `/saude` respondeu `ok` e o processo nasceu depois do pedido (`no_ar_ha_s` não passa do tempo da própria medida, com 1 s de folga). Com menos de 20 medidas, o p95 não se aplica; a tabela mostra o n.
5. Custo total das consultas abaixo de US$ 0,10.
6. Se um critério falhar, a aula conta o que aconteceu; a tabela não é refeita até passar.

## 2026-12-23 · fase 2, o que aconteceu

Horários de Brasília; no JSONL, em UTC. Repositório: a raiz deste. Medidas em `resultados/medicoes.jsonl` (36 linhas); o que não está lá é relato de quem conduziu a fase 2 e vem marcado com (relato).

- **CI** no commit e7911a8: job `testes` em 18 s, job `imagem` em 20 s, ambos verdes. A imagem foi construída e passou nas duas checagens. (relato)
- **Serviço:** Render Free, Docker, Virginia, Health Check `/saude`, Auto-Deploy "After CI Checks Pass". Primeiro deploy perto das 11:15; tempo **não medido**. (relato)
- **Verificação:** `verificar_deploy.py` passou em todos os itens depois do primeiro deploy, do segundo e do rollback. (relato; as saídas não foram guardadas)
- **`/saude`, acordado:** n = 20, p50 0,20 s, p95 0,22 s, máximo 0,23 s.
- **Teto em US$ 0,006:** primeira consulta 200, US$ 0,001313; segunda 503 `teto_diario`, custo zero. Cada troca de variável reiniciou o serviço e zerou o contador (relato).
- **`MODELO_LIGADO=nao`:** 503 `desligado`, custo zero, conferido à mão às 11:31. (relato; não está no JSONL)
- **Segundo deploy, automático** (77c98e5): push 11:37:25, CI verde 11:38:49, versão nova respondendo 11:38:58. Do push ao ar, 93 s. (relato)
- **Rollback:** confirmação perto de 11:47:44, versão anterior respondendo 11:48:07, cerca de 23 s. O Render desligou o Auto-Deploy. (relato)
- **Consultas** (11:51 a 12:12, na versão para a qual se voltou): dez, com 130 s de intervalo. Nove com 200: p50 7,40 s, máximo 13,62 s, p95 não se aplica. Só oito trouxeram resposta:
  - c02: 502 `falha_externa`, US$ 0,00388 lançados, com o pior caso da chamada perdida. **Causa não investigada.**
  - c08: 200 com motivo `teto_custo`, US$ 0,003343, sem resposta. Causa também não investigada.
  - O acerto das respostas não foi conferido; o JSONL não guarda o texto.
- **Partida a frio:** n = 3, p50 12,37 s, máximo 17,52 s, as três com hibernação confirmada.
- **Contador do dia:** US$ 0,02181 antes da primeira hibernação e zero depois. O disco apagado zera o teto, como a fase 1 previu. O valor é a soma das dez consultas (US$ 0,020446) mais US$ 0,0014, compatível com a verificação depois do rollback.
- **Custo:** US$ 0,0218 nas medições; com as três verificações, cerca de US$ 0,0043 a mais (relato), perto de US$ 0,026. É a conta do serviço, a preço de tabela.
- **Retirada:** serviço excluído por volta das 21:00, e a URL passou a responder 404 (relato). **O prazo combinado era 17:15 e foi ultrapassado em quase quatro horas**; a última medida foi às 13:01.

### Os critérios, um a um

1. **CI verde antes do serviço: cumprido.** O commit e7911a8 é das 00:04, e o deploy, das 11:15. A ordem entre o fim do CI e a criação do serviço é relato.
2. **Três verificações sem falhas: cumprido**, por relato. Da próxima vez, guardar a saída num arquivo.
3. **Teto no ar: cumprido**, com as duas respostas no JSONL.
4. **Frio só com hibernação confirmada: cumprido.** O processo tinha 2, 2 e 6 s de vida, menos que os 12,37, 12,37 e 17,52 s de cada medida.
5. **Custo abaixo de US$ 0,10: cumprido pela conta do serviço.** Falta comparar com o gasto cobrado.
6. Nenhum critério falhou, e nenhuma medida foi refeita. Nenhum critério exigia que as consultas respondessem: duas em dez não responderam, e a aula conta isso.
