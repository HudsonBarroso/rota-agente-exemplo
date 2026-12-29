"""grafo.py: a versão G1. O agente em LangGraph, com o modelo do LangChain e um nó de ferramentas próprio.

Uso, da pasta do exemplo:
    python grafo.py --desenho          # o grafo em Mermaid
    python grafo.py --desenho --pausa  # com o nó confirmar, o do pausa.py

O prompt, as definições, a execução das ferramentas, os preços e os tetos são os das aulas anteriores. São da biblioteca
o condutor, o estado, a montagem da chamada e, no pausa.py, a memória.

O nó de ferramentas não é o ToolNode por três motivos, cada um com teste em test_grafo.py: o ToolNode executa os pedidos
em paralelo, e o orçamento e o trace da etapa são sequenciais; não sabe parar quando uma busca não cabe no teto; e
deixa a exceção de uma ferramenta derrubar a execução.
"""

import json
import operator
import sys
import time
from typing import Annotated, TypedDict

import ponte
import agente_com_teto as act
import modelo_gravado as mg
import orcamento as orc
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

ag = act.ag
ESCREVE = "registrar_escalonamento"  # a única ferramenta com efeito fora do agente


class Estado(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]  # acrescenta; mensagem com id repetido substitui a anterior
    passos: Annotated[list, operator.add]
    usos: Annotated[list, operator.add]
    chamadas: int
    tokens: int
    conhecida: int  # entrada + saída da última chamada: o que a próxima com certeza reenvia
    gasto: float  # US$; está no estado para a retomada em outro processo continuar a mesma conta
    motivo: str | None


class Requisicao:
    """O que os nós usam e não é estado: a conta, o trace, o relógio e o modelo. Vive no processo, não no checkpoint."""

    def __init__(self, hoje, serie, rastreador, chamar, teto=act.TETO_REQUISICAO_US, relogio=time.monotonic):
        self.hoje, self.serie, self.rastreador, self.chamar = hoje, serie, rastreador, chamar
        self.contas, self.relogio, self.inicio = orc.OrcamentoRequisicao(teto), relogio, relogio()


def pedidos_de(mensagem):
    """Os pedidos de ferramenta no formato da API, que é o que o executar() da etapa recebe."""
    return [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]} for c in mensagem.tool_calls]


def tool_message(resultado, nome):
    """O tool_result como ToolMessage. status="error" é o is_error da API."""
    return ToolMessage(resultado["content"], tool_call_id=resultado["tool_use_id"], name=nome,
                       status="error" if resultado["is_error"] else "success")


def passo(pedido, resultado, volta):
    return {"iteracao": volta, "nome": pedido["name"], "entrada": pedido["input"],
            "is_error": resultado["is_error"], "content": resultado["content"]}


def parte_nova(mensagens):
    """O que a próxima chamada leva e ainda não foi contado, no formato da API: (texto para a reserva, texto para o
    trace). Na primeira chamada é tudo; depois, os resultados de ferramenta do fim."""
    if not any(m.type == "ai" for m in mensagens):
        sistema, pergunta = mensagens
        usuario = {"role": "user", "content": pergunta.content}
        return json.dumps([sistema.content, ag.definicoes(), [usuario]], ensure_ascii=False), pergunta.content
    resultados = []
    for m in reversed(mensagens):
        if m.type != "tool":
            break
        resultados.insert(0, {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content,
                              "is_error": m.status == "error"})
    return json.dumps(resultados, ensure_ascii=False), ag.o_que_foi({"content": resultados})


def montar(req, confirmar=None, checkpointer=None):
    """O grafo. Com confirmar, a ferramenta que escreve sai do nó comum e passa por ele."""

    def modelo(estado):
        if estado["motivo"]:  # um nó de ferramentas parou por falta de orçamento: nada mais é pago
            return {}
        req.contas.gasto = max(req.contas.gasto, estado["gasto"])
        if estado["tokens"] >= act.MAX_TOKENS_TURNO:
            return {"motivo": "teto_tokens"}
        if req.relogio() - req.inicio >= act.MAX_SEGUNDOS:
            return {"motivo": "teto_tempo"}
        novo, para_o_trace = parte_nova(estado["messages"])
        pior = orc.pior_chamada(act.HAIKU, act.MAX_TOKENS, estado["conhecida"], novo)
        if not req.contas.cabe(pior):
            return {"motivo": "teto_custo"}
        volta = estado["chamadas"] + 1
        with req.rastreador.etapa(f"chat {act.HAIKU}", "modelo", **{
                "gen_ai.operation.name": "chat", "gen_ai.provider.name": "anthropic",
                "gen_ai.request.model": act.HAIKU, "rota.iteracao": volta, "rota.pior_caso_usd": round(pior, 9)}) as etapa:
            etapa.entrada, antes = para_o_trace, req.contas.gasto
            try:
                resposta = req.chamar(estado["messages"], req.serie, req.contas, pior)
                uso = mg.uso_de(resposta)
                req.contas.lancar(orc.custo_modelo(act.HAIKU, uso))
            except act.TetoNaRepeticao:
                etapa.erro("teto_custo")
                return {"motivo": "teto_custo", "gasto": req.contas.gasto}
            finally:
                etapa.custo_usd = round(req.contas.gasto - antes, 9)
            stop_reason = resposta.response_metadata["stop_reason"]
            etapa.tokens_entrada, etapa.tokens_saida = orc.entrada_total(uso), uso["output_tokens"]
            etapa.saida = "\n".join(p for p in (resposta.text, *(f"tool_use {c['name']} {json.dumps(c['args'], ensure_ascii=False)}"
                                                                 for c in resposta.tool_calls)) if p)
            etapa.atributos["gen_ai.response.finish_reasons"] = json.dumps([stop_reason])
        conhecida = orc.entrada_total(uso) + uso["output_tokens"]
        return {"messages": [resposta], "usos": [uso], "chamadas": volta, "tokens": estado["tokens"] + conhecida,
                "conhecida": conhecida, "gasto": req.contas.gasto, "motivo": por_que_parar(resposta, stop_reason, volta, conhecida)}

    def por_que_parar(resposta, stop_reason, volta, conhecida):
        """O motivo, ou None para seguir. Decide pelo stop_reason: uma resposta cortada em max_tokens pode trazer um
        pedido de ferramenta pela metade, e o tools_condition da biblioteca o mandaria executar."""
        if stop_reason != "tool_use":
            return stop_reason
        if volta == act.MAX_ITERACOES:
            return "teto_iteracoes"
        buscas = sum(orc.pior_busca(p["input"]["consulta"]) for p in pedidos_de(resposta) if p["name"] == "buscar_trechos")
        if not req.contas.cabe(buscas + orc.pior_chamada(act.HAIKU, act.MAX_TOKENS, conhecida)):
            return "teto_custo"
        return None

    def ferramentas(estado):
        """Os pedidos em sequência, cada um pelo caminho da 3.5: trace, teto e custo da busca."""
        req.contas.gasto = max(req.contas.gasto, estado["gasto"])
        mensagens, passos, motivo = [], [], None
        for pedido in pedidos_de(estado["messages"][-1]):
            if confirmar and pedido["name"] == ESCREVE:
                continue
            resultado = act._ferramenta(pedido, req.hoje, estado["chamadas"], req.rastreador, req.contas)
            if resultado is None:
                motivo = "teto_custo"
                break
            mensagens.append(tool_message(resultado, pedido["name"]))
            passos.append(passo(pedido, resultado, estado["chamadas"]))
        return {"messages": mensagens, "passos": passos, "gasto": req.contas.gasto, "motivo": motivo}

    def proximo(estado):
        """A aresta condicional: END, um nó, ou os dois ao mesmo tempo."""
        if estado["motivo"]:
            return END
        nomes = {p["name"] for p in pedidos_de(estado["messages"][-1])}
        destinos = (["ferramentas"] if not confirmar or nomes - {ESCREVE} else [])
        return destinos + (["confirmar"] if confirmar and ESCREVE in nomes else [])

    grafo = StateGraph(Estado)
    grafo.add_node("modelo", modelo)
    grafo.add_node("ferramentas", ferramentas)
    grafo.add_edge(START, "modelo")
    grafo.add_edge("ferramentas", "modelo")
    if confirmar:
        grafo.add_node("confirmar", confirmar)
        grafo.add_edge("confirmar", "modelo")
    grafo.add_conditional_edges("modelo", proximo, ["ferramentas", *(["confirmar"] if confirmar else []), END])
    return grafo.compile(checkpointer=checkpointer)


def estado_inicial(caso):
    corpo = ag.corpo_inicial(caso)
    return {"messages": [SystemMessage(corpo["system"]), HumanMessage(corpo["messages"][0]["content"])],
            "passos": [], "usos": [], "chamadas": 0, "tokens": 0, "conhecida": 0, "gasto": 0.0, "motivo": None}


# A rede de segurança da biblioteca, logo acima do teto da etapa: dois superpassos por volta e a volta final.
LIMITE_DE_PASSOS = 2 * act.MAX_ITERACOES + 2


def resultado_de(estado):
    ultima = estado["messages"][-1]
    return {"motivo": estado["motivo"], "resposta": ultima.text.strip() if estado["motivo"] == "end_turn" else None,
            "passos": estado["passos"], "usos": estado["usos"], "custo": estado["gasto"]}


def rodar(caso, hoje, serie, rastreador, diario, chamar, teto=act.TETO_REQUISICAO_US, relogio=time.monotonic):
    """Uma requisição, com a mesma porta de entrada do act.rodar: o teto do dia reserva antes, e o trace tem uma raiz."""
    ponte.exigir_sem_tracing()
    dia = diario.abrir(teto)
    if dia is None:
        return {"motivo": "teto_diario", "resposta": None, "passos": [], "usos": [], "custo": 0.0}
    req = Requisicao(hoje, serie, rastreador, chamar, teto, relogio)
    try:
        with rastreador.etapa(f"invoke_agent {ag.AGENTE}", "agente", **{
                "gen_ai.operation.name": "invoke_agent", "gen_ai.request.model": act.HAIKU, "rota.caso": caso["id"],
                "rota.serie": serie, "rota.teto_usd": teto}) as raiz:
            raiz.entrada = caso["pergunta"]
            try:
                r = resultado_de(montar(req).invoke(estado_inicial(caso), {"recursion_limit": LIMITE_DE_PASSOS}))
            finally:
                raiz.atributos["rota.custo_total_usd"] = round(req.contas.gasto, 9)
            raiz.saida = r["resposta"] or f"parou sem resposta: {r['motivo']}"
            raiz.atributos["rota.motivo_parada"] = r["motivo"]
            if r["motivo"] != "end_turn":
                raiz.erro(r["motivo"])
    finally:
        diario.fechar(dia, teto, req.contas.gasto)  # também quando a requisição termina em exceção
    return r


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    if "--desenho" not in sys.argv:
        return print(__doc__)
    req = Requisicao(None, "desenho", None, None)
    print(montar(req, (lambda estado: {}) if "--pausa" in sys.argv else None).get_graph().draw_mermaid())


if __name__ == "__main__":
    main()
