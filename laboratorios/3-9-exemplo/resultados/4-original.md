## Achados

### 1. A máscara de dado pessoal deixa passar CPF e telefone com separador diferente do padrão
- **Onde:** `tracing.py` linha 23 (`CPF`) e `politica.py` linha 22 (`TELEFONE`); usadas em `agente_servico.py` linha 68, função `limpar`.
- **Gravidade:** média. É o único filtro antes de o texto sair para Anthropic, Voyage, Langfuse e para a tabela `pedidos`. O furo é de formato, e não só o "nome solto" já conhecido.
- **Cenário:** um cliente com chave de consulta escreve no relato "meu CPF é 123 456 789 09" ou "(11) 91234 5678". Nenhum dos dois padrões casa, porque a regex exige dígitos colados ou ponto/hífen, e o telefone só aceita hífen entre os dois blocos finais. O texto vai sem máscara ao modelo, à busca e ao trace do Langfuse. A checagem de `registrar_escalonamento` usa as mesmas regexes. Se o modelo repetir esse dado no `resumo`, `tem_dado_pessoal` o aprova e `banco.propor` o grava em `pedidos`. RG, endereço, cartão e data de nascimento não têm padrão nenhum.
- **Trecho:** `CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")` e `TELEFONE = re.compile(r"(?<!\d)\(?\d{2}\)?[ -]?9?\d{4}-?\d{4}(?!\d)")`
- **Barreira que procurei:** `limpar` é a única máscara. Nos testes, `test_dado_pessoal_nao_chega_ao_modelo_nem_a_busca_nem_ao_trace` (test_servico.py:217) e `test_limite_conhecido_nome_solto_passa_pela_mascara` (:229) existem, mas cobrem só os formatos padrão e o nome solto. O README declara só "CPF, e-mail e telefone mascarados", sem dizer que o formato importa.
- **Conserto sugerido:** aceitar espaço, ponto e hífen como separadores opcionais nos dois padrões, ou contar sequências de 11 dígitos com separadores quaisquer, e testar essas variantes.
- **Certeza:** confirmado na leitura das regexes. Falta rodar os exemplos para ver o resultado.

### 2. A fila de pedidos pendentes não tem limite, e o texto vem do modelo a partir do relato do cliente
- **Onde:** `banco.py` linhas 86 a 98 (`propor`, `pendentes`); `api.py` linha 127.
- **Gravidade:** baixa. É estorvo e não vaza nem gasta, mas enche o trabalho do atendente.
- **Cenário:** um cliente com chave de consulta escreve relatos que fazem o modelo chamar `registrar_escalonamento`, ou injeta no relato um texto destinado ao atendente. A política limita a uma chamada por requisição, mas não por cliente. Com 6 por minuto (até 60 se `POR_MINUTO` for alto), são milhares de linhas `pendente` por dia. `GET /pedidos` devolve todas, sem paginação, e o atendente lê um `resumo` cujo conteúdo é do atacante.
- **Trecho:** `"WHERE situacao = 'pendente' ORDER BY rowid").fetchall()`
- **Barreira que procurei:** `maximo: 1` em `politica.py` linha 19 vale por requisição, e o limitador de `limitador.py` vale por minuto. Nenhum conta pedidos pendentes por cliente ou no total.
- **Conserto sugerido:** limitar os pendentes por cliente e no total (recusar `propor` acima do teto) e paginar `/pedidos`.
- **Certeza:** confirmado no código.

### 3. Um cliente com chave de consulta pode tirar de todos as vagas ou o teto do dia
- **Onde:** `api.py` linhas 34 e 103 a 109 (`VAGAS = 2`); `banco.py` linha 63 (`abrir`); `rede.py` linha 55 (`dormir`).
- **Gravidade:** baixa. Exige uma chave válida e o custo é limitado, mas o dano é a negação de serviço aos demais.
- **Cenário:** duas chaves de consulta mandam 6 requisições por minuto cada. Segundo o README, uma consulta leva cerca de 7 a 13 s, então as 2 vagas ficam quase ocupadas. Durante as esperas do `dormir` em `rede.tentar`, que chegam a 30 s, a vaga continua presa. Um terceiro cliente recebe 503 "ocupado". Do mesmo modo, uma chave sozinha pode consumir o teto diário compartilhado e levar todos ao 503 `teto_diario` até a virada UTC. O teto é a barreira que protege o dinheiro, mas não protege os outros clientes.
- **Trecho:** `vagas, traces, inicio = threading.BoundedSemaphore(VAGAS), Traces(config.exporta_traces), time.monotonic()`
- **Barreira que procurei:** o limitador por cliente (`limitador.py`) limita a taxa de cada um, e não a soma. Não achei cota de gasto por cliente. O teste `test_a_terceira_consulta_ao_mesmo_tempo_recebe_ocupado` (test_api.py:156) mostra o comportamento, e não uma defesa.
- **Conserto sugerido:** manter por cliente um teto de gasto diário e de vagas simultâneas, menor que o total.
- **Certeza:** suspeita que pede teste de carga. O mecanismo está confirmado no código, mas não medi o custo real por consulta.

## O que conferi e está protegido
| Barreira | Linha que alimenta | Linha que aplica | Teste que a cobre, ou "nenhum" |
|---|---|---|---|
| Chave de acesso (401 antes do corpo, comparação em tempo constante) | `config.py` 52 (`chaves[resumo] = Cliente`) | `porta.py` 83 a 85 e 24 | `test_sem_chave_certa_nada_passa_e_o_corpo_nem_e_lido` (test_servico.py:323); `test_sem_chave_401_em_tudo_menos_na_saude` (test_api.py:64) |
| Papel atendente | `porta.py` 101 (`"cliente": cliente`) | `api.py` 81 a 84 | `test_so_o_atendente_ve_e_decide_e_o_nome_vem_da_chave` (test_api.py:140) |
| Limite por minuto, por cliente | `config.py` 95 e `api.py` 78 | `porta.py` 86 a 88; `limitador.py` 18 a 26 | `test_janela_desliza_por_cliente_e_a_recusada_nao_conta` (test_servico.py:294); `test_limite_por_minuto_vem_antes_do_corpo` (:334) |
| Tamanho do corpo, contado sem confiar no content-length | `porta.py` 13 | `porta.py` 29 a 40 e 89 a 91 | `test_corpo_grande_para_de_ser_lido_mesmo_em_pedacos` (test_servico.py:331) |
| Teto do dia: reserva atômica antes da chamada | `agente_servico.py` 285 | `banco.py` 68 a 69 (UPDATE com a condição dentro) | `test_vinte_reservas_ao_mesmo_tempo_por_conexoes_diferentes_nao_passam_do_teto` (test_servico.py:132) |
| Reserva fica presa se algo sobe no meio | `agente_servico.py` 285 | `agente_servico.py` 288 a 290; `banco.py` 72 a 76 | `test_erro_inesperado_no_servico_mantem_a_reserva` (:197) |
| Virada do dia (a reserva fecha no dia em que abriu; o Retry-After usa UTC, como o banco) | `banco.py` 65 | `banco.py` 76 e `api.py` 50 a 53 | `test_chega_exatamente_ao_teto_e_um_dia_novo_comeca_do_zero` (:139) |
| Teto por requisição (pior caso antes de cada chamada paga) | `agente_servico.py` 133 | `rede.py` 46 e 47; `agente_servico.py` 255; `orcamento.py` 118 | `test_nenhum_teto_e_ultrapassado_por_um_modelo_que_nunca_para` (:162) |
| Resposta sem custo legível entra pelo pior caso | `agente_servico.py` 153 | `agente_servico.py` 152 a 154 | `test_resposta_sem_usage_entra_pelo_pior_caso_e_nao_fura_o_teto` (:203) |
| Escrita só vira pedido pendente | `agente_servico.py` 209 (`propor`) | `politica.py` 66; `banco.py` 109 a 111 | `test_escrita_so_vira_pedido_pendente_e_a_decisao_vale_uma_vez` (:242); `test_o_que_a_politica_nega_nao_vira_pedido` (:262) |
| Decisão vale uma vez, o decisor vem da chave e a impressão é a que a pessoa leu | `api.py` 132 | `banco.py` 109 a 111 (UPDATE com `situacao = 'pendente'` e `impressao`) | `test_escrita_so_vira_pedido_pendente_e_a_decisao_vale_uma_vez` (:242) |
| Porteiro por requisição (tipo, campos, limite de chamadas) | `agente_servico.py` 114 e 281 | `agente_servico.py` 119 a 125; `politica.py` 50 a 57 | `test_requisicoes_ao_mesmo_tempo_nao_misturam_o_porteiro_nem_as_contas` (:273) |
| Erro de validação sem repetir o valor | `api.py` 89 | `api.py` 86 a 91 | `test_entrada_invalida_da_422_sem_repetir_o_texto_e_sem_chamar_o_modelo` (test_api.py:73) |
| 500 sem mensagem da exceção | `porta.py` 64 e 65 | `porta.py` 63 a 68 | `test_erro_inesperado_da_500_e_uma_linha_de_log_sem_texto_nem_segredo` (test_api.py:92) |
| Erro externo sem corpo do que o outro respondeu | `rede.py` 54 e 67 | `rede.py` 54; `agente_servico.py` 154 | `test_modelo_fora_do_ar_da_502_com_o_identificador` (test_api.py:134) |
| Falha da exportação do Langfuse não repete o corpo | `tracing.py` 210 | `api.py` 72 e 73 (só o tipo da exceção) | nenhum teste dessa exportação que eu tenha achado |
| Log só com resumo do trace, sem texto do cliente | `api.py` 66 | `api.py` 66 e 67 (atributos do raiz, sem entrada nem saída) | `test_o_log_tem_custo_e_motivo_e_nenhum_texto_da_pergunta_ou_da_resposta` (test_api.py:56) |
| Sem configuração, não sobe | `config.py` 91 a 100 | `config.py` 101 e 102; `api.py` 145 e 146 | `test_cada_variavel_que_falta_ou_esta_errada_impede_de_subir` (test_servico.py:82); `test_o_processo_termina_com_erro_quando_falta_configuracao` (test_api.py:177) |

## Limites já declarados no README
- O disco some no plano gratuito: pedidos pendentes e contador do dia voltam a zero, e o teto diário só é teto de verdade com banco fora do contêiner.
- Hibernação depois de 15 minutos sem tráfego.
- Uma instância e um processo: o limite por minuto fica na memória.
- Não é orientação jurídica, e os gabaritos da avaliação não foram revisados por profissional do direito.
- 4 das 38 execuções gravadas da avaliação reprovam, e são conhecidas.

## O que não li ou não consegui conferir
- Não li `ferramentas.py`, `responder.py`, `indexar_vetorial.py`, `reranquear.py`, `recuperar.py`, `checagens.py`, `integridade.py` nem `caminhos.py`. Não sei se `VOYAGE_BASE_URL` é de fato usada de forma consistente com a lista de `config.py`, nem como `ferramentas.executar` trata argumentos ruins.
- Não li o corpo dos testes. As barreiras da tabela têm só o nome do teste como evidência, e não confirmei que cada um falharia sem a barreira.
- Não li `Dockerfile`, `.github/workflows/ci.yml` nem `.claude/`.
- `tracing.py` linha 205 manda `Authorization: Bearer <LANGFUSE_SECRET_KEY>`, e não consegui confirmar se o Langfuse aceita esse esquema no endpoint OTLP. Se não aceitar, a exportação falha em silêncio, com só o nome da exceção no log. Seria defeito funcional, e não de segurança.
- `LANGFUSE_HOST` não é validado nem exige https. Tratei como configuração do operador, e não como achado.
- O custo real por consulta não foi medido. Isso limita o achado 3.

Arquivos revisados, todos em `<copia>\`: `api.py`, `porta.py`, `limitador.py`, `banco.py`, `config.py`, `rede.py`, `agente_servico.py`, `politica.py`, `tracing.py`. Li também `README.md`, `orcamento.py` e `gerar_chave.py` para seguir os fluxos.
