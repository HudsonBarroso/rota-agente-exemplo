"""avaliar_agente.py: a linha de base e as versões do agente no mesmo conjunto, conferidas pela mesma régua.

Uso, da pasta do exemplo:
    python avaliar_agente.py                       # sem rede: refaz tudo do cache, confere e imprime o relatório
    python avaliar_agente.py --reavaliar           # sem rede e sem cache: só a régua, sobre resultados/execucoes.jsonl
    python avaliar_agente.py --chamar dev v2       # paga as execuções que faltam de uma versão no desenvolvimento
    python avaliar_agente.py --chamar verificacao  # uma vez, com a versão fechada; recusa se já houver gravação
    python avaliar_agente.py --chamar regressao    # as 8 perguntas da Etapa 2 na versão fechada

O gasto para em TETO_EXPERIMENTO_US, somado entre execuções do programa em resultados/gasto-do-experimento.json.
Só biblioteca padrão.
"""

import collections
import datetime
import json
import os
import shutil
import sys
from contextlib import contextmanager
from pathlib import Path

import ligacao
import agente_com_teto as act
import checagens
import comparar  # da 3.2: a régua antiga, a amostra de perguntas e o ritmo da Voyage
import indexar_vetorial
import orcamento as orc
import reranquear
import responder
import tracing

RODADAS = 3
FECHADA = "v1"  # a v2 e a v3 não passaram na regra de decisão do registro.md
VERSOES = {  # prompt, saída estruturada na resposta final e aviso dentro do resultado de contar_prazo
    "v1": {"prompt": None, "campo": False, "aviso": True},  # a da 3.4, sem mudança
    "v2": {"prompt": "agente.v2.system.txt", "campo": True, "aviso": False},
    "v3": {"prompt": "agente.v3.system.txt", "campo": True, "aviso": False},
}
FORMATO = {"type": "json_schema", "schema": {
    "type": "object",
    "properties": {"resposta": {"type": "string"}, "encontrou": {"type": "boolean"}},
    "required": ["resposta", "encontrou"],
    "additionalProperties": False,
}}
TETO_EXPERIMENTO_US = 0.45  # o combinado é 0,50; a folga cobre uma chamada perdida numa interrupção
DISCO_MINIMO = 300_000_000  # bytes livres; com o disco cheio, uma resposta já paga se perde ao gravar
PIOR_LINHA_DE_BASE_US = 0.008  # duas chamadas do responder.py com o contexto cheio e a saída no máximo
JSONL = Path("resultados") / "execucoes.jsonl"
GASTO = Path("resultados") / "gasto-do-experimento.json"
TIPOS = ("prazo", "duas_leis", "artigo_inteiro", "escalar", "sem_resposta")


# ---- os conjuntos ----

def ler_jsonl(caminho):
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]


def casos(conjunto):
    if conjunto == "regressao":
        perguntas = {p["id"]: p for p in ler_jsonl(ligacao.DA_3_2 / "perguntas" / "perguntas.jsonl")}
        return [{"id": i, "pergunta": perguntas[i]["pergunta"], "fatias_esperadas": perguntas[i]["relevantes"],
                 "ferramentas_obrigatorias": ["buscar_trechos"], "ferramentas_proibidas": ["registrar_escalonamento"] + ([] if perguntas[i]["relevantes"] else ["contar_prazo"]),
                 "deve_escalar": False, "tipo": "pergunta"} for i in comparar.AMOSTRA_PERGUNTAS]
    pasta = {"dev": "casos-agente", "verificacao": "casos-agente-verificacao"}[conjunto]
    return ler_jsonl(Path(pasta) / "casos.jsonl")


def gabarito_da_3_2(conjunto):
    """O gabarito antes das mudanças desta aula, para a régua antiga."""
    if conjunto == "regressao":
        return {c["id"]: {**c, "ferramentas_proibidas": []} for c in casos(conjunto)}
    pasta = {"dev": "casos-agente", "verificacao": "casos-agente-verificacao"}[conjunto]
    return {c["id"]: c for c in ler_jsonl(ligacao.DA_3_2 / pasta / "casos.jsonl")}


# ---- uma execução do agente ----

def corpo_da_versao(caso, versao):
    corpo, config = act.ag.corpo_inicial(caso), VERSOES[versao]
    if config["prompt"]:
        texto = (ligacao.AQUI / "prompts" / config["prompt"]).read_text(encoding="utf-8")
        corpo["system"] = [{**corpo["system"][0], "text": texto}]
    if config["campo"]:
        corpo["output_config"] = {"format": FORMATO}
    return corpo


@contextmanager
def versao_em_uso(versao, passos):
    """O laço da 3.5 com o corpo desta versão; cada ferramenta executada entra em passos, com a saída inteira."""
    corpo_inicial, executar = act.corpo_inicial, act.ag.executar

    def executar_e_anotar(pedido, hoje, *_):
        resultado = executar(pedido, hoje, VERSOES[versao]["aviso"])
        resultado.pop("para_pessoa", None)  # o aviso é para a tela de atendimento, não para o modelo
        passos.append(passo(pedido["name"], pedido["input"], resultado["is_error"], resultado["content"]))
        return resultado

    act.corpo_inicial = lambda caso, *_: corpo_da_versao(caso, versao)
    act.ag.executar = executar_e_anotar
    try:
        yield
    finally:
        act.corpo_inicial, act.ag.executar = corpo_inicial, executar


def passo(nome, entrada, is_error, conteudo):
    return {"nome": nome, "entrada": entrada, "is_error": is_error,
            "fatias": checagens.sem_repetir(checagens.PADRAO_FATIA.findall(conteudo)),
            "datas": sorted(checagens.datas_de(conteudo))}


def ler_final(texto, versao):
    """(motivo, resposta, encontrou). O JSON só é lido quando a parada foi end_turn."""
    if texto is None or not VERSOES[versao]["campo"]:
        return "end_turn", texto, None
    try:
        dado = json.loads(texto)
        return "end_turn", dado["resposta"], dado["encontrou"]
    except (json.JSONDecodeError, KeyError):
        return "json_invalido", texto, None


def rodar_agente(caso, versao, rodada, cofre, relogio, do_cache_da_3_4=False):
    passos, rastreador = [], tracing.Rastreador(None)
    hoje = datetime.date.fromisoformat(caso["data_hoje"]) if caso.get("data_hoje") else None
    with versao_em_uso(versao, passos):
        if do_cache_da_3_4:  # as 39 já pagas; a chave do cache é a do agente_rastreado.py
            r = act.ag.rodar(caso, hoje, rodada, rastreador, relogio=relogio)
        else:
            r = act.rodar(caso, hoje, f"{versao}-{rodada}", rastreador, cofre, relogio=relogio)
    if r["motivo"] == "teto_diario":
        raise SystemExit("teto do experimento atingido; nada mais é chamado")
    motivo, resposta, encontrou = ler_final(r["resposta"], versao) if r["motivo"] == "end_turn" else (r["motivo"], None, None)
    modelo = [e for e in rastreador.fechadas if e["tipo"] == "modelo"]
    buscas = sum(act.custo_da_busca(p["entrada"]["consulta"])[0] for p in passos
                 if p["nome"] == "buscar_trechos" and not p["is_error"])
    return {"motivo": motivo, "resposta": resposta, "encontrou": encontrou, "status": None, "passos": passos,
            "chamadas": len(modelo), "entrada": sum(e.get("tokens_entrada", 0) for e in modelo),
            "saida": sum(e.get("tokens_saida", 0) for e in modelo),
            "custo_modelo": round(sum(e["custo_usd"] for e in modelo), 9), "custo_busca": round(buscas, 9)}


# ---- uma execução da linha de base ----

@contextmanager
def na_pasta(pasta):
    antes = Path.cwd()
    os.chdir(pasta)
    try:
        yield
    finally:
        os.chdir(antes)


def rodar_linha_de_base(caso, rodada, cofre, conjunto):
    """O responder.py da 2.7, sem mudança: uma busca, uma chamada. No desenvolvimento, do cache da 3.2."""
    dia = cofre.abrir(PIOR_LINHA_DE_BASE_US)
    if dia is None:
        raise SystemExit("teto do experimento atingido; nada mais é chamado")
    contas, original = orc.OrcamentoRequisicao(PIOR_LINHA_DE_BASE_US), responder.chamar_com_retry

    def chamar_no_teto(corpo):
        pior = orc.pior_chamada(corpo["model"], corpo["max_tokens"], 0, json.dumps(corpo, ensure_ascii=False))
        if not contas.cabe(pior):
            raise SystemExit("a linha de base não cabe no teto dela")
        dados, segundos, tentativas = act.chamar_com_retry(corpo, contas, pior)
        contas.lancar(orc.custo_modelo(corpo["model"], dados["usage"]))
        return dados, segundos, tentativas

    r32 = act.ag.ferramentas.recursos()
    recursos = (r32["lexical"], r32["vetorial"], r32["fatias"])
    pasta = ligacao.DA_3_2 / "cache" if conjunto == "dev" else ligacao.CACHE
    responder.CACHE_RESPOSTAS = pasta / "respostas" / responder.MODELO
    if responder.chamar_com_retry is not sem_rede:
        responder.chamar_com_retry = chamar_no_teto
    try:
        with na_pasta(ligacao.DA_3_2):  # o prompt da linha de base é lido de lá
            r = responder.responder(caso["pergunta"], recursos, rodada=rodada)
    finally:
        responder.chamar_com_retry = original
        cofre.fechar(dia, PIOR_LINHA_DE_BASE_US, contas.gasto)  # sem a busca; o relatório a soma (registro.md)
    contexto = " ".join(r["contexto"]) + " " + " ".join(r32["fatias"][i]["texto"] for i in r["contexto"])
    validas = [c for c in r["citacoes"] if c in r["contexto"]]
    texto = r["resposta"] or ""
    faltam = [c for c in r["citacoes"] if c not in texto]  # as citações da linha de base vêm num campo à parte
    return {"motivo": "falhou" if r["status"] == "falhou" else "end_turn", "encontrou": None, "status": r["status"],
            "resposta": texto + "".join(f" [{c}]" for c in faltam), "citadas_no_campo": validas,
            "passos": [passo("buscar_trechos", {"consulta": caso["pergunta"]}, False, contexto)],
            "chamadas": len(r["usage"]), "entrada": sum(map(orc.entrada_total, r["usage"])),
            "saida": sum(u["output_tokens"] for u in r["usage"]),
            "custo_modelo": round(sum(orc.custo_modelo(responder.MODELO, u) for u in r["usage"]), 9),
            "custo_busca": round(act.custo_da_busca(caso["pergunta"])[0], 9)}


# ---- as séries e a rede ----

def series():
    """(conjunto, sistema) na ordem do registro. Tudo o que o relatório espera."""
    outras = [("dev", v) for v in VERSOES if v != "v1"]
    return [("dev", "linha de base"), ("dev", "v1"), *outras,
            *(("verificacao", s) for s in dict.fromkeys(("linha de base", "v1", FECHADA))), ("regressao", FECHADA)]


def executar(conjunto, sistema, caso, rodada, cofre, relogio):
    if sistema == "linha de base":
        r = rodar_linha_de_base(caso, rodada, cofre, conjunto)
    else:
        r = rodar_agente(caso, sistema, rodada, cofre, relogio, (conjunto, sistema) == ("dev", "v1"))
    return json.loads(json.dumps({"conjunto": conjunto, "sistema": sistema, "caso": caso["id"], "rodada": rodada, **r}))


def sem_rede(*_, **__):
    raise SystemExit("falta uma resposta no cache; rode com --chamar")


def queda_gravada(corpo, contas, pior):
    """No replay de uma requisição que terminou em teto_custo porque a API falhou: repete a conta, sem rede."""
    contas.lancar(pior)
    raise act.TetoNaRepeticao


def preparar_rede(chamar):
    ritmo = comparar.Ritmo()
    if not chamar:
        indexar_vetorial.chamar_api = reranquear.chamar_rerank = sem_rede
        act.chamar_com_retry = responder.chamar_com_retry = act.ag.chamar_com_retry = sem_rede
        return ritmo

    def no_ritmo(original, rerank):
        def chamada(*args):
            ritmo.esperar(rerank=rerank)
            ritmo.contagem["reranks" if rerank else "embeddings"] += 1
            return original(*args)
        return chamada

    indexar_vetorial.chamar_api = no_ritmo(indexar_vetorial.chamar_api, False)
    reranquear.chamar_rerank = no_ritmo(reranquear.chamar_rerank, True)
    return ritmo


def chave(execucao):
    return execucao["conjunto"], execucao["sistema"], execucao["caso"], execucao["rodada"]


def gravadas():
    return {chave(e): e for e in ler_jsonl(JSONL)} if JSONL.exists() else {}


def pagar(pedidas):
    ligacao.carregar_chaves()
    ritmo, feitas = preparar_rede(True), gravadas()
    cofre = orc.TetoDiario(TETO_EXPERIMENTO_US, GASTO, dia=lambda: "aula-3-6")
    JSONL.parent.mkdir(exist_ok=True)
    for conjunto, sistema in pedidas:
        for rodada in range(1, RODADAS + 1):
            for caso in casos(conjunto):
                if (conjunto, sistema, caso["id"], rodada) in feitas:
                    continue
                if shutil.disk_usage(".").free < DISCO_MINIMO:
                    raise SystemExit("disco quase cheio; nada mais é chamado")
                execucao = executar(conjunto, sistema, caso, rodada, cofre, ritmo.relogio)
                with JSONL.open("a", encoding="utf-8", newline="\n") as saida:
                    saida.write(json.dumps(execucao, ensure_ascii=False) + "\n")
                print(f"  {conjunto} {sistema} {caso['id']} rodada {rodada}: {execucao['motivo']}; experimento "
                      f"US$ {cofre.comprometido():.4f}; {ritmo.contagem}", flush=True)


def refazer():
    """Sem rede: cada execução gravada refeita do cache tem de sair igual."""
    ritmo, cofre = preparar_rede(False), orc.TetoDiario(1e9)
    for (conjunto, sistema, id_, rodada), gravada in gravadas().items():
        caso = next(c for c in casos(conjunto) if c["id"] == id_)
        act.chamar_com_retry = queda_gravada if gravada["motivo"] == "teto_custo" else sem_rede
        if executar(conjunto, sistema, caso, rodada, cofre, ritmo.relogio) != gravada:
            raise SystemExit(f"{conjunto} {sistema} {id_} rodada {rodada}: o cache não reproduz a execução gravada")


# ---- a régua e o relatório ----

def pela_regua_antiga(caso, e):
    """comparar.checar, da 3.2, sem mudança. A recusa vem do campo quando a versão o tem."""
    certos = [p for p in e["passos"] if not p["is_error"]]
    devolvidas = [f for p in certos for f in p["fatias"]]
    citadas = e.get("citadas_no_campo")
    if citadas is None:
        citadas = [c for c in checagens.PADRAO_FATIA.findall(e["resposta"] or "") if c in devolvidas]
    nomes = [p["nome"] for p in e["passos"]]
    return comparar.checar(caso, citadas, devolvidas, nomes, e["motivo"] == "end_turn", checagens.recusou(e))["acerto"]


def avaliar(execucoes):
    """Cada execução com a checagem, as falhas e os acertos pelas duas réguas."""
    por_conjunto = {c: ({k["id"]: k for k in casos(c)}, gabarito_da_3_2(c)) for c in ("dev", "verificacao", "regressao")}
    saida = []
    for e in execucoes:
        novo, antigo = (g[e["caso"]] for g in por_conjunto[e["conjunto"]])
        checagem = checagens.checar(novo, e)
        saida.append({**e, "tipo": novo["tipo"], "checagem": checagem, "falhas": checagens.falhas(checagem),
                      "acerto": checagens.acertou(checagem), "acerto_3_2": pela_regua_antiga(antigo, e),
                      "custo": e["custo_modelo"] + e["custo_busca"]})
    return saida


def br(valor, casas):
    return comparar.br(valor, casas)


def fracao(itens, campo):
    return f"{sum(bool(i[campo]) for i in itens)}/{len(itens)}"


def por_caso(execucoes):
    grupos = collections.defaultdict(list)
    for e in sorted(execucoes, key=lambda e: e["rodada"]):
        grupos[e["caso"]].append(e)
    return grupos


def tabela_por_tipo(avaliadas, conjunto):
    sistemas = [s for c, s in series() if c == conjunto]
    linhas = ["| Tipo (casos × rodadas) | " + " | ".join(sistemas) + " |", "|---|" + "---|" * len(sistemas)]
    deste = [e for e in avaliadas if e["conjunto"] == conjunto]
    grupos = [(t, [e for e in deste if e["tipo"] == t]) for t in TIPOS]
    for nome, grupo in [*grupos, ("todos", deste)]:
        n = len({e["caso"] for e in grupo})
        linhas.append(f"| {nome} ({n} × {RODADAS}) | "
                      + " | ".join(fracao([e for e in grupo if e["sistema"] == s], "acerto") for s in sistemas) + " |")
    return linhas


def tabela_geral(avaliadas, conjunto):
    linhas = ["| Sistema | Acerto, régua da 3.6 | Casos 3 de 3 | Casos 0 de 3 | Acerto, régua da 3.2 | Chamadas ao modelo "
              "| Custo por execução, US$ |", "|---|---|---|---|---|---|---|"]
    for c, sistema in series():
        dele = [e for e in avaliadas if (e["conjunto"], e["sistema"]) == (conjunto, sistema)]
        if c != conjunto or not dele:
            continue
        acertos = [sum(e["acerto"] for e in g) for g in por_caso(dele).values()]
        linhas.append(f"| {sistema} | {fracao(dele, 'acerto')} | {acertos.count(RODADAS)} de {len(acertos)} "
                      f"| {acertos.count(0)} de {len(acertos)} | {fracao(dele, 'acerto_3_2')} "
                      f"| {br(sum(e['chamadas'] for e in dele) / len(dele), 1)} "
                      f"| {br(sum(e['custo'] for e in dele) / len(dele), 5)} |")
    return linhas


def tabela_de_falhas(avaliadas, conjunto):
    linhas = ["| Sistema | " + " | ".join(checagens.ORDEM) + " |", "|---|" + "---|" * len(checagens.ORDEM)]
    for c, sistema in series():
        dele = [e for e in avaliadas if (e["conjunto"], e["sistema"]) == (conjunto, sistema)]
        if c == conjunto and dele:
            contagem = collections.Counter(f for e in dele for f in e["falhas"])
            linhas.append(f"| {sistema} | " + " | ".join(str(contagem[n]) for n in checagens.ORDEM) + " |")
    return linhas


def tabela_por_caso(avaliadas, conjunto):
    sistemas = [s for c, s in series() if c == conjunto]
    linhas = ["| Caso | Tipo | " + " | ".join(f"{s} | falhas de {s}" for s in sistemas) + " |",
              "|---|---|" + "---|---|" * len(sistemas)]
    for caso in casos(conjunto):
        celulas = []
        for s in sistemas:
            dele = [e for e in avaliadas if (e["conjunto"], e["sistema"], e["caso"]) == (conjunto, s, caso["id"])]
            contagem = collections.Counter(f for e in dele for f in e["falhas"])
            celulas += [fracao(dele, "acerto"), ", ".join(f"{n} {contagem[n]}" for n in checagens.ORDEM if contagem[n]) or "—"]
        linhas.append(f"| {caso['id']} | {caso['tipo']} | " + " | ".join(celulas) + " |")
    return linhas


def relatorio(avaliadas):
    nomes = {"dev": "Desenvolvimento", "verificacao": "Verificação", "regressao": "Regressão: perguntas da Etapa 2"}
    saida = []
    for conjunto, nome in nomes.items():
        if not any(e["conjunto"] == conjunto for e in avaliadas):
            continue
        saida += [f"## {nome}\n", *tabela_geral(avaliadas, conjunto), ""]
        if conjunto != "regressao":
            saida += [f"### {nome}: acerto por tipo de caso\n", *tabela_por_tipo(avaliadas, conjunto), ""]
        saida += [f"### {nome}: execuções reprovadas em cada checagem\n", *tabela_de_falhas(avaliadas, conjunto), "",
                  f"### {nome}: por caso\n", *tabela_por_caso(avaliadas, conjunto), ""]
    novas = [e for e in avaliadas if (e["conjunto"], e["sistema"]) not in (("dev", "linha de base"), ("dev", "v1"))]
    saida.append(f"{len(avaliadas)} execuções, {len(novas)} pagas nesta aula: {sum(e['chamadas'] for e in novas)} chamadas "
                 f"ao modelo, {sum(e['entrada'] for e in novas)} tokens de entrada (com cache) e "
                 f"{sum(e['saida'] for e in novas)} de saída; US$ {br(sum(e['custo_modelo'] for e in novas), 4)} no modelo "
                 f"e US$ {br(sum(e['custo_busca'] for e in novas), 4)} de busca a preço de tabela, preços de {orc.PRECOS_EM}")
    return "\n".join(saida)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    if "--chamar" in sys.argv:
        conjunto, *resto = sys.argv[sys.argv.index("--chamar") + 1:]
        pedidas = [(c, s) for c, s in series() if c == conjunto and (not resto or s in resto)]
        if conjunto == "verificacao" and "--retomar" not in resto and any(c == conjunto for c, *_ in gravadas()):
            raise SystemExit("a verificação já rodou; ela roda uma vez por versão fechada (--retomar só depois de uma queda)")
        if "--retomar" in resto:
            pedidas = [(c, s) for c, s in series() if c == conjunto]
        return pagar(pedidas)
    if "--reavaliar" not in sys.argv:
        refazer()
    print(relatorio(avaliar(gravadas().values())))


if __name__ == "__main__":
    main()
