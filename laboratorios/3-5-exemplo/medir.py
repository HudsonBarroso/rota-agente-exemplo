"""medir.py: a distribuição do custo por requisição, os tetos e as séries pagas da aula.

Uso, da pasta do exemplo:
    python medir.py                      # sem rede: refaz as séries do cache, confere com o JSONL e imprime o relatório
    python medir.py --reavaliar          # sem rede e sem cache de mensagens: só o relatório, dos JSONL
    python medir.py --tokens-consulta    # Voyage, 1 requisição: tokens de embedding das consultas da 3.4
    python medir.py --chamar             # chamadas pagas das séries que faltam, sob o teto do experimento

As 40 execuções da distribuição são as da 3.4, já pagas: vêm de ../3-4-exemplo/traces/execucoes.jsonl.
Só biblioteca padrão.
"""

import json
import sys
from pathlib import Path

import base
import agente_com_teto as act
import comparar  # da 3.2: o ritmo da Voyage
import indexar_vetorial
import orcamento as orc
import reranquear
import responder
import rodar as r34  # da 3.4: casos, checagens e resumo de um trace
import tracing

JSONL = Path("traces") / "execucoes.jsonl"
TOKENS_CONSULTA = Path("resultados") / "tokens-consulta.json"
GASTO = Path("resultados") / "gasto-do-experimento.json"
TETO_EXPERIMENTO_US = 0.45  # o combinado é 0,50; a folga cobre uma chamada perdida numa interrupção
JSONL_3_4 = base.DA_3_4 / "traces" / "execucoes.jsonl"
TETO_SONNET_US = 0.12  # por requisição: 20 vezes os preços do Haiku, com a mesma reserva por max_tokens
DIARIO_TESTE_US, TETO_BAIXO_US, TETO_MAIS_BAIXO_US = 0.012, 0.0045, 0.0035


# ---- as séries pagas, na ordem de execução (registro.md) ----

def casos():
    return {c["id"]: c for c in r34.ler_jsonl(r34.CASOS_3_2)}


def series():
    """(série, casos, argumentos de act.rodar, limite do teto diário próprio ou None)."""
    todos = list(casos())
    return [
        ("teto-requisicao", ["c07"], {"teto": TETO_BAIXO_US}, None),
        ("teto-diario", todos[:8], {}, DIARIO_TESTE_US),
        ("sonnet", todos[:10], {"modelo": act.SONNET, "effort": "medium", "teto": TETO_SONNET_US}, None),
        ("task-budget", todos, {"task_budget": 20_000}, None),
        ("teto-requisicao-2", ["c07"], {"teto": TETO_MAIS_BAIXO_US}, None),  # combinada depois da 1ª não parar
    ]


def reserva_fixa(consulta):
    """A reserva de busca com que as séries pagas rodaram: 15 mil tokens de rerank, sem olhar a consulta.

    A revisão mostrou que uma consulta longa a furava, e orcamento.pior_busca passou a depender da consulta.
    O replay usa a antiga, porque é a que produziu os traces; o relatório diz o que a nova faria com eles.
    """
    return orc.custo_rerank("rerank-3", 15_000) + orc.custo_embedding("voyage-4", 200)


class Cofre(orc.TetoDiario):
    """O teto do experimento: o mesmo TetoDiario, com o experimento inteiro no lugar do dia."""

    def __init__(self, arquivo):
        super().__init__(TETO_EXPERIMENTO_US, arquivo, dia=lambda: "aula-3-5")


class DoisTetos:
    """Reserva no teto de fora (experimento) e no de dentro (o dia do teste). Só passa se couber nos dois."""

    def __init__(self, fora, dentro):
        self.fora, self.dentro = fora, dentro

    def abrir(self, reserva):
        fora = self.fora.abrir(reserva)
        if fora is None:
            raise SystemExit("teto do experimento atingido; nada mais é chamado")
        dentro = self.dentro.abrir(reserva)
        if dentro is None:
            self.fora.fechar(fora, reserva, 0.0)
            return None
        return fora, dentro

    def fechar(self, dias, reserva, gasto):
        self.fora.fechar(dias[0], reserva, gasto)
        self.dentro.fechar(dias[1], reserva, gasto)


def preparar_rede(chamar):
    ritmo = comparar.Ritmo()
    embedar, rerank = indexar_vetorial.chamar_api, reranquear.chamar_rerank

    def sem_rede(*_, **__):
        raise SystemExit("falta uma resposta no cache; rode com --chamar")

    def no_ritmo(original, e_rerank):
        def chamada(*args):
            ritmo.esperar(rerank=e_rerank)
            ritmo.contagem["reranks" if e_rerank else "embeddings"] += 1
            return original(*args)
        return chamada

    if chamar:
        indexar_vetorial.chamar_api = no_ritmo(embedar, False)
        reranquear.chamar_rerank = no_ritmo(rerank, True)
    else:
        indexar_vetorial.chamar_api = reranquear.chamar_rerank = act.chamar_com_retry = sem_rede
    return ritmo


def executar_series(chamar):
    """Roda as séries. Com chamar, grava; sem, refaz do cache e exige as mesmas etapas pagas."""
    ritmo, pior_busca = preparar_rede(chamar), orc.pior_busca
    if not chamar:
        orc.pior_busca = reserva_fixa
    try:
        return _executar_series(chamar, ritmo)
    finally:
        orc.pior_busca = pior_busca


def _executar_series(chamar, ritmo):
    gravados = por_execucao() if JSONL.exists() else {}
    cofre, recusas = Cofre(GASTO if chamar else None), {}
    for serie, ids, argumentos, limite in series():
        dia = orc.TetoDiario(limite if limite is not None else 1e9, dia=lambda: "dia do teste")
        for id_ in ids:
            if chamar and (serie, id_) in gravados:
                raiz = next(e for e in gravados[serie, id_] if e["pai"] is None)
                dia.fechar(dia.abrir(0.0), 0.0, raiz["atributos"]["rota.custo_total_usd"])
                continue  # já pago e gravado: só entra na conta do dia
            caso = casos()[id_]
            rastreador = tracing.Rastreador(JSONL if chamar else None)
            r = act.rodar(caso, r34.hoje_de(caso), serie, rastreador, DoisTetos(cofre, dia), relogio=ritmo.relogio,
                          **argumentos)
            if r["motivo"] == "teto_diario":
                recusas.setdefault(serie, []).append(id_)
            elif not chamar and r34.assinatura(rastreador.fechadas) != r34.assinatura(gravados[serie, id_]):
                raise SystemExit(f"{serie} {id_}: o cache não reproduz o trace gravado")
            if chamar:
                print(f"  {serie} {id_}: {r['motivo']}, US$ {r['custo']:.5f}; experimento "
                      f"US$ {cofre.comprometido():.4f}; {ritmo.contagem}", flush=True)
    return recusas


def por_execucao():
    saida = {}
    for etapas in tracing.ler_jsonl(JSONL).values():
        raiz = next((e for e in etapas if e["pai"] is None), None)
        if raiz is None:
            raise SystemExit(f"trace sem raiz em {JSONL}: {etapas[0]['trace_id']}")
        saida[raiz["atributos"]["rota.serie"], raiz["atributos"]["rota.caso"]] = etapas
    return saida


# ---- o custo de cada requisição, a partir das etapas ----

def usage_da_etapa(etapa):
    """O usage de uma etapa de modelo, refeito dos atributos gen_ai.* (a entrada lá é a total)."""
    a = etapa["atributos"]
    leitura, escrita = a["gen_ai.usage.cache_read.input_tokens"], a["gen_ai.usage.cache_write.input_tokens"]
    return {"input_tokens": a["gen_ai.usage.input_tokens"] - leitura - escrita, "cache_read_input_tokens": leitura,
            "cache_creation_input_tokens": escrita, "output_tokens": a["gen_ai.usage.output_tokens"]}


def contas_do_trace(etapas):
    """Custo do modelo e da busca, chamadas, buscas e tokens de uma requisição."""
    raiz = next(e for e in etapas if e["pai"] is None)
    modelos = sorted((e for e in etapas if e["tipo"] == "modelo"), key=lambda e: e["inicio_ms"])
    buscas = [e for e in etapas if e["nome"] == "execute_tool buscar_trechos" and e["status"] == "ok"]
    usos = [usage_da_etapa(e) for e in modelos]
    modelo = sum(orc.custo_modelo(e["atributos"]["gen_ai.request.model"], u) for e, u in zip(modelos, usos))
    busca = sum(act.custo_da_busca(json.loads(e["entrada"])["consulta"])[0] for e in buscas)
    a = raiz["atributos"]
    return {"trace_id": raiz["trace_id"], "caso": a["rota.caso"], "serie": a.get("rota.serie", a.get("rota.rodada")),
            "motivo": a["rota.motivo_parada"], "chamadas": len(modelos), "buscas": len(buscas), "modelo": modelo,
            "busca": busca, "total": modelo + busca, "usos": usos,
            "entrada": sum(map(orc.entrada_total, usos)), "saida": sum(u["output_tokens"] for u in usos)}


def acerto(caso, etapas):
    """A checagem da 3.2, sem mudança. O resumo da 3.4 pede a rodada; aqui, quem faz esse papel é a série."""
    etapas = [{**e, "atributos": {"rota.rodada": e["atributos"].get("rota.serie"), **e["atributos"]}} for e in etapas]
    return r34.checagem_3_2(caso, r34.resumo_do_trace(etapas), etapas)["acerto"]


def execucoes_3_4():
    return [(contas_do_trace(e), e) for e in tracing.ler_jsonl(JSONL_3_4).values()]


# ---- os tetos, aplicados às execuções gravadas ----

def passos_pagos(caso, etapas, contas_reais):
    """De cada chamada gravada: modelo, usage, buscas pedidas, custo delas e o texto que a chamada recebeu de novo.

    Os resultados das ferramentas são refeitos, porque o trace corta cada saída em 4.000 caracteres.
    """
    modelos = sorted((e for e in etapas if e["tipo"] == "modelo"), key=lambda e: e["inicio_ms"])
    corpo, passos = act.corpo_inicial(caso), []
    novo = json.dumps([corpo["system"], corpo["tools"], corpo["messages"]], ensure_ascii=False)
    for etapa, uso in zip(modelos, contas_reais["usos"]):
        pedidas = [e for e in etapas if e["tipo"] == "ferramenta"
                   and e["atributos"]["rota.iteracao"] == etapa["atributos"]["rota.iteracao"]]
        consultas = [json.loads(e["entrada"])["consulta"] for e in pedidas
                     if e["nome"] == "execute_tool buscar_trechos" and e["status"] == "ok"]
        passos.append({"modelo": etapa["atributos"]["gen_ai.request.model"], "uso": uso, "texto_novo": len(novo),
                       "pedidas": len(pedidas), "pior_buscas": sum(map(orc.pior_busca, consultas)),
                       "custo_buscas": sum(act.custo_da_busca(c)[0] for c in consultas)})
        novo = json.dumps([act.ag.executar({"name": e["atributos"]["gen_ai.tool.name"],
                                            "id": e["atributos"]["gen_ai.tool.call.id"],
                                            "input": json.loads(e["entrada"])}, r34.hoje_de(caso))
                           for e in pedidas], ensure_ascii=False)
    return passos


def aplicar_teto(passos, teto, max_tokens=act.MAX_TOKENS):
    """(chamada antes da qual o teto para, ou None; gasto até ali). A mesma regra de agente_com_teto._laco."""
    contas, conhecida = orc.OrcamentoRequisicao(teto), 0
    for n, p in enumerate(passos, start=1):
        if not contas.cabe(orc.pior_chamada(p["modelo"], max_tokens, conhecida, "x" * p["texto_novo"])):
            return n, contas.gasto
        contas.lancar(orc.custo_modelo(p["modelo"], p["uso"]))
        conhecida = orc.entrada_total(p["uso"]) + p["uso"]["output_tokens"]
        if p["pedidas"] and not contas.cabe(p["pior_buscas"]
                                            + orc.pior_chamada(p["modelo"], max_tokens, conhecida)):
            return n + 1, contas.gasto
        contas.lancar(p["custo_buscas"])
    return None, contas.gasto


def folga_do_pior_caso(passos):
    """Por chamada: (entrada estimada / real, pior caso em US$ / custo real)."""
    saida, conhecida = [], 0
    for p in passos:
        real, texto = orc.entrada_total(p["uso"]), "x" * p["texto_novo"]
        estimada = conhecida + orc.math.ceil(len(texto) / orc.CARACTERES_POR_TOKEN_MIN)
        saida.append((estimada / real, orc.pior_chamada(p["modelo"], act.MAX_TOKENS, conhecida, texto)
                      / orc.custo_modelo(p["modelo"], p["uso"])))
        conhecida = real + p["uso"]["output_tokens"]
    return saida


def todos_os_casos():
    return {**casos(), **{c["id"]: c for c in r34.ler_jsonl(base.DA_3_4 / r34.MASCARA)}}


# ---- o relatório ----

def br(valor, casas=5):
    return r34.br(valor, casas)


def linha_distribuicao(rotulo, custos):
    d = orc.distribuicao(custos)
    return (f"| {rotulo} | {d['n']} | {br(d['media'])} | {br(d['p50'])} | {br(d['p95'])} | {br(d['maximo'])} |")


def soma_por_parcela(contas):
    """US$ por parcela do custo, somando todas as requisições."""
    parcelas = dict.fromkeys(("entrada sem cache", "escrita no cache", "leitura do cache", "saída"), 0.0)
    for c in contas:
        for u in c["usos"]:
            p = orc.tabela_de(act.HAIKU, orc.entrada_total(u))
            parcelas["entrada sem cache"] += u["input_tokens"] * p["entrada"] / orc.MILHAO
            parcelas["escrita no cache"] += u["cache_creation_input_tokens"] * p["escrita_5m"] / orc.MILHAO
            parcelas["leitura do cache"] += u["cache_read_input_tokens"] * p["leitura"] / orc.MILHAO
            parcelas["saída"] += u["output_tokens"] * p["saida"] / orc.MILHAO
    parcelas["busca (embedding e reranker)"] = sum(c["busca"] for c in contas)
    return parcelas


CABECALHO = "| Grupo | n | Média | p50 | p95 | Máximo |\n|---|---|---|---|---|---|"


def relatorio():
    antes = execucoes_3_4()
    contas = [c for c, _ in antes]
    total = sum(c["total"] for c in contas)
    saida = ["## Distribuição do custo por requisição, US$ (40 execuções da 3.4)\n", CABECALHO,
             linha_distribuicao("custo total", [c["total"] for c in contas]),
             linha_distribuicao("só o modelo", [c["modelo"] for c in contas])]
    for n in sorted({c["chamadas"] for c in contas}):
        saida.append(linha_distribuicao(f"{n} chamadas ao modelo", [c["total"] for c in contas if c["chamadas"] == n]))
    for n in sorted({c["buscas"] for c in contas}):
        saida.append(linha_distribuicao(f"{n} busca{'s' if n > 1 else ''}",
                                        [c["total"] for c in contas if c["buscas"] == n]))
    haiku = orc.PRECOS[act.HAIKU]
    frias = [c["total"] + c["usos"][0]["cache_read_input_tokens"] * (haiku["escrita_5m"] - haiku["leitura"]) / orc.MILHAO
             for c in contas]
    quentes = sum(c["usos"][0]["cache_read_input_tokens"] > 0 for c in contas)
    saida.append(f"\nleram o prefixo do cache na 1ª chamada: {quentes} de {len(contas)}; se todas começassem com o cache "
                 "frio: " + linha_distribuicao("custo total", frias))
    saida += ["\n## Onde o custo mora (soma das 40)\n", "| Parcela | US$ | Parte |", "|---|---|---|"]
    for nome, valor in soma_por_parcela(contas).items():
        saida.append(f"| {nome} | {br(valor)} | {br(100 * valor / total, 1)}% |")
    saida.append(f"| total | {br(total)} | 100% |")
    saida.append(f"\nmaior total de tokens de uma requisição: {max(c['entrada'] + c['saida'] for c in contas)}; "
                 f"maior saída de uma chamada: {max(u['output_tokens'] for c in contas for u in c['usos'])}")

    passos = [passos_pagos(todos_os_casos()[c["caso"]], e, c) for c, e in antes]
    saida += ["\n## Tetos por requisição aplicados às 40\n",
              "| Teto, US$ | max_tokens | Interrompidas | Gasto nas interrompidas, US$ | Casos |", "|---|---|---|---|---|"]
    for max_tokens, tetos in ((4096, (0.003, 0.0035, 0.004, 0.0045, 0.005, 0.0055, 0.006)),
                              (2048, (0.003, 0.0035, 0.004, 0.0045))):
        for teto in tetos:
            efeito = [(c["caso"], *aplicar_teto(p, teto, max_tokens)) for c, p in zip(contas, passos)]
            paradas = [e for e in efeito if e[1]]
            saida.append(f"| {br(teto, 4)} | {max_tokens} | {len(paradas)} de {len(efeito)} "
                         f"| {br(sum(e[2] for e in paradas))} | {', '.join(sorted({e[0] for e in paradas})) or '—'} |")
    folgas = [f for p in passos for f in folga_do_pior_caso(p)]
    saida.append(f"\npior caso nas {len(folgas)} chamadas: entrada estimada de {br(min(f[0] for f in folgas), 2)} a "
                 f"{br(max(f[0] for f in folgas), 2)} vezes a real; custo de {br(min(f[1] for f in folgas), 1)} a "
                 f"{br(max(f[1] for f in folgas), 1)} vezes o real")
    if JSONL.exists():
        saida += relatorio_pago(contas, antes)
    return "\n".join(saida)


def leitura_depois_da_1a(contas):
    """Parte da entrada lida do cache, da 2ª chamada em diante."""
    usos = [u for c in contas for u in c["usos"][1:]]
    return sum(u["cache_read_input_tokens"] for u in usos) / sum(map(orc.entrada_total, usos))


def linha_comparacao(rotulo, execucoes):
    contas = [c for c, _ in execucoes]
    n, certos = len(contas), sum(acerto(casos()[c["caso"]], e) for c, e in execucoes)

    def media(campo):
        return sum(c[campo] for c in contas) / n
    return (f"| {rotulo} | {n} | {certos} de {n} | {br(media('chamadas'), 1)} | {br(media('buscas'), 1)} "
            f"| {br(media('entrada'), 0)} | {br(media('saida'), 0)} | {br(100 * leitura_depois_da_1a(contas), 0)}% "
            f"| {br(media('modelo'))} | {br(media('total'))} | {br(max(c['total'] for c in contas))} |")


def relatorio_pago(contas_antes, antes):
    por = {chave: (contas_do_trace(e), e) for chave, e in por_execucao().items()}
    saida = ["\n## As séries pagas desta aula\n",
             "| Série | Caso | Motivo | Chamadas | Buscas | Acerto pela 3.2 | Modelo, US$ | Total, US$ |",
             "|---|---|---|---|---|---|---|---|"]
    for serie, ids, _, _ in series():
        for id_ in ids:
            if (serie, id_) not in por:
                saida.append(f"| {serie} | {id_} | teto_diario | 0 | 0 | — | 0 | 0 |")
                continue
            c, e = por[serie, id_]
            certo = "—" if c["motivo"] != "end_turn" else ("sim" if acerto(casos()[id_], e) else "não")
            saida.append(f"| {serie} | {id_} | {c['motivo']} | {c['chamadas']} | {c['buscas']} | {certo} "
                         f"| {br(c['modelo'])} | {br(c['total'])} |")
    cabecalho = ("| Série | n | Acerto pela 3.2 | Chamadas | Buscas | Entrada | Saída | Lida do cache, da 2ª chamada em "
                 "diante | Modelo, US$ | Total, US$ | Máximo, US$ |\n|---|---|---|---|---|---|---|---|---|---|---|")
    saida += ["\n## Comparações (médias por requisição, nos mesmos casos)\n", cabecalho]
    for serie, rotulo in (("sonnet", "claude-sonnet-5-5"), ("task-budget", "claude-haiku-5-5, task budget de 20 mil")):
        ids = next(s[1] for s in series() if s[0] == serie)
        feitos = [por[serie, i] for i in ids if (serie, i) in por]
        mesmos = {c["caso"] for c, _ in feitos}
        saida.append(linha_comparacao(f"claude-haiku-5-5, 3.4 ({len(mesmos)} casos, 3 rodadas)",
                                      [(c, e) for c, e in antes if c["caso"] in mesmos]))
        if feitos:
            saida.append(linha_comparacao(f"{rotulo} ({len(mesmos)} casos, 1 rodada)", feitos))
    tetos = {serie: argumentos.get("teto", act.TETO_REQUISICAO_US) for serie, _, argumentos, _ in series()}
    novas = {chave: passos_pagos(casos()[chave[1]], e, c) for chave, (c, e) in por.items()}
    paradas = [f"{s} {i} antes da chamada {n}, com US$ {br(gasto)}" for (s, i), p in novas.items()
               for n, gasto in [aplicar_teto(p, tetos[s])] if n and por[s, i][0]["motivo"] == "end_turn"]
    folgas = [f[0] for p in novas.values() for f in folga_do_pior_caso(p)]
    saida.append(f"\ncom a reserva de busca corrigida depois, pelo tamanho da consulta, parariam no teto: "
                 f"{'; '.join(paradas) or 'nenhuma'}")
    saida.append(f"entrada estimada nas {len(folgas)} chamadas destas séries: de {br(min(folgas), 3)} a "
                 f"{br(max(folgas), 3)} vezes a real")
    todas = [c for c, _ in por.values()]
    saida.append(f"\nséries pagas: {len(todas)} requisições, {sum(c['chamadas'] for c in todas)} chamadas ao modelo, "
                 f"{sum(c['entrada'] for c in todas)} tokens de entrada e {sum(c['saida'] for c in todas)} de saída; "
                 f"US$ {br(sum(c['modelo'] for c in todas), 4)} no modelo e US$ {br(sum(c['busca'] for c in todas), 4)} "
                 f"de busca a preço de tabela, preços de {orc.PRECOS_EM}")
    return saida


def medir_tokens_das_consultas():
    """Um lote só com as consultas distintas da 3.4: o usage.total_tokens dele dá a média por consulta."""
    consultas = sorted({json.loads(e["entrada"])["consulta"] for etapas in tracing.ler_jsonl(JSONL_3_4).values()
                        for e in etapas if e["nome"] == "execute_tool buscar_trechos"})
    _, tokens = indexar_vetorial.chamar_com_retry(consultas, "query", indexar_vetorial.ler_chave())
    TOKENS_CONSULTA.parent.mkdir(exist_ok=True)
    TOKENS_CONSULTA.write_text(json.dumps({"consultas": len(consultas), "total_tokens": tokens,
                                           "media": round(tokens / len(consultas), 2)}, indent=1) + "\n",
                               encoding="utf-8", newline="\n")
    print(TOKENS_CONSULTA.read_text(encoding="utf-8"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    if "--tokens-consulta" in sys.argv:
        base.carregar_chaves()
        return medir_tokens_das_consultas()
    if "--reavaliar" not in sys.argv:
        chamar = "--chamar" in sys.argv
        if chamar:
            base.carregar_chaves()
        executar_series(chamar)
        if chamar:
            preparar_rede(False)  # o relatório nunca vai à rede
    print(relatorio())


if __name__ == "__main__":
    main()
