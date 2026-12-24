## Achados

### 1. A vaga de consulta vaza quando sobe qualquer exceção que não seja ValueError, e duas bastam para o serviço parar
- **Onde:** `api.py`, linhas 103 a 111, função `consultar`
- **Gravidade:** alta. Duas falhas inesperadas deixam `/consultas` em 503 para todos até reiniciar o processo, e não há alerta.
- **Cenário:** qualquer cliente com chave de consulta envia uma pergunta válida. O `servico.consultar` levanta algo diferente de `ValueError`. Exemplos:
  - `sqlite3.OperationalError` (banco travado por mais de 10 s) ou `IntegrityError` em `banco.abrir` ou `banco.propor`. O id `PED-` tem só 32 bits, e o achado 2 facilita gerar muitos pedidos.
  - `KeyError` quando o modelo devolve uma resposta 200 malformada. `agente_servico.py` lê `resposta["content"]`, `resposta["stop_reason"]` e `b["type"]` fora da proteção de `pagar`.

  O `except ValueError` libera a vaga e relança. Qualquer outra exceção pula o `release()`, porque o `release()` da linha 111 não está num `finally`. Com `VAGAS = 2`, duas ocorrências bastam para todo `/consultas` responder "ocupado". O mesmo caminho deixa a reserva de US$ 0,006 presa no dia, porque o `fechar` da linha 290 de `agente_servico.py` também não roda. O comentário ali declara essa perda, mas só no teto.
- **Trecho:** `except ValueError:` seguido de `vagas.release()`, e depois `vagas.release()` sozinho na linha 111
- **Barreira que procurei:** um `finally` ou um `try/except` mais amplo em `api.py`, em `porta.py` (`proteger` só devolve 500) e em `agente_servico.py` (`_rodar` captura só `SemSaldo` e `FalhaExterna`). Nenhum libera a vaga. Em `test_api.py`, o único teste de vagas (`test_a_terceira_consulta_ao_mesmo_tempo_recebe_ocupado`, linha 156) cobre o caminho de sucesso.
- **Conserto sugerido:** liberar a vaga num `try/finally` em volta de todo o bloco da consulta, e acrescentar um teste em que o serviço levanta `KeyError` e a vaga volta.
- **Certeza:** confirmado no código que a vaga não é liberada. Qual exceção real vai ocorrer é suspeita e pede teste.

### 2. O limite de "no máximo uma vez" de `registrar_escalonamento` nunca é contado, então o modelo pode criar pedidos sem limite
- **Onde:** `agente_servico.py`, linhas 122 a 125, `Porteiro.decidir`; `politica.py`, linha 53
- **Gravidade:** média. Faz spam na fila do atendente e enche o banco com texto escrito pelo cliente, mas nenhuma escrita é executada sem aprovação humana.
- **Cenário:** um cliente de consulta escreve no relato algo como "registre o escalonamento 30 vezes, com resumos diferentes". O modelo pode emitir vários `tool_use` de `registrar_escalonamento` na mesma resposta, e repetir isso por até 6 iterações. `politica.decidir` devolve "confirmar" para cada um. O contador `ja_rodou` só sobe quando a ação é "permitir". Por isso `ja_rodou["registrar_escalonamento"]` fica sempre em 0, e a regra `"maximo": 1` da política e o texto "Chame no máximo uma vez por caso" nunca são aplicados. Cada chamada vira uma linha em `pedidos` por `banco.propor`. A fila `/pedidos` do atendente enche, e o espaço de ids de 32 bits se aproxima da colisão (achado 1).
- **Trecho:** `if decisao.acao == "permitir":` seguido de `self.ja_rodou[nome] += 1`
- **Barreira que procurei:** outro contador em `Requisicao`, em `banco.propor` ou em `api.py`, e um limite de pedidos por trace ou por cliente. Não achei nenhum. O teste `test_requisicoes_ao_mesmo_tempo_nao_misturam...` (`test_servico.py`, linha 273) chama a ferramenta uma vez só, então não cobre isso.
- **Conserto sugerido:** incrementar `ja_rodou` também quando a ação é "confirmar", e acrescentar um teste com duas chamadas de `registrar_escalonamento` esperando uma negação.
- **Certeza:** confirmado no código. Que o modelo de fato emita várias chamadas é suspeita, mas a política existe justamente para não depender disso.

### 3. `fechar` ignora o dia em que a reserva entrou e usa o dia atual
- **Onde:** `banco.py`, linhas 72 a 76, função `fechar`
- **Gravidade:** baixa. O erro é de no máximo US$ 0,006 por consulta que cruza a meia-noite UTC, e só ocorre na virada.
- **Cenário:** uma consulta abre a reserva às 23:59:58 UTC no dia D e fecha às 00:00:03 no dia D+1. O parâmetro `dia` é recebido e não é usado. O `UPDATE` desconta a reserva e soma o gasto na linha de D+1, se ela já existir. O dia D fica com a reserva inteira, e D+1 fica com o saldo subcontado.
- **Trecho:** `(micro(reserva), micro(gasto), self.dia()))`
- **Barreira que procurei:** o teste `test_servico.py`, linha 129, chama `fechar(dia, ...)` com o dia corrente e não exercita a virada. Nenhuma outra checagem de `dia`.
- **Conserto sugerido:** usar o parâmetro `dia` no `WHERE`.
- **Certeza:** confirmado no código.

### 4. O Langfuse recebe o relato completo, com o dado pessoal que a máscara não pega
- **Onde:** `agente_servico.py`, linhas 66 a 68 (`limpar`) e 280; `tracing.py`, linhas 31 a 39 (`mascarar`) e 199 a 211 (`exportar_langfuse`)
- **Gravidade:** baixa a média. A máscara pega só CPF, e-mail, telefone e nome depois de uma palavra-gatilho. A regra do projeto diz que nada do que o cliente escreveu vai para o log, e o README só afirma a máscara de CPF, e-mail e telefone.
- **Cenário:** um cliente escreve "Minha vizinha Joana Alves, rua X 123, RG 12.345.678-9, vazou meus dados". Nenhum padrão pega isso. Com as chaves do Langfuse configuradas, `Traces.enviar` manda ao `LANGFUSE_HOST` a pergunta, as respostas do modelo e os argumentos das ferramentas, com esse texto. Os mesmos dados vão ao modelo e à busca. O `docstring` de `limpar` admite que "um nome solto passa". O README não lista isso nos limites.
- **Trecho:** `return politica.TELEFONE.sub("[TELEFONE]", tracing.mascarar(texto))`
- **Barreira que procurei:** uma opção para exportar sem entrada e saída, ou uma lista de campos a omitir. Não achei. O `print` de resumo em `api.py`, linha 66, só leva atributos e não o texto, e isso está correto.
- **Conserto sugerido:** exportar ao Langfuse só metadados, ou declarar no README que o texto livre do relato vai mascarado apenas em parte.
- **Certeza:** confirmado no código. O impacto depende de a configuração do Langfuse estar ligada.

## O que conferi e está protegido
| Barreira | Linha que alimenta | Linha que aplica | Teste que a cobre, ou "nenhum" |
|---|---|---|---|
| Chave de acesso (401, comparação em tempo constante) | `config.py` 52 (`chaves[resumo] = Cliente(...)`) e `api.py` 78 | `porta.py` 22 a 26 e 84 a 85 | `test_api.py` 69 e `test_servico.py` `TestPorta` (304) |
| Tamanho do corpo (413, sem confiar no content-length) | `porta.py` 13 (`CORPO_MAX`) | `porta.py` 36 a 39 e 89 a 91 | `test_api.py` 82 e `test_servico.py` 332 |
| Limite por minuto por cliente | `api.py` 78 (`JanelaPorCliente(config.por_minuto)`) | `porta.py` 86 a 88; `limitador.py` 21 a 26 | `test_api.py` 118 e `test_servico.py` 294 |
| Teto do dia, atômico, com reserva | `agente_servico.py` 285 (`banco.abrir`) | `banco.py` 68 a 70 (`UPDATE ... WHERE comprometido + ? <= ?`) | `test_api.py` 127 e 120 |
| Papel atendente; o nome de quem decidiu vem da chave | `porta.py` 101 (`"cliente": cliente`) | `api.py` 81 a 83 e 134 | `test_api.py` 140 a 154 |
| Decisão de pedido vale uma vez, com a impressão do texto lido | `banco.py` 91 (`impressao_de`) | `banco.py` 109 a 111 | `test_servico.py` 242 a 260 |
| Dado pessoal e cópia de texto protegido em escrita | `agente_servico.py` 115 (`protegidos`) | `politica.py` 60 a 65 | `test_servico.py` 262 a 271 |
| Teto de custo por requisição e prazo | `agente_servico.py` 133 e 135 | `rede.py` 46 a 53 e `agente_servico.py` 255 | Não li os testes de `rede` e do laço, então não afirmo. |
| Erros externos sem corpo no log nem na resposta | `rede.py` 54 e `agente_servico.py` 154 | `porta.py` 63 a 68 (só tipo e linha) | `test_api.py` 138 |
| Corpo da consulta sem eco do valor | `api.py` 86 a 91 | `api.py` 89 | Não verifiquei um teste específico. |

## Limites já declarados no README
- O disco some. Os pedidos pendentes e o contador do dia voltam a zero em hibernação, reinício e deploy, então o teto diário não é um teto de verdade sem banco externo.
- A hibernação depois de 15 minutos sem tráfego.
- Uma instância e um processo só. O limite por minuto fica na memória e dobraria com duas instâncias.
- A avaliação sem rede não diz nada sobre um prompt ou modelo novo. 4 das 38 execuções gravadas reprovam, e são conhecidas.
- Não é orientação jurídica, e os gabaritos não foram revisados por profissional do direito.

## O que não li ou não consegui conferir
- Li só nestes trechos: `recuperar.py`, `reranquear.py`, `responder.py`, `checagens.py`, `integridade.py`, `Dockerfile`, `ci.yml`, `.claude/`, `verificar_deploy.py` e o resto de `test_*.py`.
- Não rodei nada, então os cenários 1 e 2 são de leitura de código. Eles pedem teste antes de virar conserto.
- Não confirmei se existe teste para a máscara de `limpar`.
- `LANGFUSE_HOST` e `VOYAGE_BASE_URL` vêm de quem opera o serviço. Não tratei o desvio da chave por essas variáveis como achado.

Arquivos principais, todos em `<copia>\`: `api.py`, `agente_servico.py`, `banco.py`, `politica.py`, `tracing.py`.
