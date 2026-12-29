# Exemplo da aula 3.11: o mesmo agente em LangGraph

Refaz em grafo o agente das aulas 3.1 a 3.5 e o compara com o laço à mão, nos casos e com a régua da 3.6. Não copia as pastas anteriores: `ponte.py` usa o exemplo da 3.6 e, por ele, os de trás. Os caches antigos são só para leitura.

## As versões

| Código | Quem conduz | Chamada e ferramentas | De onde vêm as respostas |
|---|---|---|---|
| M | laço à mão, v1 | as da etapa | gravadas de 15 a 22/12/2026 |
| M2 | o mesmo laço, com os tetos da 3.5 | as da etapa | pagas em 28/12/2026: controle do mesmo dia |
| G0 | grafo | as mesmas de M | relidas do cache da 3.4 |
| G1 | grafo | `ChatAnthropic` e um nó de ferramentas próprio | pagas em 28/12/2026 |

## Arquivos

- `ponte.py`: liga as pastas e mantém a rede fechada. Falta de cache é erro, nunca uma chamada.
- `grafo_mesma_chamada.py`: o G0 e o portão das 39 execuções.
- `grafo.py`: o G1. `modelo_gravado.py`: o `ChatAnthropic` com os padrões fixados, gravado e relido.
- `pausa.py`: aprovação de uma pessoa e retomada em outro processo.
- `comparar_grafo.py`: a medição, a régua, a regra e as tabelas.
- `servidor_local.py`: uma API de mentira, nesta máquina, para ver o que a biblioteca envia.
- `test_grafo.py`: o que o grafo garante e o que a biblioteca esconde.
- `registro.md`: critérios e regra, escritos antes de pagar, os resultados, a leitura dos erros e o que não se pode afirmar.
- `resultados/`: `portao-g0.json`, com as 39 execuções do G0; `execucoes.jsonl`, com as 128 pagas; e o gasto somado.
- `saida-refazer-2026-12-28.txt`: a saída de `python comparar_grafo.py --refazer`, que os testes comparam.
- `cache/`: as respostas da API e da busca, como vieram. Os casos são inventados; com casos reais, não guarde respostas assim.

## Rodar, sem rede e sem chave

Python 3.13 e os pacotes de `requirements.txt`, num ambiente só deste exemplo. Da pasta do exemplo:

```
python -m unittest test_grafo
python grafo_mesma_chamada.py --portao
python grafo_mesma_chamada.py c02
python grafo.py --desenho --pausa
python comparar_grafo.py
python comparar_grafo.py --refazer
```

A pausa, com um processo por linha:

```
python pausa.py pedir c02
python pausa.py aprovar c02 Ana --cair
python pausa.py continuar c02
python pausa.py limpar
```

`--cair` derruba o processo logo depois da escrita. O `continuar` termina o caso, e o escalonamento está gravado uma vez.

## O caminho pago

Já rodou inteiro, por US$ 0,18, e não paga de novo o que está em `resultados/execucoes.jsonl`. `python comparar_grafo.py --pagar piloto`, depois `dev`, `verificacao` e `regressao`, com `ANTHROPIC_API_KEY` e `VOYAGE_API_KEY`. A soma de todas as vezes para em US$ 0,25. Sem `--pagar`, nada é pago.

## Três cuidados

- **Tracing.** O `langsmith` vem junto com o LangChain. Com `LANGSMITH_TRACING` ou uma das outras três variáveis de `ponte.py` ligada, a conversa inteira sai da máquina. O exemplo se recusa a rodar assim.
- **Memória.** `pausa-local/` guarda a conversa inteira em disco. Com caso real, isso é tratar dado pessoal: `python pausa.py limpar` no fim.
- **Decisão.** O LangGraph guarda o primeiro valor do `resume` e ignora os seguintes. `pausa.py` confere e registra a decisão antes de entregá-la.
