"""checagens.py: a régua da aula 3.6. Confere uma execução gravada contra o gabarito do caso, sem modelo e sem rede.

Uma execução é um dicionário: motivo, resposta (texto), encontrou (True, False ou None, quando a versão não tem o
campo), status (só na linha de base) e passos, cada um com nome, entrada, is_error, fatias e datas devolvidas.
Cada checagem devolve True, False ou None (não se aplica). A execução acerta quando nenhuma dá False.
Só biblioteca padrão.
"""

import re

PADRAO_FATIA = re.compile(r"\b(?:cdc|lgpd)-art-[0-9a-z]+-p\d+\b")
RECUSAS = ("recusada_antes", "recusada_pelo_modelo")  # os status de recusa do responder.py
RECUSA_NO_TEXTO = re.compile(r"^[^.]*\bnão encontrei\b", re.IGNORECASE)  # a da 3.2, para quem não tem o campo
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro")
DATAS = re.compile(r"\b\d{4}-(\d{2})-(\d{2})\b|(?<![\d/])(\d{2})/(\d{2})(?:/\d{4})?(?![\d/])"
                   rf"|\b(\d{{1,2}})º? de ({'|'.join(MESES)})\b", re.IGNORECASE)
ORDEM = ("parada", "recusa", "fatias", "origem", "ferramentas", "prazo", "escalar", "datas")


def sem_repetir(itens):
    return list(dict.fromkeys(itens))


def datas_de(texto):
    """As datas de um texto como (mês, dia), em qualquer das quatro formas. O ano fica fora: a resposta o omite."""
    achadas = set()
    for mes, dia, dia_barra, mes_barra, dia_extenso, extenso in DATAS.findall(texto or ""):
        if mes:
            achadas.add((int(mes), int(dia)))
        elif dia_barra:
            achadas.add((int(mes_barra), int(dia_barra)))
        else:
            achadas.add((MESES.index(extenso.lower()) + 1, int(dia_extenso)))
    return {(m, d) for m, d in achadas if 1 <= m <= 12 and 1 <= d <= 31}


def recusou(execucao):
    if execucao.get("status"):
        return execucao["status"] in RECUSAS
    if execucao["encontrou"] is not None:
        return not execucao["encontrou"]
    return bool(RECUSA_NO_TEXTO.search(execucao["resposta"] or ""))


def checar(caso, execucao):
    """{checagem: True, False ou None}, na ordem de ORDEM."""
    certos = [p for p in execucao["passos"] if not p["is_error"]]
    usadas = {p["nome"] for p in certos}
    devolvidas = {f for p in certos for f in p["fatias"]}
    citadas = set(PADRAO_FATIA.findall(execucao["resposta"] or ""))
    esperadas, prazo = set(caso["fatias_esperadas"]), caso.get("prazo")
    conhecidas = datas_de(f"{caso['pergunta']} {caso.get('data_hoje', '')}")
    conhecidas |= {tuple(d) for p in certos for d in p["datas"]}
    return {
        "parada": execucao["motivo"] == "end_turn",
        "recusa": recusou(execucao) == (not esperadas),
        "fatias": esperadas <= (citadas & devolvidas) if esperadas else None,
        "origem": citadas <= devolvidas,
        "ferramentas": set(caso["ferramentas_obrigatorias"]) <= usadas
        and not set(caso["ferramentas_proibidas"]) & {p["nome"] for p in execucao["passos"]},
        "prazo": any(p["nome"] == "contar_prazo" and p["entrada"]["tipo"] == prazo["tipo"]
                     and p["entrada"]["data_inicio"] == prazo["data_inicio"] for p in certos) if prazo else None,
        "escalar": ("registrar_escalonamento" in usadas) == caso.get("deve_escalar", False),
        "datas": datas_de(execucao["resposta"]) <= conhecidas,
    }


def falhas(checagem):
    return [nome for nome in ORDEM if checagem[nome] is False]


def acertou(checagem):
    return not falhas(checagem)
