# Exemplo da aula 3.4: tracing, ver cada passo

Este exemplo não copia a pasta da 3.2: `ambiente.py` lê dela o código, os índices, as fatias, os prompts e os casos, e lê os caches de embeddings e de rerank da 3.2 e da 3.3, sem alteração. O que este exemplo grava fica aqui: `cache/` (só o que for novo), `traces/` e `resultados/`.

## Arquivos

- `ambiente.py`: liga o exemplo à pasta `../3-2-exemplo/`, aponta os caches da Voyage para esta pasta (com a 3.2 e a 3.3 como reserva) e lê as chaves do `.env.local` do repositório quando o exemplo vai à rede, sem imprimi-las.
- `tracing.py`: o registro de traces. `Rastreador` grava uma linha de JSONL por etapa, com tempos, tokens, custo, entrada, saída e atributos `gen_ai.*`, e mascara CPF, e-mail e nome antes de gravar. `para_otlp` converte as etapas em OTLP/JSON, e `exportar_langfuse` envia ao Langfuse por HTTP.
- `agente_rastreado.py`: o laço da 3.2 com o cache de prompt da 3.3, uma etapa por chamada ao modelo e por ferramenta, e a quarta ferramenta, `registrar_escalonamento`, ainda sem confirmação (é da 3.7). Com `aviso_no_resultado=False`, a correção do incidente da aula: o resultado de `contar_prazo` vai ao modelo sem o campo `aviso`, que fica no atributo `rota.aviso_para_pessoa` da etapa.
- `rodar.py`: roda os 13 casos de desenvolvimento da 3.2 em 3 rodadas (2 combinadas e a 3ª pela regra do `registro.md`) e o caso `m01` (dados pessoais sintéticos), grava `traces/execucoes.jsonl`, imprime o relatório e exporta os traces. Com `--chamar-correcao`, mede a correção em 7 casos e 2 séries e grava `traces/correcao.jsonl`. `TEXTO_ESCALA` é o critério da frase que manda o caso ao jurídico.
- `gravar_trace.py`: escreve `../3-4-incidente.json` e `../3-4-mascara.json`, os dados do `VisualizadorTrace`, a partir do JSONL, com o incidente escolhido pela regra do `registro.md` e os textos de `textos-dos-traces.json`.
- `textos-dos-traces.json`: título e "O que observar" de cada trace da aula, escritos à mão; tempos, tokens e custos vêm só do JSONL.
- `casos/mascara.jsonl`: o caso com nome, CPF e e-mail inventados, para testar a máscara.
- `registro.md`: a medição combinada antes de rodar, a execução real, as duas interrupções, o incidente escolhido, a correção, os `trace_id` exportados e o que mudou depois.
- `traces/`: os JSONL gravados e os logs das execuções com `--chamar` (`log-*.txt`).
- `resultados/exportados.json`: o status HTTP do Langfuse para cada trace exportado.
- `saida-rodar-2026-12-17.txt`: a saída de `python rodar.py`, que os testes da aula comparam com `--reavaliar`.

## Rodar

Da pasta do exemplo, com Python 3.10 ou mais novo, só a biblioteca padrão:

```
python rodar.py
python rodar.py --reavaliar
python gravar_trace.py
```

Com o cache versionado, nada vai à rede. `python rodar.py` refaz cada execução do cache e confere que modelo e ferramentas dão o mesmo que o JSONL gravado; `--reavaliar` lê só o JSONL. `python rodar.py --chamar` faz as chamadas que faltam, `python rodar.py --chamar-correcao` faz as da correção e `python rodar.py --exportar` envia os traces ao Langfuse; os dois leem `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` e `LANGFUSE_HOST` (ou `LANGFUSE_BASE_URL`) do ambiente ou do `.env.local`. As chaves nunca são impressas.

## Cuidado: o cache de respostas não é mascarado

`cache/mensagens/` guarda cada resposta da API como veio, para o exemplo rodar sem rede. A máscara de `tracing.py` vale para os traces, não para esse cache. No caso `m01`, nenhum dado pessoal foi parar lá só porque o modelo não repetiu nome, CPF nem e-mail; o teste da aula confere, mas não impede. Em produção, não guarde respostas da API em disco; se precisar guardar, passe o conteúdo pela mesma máscara e aplique o mesmo prazo de retenção dos traces.

## Autoria dos gabaritos

Os gabaritos destes casos e perguntas foram escritos com um modelo e **ainda não foram conferidos por uma pessoa**. Onde o campo `anotado_por` diz "escrito à mão" ou "autor", leia assim: redigido antes da execução, não gerado por script, e sem revisão humana registrada. Os arquivos `.jsonl` não foram alterados.
