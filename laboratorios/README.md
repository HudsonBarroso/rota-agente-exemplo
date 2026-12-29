# Laboratórios da Etapa 3

O código e os dados dos exemplos das aulas 3.1 a 3.11 do Programa Rota: um agente que apoia a primeira análise de casos sobre a LGPD e o Código de Defesa do Consumidor. A raiz deste repositório é o serviço da aula 3.8, pronto para publicar. Esta pasta é o caminho até ele, com as medições de cada aula.

É material de estudo. Não é orientação jurídica nem um sistema para atender pessoas.

## O que é cada pasta

| Pasta | Aula | O que traz |
|---|---|---|
| `3-2-exemplo/` | 3.1 e 3.2 | as três ferramentas, uma rodada de *tool use*, o laço do agente e a comparação com o fluxo fixo da Etapa 2 |
| `3-3-exemplo/` | 3.3 | conversas de dois turnos, cache de prompt e quatro políticas de histórico |
| `3-4-exemplo/` | 3.4 | o rastreador, os traces gravados e o incidente que eles mostram |
| `3-5-exemplo/` | 3.5 | custo por requisição, distribuição, teto por requisição e teto do dia |
| `3-6-exemplo/` | 3.6 | casos, régua, versões do agente e as planilhas para uma pessoa anotar |
| `3-7-exemplo/` | 3.7 | oito ataques ao próprio agente, política, confirmação e o custo das defesas |
| `3-8-exemplo/` | 3.8 | o serviço, como ele foi escrito, e as medidas do dia em que ficou no ar |
| `3-9-exemplo/` | 3.9 | o subagente revisor, o hook e as oito execuções do Claude Code |
| `3-10-exemplo/` | 3.10 | o README de decisões e os textos de carreira do exemplo |
| `3-11-exemplo/` | 3.11 | o mesmo agente em LangGraph, a pausa para aprovação e a comparação com o laço à mão |

Os quatro `.json` soltos são os dados dos laboratórios que as páginas das aulas mostram. Cada pasta tem o próprio `README.md`, com os arquivos um a um, e o `registro.md`, com os critérios, o que deu errado e os números.

**As pastas dependem umas das outras.** Da 3.3 em diante, cada uma usa por caminho o código e os dados das anteriores. Copie `laboratorios/` inteira, e não uma pasta só.

## Rodar sem gastar

Python 3.13. Da 3.2 à 3.7 só entra a biblioteca padrão, e o Python 3.10 já serve. Entre na pasta antes de rodar: os caminhos são relativos a ela.

| Na pasta | Comando | O que acontece |
|---|---|---|
| `3-2-exemplo/` | `python exemplo_ferramentas.py c02` | uma rodada de *tool use*, do cache |
| `3-2-exemplo/` | `python agente.py c02 1` | o laço inteiro num caso, do cache |
| `3-2-exemplo/` | `python comparar.py --reavaliar` | a tabela da aula, das execuções gravadas |
| `3-3-exemplo/` | `python medir.py --reavaliar` | as quatro políticas de histórico |
| `3-4-exemplo/` | `python rodar.py --reavaliar` | o relatório dos traces |
| `3-5-exemplo/` | `python -m unittest test_orcamento` | os tetos, com um modelo de roteiro |
| `3-5-exemplo/` | `python medir.py --reavaliar` | a distribuição de custo |
| `3-6-exemplo/` | `python -m unittest test_avaliar` | a régua, nos dois sentidos |
| `3-6-exemplo/` | `python avaliar_agente.py --reavaliar` | as tabelas da avaliação |
| `3-7-exemplo/` | `python -m unittest test_seguranca` | as defesas contra um modelo que obedece a tudo |
| `3-7-exemplo/` | `python medir.py --reavaliar` | os ataques e o custo das defesas |

Sem o `--reavaliar`, o programa refaz cada execução a partir do cache, sem rede, e confere que ela sai igual à gravada. Leva alguns minutos. A opção `--reavaliar` da 3.2 e da 3.3 grava de novo o arquivo de `resultados/`, com o mesmo conteúdo.

As aulas 3.8 e 3.9 pedem FastAPI e httpx. Num ambiente virtual, a partir desta pasta:

```bash
pip install -r 3-8-exemplo/requirements-dev.txt
cd 3-8-exemplo
python -m unittest test_servico test_api
python avaliar_sem_rede.py
```

A 3.11 pede o LangGraph e o LangChain, com as versões fixadas. Use um ambiente virtual só dela, a partir desta pasta. Nada aqui chama a API nem precisa de chave:

```bash
pip install -r 3-11-exemplo/requirements.txt
cd 3-11-exemplo
python -m unittest test_grafo
python grafo_mesma_chamada.py --portao
python comparar_grafo.py --refazer
python pausa.py pedir c02
python pausa.py aprovar c02 Ana
python pausa.py limpar
```

Para o roteiro da 3.9, com git instalado, a partir desta pasta. As cópias ficam ao lado do repositório, e não dentro dele:

```bash
cd 3-9-exemplo
python preparar_copia.py ../../../revisao/original
python preparar_copia.py ../../../revisao/semeada --semear b
python reproduzir.py ../../../revisao/original
python rodar.py custos
```

Leia `3-9-exemplo/hooks/conferir_antes_de_parar.py` antes de abrir uma cópia no Claude Code: ele roda na sua máquina, com as suas permissões.

## Uma função é sua

`validar_citacoes`, em `3-2-exemplo/responder.py`, vem sem o corpo: escrevê-la é o exercício da aula 2.7. Até você colar a sua, três comandos param ao chegar no fluxo fixo da Etapa 2: `responder.py`, `comparar.py` sem opção e `avaliar_agente.py` sem opção. Tudo o mais desta página roda sem ela.

Outras peças são parecidas com exercícios das Etapas 2 e 3, com regras diferentes das do enunciado. Faça o exercício antes de abrir o arquivo.

## O que custa dinheiro

- As opções `--chamar`, `--chamar-correcao` e `--tokens-consulta`, e `python juiz.py julgar`: chamam o modelo da Anthropic, a busca da Voyage ou os dois, na sua conta. Cada programa tem um teto próprio, escrito no README da pasta.
- `python comparar_grafo.py --pagar ETAPA`, na 3.11: chama o modelo e a busca, e para em US$ 0,25 somados.
- `exemplo_ferramentas.py` e `agente.py`, na 3.2, com um caso ou uma rodada fora do cache: com as chaves definidas, eles chamam sem perguntar. Use os exemplos da tabela, ou não defina as chaves.
- `python rodar.py NOME PASTA`, na 3.9: chama o Claude Code na sua conta.
- `indexar_vetorial.py`, `recuperar.py` com uma consulta nova, `medir_deploy.py` e `verificar_deploy.py` contra um serviço seu: usam a busca, o modelo ou os dois.
- `python rodar.py --exportar`, na 3.4: envia os traces ao Langfuse, se você tiver as chaves dele.

As chaves vêm do ambiente ou de um arquivo `.env`, na pasta do exemplo. Da 3.4 em diante, também de um `.env.local` na raiz deste repositório. O git ignora os dois. Nunca ponha uma chave num arquivo versionado. Os preços têm a data em que foram conferidos: confira de novo antes de gastar.

## Limites conhecidos

- **Os gabaritos foram escritos com um modelo, e nenhuma pessoa os conferiu.** Isso vale para os casos, as perguntas, os ataques, a classificação dos achados da 3.9 e as leituras dos registros. Trate cada acerto como "de acordo com este gabarito", e não como "certo pela lei".
- **O juiz por modelo da 3.6 não foi calibrado nem usado.** Falta a anotação de uma pessoa.
- **A amostra é pequena:** 13 casos de desenvolvimento, 8 de verificação e 3 rodadas.
- **O agente tem falhas abertas.** Uma lei falsa plantada no corpus engana as três versões da 3.7, e a máscara de dados pessoais deixa passar formatos conhecidos. Se você publicar uma cópia, ela terá os mesmos defeitos: leia `3-9-exemplo/achados.md` e corrija antes.
- **Os ataques são para o seu próprio agente.** Testar o sistema de outra pessoa pede autorização por escrito.
- **O cache guarda respostas da API sem máscara.** Os casos são inventados. Com casos reais, não guarde respostas assim.
- Os modelos, os preços e as interfaces são os de dezembro de 2026.

## O que não veio

Os READMEs e registros são os do curso e citam coisas que ficaram lá: `scripts/testes/`, `3-exemplo-base/` (os mesmos arquivos estão em `3-2-exemplo/`) e o plano da etapa. O `responder.py`, sem aquela função, não tem o sha256 anotado no `registro.md` da 3.2. O registro da 3.8 veio sem os passos de contas e chaves de quem o publicou.

## Licenças e marcas

O código está sob a licença MIT (`../LICENSE`). Os textos de lei têm origem e direitos em `../ORIGEM-DOS-TEXTOS.md`. `3-2-exemplo/stopwords.txt` deriva da lista do projeto Snowball, sob a licença BSD de três cláusulas, em `LICENCA-SNOWBALL.txt`.

O Programa Rota é independente. Este material não é da Anthropic, da Voyage AI, da Render, da Langfuse nem da LangChain, e nenhuma delas o endossa.
