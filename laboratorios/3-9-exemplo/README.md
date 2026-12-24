# Exemplo da aula 3.9: fluxo completo com subagente revisor

O serviço da 3.8 passa por uma revisão de segurança feita por um subagente que só lê, por um conserto planejado e por um hook que devolve o agente ao trabalho, por até três vezes, se um teste estiver vermelho.

| Arquivo | O que é |
|---|---|
| `agents/revisor-de-seguranca.md` | o subagente, versão 2; `v1` é a primeira, que achou 1 de 3 |
| `hooks/conferir_antes_de_parar.py` | hook `Stop`, versão 2: testes e avaliação sem rede, com lista permitida de variáveis; **não rodou com um agente** |
| `hooks/conferir_antes_de_parar.v1.py` | a versão instalada nas oito execuções, com os furos descritos no `registro.md` |
| `exemplo-settings.json`, `exemplo-CLAUDE.md` | permissões, hook e regras da cópia |
| `preparar_copia.py` | monta a cópia isolada, com ou sem defeitos semeados |
| `rodar.py` | cada execução de `claude -p`, com teto e saída limpa |
| `reproduzir.py` | os achados postos à prova, sem rede |
| `resultados/` | as oito execuções, os relatórios, o conserto e o custo |
| `achados.md` | o que foi feito com cada achado |
| `registro.md` | critérios, mudanças de plano, erros e pendências |

A configuração está sem o ponto no nome (`exemplo-settings.json`, `agents/`) para não valer dentro deste repositório. `preparar_copia.py` a põe em `.claude/`, na cópia.

## Sem gastar

Python 3.13, com as bibliotecas do `requirements-dev.txt` da 3.8 instaladas. Use uma pasta nova, fora do repositório. Os caminhos abaixo valem no repositório público `rota-agente-exemplo`, com `laboratorios/` na raiz; em outra estrutura, troque-os por uma pasta de fora:

```bash
python preparar_copia.py ../../../revisao/original
python preparar_copia.py ../../../revisao/semeada --semear b
python reproduzir.py ../../../revisao/original
python rodar.py custos
```

Dentro da cópia, `python -m unittest` e `python avaliar_sem_rede.py` rodam sem chave.

## Gastando da sua conta

`python rodar.py NOME PASTA_DA_COPIA` chama `claude -p`. Um nome que já está em `resultados/custos.jsonl` não roda de novo: para refazer, copie esta pasta e esvazie `resultados/` na sua cópia. As oito execuções somaram US$ 1,4462 pela estimativa do Claude Code, que pode diferir da cobrança.

O `--max-budget-usd` não é exato: a execução 7 tinha teto de US$ 0,20 e gastou US$ 0,2152.

Sessões interativas começam em modo auto desde a versão 2.1.283. Abra a cópia em modo manual:

```bash
claude --permission-mode default
```

Leia o hook antes de copiá-lo: ele roda na sua máquina, com as suas permissões, e executa os testes que o agente escreveu. As regras `deny` não alcançam o que um teste faz. Use uma cópia sem segredo e, de preferência, um contêiner.
