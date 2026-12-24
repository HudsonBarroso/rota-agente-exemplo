"""agente_com_teto.py: o laço rastreado da 3.4 com o orçamento dentro, em US$.

O que muda em relação ao agente_rastreado.py: o modelo é um parâmetro; cada etapa paga leva o custo,
inclusive a busca (embedding e reranker, que a 3.4 não contava); antes de cada passo pago, e de cada nova
tentativa dele, o pior caso tem de caber no teto da requisição; a tentativa que falha sem usage é lançada pelo
pior caso; e a requisição só começa se o teto do dia aceitar a reserva.
task_budget (beta) entra como opção, para medir. Só biblioteca padrão.
"""

import contextvars
import functools
import hashlib
import json
import random
import time
import urllib.error
import urllib.request

import base
import agente_rastreado as ag
import ferramentas
import indexar_vetorial
import orcamento as orc
import recuperar
import reranquear
import responder
from responder import VERSAO_API, ErroAPI

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
MAX_TOKENS = 4096  # por chamada, como na 3.4
# Recalibrados pela distribuição das 40 execuções da 3.4 (registro.md); os da 3.2 eram 8 e 80 mil.
MAX_ITERACOES, MAX_TOKENS_TURNO, MAX_SEGUNDOS = 6, 45_000, 180
TETO_REQUISICAO_US = 0.006
BETA_TASK_BUDGET = "task-budgets-2026-03-13"
SEM_RESPOSTA = "Não concluí esta consulta dentro do orçamento. Encaminhe o caso a uma pessoa, com o identificador {}."
CACHE_MENSAGENS = base.CACHE / "mensagens"


# ---- a chamada ----

def chamar_api(corpo, chave):
    """A chamar_api da 2.7 com o cabeçalho beta, só quando o corpo traz task_budget."""
    cabecalhos = {"x-api-key": chave, "anthropic-version": VERSAO_API, "content-type": "application/json"}
    if "task_budget" in corpo.get("output_config", {}):
        cabecalhos["anthropic-beta"] = BETA_TASK_BUDGET
    pedido = urllib.request.Request("https://api.anthropic.com/v1/messages", method="POST", headers=cabecalhos,
                                    data=json.dumps(corpo).encode("utf-8"))
    try:
        with urllib.request.urlopen(pedido, timeout=responder.TEMPO_LIMITE_S) as resposta:
            return json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode("utf-8", "replace")[:300]
        raise ErroAPI(erro.code, detalhe, erro.headers.get("retry-after"), erro.headers.get("x-should-retry")) from None


class TetoNaRepeticao(Exception):
    """A nova tentativa não cabe no teto da requisição."""


def chamar_com_retry(corpo, contas, pior):
    """O retry da 2.7 com o orçamento dentro. Devolve (dados, segundos, tentativas).

    Tentativa que falha não traz usage: a API pode ter gerado, e cobrado, uma resposta que não chegou. Ela é
    lançada pelo pior caso, e a seguinte só sai se outro pior caso ainda couber.
    """
    chave = responder.ler_chave()
    for n in range(responder.TENTATIVAS):
        if n and not contas.cabe(pior):
            raise TetoNaRepeticao
        inicio = time.perf_counter()
        try:
            return chamar_api(corpo, chave), time.perf_counter() - inicio, n + 1
        except (ErroAPI, OSError) as erro:  # OSError: rede e timeout
            contas.lancar(pior)
            if not responder.vale_repetir(erro) or n == responder.TENTATIVAS - 1:
                raise
            esperar(n, erro)


def esperar(n, erro):
    """A espera da 2.7: dobra até um teto, com sorteio, e respeita o retry-after."""
    segundos = min(responder.ESPERA_TETO_S, responder.ESPERA_BASE_S * 2**n) * random.uniform(0.5, 1.0)
    try:
        segundos = max(segundos, float(getattr(erro, "retry_after", None) or 0))
    except ValueError:
        pass
    print(f"  tentativa {n + 1}: {erro}; nova tentativa em {segundos:.1f} s")
    time.sleep(segundos)


def chamar(corpo, serie, contas, pior):
    """Uma chamada, do cache desta pasta quando já houver. A série separa repetições do mesmo corpo."""
    chave = hashlib.sha256(json.dumps(corpo, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    caminho = CACHE_MENSAGENS / corpo["model"] / f"{chave}-{serie}.json"
    if caminho.exists():
        return json.loads(caminho.read_text(encoding="utf-8"))["resposta"]
    resposta, segundos, tentativas = chamar_com_retry(corpo, contas, pior)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps({"quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                   "segundos": round(segundos, 3), "tentativas": tentativas,
                                   "versao_api": VERSAO_API, "resposta": resposta},
                                  ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return resposta


def corpo_inicial(caso, modelo=HAIKU, effort=None, task_budget=None):
    corpo = {**ag.corpo_inicial(caso), "model": modelo, "max_tokens": MAX_TOKENS}
    config = {}
    if effort:
        config["effort"] = effort
    if task_budget:
        config["task_budget"] = {"type": "tokens", "total": task_budget}
    return {**corpo, "output_config": config} if config else corpo


# ---- o custo de uma busca ----

TOKENS_POR_CONSULTA = 19  # média do embedding das consultas, medida num lote (resultados/tokens-consulta.json)
CONSULTA_MEDIDA_MAX = 155  # caracteres da maior consulta gravada; acima disso, a média não vale


@functools.lru_cache(maxsize=None)
def tokens_do_rerank(consulta):
    """O usage do rerank de uma consulta já feita, relido do cache da busca."""
    r = ferramentas.recursos()
    ids = [i for i, _ in recuperar.recuperar_hibrida(consulta, recuperar.CANDIDATOS, r["lexical"], r["vetorial"])]
    return base.ambiente.reranquear_com_reservas(consulta, ids, [r["fatias"][i]["texto"] for i in ids])[1]["tokens"]


def custo_da_busca(consulta):
    """(US$, tokens do rerank): o preço de tabela, tenha a resposta vindo do cache do exemplo ou não."""
    tokens = tokens_do_rerank(consulta)
    da_consulta = TOKENS_POR_CONSULTA if len(consulta) <= CONSULTA_MEDIDA_MAX else orc.tokens_max(len(consulta))
    return orc.custo_embedding("voyage-4", da_consulta) + orc.custo_rerank("rerank-3", tokens), tokens


class BuscaEmCurso:
    """As idas à Voyage de uma busca. O retry da 2.4 repete por dentro; aqui cada tentativa passa pelo teto."""

    def __init__(self, contas, pior):
        self.contas, self.pior = contas, pior
        self.idas, self.falhas, self.recusada = 0, 0, False

    def tentar(self, chamada, *args):
        if not self.contas.cabe(self.pior):
            self.recusada = True
            raise TetoNaRepeticao("a nova tentativa da busca não cabe no teto")
        self.idas += 1
        try:
            return chamada(*args)
        except BaseException:
            self.falhas += 1
            self.contas.lancar(self.pior)
            raise


_busca = contextvars.ContextVar("busca em curso", default=None)


def _pelo_teto(original):
    def chamada(*args):
        busca = _busca.get()
        return busca.tentar(original, *args) if busca else original(*args)
    return chamada


indexar_vetorial.chamar_api = _pelo_teto(indexar_vetorial.chamar_api)
reranquear.chamar_rerank = _pelo_teto(reranquear.chamar_rerank)


# ---- o laço ----

def rodar(caso, hoje, serie, rastreador, diario, teto=TETO_REQUISICAO_US, modelo=HAIKU, effort=None,
          task_budget=None, chamar=chamar, relogio=time.monotonic):
    """Roda um caso num trace. Devolve motivo, resposta (ou None), mensagem para a pessoa, custo e trace_id."""
    dia = diario.abrir(teto)
    if dia is None:  # nenhuma etapa, nenhuma chamada: a requisição nem começa
        return {"trace_id": rastreador.trace_id, "motivo": "teto_diario", "resposta": None,
                "mensagem": SEM_RESPOSTA.format(rastreador.trace_id), "custo": 0.0}
    contas = orc.OrcamentoRequisicao(teto)
    try:
        with rastreador.etapa(f"invoke_agent {ag.AGENTE}", "agente", **{
                "gen_ai.operation.name": "invoke_agent", "gen_ai.request.model": modelo, "rota.caso": caso["id"],
                "rota.serie": serie, "rota.teto_usd": teto, "rota.task_budget": task_budget or 0}) as raiz:
            raiz.entrada = caso["pergunta"]
            try:
                motivo, final = _laco(corpo_inicial(caso, modelo, effort, task_budget), hoje, serie, rastreador,
                                      contas, chamar, relogio)
            finally:  # a requisição que termina em exceção também mostra o que gastou
                raiz.atributos["rota.custo_total_usd"] = round(contas.gasto, 9)
            resposta = ag.texto_de(final["content"]) if motivo == "end_turn" else None
            raiz.saida = resposta or f"parou sem resposta: {motivo}"
            raiz.atributos["rota.motivo_parada"] = motivo
            if motivo != "end_turn":
                raiz.erro(motivo)
    finally:
        diario.fechar(dia, teto, contas.gasto)
    return {"trace_id": rastreador.trace_id, "motivo": motivo, "resposta": resposta, "custo": contas.gasto,
            "mensagem": resposta or SEM_RESPOSTA.format(rastreador.trace_id)}


def _laco(corpo, hoje, serie, rastreador, contas, chamar, relogio):
    """(motivo, última resposta). contas recebe cada custo no momento em que ele acontece."""
    modelo, inicio, tokens = corpo["model"], relogio(), 0
    conhecida = 0  # entrada + saída da última chamada: o que a próxima com certeza reenvia
    novo = json.dumps([corpo["system"], corpo["tools"], corpo["messages"]], ensure_ascii=False)
    for iteracao in range(1, MAX_ITERACOES + 1):
        if tokens >= MAX_TOKENS_TURNO:
            return "teto_tokens", None
        if relogio() - inicio >= MAX_SEGUNDOS:
            return "teto_tempo", None
        pior = orc.pior_chamada(modelo, corpo["max_tokens"], conhecida, novo)
        if not contas.cabe(pior):
            return "teto_custo", None
        with rastreador.etapa(f"chat {modelo}", "modelo", **{
                "gen_ai.operation.name": "chat", "gen_ai.provider.name": "anthropic", "gen_ai.request.model": modelo,
                "rota.iteracao": iteracao, "rota.pior_caso_usd": round(pior, 9)}) as etapa:
            etapa.entrada, antes = ag.o_que_foi(corpo["messages"][-1]), contas.gasto
            try:
                resposta = chamar(corpo, serie, contas, pior)
                contas.lancar(orc.custo_modelo(modelo, resposta["usage"]))
            except TetoNaRepeticao:
                etapa.erro("teto_custo")
                return "teto_custo", None
            finally:  # com as tentativas que falharam
                etapa.custo_usd = round(contas.gasto - antes, 9)
            uso = resposta["usage"]
            etapa.tokens_entrada, etapa.tokens_saida = orc.entrada_total(uso), uso["output_tokens"]
            etapa.saida = ag.o_que_veio(resposta["content"])
            etapa.atributos.update({
                "gen_ai.usage.input_tokens": orc.entrada_total(uso), "gen_ai.usage.output_tokens": uso["output_tokens"],
                "gen_ai.usage.cache_read.input_tokens": uso.get("cache_read_input_tokens", 0),
                "gen_ai.usage.cache_write.input_tokens": uso.get("cache_creation_input_tokens", 0),
                "gen_ai.response.finish_reasons": json.dumps([resposta["stop_reason"]])})
        conhecida = orc.entrada_total(uso) + uso["output_tokens"]
        tokens += conhecida
        if resposta["stop_reason"] != "tool_use":
            return resposta["stop_reason"], resposta
        if iteracao == MAX_ITERACOES:
            return "teto_iteracoes", None
        pedidos = [b for b in resposta["content"] if b["type"] == "tool_use"]
        buscas = sum(orc.pior_busca(p["input"]["consulta"]) for p in pedidos if p["name"] == "buscar_trechos")
        # Busca que o modelo não vai poder ler é dinheiro perdido: a chamada seguinte entra na conta.
        if not contas.cabe(buscas + orc.pior_chamada(modelo, corpo["max_tokens"], conhecida)):
            return "teto_custo", None
        resultados = []
        for pedido in pedidos:
            resultado = _ferramenta(pedido, hoje, iteracao, rastreador, contas)
            if resultado is None:
                return "teto_custo", None
            resultados.append(resultado)
        novo = json.dumps(resultados, ensure_ascii=False)
        corpo["messages"] += [{"role": "assistant", "content": resposta["content"]},
                              {"role": "user", "content": resultados}]
    raise AssertionError("inalcançável: o laço sai por um return")


def _ferramenta(pedido, hoje, iteracao, rastreador, contas):
    """O tool_result, com o custo lançado; ou None, se uma busca, ou uma nova tentativa dela, não coube no teto."""
    e_busca = pedido["name"] == "buscar_trechos"
    busca = BuscaEmCurso(contas, orc.pior_busca(pedido["input"]["consulta"]) if e_busca else 0.0)
    with rastreador.etapa(f"execute_tool {pedido['name']}", "ferramenta", **{
            "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": pedido["name"],
            "gen_ai.tool.call.id": pedido["id"], "rota.iteracao": iteracao}) as etapa:
        etapa.entrada, antes = json.dumps(pedido["input"], ensure_ascii=False), contas.gasto
        if not contas.cabe(busca.pior):  # uma busca anterior falhou e gastou a reserva desta
            etapa.erro("teto_custo")
            return None
        ficha = _busca.set(busca if e_busca else None)
        try:
            resultado = ag.executar(pedido, hoje)
        finally:
            _busca.reset(ficha)
        etapa.saida = resultado["content"]
        if resultado["is_error"]:
            etapa.erro("teto_custo" if busca.recusada else "tool_error")
            if busca.idas and not busca.falhas:  # foi à rede e o erro veio depois: pago, sem usage na mão
                contas.lancar(busca.pior)
        elif e_busca:
            custo, etapa.atributos["rota.rerank_tokens"] = custo_da_busca(pedido["input"]["consulta"])
            contas.lancar(custo)
        if contas.gasto > antes:
            etapa.custo_usd = round(contas.gasto - antes, 9)
    return None if busca.recusada else resultado
