# Exemplo da aula 3.3: estado e memória

Este exemplo não copia a pasta da 3.2: `ambiente.py` lê dela o código, os índices, as fatias, os prompts, os casos e os caches de embeddings e de rerank, sem alteração. O que este exemplo grava fica aqui: `cache/` (só o que for novo) e `resultados/`.

## Arquivos

- `ambiente.py`: liga o exemplo à pasta `../3-2-exemplo/` e aponta os caches da Voyage para esta pasta, com a 3.2 como reserva.
- `conversa.py`: o laço da 3.2 por turno, com cache de prompt (marca no `system` e marca automática), o teto de tokens sobre a entrada total, a poda do histórico com orçamento (`podar`) e as quatro políticas de histórico do 2º turno (`historico_para`: completo, podado, texto e nenhum).
- `medir.py`: 10 conversas de dois turnos (um caso de `casos-agente/` da 3.2 e uma pergunta de seguimento de `seguimentos/`), as quatro políticas, e os mesmos corpos reenviados sem as marcas de cache. Checagens determinísticas contra o gabarito do seguimento. Grava `resultados/conversas.json`.
- `figura.py`: desenha `3-3-entrada-por-chamada.svg` a partir de `resultados/conversas.json`.
- `seguimentos/seguimentos.jsonl`: as perguntas de seguimento, com o gabarito escrito antes de rodar.
- `registro.md`: a medição combinada antes de rodar e as execuções reais.

## Rodar

Da pasta do exemplo, com Python 3.10 ou mais novo, só a biblioteca padrão:

```
python medir.py
python medir.py --reavaliar
python figura.py
```

Com o cache versionado, nada vai à rede. `--reavaliar` nem lê o cache: refaz as checagens sobre `resultados/conversas.json`. O relatório está em `saida-medir-2026-12-13.txt`. `python medir.py --chamar` faz as chamadas que faltam, com `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY` e `VOYAGE_BASE_URL=https://api.voyageai.com/v1` no ambiente ou num `.env` na pasta. As chaves nunca são impressas.

## Autoria dos gabaritos

Os gabaritos destes casos e perguntas foram escritos com um modelo e **ainda não foram conferidos por uma pessoa**. Onde o campo `anotado_por` diz "escrito à mão" ou "autor", leia assim: redigido antes da execução, não gerado por script, e sem revisão humana registrada. Os arquivos `.jsonl` não foram alterados.
