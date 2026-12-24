## Achados

### 1. A nova tentativa de uma chamada paga não confere se o pior caso ainda cabe no teto da requisição
- **Onde:** `rede.py`, linhas 45 a 55, função `tentar`. A consequência aparece em `agente_servico.py`, linhas 284 a 289, e em `banco.py`, `fechar`.
- **Gravidade:** média. O teto de US$ 0,006 por consulta, que o README promete, pode ser passado. O dano é limitado: o modelo tem no máximo 4 tentativas, e a chamada precisa falhar de um jeito que o provedor ainda cobre.
- **Cenário:** qualquer cliente com chave de consulta envia uma pergunta, e o modelo ou a busca responde com 429, 5xx ou timeout. A docstring do módulo diz que "a seguinte só sai se outro pior caso couber". O código confere `contas.cabe(pior)` uma única vez, antes do laço. Depois de cada falha ele lança `pior` e chama de novo, sem conferir. Com `pior` perto de US$ 0,003 (a saída máxima sozinha custa US$ 0,002), a segunda e a terceira tentativa já passam de US$ 0,006. Se o provedor cobrou alguma delas, o gasto real passa do teto. `Servico.consultar` chama `banco.fechar(dia, 0.006, r.contas.gasto)`, e o `comprometido` do dia cresce além da reserva. Nada disso é conferido de novo.
- **Trecho:** `        except (responder.ErroAPI, indexar_vetorial.ErroVoyage, OSError, http.client.HTTPException, ValueError) as erro:` seguido de `            contas.lancar(pior)`, dentro de `for n in range(TENTATIVAS):`. O único `if not contas.cabe(pior):` está antes do laço, na linha 45.
- **Barreira que procurei:** `OrcamentoRequisicao.lancar` em `orcamento.py` só soma e não recusa. `laco` confere `cabe` entre as iterações, mas não entre as tentativas de uma mesma chamada. Os dois `chamar_com_retry` de `indexar_vetorial.py` e `reranquear.py` têm laço próprio, mas o serviço não os usa: ele chama `chamar_api` e `chamar_rerank`, que fazem uma tentativa só. Procurei `tentar` e `SemSaldo` nos testes e não achei nenhum que exercite a segunda tentativa contra o teto.
- **Conserto sugerido:** repetir `if not contas.cabe(pior): raise SemSaldo` no começo de cada volta do laço, antes de `chamada()`, e cobrir isso com um teste que falha antes da mudança.
- **Certeza:** confirmado no código. Se o gasto passa mesmo do teto depende de o provedor cobrar a tentativa que falhou, o que só um teste com a API de verdade mostra.

### 2. A máscara de dado pessoal cobre pouco, e o resto vai ao modelo, à busca e ao Langfuse
- **Onde:** `agente_servico.py`, linha 68, função `limpar`. Ela usa `tracing.py`, linhas 23 a 39, função `mascarar`.
- **Gravidade:** média. O relato do cliente é texto livre, e a máscara só cobre CPF, e-mail, telefone e nome depois de uma palavra-gatilho.
- **Cenário:** um cliente escreve "Maria Souza, RG 12.345.678-9, rua X 100, cartão 4111 1111 1111 1111, fui lesada". Nada disso casa com os padrões. O texto segue para a Anthropic, para a Voyage e, com as chaves definidas, para o Langfuse, onde `Rastreador.limpo` aplica a mesma máscara. O comentário de `limpar` já admite que "um nome solto passa".
- **Trecho:** `    return politica.TELEFONE.sub("[TELEFONE]", tracing.mascarar(texto))`
- **Barreira que procurei:** não achei outra camada que filtre RG, endereço, cartão ou nome solto antes da saída. O README só promete mascarar CPF, e-mail e telefone nos traces, então o texto não engana. Mesmo assim, o limite não está na lista de limites do README.
- **Conserto sugerido:** declarar esse limite no README e, se o risco importar, mascarar também RG, cartão e CEP, ou avisar o cliente de que o texto sai para terceiros.
- **Certeza:** confirmado no código, para os padrões de máscara. O que o texto livre real carrega não foi testado.

Descartei estes pontos depois de procurar a barreira:
- **Entrada e papéis:** o 401 sai antes do corpo, a comparação das chaves é em tempo constante, e `/gasto`, `/pedidos` e a decisão exigem o papel atendente pela chave.
- **Escrita sem pessoa:** só gera pedido pendente, e `banco.decidir` é atômico e confere a impressão digital do pedido.
- **Teto diário:** a reserva em `banco.abrir` é um UPDATE condicional, atômico.
- **Log:** não recebe o texto do cliente. Só trace_id, tempos e atributos de trace entram nele.
- **Argumentos de ferramenta:** o `Porteiro` confere tipo e chaves, e a política barra dado pessoal e cópia do relato ou do prompt.

## Limites já declarados no README
- O disco some com o plano gratuito, e o teto diário e os pedidos pendentes vão junto.
- Hibernação.
- Uma instância e um processo, com o limite por minuto na memória.
- Quatro execuções gravadas reprovam na avaliação sem rede.
- Os gabaritos não foram revisados por um profissional do direito.
- Os traces mascaram só CPF, e-mail e telefone. Isso aparece na tabela de variáveis, não na seção de limites.

## O que não li ou não consegui conferir
- Não li `responder.py`, `ferramentas.py`, `checagens.py`, `recuperar.py`, `integridade.py`, `gerar_chave.py`, `verificar_deploy.py`, os testes `test_api.py` e `test_servico.py`, nem o Dockerfile e o CI.
- Por isso não confirmei a entropia das chaves geradas, nem o que o `responder.vale_repetir` considera repetível.
- Não executei nada, nem os testes.
- Não vi o texto do prompt do sistema.
