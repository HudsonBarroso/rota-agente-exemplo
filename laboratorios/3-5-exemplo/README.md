# Exemplo da aula 3.5: custo por requisição e orçamento

Este exemplo não copia as pastas anteriores: `base.py` usa o rastreador e a máscara da 3.4 e, por ela, o código, os índices, as fatias, os prompts e os casos da 3.2. Os caches da 3.2, da 3.3 e da 3.4 são só para leitura. O que este exemplo grava fica aqui: `cache/`, `traces/` e `resultados/`.

## Arquivos

- `orcamento.py`: preços com data, custo de uma chamada pelo `usage`, custo do embedding e do reranker, percentis, pior caso do próximo passo, `OrcamentoRequisicao` (teto por requisição) e `TetoDiario` (teto do dia, com reserva). Só biblioteca padrão, sem depender do agente.
- `agente_com_teto.py`: o laço rastreado da 3.4 com o orçamento dentro. O modelo, o `effort`, o teto e o `task_budget` (beta) são parâmetros.
- `test_orcamento.py`: os tetos testados sem rede, com um modelo de respostas roteirizadas.
- `medir.py`: a distribuição das 40 execuções da 3.4, os tetos aplicados a elas e as séries pagas desta aula.
- `base.py`: liga o exemplo às pastas da 3.4 e da 3.2 e lê as chaves do repositório quando o exemplo vai à rede, sem imprimi-las.
- `registro.md`: preços conferidos, medição combinada antes de rodar, execução real e o que não saiu como esperado.
- `traces/execucoes.jsonl`: uma linha por etapa das séries pagas, com o custo de cada uma. `traces/log-*.txt`: os logs das execuções com `--chamar`.
- `resultados/`: tokens de embedding das consultas e o gasto acumulado do experimento.
- `saida-medir-2026-12-22.txt`: a saída de `python medir.py`, que os testes da aula comparam.

## Rodar

Da pasta do exemplo, com Python 3.10 ou mais novo, só a biblioteca padrão:

```
python -m unittest test_orcamento
python medir.py
python medir.py --reavaliar
```

Nada disso vai à rede nem pede chave. `python medir.py` refaz cada série paga do cache versionado, confere que as etapas são as do JSONL e imprime o relatório; `--reavaliar` lê só os JSONL. `python medir.py --chamar` faz as chamadas que faltarem, com `ANTHROPIC_API_KEY` e `VOYAGE_API_KEY` do ambiente ou do arquivo local do repositório, e para sozinho em US$ 0,45 somados (`TETO_EXPERIMENTO_US`).

## Três cuidados

- `cache/mensagens/` guarda as respostas da API como vieram, sem máscara. Os casos desta aula são sintéticos e sem dado pessoal; em produção, vale o aviso do README da 3.4.
- O teto vale enquanto a estimativa de 1,8 caractere por token errar para cima. Nas 166 chamadas gravadas isso aconteceu, com folga mínima de 0,6%; em outro tipo de texto, meça de novo. Tentativa que falha sem `usage` entra pelo pior caso, então um dia de rede ruim interrompe mais requisições.
- O `TetoDiario` em arquivo serve a **um** processo, com **uma** instância: a trava é dela. Com mais de um processo, a reserva precisa ser uma operação atômica num banco.
