"""grafo_mesma_chamada.py: a versão G0. O agente da 3.4 com o laço trocado por um grafo, e mais nada.

Uso, da pasta do exemplo:
    python grafo_mesma_chamada.py [caso] [rodada]   # um caso, relido do cache da 3.4 (padrão: c02, rodada 1)
    python grafo_mesma_chamada.py --desenho         # o grafo em Mermaid
    python grafo_mesma_chamada.py --portao          # as 39 execuções da 3.4 contra o grafo; grava o resultado

O corpo, a chamada, as ferramentas e os tetos são os do agente_rastreado.py: o corpo é igual byte a byte, e a resposta
sai do cache dele. O que sobra de diferente é quem decide o próximo passo e quem guarda o estado. Nada vai à rede.
"""

import copy
import datetime
import importlib.metadata
import json
import operator
import sys
import time
from typing import Annotated, TypedDict

import ponte
import agente_com_teto as act
import avaliar_agente as av
import tracing
from langgraph.graph import END, START, StateGraph

ag = act.ag
RESULTADO = ponte.AQUI / "resultados" / "portao-g0.json"


class Estado(TypedDict):
    # Com redutor, o que o nó devolve é somado à lista. operator.add, e não add_messages: o add_messages converte cada
    # mensagem para uma classe do LangChain, e aqui o corpo tem de sair igual ao do laço à mão.
    messages: Annotated[list, operator.add]
    usos: Annotated[list, operator.add]
    passos: Annotated[list, operator.add]
    # Sem redutor, o que o nó devolve substitui o valor anterior.
    chamadas: int
    tokens: int
    motivo: str | None


def montar(corpo, hoje, rodada, chamar=ag.chamar, relogio=time.monotonic):
    """O grafo de uma execução. corpo é o da primeira chamada; as mensagens vivem no estado."""
    inicio = relogio()

    def modelo(estado):
        # Os tetos são seus: o recursion_limit conta passos, não dinheiro.
        if estado["tokens"] >= ag.MAX_TOKENS_TURNO:
            return {"motivo": "teto_tokens"}
        if relogio() - inicio >= ag.MAX_SEGUNDOS:
            return {"motivo": "teto_tempo"}
        resposta, _ = chamar({**corpo, "messages": estado["messages"]}, rodada)
        uso, chamadas = resposta["usage"], estado["chamadas"] + 1
        motivo = None
        if resposta["stop_reason"] != "tool_use":
            motivo = resposta["stop_reason"]
        elif chamadas == ag.MAX_ITERACOES:
            motivo = "teto_iteracoes"  # antes de executar: nada roda sem o modelo ler depois
        return {"messages": [{"role": "assistant", "content": resposta["content"]}], "usos": [uso],
                "chamadas": chamadas, "tokens": estado["tokens"] + ag.entrada_total(uso) + uso["output_tokens"],
                "motivo": motivo}

    def ferramentas(estado):
        pedidos = [b for b in estado["messages"][-1]["content"] if b["type"] == "tool_use"]
        resultados = [ag.executar(p, hoje) for p in pedidos]
        passos = [{"iteracao": estado["chamadas"], "nome": p["name"], "entrada": p["input"],
                   "is_error": r["is_error"], "content": r["content"]} for p, r in zip(pedidos, resultados)]
        return {"messages": [{"role": "user", "content": resultados}], "passos": passos}

    def proximo(estado):
        return END if estado["motivo"] else "ferramentas"

    grafo = StateGraph(Estado)
    grafo.add_node("modelo", modelo)
    grafo.add_node("ferramentas", ferramentas)
    grafo.add_edge(START, "modelo")
    grafo.add_conditional_edges("modelo", proximo, ["ferramentas", END])
    grafo.add_edge("ferramentas", "modelo")
    return grafo.compile()


def rodar(caso, hoje, rodada, chamar=ag.chamar, relogio=time.monotonic):
    ponte.exigir_sem_tracing()
    corpo = ag.corpo_inicial(caso)
    mensagens = corpo.pop("messages")
    # Cada volta gasta dois superpassos; o limite da biblioteca fica logo acima do nosso, como rede de segurança.
    final = montar(corpo, hoje, rodada, chamar, relogio).invoke(
        {"messages": mensagens, "usos": [], "passos": [], "chamadas": 0, "tokens": 0, "motivo": None},
        {"recursion_limit": 2 * ag.MAX_ITERACOES + 1})
    ultimo = final["messages"][-1]["content"]
    return {"motivo": final["motivo"], "resposta": ag.texto_de(ultimo) if final["motivo"] == "end_turn" else None,
            "passos": final["passos"], "usos": final["usos"]}


# ---- o portão: 39 de 39 iguais, ou o grafo tem defeito ----

def a_mao(caso, hoje, rodada):
    """O laço da 3.4 no mesmo cache, com o usage de cada chamada anotado."""
    usos = []

    def anotar(corpo, rodada_):
        resposta, do_cache = ag.chamar(corpo, rodada_)
        usos.append(resposta["usage"])
        return resposta, do_cache

    r = ag.rodar(caso, hoje, rodada, tracing.Rastreador(None), chamar=anotar)
    return {"motivo": r["motivo"], "resposta": r["resposta"], "passos": r["passos"], "usos": usos}


def como_a_3_6_gravou(r):
    """O resultado nos campos de 3-6-exemplo/resultados/execucoes.jsonl."""
    passos = [av.passo(p["nome"], p["entrada"], p["is_error"], p["content"]) for p in r["passos"]]
    return json.loads(json.dumps({
        "motivo": r["motivo"], "resposta": r["resposta"], "passos": passos, "chamadas": len(r["usos"]),
        "entrada": sum(map(ag.entrada_total, r["usos"])), "saida": sum(u["output_tokens"] for u in r["usos"]),
        "custo_modelo": round(sum(round(ag.custo(u), 9) for u in r["usos"]), 9)}))


def casos(conjunto):
    with av.na_pasta(ponte.DA_3_6):
        return av.casos(conjunto)


def gravadas_na_3_6():
    with av.na_pasta(ponte.DA_3_6):
        return av.gravadas()


def hoje_de(caso):
    return datetime.date.fromisoformat(caso["data_hoje"]) if caso.get("data_hoje") else None


def portao(rodar_grafo=rodar):
    """Cada execução contra o laço à mão, refeito agora, e contra o que a 3.6 gravou em 22/12."""
    gravadas, linhas = gravadas_na_3_6(), []
    for rodada in range(1, av.RODADAS + 1):
        for caso in casos("dev"):
            mao, grafo = a_mao(caso, hoje_de(caso), rodada), rodar_grafo(caso, hoje_de(caso), rodada)
            difere = [campo for campo in ("motivo", "resposta", "passos", "usos") if mao[campo] != grafo[campo]]
            gravada = gravadas["dev", "v1", caso["id"], rodada]
            resumo = como_a_3_6_gravou(grafo)
            difere += [f"{campo} (gravado na 3.6)" for campo in resumo if resumo[campo] != gravada[campo]]
            linhas.append({"caso": caso["id"], "rodada": rodada, "motivo": grafo["motivo"], "difere": difere,
                           **{c: resumo[c] for c in ("chamadas", "entrada", "saida", "custo_modelo")},
                           "ferramentas": [p["nome"] for p in grafo["passos"]]})
    return linhas


def bibliotecas():
    return {p: importlib.metadata.version(p) for p in ("langgraph", "langchain-core", "langchain-anthropic", "anthropic")}


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    if "--desenho" in sys.argv:
        corpo = ag.corpo_inicial({"pergunta": ""})
        return print(montar(corpo, None, 1).get_graph().draw_mermaid())
    if "--portao" in sys.argv:
        linhas = portao()
        iguais = sum(not linha["difere"] for linha in linhas)
        RESULTADO.parent.mkdir(exist_ok=True)
        RESULTADO.write_text(json.dumps({"quando": datetime.date.today().isoformat(), "bibliotecas": bibliotecas(),
                                         "iguais": iguais, "total": len(linhas), "execucoes": linhas},
                                        ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        for linha in linhas:
            if linha["difere"]:
                print(f"{linha['caso']} rodada {linha['rodada']} difere em: {', '.join(linha['difere'])}")
        print(f"{iguais} de {len(linhas)} execuções iguais em motivo, resposta, passos e usage")
        return sys.exit(iguais != len(linhas))
    argumentos = sys.argv[1:] or ["c02"]
    caso = next(c for c in casos("dev") if c["id"] == argumentos[0])
    r = rodar(copy.deepcopy(caso), hoje_de(caso), int(argumentos[1]) if len(argumentos) > 1 else 1)
    for passo in r["passos"]:
        print(f"volta {passo['iteracao']}: {passo['nome']} {json.dumps(passo['entrada'], ensure_ascii=False)}")
    print(f"motivo de parada: {r['motivo']}, em {len(r['usos'])} chamadas relidas do cache\n{r['resposta']}")


if __name__ == "__main__":
    main()
