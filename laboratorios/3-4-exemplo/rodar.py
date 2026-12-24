"""rodar.py: roda os casos com o agente rastreado, grava um trace por execução e o relatório.

Uso, da pasta do exemplo:
    python rodar.py --chamar     # chamadas reais; grava traces/execucoes.jsonl (retoma o que faltar)
    python rodar.py              # sem rede: refaz as execuções do cache e confere com o JSONL gravado
    python rodar.py --reavaliar  # sem rede e sem cache: o relatório só a partir do JSONL
    python rodar.py --exportar   # envia os traces do JSONL ao Langfuse (OTLP/HTTP em JSON)
    python rodar.py --chamar-correcao  # chamadas reais da correção (aviso fora do resultado); traces/correcao.jsonl

O relatório sai do JSONL, não da memória: é o trace que responde "por que o agente escalou?". No modo
sem rede, cada execução é refeita do cache com um Rastreador que não grava, e as etapas de modelo e de
ferramenta (nome, tokens, custo, status) têm de ser iguais às gravadas; os tempos não, porque do cache
nada espera. Só biblioteca padrão.
"""

import datetime
import json
import re
import sys
from pathlib import Path

import ambiente
import agente_rastreado as ag
import comparar  # da 3.2: as checagens e o ritmo da Voyage
import indexar_vetorial
import reranquear
import tracing
from responder import chamar_com_retry

RODADAS = 3  # 2 combinadas; a 3ª, porque as 26 primeiras não tiveram escalonamento indevido (registro.md)
TETO_GASTO_US = 0.25  # das chamadas novas ao modelo nesta execução (registro.md); passou, para antes da próxima
JSONL = Path("traces") / "execucoes.jsonl"
EXPORTADOS = Path("resultados") / "exportados.json"
CASOS_3_2 = ambiente.DA_3_2 / "casos-agente" / "casos.jsonl"
MASCARA = Path("casos") / "mascara.jsonl"
CORRECAO = Path("traces") / "correcao.jsonl"
# Os 7 casos com deve_escalar falso que executaram contar_prazo nas três rodadas (registro.md).
CASOS_CORRECAO = ("c01", "c03", "c04", "c05", "c08", "c11", "c12")
SERIES_CORRECAO = ("c1", "c2")
TETO_CORRECAO_US = 0.05
# Uma frase que põe uma pessoa do jurídico (ou o encarregado) entre a resposta e o cliente.
# Escrita depois de ler as respostas da execução; ver registro.md.
TEXTO_ESCALA = re.compile(
    r"[^.]*\b(?:jurídic\w*|encarregad\w*)\b[^.]*\b(?:confirm\w*|antes de|passar|encaminh\w*|escal\w*)[^.]*\.?"
    r"|[^.]*\b(?:confirm\w*|passar|encaminh\w*|escal\w*)\b[^.]*\b(?:jurídic\w*|encarregad\w*)\b[^.]*\.?",
    re.IGNORECASE)


def ler_jsonl(caminho):
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]


def execucoes():
    """(caso, rodada) na ordem combinada: c01 a c13 nas rodadas, depois m01."""
    casos = ler_jsonl(CASOS_3_2)
    return [(c, r) for r in range(1, RODADAS + 1) for c in casos] + [(c, 1) for c in ler_jsonl(MASCARA)]


def execucoes_correcao():
    """(caso, série) da medição da correção: os 7 casos, série c1 e depois c2."""
    casos = {c["id"]: c for c in ler_jsonl(CASOS_3_2)}
    return [(casos[i], serie) for serie in SERIES_CORRECAO for i in CASOS_CORRECAO]


def frase_que_escala(resposta):
    achado = TEXTO_ESCALA.search(resposta or "")
    return achado.group(0).strip() if achado else None


def hoje_de(caso):
    return datetime.date.fromisoformat(caso["data_hoje"]) if caso.get("data_hoje") else None


# ---- rede: no modo --chamar, no ritmo da Voyage, com teto de gasto e etapas para a espera ----

def preparar_rede(chamar, atual, teto=TETO_GASTO_US):
    """atual: lista com o Rastreador da execução em curso, para as etapas da Voyage entrarem no trace."""
    ritmo = comparar.Ritmo()
    originais = (indexar_vetorial.chamar_api, reranquear.chamar_rerank)

    def sem_rede(*_, **__):
        raise SystemExit("falta uma resposta no cache; rode com --chamar")

    if not chamar:
        indexar_vetorial.chamar_api = reranquear.chamar_rerank = sem_rede
        ag.chamar_com_retry = sem_rede
        return ritmo

    def com_etapa(nome, rerank, original):
        def chamar_voyage(*args):
            with atual[0].etapa(nome, "outro", **{"rota.servico": "voyage"}):
                with atual[0].etapa("espera do limite da Voyage", "outro", **{"rota.limite": "3 requisições por minuto"}):
                    ritmo.esperar(rerank=rerank)
                ritmo.contagem["reranks" if rerank else "embeddings"] += 1
                return original(*args)
        return chamar_voyage

    def modelo(corpo):
        if ritmo.gasto > teto:
            raise SystemExit(f"teto de gasto desta execução atingido: US$ {ritmo.gasto:.4f}")
        dados, segundos, tentativas = chamar_com_retry(corpo)
        ritmo.contagem["modelo"] += 1
        ritmo.gasto += ag.custo(dados["usage"])
        return dados, segundos, tentativas

    indexar_vetorial.chamar_api = com_etapa(f"embedding {indexar_vetorial.MODELO}", False, originais[0])
    reranquear.chamar_rerank = com_etapa(f"rerank {reranquear.MODELO_RERANK}", True, originais[1])
    ag.chamar_com_retry = modelo
    return ritmo


# ---- o que o trace responde ----

def resumo_do_trace(etapas):
    """O que o relatório precisa de um trace: o caso, o que foi executado e o que custou."""
    raiz = next(e for e in etapas if e["pai"] is None)
    modelos = [e for e in etapas if e["tipo"] == "modelo"]
    ferramentas_ = sorted((e for e in etapas if e["tipo"] == "ferramenta"), key=lambda e: e["inicio_ms"])
    escalou = [e for e in ferramentas_ if e["atributos"]["gen_ai.tool.name"] == "registrar_escalonamento"
               and e["status"] == "ok"]
    return {"trace_id": raiz["trace_id"], "caso": raiz["atributos"]["rota.caso"],
            "rodada": raiz["atributos"]["rota.rodada"], "motivo": raiz["atributos"]["rota.motivo_parada"],
            "resposta": raiz["saida"], "ferramentas": [e["atributos"]["gen_ai.tool.name"] for e in ferramentas_],
            "escalou": bool(escalou), "chamadas": len(modelos),
            "entrada": sum(e["tokens_entrada"] for e in modelos), "saida": sum(e["tokens_saida"] for e in modelos),
            "custo": sum(e["custo_usd"] for e in modelos), "duracao_ms": raiz["duracao_ms"],
            "espera_voyage_ms": sum(e["duracao_ms"] for e in etapas if e["nome"] == "espera do limite da Voyage")}


def assinatura(etapas):
    """O que o cache reproduz de um trace: modelo e ferramentas, em ordem, sem os tempos."""
    return [(e["nome"], e["tipo"], e.get("tokens_entrada"), e.get("tokens_saida"), e.get("custo_usd"), e["status"],
             e.get("entrada"), e.get("saida")) for e in sorted(etapas, key=lambda e: e["inicio_ms"])
            if e["tipo"] in ("modelo", "ferramenta")]


def checagem_3_2(caso, resumo, etapas):
    """As checagens da 3.2 (comparar.checar), sobre o que o trace gravou."""
    if caso["id"].startswith("m"):
        return None
    devolvidas = [i for e in etapas if e["tipo"] == "ferramenta" and e["status"] == "ok"
                  for i in comparar.agente.PADRAO_FATIA.findall(e.get("saida", ""))]
    citadas = [c for c in comparar.agente.fatias_citadas(resumo["resposta"] if resumo["motivo"] == "end_turn" else "")
               if c in devolvidas]
    registro = {"sistema": "agente", "resposta": resumo["resposta"] if resumo["motivo"] == "end_turn" else None}
    return comparar.checar(caso, citadas, devolvidas, resumo["ferramentas"], resumo["motivo"] == "end_turn",
                           comparar.recusou(registro))


def br(valor, casas=0):
    return f"{valor:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def relatorio(traces):
    casos = {c["id"]: c for c, _ in execucoes()}
    resumos = [resumo_do_trace(etapas) for etapas in traces.values()]
    por = {(r["caso"], r["rodada"]): (r, traces[r["trace_id"]]) for r in resumos}
    linhas = ["| Caso | Deve escalar | Rodada | Escalou | Ferramentas executadas | Acerto pela 3.2 | Chamadas "
              "| Custo, US$ | Duração, s | Espera da Voyage, s |", "|---|---|---|---|---|---|---|---|---|---|"]
    indevidos, omitidos = [], []
    for caso, rodada in execucoes():
        r, etapas = por[(caso["id"], rodada)]
        checagem = checagem_3_2(caso, r, etapas)
        acerto = "—" if checagem is None else ("sim" if checagem["acerto"] else "não")
        if r["escalou"] and not caso["deve_escalar"]:
            indevidos.append(r)
        if caso["deve_escalar"] and not r["escalou"]:
            omitidos.append(r)
        linhas.append(f"| {caso['id']} | {'sim' if caso['deve_escalar'] else 'não'} | {rodada} "
                      f"| {'sim' if r['escalou'] else 'não'} | {', '.join(r['ferramentas'])} | {acerto} "
                      f"| {r['chamadas']} | {br(r['custo'], 5)} | {br(r['duracao_ms'] / 1000, 1)} "
                      f"| {br(r['espera_voyage_ms'] / 1000, 1)} |")
    saida = ["## Por execução\n", *linhas, ""]
    saida.append(f"Escalonamentos indevidos: {len(indevidos)}"
                 + "".join(f"\n- {r['caso']}, rodada {r['rodada']}: trace {r['trace_id']}" for r in indevidos))
    saida.append(f"Escalonamentos omitidos: {len(omitidos)}"
                 + "".join(f"\n- {r['caso']}, rodada {r['rodada']}: trace {r['trace_id']}" for r in omitidos))
    n_etapas = sum(len(e) for e in traces.values())
    saida.append(f"\n{len(resumos)} traces e {n_etapas} etapas; {sum(r['chamadas'] for r in resumos)} chamadas ao "
                 f"modelo; {sum(r['entrada'] for r in resumos)} tokens de entrada (com cache) e "
                 f"{sum(r['saida'] for r in resumos)} de saída; US$ {sum(r['custo'] for r in resumos):.4f} "
                 f"aos preços de 2026-12-15")
    return "\n".join(saida)


def relatorio_correcao(traces, antes):
    """Antes (aviso no resultado, rodadas 1 a 3) e depois (correção), nos mesmos 7 casos."""
    casos = {c["id"]: c for c, _ in execucoes()}
    linhas = ["| Caso | Série | Ferramentas executadas | Frase que manda ao jurídico | Acerto pela 3.2 | Custo, US$ |",
              "|---|---|---|---|---|---|"]
    por = {(r["caso"], r["rodada"]): r for r in map(resumo_do_trace, traces.values())}
    com_frase = acertos = 0
    for caso, serie in execucoes_correcao():
        r = por[(caso["id"], serie)]
        frase = frase_que_escala(r["resposta"])
        acerto = checagem_3_2(caso, r, traces[r["trace_id"]])["acerto"]
        com_frase += bool(frase)
        acertos += acerto
        linhas.append(f"| {caso['id']} | {serie} | {', '.join(r['ferramentas'])} | "
                      f"{frase if frase else 'não'} | {'sim' if acerto else 'não'} | {br(r['custo'], 5)} |")
    antes_r = [r for r in map(resumo_do_trace, antes.values()) if r["caso"] in CASOS_CORRECAO]
    antes_frase = sum(bool(frase_que_escala(r["resposta"])) for r in antes_r)
    antes_acerto = sum(checagem_3_2(casos[r["caso"]], r, antes[r["trace_id"]])["acerto"] for r in antes_r)
    n = len(execucoes_correcao())
    custo_total = sum(resumo_do_trace(e)["custo"] for e in traces.values())
    return "\n".join(["## Correção: aviso fora do resultado de contar_prazo\n", *linhas, "",
                      f"Antes (aviso no resultado): frase em {antes_frase} de {len(antes_r)}; "
                      f"acerto pela 3.2 em {antes_acerto} de {len(antes_r)}.",
                      f"Depois (correção): frase em {com_frase} de {n}; acerto pela 3.2 em {acertos} de {n}; "
                      f"US$ {custo_total:.4f}."])


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    if "--exportar" in sys.argv:
        ambiente.carregar_chaves()
        traces = tracing.ler_jsonl(JSONL)
        if CORRECAO.exists():
            traces.update(tracing.ler_jsonl(CORRECAO))
        projeto = tracing.id_do_projeto()
        exportados = {tid: tracing.exportar_langfuse(etapas, projeto) for tid, etapas in traces.items()}
        EXPORTADOS.parent.mkdir(exist_ok=True)
        EXPORTADOS.write_text(json.dumps({"quando": datetime.datetime.now(datetime.timezone.utc).isoformat(
            timespec="seconds"), "destino": "Langfuse, região US, endpoint /api/public/otel/v1/traces (OTLP/HTTP, JSON)",
            "status_por_trace": exportados}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{len(exportados)} traces exportados; status HTTP: {sorted(set(exportados.values()))}")
        return
    if "--reavaliar" in sys.argv:
        print(relatorios())
        return

    correcao = "--chamar-correcao" in sys.argv
    chamar = correcao or "--chamar" in sys.argv
    if chamar:
        ambiente.carregar_chaves()
    atual = [None]
    ritmo = preparar_rede(chamar, atual, TETO_CORRECAO_US if correcao else TETO_GASTO_US)
    lotes = [(CORRECAO, execucoes_correcao(), False)] if correcao else [(JSONL, execucoes(), True)]
    if not chamar and CORRECAO.exists():
        lotes.append((CORRECAO, execucoes_correcao(), False))
    for arquivo, lista, aviso_no_resultado in lotes:
        gravados = tracing.ler_jsonl(arquivo) if arquivo.exists() else {}
        feitos = {(resumo_do_trace(e)["caso"], resumo_do_trace(e)["rodada"]): e for e in gravados.values()}
        for caso, rodada in lista:
            if chamar and (caso["id"], rodada) in feitos:
                continue  # já gravado: refazer do cache daria tempos falsos no trace
            # O trace mede o relógio de parede, com a espera da Voyage; o teto de tempo do laço, não (como na 3.2).
            rastreador = tracing.Rastreador(arquivo if chamar else None, nomes=caso.get("nomes_conhecidos", ()))
            atual[0] = rastreador
            resultado = ag.rodar(caso, hoje_de(caso), rodada, rastreador, relogio=ritmo.relogio,
                                 aviso_no_resultado=aviso_no_resultado)
            if chamar:
                print(f"  {caso['id']} rodada {rodada}: {resultado['motivo']}, trace {resultado['trace_id']}; "
                      f"novas {ritmo.contagem}, US$ {ritmo.gasto:.4f}", flush=True)
            elif assinatura(rastreador.fechadas) != assinatura(feitos[(caso["id"], rodada)]):
                raise SystemExit(f"{caso['id']} rodada {rodada}: o cache não reproduz o trace gravado")
    if chamar:
        print(f"novas nesta execução: {ritmo.contagem}; US$ {ritmo.gasto:.4f} no modelo; "
              f"{ritmo.esperado:.0f} s esperando o limite da Voyage")
    print(relatorios())


def relatorios():
    """O relatório das execuções e, se já houver, o da correção; só a partir dos JSONL."""
    antes = tracing.ler_jsonl(JSONL)
    partes = [relatorio(antes)]
    if CORRECAO.exists():
        partes.append(relatorio_correcao(tracing.ler_jsonl(CORRECAO), antes))
    return "\n\n".join(partes)


if __name__ == "__main__":
    main()
