# Exemplo da aula 3.6: avaliar o agente

Avalia a linha de base da Etapa 2 e as versões do agente nos mesmos casos, com a mesma régua. Não copia as pastas anteriores: `ligacao.py` usa o agente com teto da 3.5 e, por ele, o rastreador da 3.4 e o código, os índices, as fatias e o prompt v1 da 3.2. Os caches antigos são só para leitura; o que este exemplo grava fica aqui.

## Arquivos

- `casos-agente/casos.jsonl` (13 casos, desenvolvimento) e `casos-agente-verificacao/casos.jsonl` (8, verificação): 21 casos de vários passos, com resposta e fatias esperadas, ferramentas obrigatórias e proibidas, escalar ou não e, onde há data, o prazo. `casos-agente/guia-de-anotacao.md`: a regra de cada campo.
- `checagens.py`: a régua. Oito checagens no código, sem modelo.
- `avaliar_agente.py`: roda, grava e resume. Traz as versões do agente, o teto de gasto e as tabelas da aula.
- `test_avaliar.py`: cada checagem nos dois sentidos, e a conta da calibração com rótulos inventados.
- `prompts/`: as versões do agente escritas nesta aula e o prompt do juiz.
- `juiz.py` e `anotacao/`: as planilhas para uma pessoa anotar, o juiz por modelo e a calibração dele.
- `gravar_laboratorio.py`: gera `../3-6-trajetorias-c07.json`, o laboratório da aula.
- `registro.md`: critérios, regra de decisão e amostras, escritos antes de rodar, e o que aconteceu depois.
- `resultados/`: `execucoes.jsonl` (uma linha por execução, com os passos), logs das chamadas e gasto acumulado. `saida-avaliar-2026-12-22.txt`: a saída de `python avaliar_agente.py`, que os testes da aula comparam.

## Rodar

Da pasta do exemplo, com Python 3.10 ou mais novo, só a biblioteca padrão:

```
python -m unittest test_avaliar
python avaliar_agente.py --reavaliar
python avaliar_agente.py
```

Nada disso vai à rede nem pede chave. `--reavaliar` aplica a régua às execuções gravadas, em cerca de um segundo: é o que se roda depois de mexer numa checagem. Sem opção, o programa refaz cada execução do cache e confere que ela sai igual à gravada (alguns minutos).

`--chamar dev <versão>`, `--chamar verificacao` e `--chamar regressao` pagam o que falta, com `ANTHROPIC_API_KEY` e `VOYAGE_API_KEY`, e param em US$ 0,45 somados. A verificação se recusa a rodar duas vezes.

## O que falta: a anotação de uma pessoa

Quem escreveu este exemplo é um modelo, e não há registro de uma pessoa conferindo nada aqui. **Se você vai anotar, faça isso antes de ler a aula 3.6 e o `registro.md`**: os dois contam o que cada versão errou. A ordem dos passos importa, porque a planilha de respostas traz a resposta de referência, que sai do gabarito.

1. **Confira o gabarito**, em `anotacao/conferir-gabarito.csv`: os 21 casos e as 8 perguntas da regressão, com o texto das fatias e as ferramentas obrigatórias e proibidas. Preencha `gabarito_correto` (sim ou não), `observacao` e `conferido_por`. As regras estão em `casos-agente/guia-de-anotacao.md`; leia ao menos as linhas 11 (quando escalar), 18 (compra pela internet), 19 (início do prazo de conserto) e 22 (remissão a outro artigo). Dois pontos em aberto dependem de você: se o c07 exige mesmo o art. 46 e se a q14 deve escalar.
2. **Corrija os casos à mão.** Nenhum código lê esse CSV. As mudanças vão para `casos-agente/casos.jsonl` e `casos-agente-verificacao/casos.jsonl`, com `conferido_por` preenchido; as da regressão, para `casos()` em `avaliar_agente.py`. Escreva cada mudança no `registro.md`.
3. **Aplique a régua de novo**, com `python avaliar_agente.py --reavaliar`. Se um caso de verificação mudou, os resultados dele já tinham sido vistos: publique os dois números, o de antes e o de depois da correção, e diga por quê. Uma mudança no c07 também muda a condição dele na regra de decisão.
4. **Gere a planilha de respostas outra vez**, com `python juiz.py planilha`. A que está na pasta usa o gabarito atual. O comando não mexe em `conferir-gabarito.csv` já preenchido e recusa apagar respostas já anotadas.
5. **Só então anote** `anotacao/respostas-para-anotar.csv`: `conclusao_correta` e `afirmacoes_sustentadas` (sim ou não) e `anotado_por`. Os critérios estão em `prompts/juiz.v1.system.txt`. Não abra `chave.json` antes de terminar, não apague linhas e salve como **CSV UTF-8**, separado por ponto e vírgula. Só os rótulos são lidos da planilha; o conteúdo que vai ao juiz sai da fonte.

A planilha não diz de qual sistema veio cada resposta, mas a cegueira é parcial: a linha de base recusa sempre com a mesma frase, e algumas respostas do agente citam um protocolo.

Depois vem o juiz, que é pago e precisa de autorização: `python juiz.py julgar ajuste`, a leitura das discordâncias, `python juiz.py julgar medida` e `python juiz.py calibrar`. O código para em **US$ 1,00**, somadas todas as versões do prompt. O uso provável das duas partes é de cerca de US$ 0,40, estimado pelo tamanho dos textos. O pior caso das duas é US$ 1,32, acima do limite: se ele se aproximar, o programa para no meio, e não gasta mais. Se o prompt do juiz mudar, crie os arquivos `prompts/juiz.v2.*` e troque `VERSAO` em `juiz.py`; os julgamentos de cada versão ficam em arquivos separados.

## Três cuidados

- `cache/mensagens/` guarda respostas da API como vieram. Os casos são sintéticos; com casos reais, vale a máscara da 3.4.
- A régua confere o que o código consegue conferir. Uma resposta com as fatias certas e a conclusão errada passa.
- Execução que caiu por erro da API conta como falha, e o motivo fica em `registro.md`.
