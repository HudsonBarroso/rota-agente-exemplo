# Exemplo da aula 3.2: o laço do agente e a comparação com a linha de base

Cópia do exemplo-base da Etapa 3 (`3-exemplo-base/`), com dois arquivos novos. Os arquivos copiados não mudaram; o sha256 de cada um, com fim de linha LF, está em `registro.md` e é conferido por `scripts/testes/test_aula_3_2.py`.

## Arquivos novos

- `agente.py`: o laço sobre a API de Mensagens. Repete enquanto o `stop_reason` for `tool_use`, executa os pedidos em `ferramentas.py`, devolve todos os `tool_result` numa mensagem `user`, na ordem dos pedidos, e reenvia o `content` do modelo como veio. Tetos de iterações, de tokens acumulados e de tempo; para também em `max_tokens` e `refusal`. Devolve sempre o motivo de parada e o `usage` de cada chamada.
- `comparar.py`: a linha de base fixa da Etapa 2 (`responder.py`, uma busca e uma resposta) contra o agente, nos 13 casos de desenvolvimento de `casos-agente/` e em 8 perguntas de uma busca de `perguntas/`, 3 rodadas cada, com checagens determinísticas contra o gabarito. Grava `resultados/comparacao.json`; `--reavaliar` refaz as checagens só a partir dele. A verificação não roda aqui: é da aula 3.6.

## Rodar

Da pasta do exemplo, com Python 3.10 ou mais novo, só a biblioteca padrão:

```
python agente.py c02 1
python comparar.py
python comparar.py --reavaliar
```

Com o cache versionado, nada vai à rede. `--reavaliar` nem lê o cache: refaz as checagens sobre `resultados/comparacao.json` e o regrava, com conteúdo idêntico ao que `python comparar.py` grava do cache. O relatório da comparação está em `saida-comparar-2026-12-12.txt`. `python comparar.py --chamar` faz as chamadas que faltam, com `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY` e, com chave da plataforma da Voyage AI, `VOYAGE_BASE_URL=https://api.voyageai.com/v1`, no ambiente ou num `.env` na pasta. As chaves nunca são impressas.

## Autoria dos gabaritos

Os gabaritos destes casos e perguntas foram escritos com um modelo e **ainda não foram conferidos por uma pessoa**. Onde o campo `anotado_por` diz "escrito à mão" ou "autor", leia assim: redigido antes da execução, não gerado por script, e sem revisão humana registrada. Os arquivos `.jsonl` não foram alterados.
