"""comparar_grafo.py: o laço à mão contra o grafo, nos casos da 3.6 e com a régua dela.

Uso, da pasta do exemplo:
    python comparar_grafo.py                      # sem rede: aplica a régua ao que está gravado; o que falta sai [X]
    python comparar_grafo.py --refazer            # sem rede: refaz cada execução do cache e confere que sai igual
    python comparar_grafo.py --pagar piloto       # PAGO: um caso, uma vez em cada versão
    python comparar_grafo.py --pagar dev          # PAGO: 13 casos, 3 rodadas, M2 e G1 alternados
    python comparar_grafo.py --pagar verificacao  # PAGO: 8 casos, 3 rodadas, só G1, uma vez
    python comparar_grafo.py --pagar regressao    # PAGO: 8 perguntas da Etapa 2, 3 rodadas, só G1, uma vez

Sem --pagar, a rede fica fechada pelo ponte.py. Com ele, o gasto somado de todas as vezes para em TETO_US: cada
requisição reserva o teto dela antes de começar, e a que não cabe não começa. --retomar continua uma etapa interrompida.

M  é o laço à mão com as gravações de 15 a 22/12. M2 é o mesmo laço, com os tetos da 3.5, rodado no mesmo dia que o G1.
"""

import datetime
import json
import shutil
import sys

import ponte
import agente_com_teto as act
import avaliar_agente as av
import checagens
import grafo
import grafo_mesma_chamada as g0
import modelo_gravado as mg
import orcamento as orc
import responder
import tracing

TETO_US = 0.25  # o aprovado pelo dono, somado entre todas as execuções do programa
RODADAS = av.RODADAS
RESULTADOS = ponte.AQUI / "resultados"
JSONL, GASTO = RESULTADOS / "execucoes.jsonl", RESULTADOS / "gasto-do-experimento.json"
ETAPAS = ("piloto", "dev", "verificacao", "regressao")
CASO_PILOTO = "c02"
MARGEM = 3  # execuções a menos no desenvolvimento que ainda contam como "não piorou"
A_CONFERIR = ("motivo", "resposta", "passos", "chamadas", "entrada", "saida")  # o que o cache tem de reproduzir


# ---- o que rodar ----

def casos(conjunto):
    if conjunto == "piloto":
        return [c for c in g0.casos("dev") if c["id"] == CASO_PILOTO]
    return g0.casos(conjunto)


def itens(etapa):
    """(sistema, caso, rodada), na ordem. No par M2 e G1, quem vai primeiro alterna: o segundo encontra o prompt do
    primeiro no cache da API e paga menos, e a ordem fixa daria essa vantagem sempre à mesma versão."""
    pares = etapa in ("piloto", "dev")
    vez = 0
    for rodada in range(1, 1 + (1 if etapa == "piloto" else RODADAS)):
        for caso in casos(etapa):
            for sistema in (("M2", "G1") if vez % 2 == 0 else ("G1", "M2")) if pares else ("G1",):
                yield sistema, caso, rodada
            vez += 1


# ---- uma execução ----

def executar(etapa, sistema, caso, rodada, cofre, chamar_g1, relogio):
    """Uma requisição de uma das versões, nos campos do execucoes.jsonl da 3.6 mais os tempos."""
    rastreador, serie, hoje, passos = tracing.Rastreador(None), f"{etapa}-{rodada}", g0.hoje_de(caso), []
    if sistema == "M2":
        with av.versao_em_uso("v1", passos):
            r = act.rodar(caso, hoje, serie, rastreador, cofre, relogio=relogio)
    else:
        r = grafo.rodar(caso, hoje, serie, rastreador, cofre, chamar_g1, relogio=relogio)
        passos = [av.passo(p["nome"], p["entrada"], p["is_error"], p["content"]) for p in r["passos"]]
    if r["motivo"] == "teto_diario":
        raise SystemExit(f"o gasto chegou ao teto de US$ {TETO_US}; nada mais é chamado")
    modelo = [e for e in rastreador.fechadas if e["tipo"] == "modelo"]
    buscas = [e for e in rastreador.fechadas if e["nome"] == "execute_tool buscar_trechos"]
    raiz = rastreador.fechadas[-1]
    return json.loads(json.dumps({
        "conjunto": etapa, "sistema": sistema, "caso": caso["id"], "rodada": rodada, "motivo": r["motivo"],
        "resposta": r["resposta"], "encontrou": None, "status": None, "passos": passos, "chamadas": len(modelo),
        "entrada": sum(e.get("tokens_entrada", 0) for e in modelo), "saida": sum(e.get("tokens_saida", 0) for e in modelo),
        "entrada_por_chamada": [e.get("tokens_entrada", 0) for e in modelo],
        "custo_modelo": round(sum(e["custo_usd"] for e in modelo), 9),
        "custo_busca": round(sum(e.get("custo_usd", 0) for e in buscas), 9),
        "ms_modelo": round(sum(e["duracao_ms"] for e in modelo), 1),
        "ms_fora": round(raiz["duracao_ms"] - sum(e["duracao_ms"] for e in modelo + buscas), 1)}, ensure_ascii=False))


# ---- o que está gravado ----

def chave(e):
    return e["conjunto"], e["sistema"], e["caso"], e["rodada"]


def gravadas():
    return {chave(e): e for e in av.ler_jsonl(JSONL)} if JSONL.exists() else {}


def faltam(etapa, feitas):
    return [(s, c, r) for s, c, r in itens(etapa) if (etapa, s, c["id"], r) not in feitas]


# ---- o caminho pago ----

def conferir_ordem(etapa, feitas, retomar):
    """O piloto antes do desenvolvimento; o desenvolvimento antes das outras duas; cada uma dessas, uma vez."""
    if etapa not in ETAPAS:
        raise SystemExit(f"diga o que pagar: {', '.join(ETAPAS)}")
    anterior = {"dev": "piloto", "verificacao": "dev", "regressao": "dev"}.get(etapa)
    if anterior and faltam(anterior, feitas):
        raise SystemExit(f"rode antes: --pagar {anterior}")
    if etapa in ("verificacao", "regressao") and not retomar and any(c == etapa for c, *_ in feitas):
        raise SystemExit(f"{etapa} já rodou; ela roda uma vez (--retomar só depois de uma queda)")


def pagar(etapa, retomar=False):
    feitas = gravadas()
    conferir_ordem(etapa, feitas, retomar)
    ponte.abrir_rede()  # recusa se o tracing do LangSmith estiver ligado
    ponte.carregar_chaves()
    ritmo = av.preparar_rede(True)  # o ritmo da Voyage: até 3 requisições por minuto
    chamar_g1 = mg.ModeloGravado(mg.chat(responder.ler_chave()))
    try:
        rodar_etapa(etapa, feitas, orc.TetoDiario(TETO_US, GASTO, dia=lambda: "aula-3-11"), chamar_g1, ritmo.relogio)
    finally:
        ponte.fechar_rede()


def rodar_etapa(etapa, feitas, cofre, chamar_g1, relogio, executar=executar):
    RESULTADOS.mkdir(exist_ok=True)
    for sistema, caso, rodada in faltam(etapa, feitas):
        if shutil.disk_usage(ponte.AQUI).free < av.DISCO_MINIMO:
            raise SystemExit("disco quase cheio; nada mais é chamado")
        execucao = {**executar(etapa, sistema, caso, rodada, cofre, chamar_g1, relogio),
                    "quando": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        with JSONL.open("a", encoding="utf-8", newline="\n") as saida:
            saida.write(json.dumps(execucao, ensure_ascii=False) + "\n")
        print(f"  {etapa} {sistema} {caso['id']} rodada {rodada}: {execucao['motivo']}; entrada por chamada "
              f"{execucao['entrada_por_chamada']}; US$ {execucao['custo_modelo'] + execucao['custo_busca']:.5f}; "
              f"somado US$ {cofre.comprometido():.4f} de {TETO_US}", flush=True)


# ---- sem rede: refazer ----

def refazer():
    """Cada execução gravada, refeita do cache. A que parou por queda da API não se refaz: não há o que reler."""
    cofre, chamar_g1, puladas = orc.TetoDiario(1e9), mg.ModeloGravado(), 0
    for (etapa, sistema, id_, rodada), gravada in gravadas().items():
        caso = next(c for c in casos(etapa) if c["id"] == id_)
        if gravada["motivo"] == "teto_custo":
            puladas += 1
            continue
        nova = executar(etapa, sistema, caso, rodada, cofre, chamar_g1, av.comparar.Ritmo().relogio)
        if diferentes := [c for c in A_CONFERIR if nova[c] != gravada[c]]:
            raise SystemExit(f"{etapa} {sistema} {id_} rodada {rodada}: o cache não reproduz {', '.join(diferentes)}")
    return puladas


# ---- a régua, a regra e o relatório ----

def aplicar_regua(execucoes, conjunto):
    por_id = {c["id"]: c for c in casos(conjunto)}
    avaliadas = []
    for e in execucoes:
        falhas = checagens.falhas(checagens.checar(por_id[e["caso"]], e))
        avaliadas.append({**e, "falhas": falhas, "acerto": not falhas, "custo": e["custo_modelo"] + e["custo_busca"]})
    return avaliadas


def acertos_por_caso(avaliadas):
    casos_ = {}
    for e in avaliadas:
        casos_[e["caso"]] = casos_.get(e["caso"], 0) + e["acerto"]
    return casos_


def regra(m2, g1):
    """A do registro.md, para o desenvolvimento completo. Devolve se o G1 não piorou, os motivos e o custo."""
    antes, depois = acertos_por_caso(m2), acertos_por_caso(g1)
    motivos = []
    if sum(depois.values()) < sum(antes.values()) - MARGEM:
        motivos.append(f"acertou {sum(depois.values())}, mais de {MARGEM} abaixo dos {sum(antes.values())} do M2")
    motivos += [f"{c} caiu de {RODADAS} para {depois.get(c, 0)} de {RODADAS}"
                for c in antes if antes[c] == RODADAS and depois.get(c, 0) <= 1]
    diferenca = sum(e["custo"] for e in g1) / sum(e["custo"] for e in m2) - 1
    return {"nao_piorou": not motivos, "motivos": motivos, "diferenca_de_custo": diferenca,
            "investigar_custo": abs(diferenca) > 0.10}


def coluna(avaliadas, esperadas):
    """Os números de uma versão, ou [X] em tudo enquanto a etapa não estiver completa."""
    linhas = ("Acerto", "Casos 3 de 3", "Reprovações por checagem", "Chamadas por execução",
              "Tokens de entrada por execução, com cache", "Tokens de saída por execução", "Custo médio, US$",
              "Custo p95, US$", "Custo máximo, US$", "Tempo do modelo por execução, s",
              "Tempo fora do modelo e da busca por execução, ms")
    if len(avaliadas) < esperadas:
        return dict.fromkeys(linhas, "[X]")
    n, d = len(avaliadas), orc.distribuicao([e["custo"] for e in avaliadas])
    contagem = {nome: sum(nome in e["falhas"] for e in avaliadas) for nome in checagens.ORDEM}
    media = lambda campo: sum(e[campo] for e in avaliadas) / n  # noqa: E731
    tem_tempo = all("ms_fora" in e for e in avaliadas)  # as gravações da 3.6 não têm
    valores = (f"{sum(e['acerto'] for e in avaliadas)} de {n}",
               f"{list(acertos_por_caso(avaliadas).values()).count(RODADAS)} de {n // RODADAS}",
               ", ".join(f"{nome} {q}" for nome, q in contagem.items() if q) or "nenhuma",
               av.br(media("chamadas"), 1), av.br(media("entrada"), 0), av.br(media("saida"), 0),
               av.br(d["media"], 5), av.br(d["p95"], 5), av.br(d["maximo"], 5),
               av.br(media("ms_modelo") / 1000, 1) if tem_tempo else "—", av.br(media("ms_fora"), 1) if tem_tempo else "—")
    return dict(zip(linhas, valores))


def por_caso(avaliadas):
    """Só os casos em que alguma versão reprovou: acertos em cada uma e as checagens que caíram."""
    linhas = [f"| Caso | {' | '.join(avaliadas)} |", "|---|" + "---|" * len(avaliadas)]
    for id_ in dict.fromkeys(e["caso"] for es in avaliadas.values() for e in es):
        celulas, reprovou = [], False
        for es in avaliadas.values():
            dele = [e for e in es if e["caso"] == id_]
            falhas = [f"{f} na rodada {e['rodada']}" for e in sorted(dele, key=lambda e: e["rodada"]) for f in e["falhas"]]
            reprovou = reprovou or bool(falhas)
            celulas.append(f"{sum(e['acerto'] for e in dele)} de {len(dele)}" + (f": {', '.join(falhas)}" if falhas else "")
                           if dele else "[X]")
        if reprovou:
            linhas.append(f"| {id_} | {' | '.join(celulas)} |")
    return linhas


def tabelas():
    da_3_6, novas, saida = g0.gravadas_na_3_6().values(), gravadas().values(), []
    for conjunto, nome in (("dev", "Desenvolvimento"), ("verificacao", "Verificação"), ("regressao", "Regressão")):
        esperadas = len(casos(conjunto)) * RODADAS
        colunas = {"M (gravada)": [e for e in da_3_6 if (e["conjunto"], e["sistema"]) == (conjunto, "v1")]}
        for sistema in ("M2", "G1") if conjunto == "dev" else ("G1",):
            colunas[sistema] = [e for e in novas if (e["conjunto"], e["sistema"]) == (conjunto, sistema)]
        avaliadas = {s: aplicar_regua(es, conjunto) for s, es in colunas.items()}
        valores = {s: coluna(a, esperadas) for s, a in avaliadas.items()}
        saida += [f"## {nome}\n", f"| Medida | {' | '.join(valores)} |", "|---|" + "---|" * len(valores)]
        saida += [f"| {linha} | {' | '.join(v[linha] for v in valores.values())} |" for linha in next(iter(valores.values()))]
        if conjunto == "dev" and all(len(avaliadas[s]) == esperadas for s in ("M2", "G1")):
            r = regra(avaliadas["M2"], avaliadas["G1"])
            saida.append(f"\nRegra: {'não piorou' if r['nao_piorou'] else 'piorou: ' + '; '.join(r['motivos'])}. Custo do G1 "
                         f"contra o do M2: {av.br(100 * r['diferenca_de_custo'], 1)}%"
                         + (", acima de 10%: achar a causa antes de concluir." if r["investigar_custo"] else "."))
        elif conjunto == "dev":
            saida.append("\nRegra: [X], falta rodar.")
        saida += ["\nCasos com alguma reprovação:\n", *por_caso(avaliadas), ""]
    gasto = json.loads(GASTO.read_text(encoding="utf-8"))["aula-3-11"] if GASTO.exists() else 0.0
    saida.append(f"Gasto somado: US$ {av.br(gasto, 4)}, de no máximo {av.br(TETO_US, 2)}; preços de {orc.PRECOS_EM}.")
    return "\n".join(saida)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    if "--pagar" in sys.argv:
        resto = sys.argv[sys.argv.index("--pagar") + 1:]
        return pagar(resto[0] if resto else "", "--retomar" in resto)
    if "--refazer" in sys.argv:
        print(f"{len(gravadas())} execuções gravadas; {refazer()} puladas por queda da API; as outras saem iguais do cache")
    print(tabelas())


if __name__ == "__main__":
    main()
