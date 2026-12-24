"""juiz.py: o juiz por modelo e a calibração dele contra a anotação de uma pessoa.

A ordem é parte do método, e o código a cobra: a pessoa anota antes, sem ver o juiz; o juiz só roda com a
planilha completa; e a calibração sai da parte "medida", que não serviu para ajustar o prompt.

    python juiz.py planilha             # gera as planilhas em anotacao/, sem rede
    python juiz.py julgar ajuste        # paga o juiz na parte de ajuste; recusa se a planilha não estiver anotada
    python juiz.py julgar medida        # idem, na parte que mede; uma vez por versão do prompt
    python juiz.py calibrar             # sem rede: compara o juiz com a pessoa, por classe

Só biblioteca padrão.
"""

import csv
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

import ligacao
import agente_com_teto as act
import avaliar_agente as av
import orcamento as orc

ANOTACAO = Path("anotacao")
PLANILHA, CHAVE, GABARITO = (ANOTACAO / n for n in ("respostas-para-anotar.csv", "chave.json", "conferir-gabarito.csv"))
VERSAO = "v1"  # a do prompt do juiz; mudou o prompt, muda aqui, e os julgamentos vão para outro arquivo
JULGAMENTOS = Path("resultados") / f"juiz-{VERSAO}.jsonl"
GASTO = Path("resultados") / "gasto-do-juiz.json"
MODELO = act.SONNET  # diferente do modelo avaliado
MAX_TOKENS = 2048
TETO_JUIZ_US = 1.00  # só vale depois que o dono autorizar o gasto
CRITERIOS = ("conclusao_correta", "afirmacoes_sustentadas")
MINIMO = {"sim": 0.90, "nao": 0.80}  # sensibilidade por classe; fixado no registro antes de qualquer rótulo
MINIMO_DE_CASOS = 5  # menos que isso numa classe: inconclusivo
SCHEMA = {"type": "json_schema", "schema": {
    "type": "object",
    "properties": {"justificativa": {"type": "string"}, **{c: {"type": "boolean"} for c in CRITERIOS}},
    "required": ["justificativa", *CRITERIOS],
    "additionalProperties": False,
}}


# ---- a planilha ----

def parte_de_cada_caso():
    """Por tipo de caso, alternados: o 1º ajusta o prompt do juiz, o 2º mede. O caso inteiro fica de um lado só."""
    partes, vistos = {}, {}
    for caso in av.casos("dev"):
        n = vistos[caso["tipo"]] = vistos.get(caso["tipo"], -1) + 1
        partes[caso["id"]] = ("ajuste", "medida")[n % 2]
    return partes


def escolhidas():
    """A rodada 1 da linha de base, da v1 e da v3 e toda execução do agente que a régua reprovou, se tem resposta."""
    avaliadas = [e for e in av.avaliar(av.gravadas().values()) if e["conjunto"] == "dev" and e["resposta"]]
    return [e for e in avaliadas if (e["rodada"] == 1 and e["sistema"] != "v2")
            or (e["sistema"] != "linha de base" and not e["acerto"])]


def evidencia(caso, execucao):
    """O que a pessoa e o juiz veem: as fatias que a resposta cita e as contas de contar_prazo."""
    fatias = act.ag.ferramentas.recursos()["fatias"]
    citadas = av.checagens.sem_repetir(av.checagens.PADRAO_FATIA.findall(execucao["resposta"]))
    partes = [f"[{i}] {fatias[i]['texto']}" for i in citadas if i in fatias]
    for p in execucao["passos"]:
        if p["nome"] == "contar_prazo" and not p["is_error"]:
            hoje = datetime.date.fromisoformat(caso["data_hoje"])
            r = act.ag.executar({"name": p["nome"], "id": "x", "input": p["entrada"]}, hoje, False)
            partes.append(f"contar_prazo: {r['content']}")
    return "\n\n".join(partes) or "(nenhuma)"


def conteudo(caso, execucao):
    """O que a pessoa lê e o juiz recebe. As citações saem do texto: a linha de base as traz no fim, e o agente, no meio."""
    padrao = av.checagens.PADRAO_FATIA
    citacoes = av.checagens.sem_repetir(padrao.findall(execucao["resposta"]))
    texto = re.sub(rf"\s*\[(?:{padrao.pattern})(?:[,;\s]+(?:{padrao.pattern}))*\]", "", execucao["resposta"])
    return {"caso": caso["pergunta"], "data_hoje": caso.get("data_hoje", ""), "referencia": caso["resposta_esperada"],
            "evidencia": evidencia(caso, execucao), "resposta": texto.strip(), "citacoes": ", ".join(citacoes)}


def resumo(dado):
    return hashlib.sha256(json.dumps(dado, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def amostra():
    """[(id, chave, conteúdo)], sempre da fonte: casos.jsonl e execucoes.jsonl. A ordem por hash mistura os sistemas."""
    casos, partes = {c["id"]: c for c in av.casos("dev")}, parte_de_cada_caso()
    itens = sorted(escolhidas(), key=lambda e: hashlib.sha256(f"{e['sistema']}{e['caso']}{e['rodada']}".encode()).hexdigest())
    saida = []
    for n, e in enumerate(itens, 1):
        dado = conteudo(casos[e["caso"]], e)
        saida.append((f"r{n:02}", {"caso": e["caso"], "sistema": e["sistema"], "rodada": e["rodada"],
                                   "parte": partes[e["caso"]], "resumo": resumo(dado)}, dado))
    return saida


def celula(texto):
    """Um texto que começa com =, +, - ou @ viraria fórmula ao abrir a planilha."""
    return f" {texto}" if texto.startswith(("=", "+", "-", "@")) else texto


def gravar_csv(caminho, linhas):
    caminho.parent.mkdir(exist_ok=True)
    with caminho.open("w", encoding="utf-8-sig", newline="") as saida:  # a marca inicial faz o Excel ler os acentos
        escritor = csv.DictWriter(saida, fieldnames=list(linhas[0]), delimiter=";")
        escritor.writeheader()
        escritor.writerows({k: celula(v) for k, v in linha.items()} for linha in linhas)


def ler_csv(caminho):
    try:
        with caminho.open(encoding="utf-8-sig", newline="") as entrada:
            linhas = list(csv.DictReader(entrada, delimiter=";"))
    except UnicodeDecodeError:
        raise SystemExit(f"{caminho} não está em UTF-8; salve de novo como 'CSV UTF-8 (delimitado por ponto e vírgula)'") from None
    if not linhas or "id" not in linhas[0]:
        raise SystemExit(f"{caminho}: não achei a coluna id; o separador precisa ser ponto e vírgula")
    return linhas


def preenchida(caminho, colunas):
    return caminho.exists() and any(linha[c].strip() for linha in ler_csv(caminho) for c in colunas)


def gerar_planilhas():
    if preenchida(PLANILHA, (*CRITERIOS, "anotado_por")):
        raise SystemExit(f"{PLANILHA} já tem anotação; mova o arquivo antes de gerar outro")
    itens = amostra()
    gravar_csv(PLANILHA, [{"id": id_, **dado, **{c: "" for c in CRITERIOS}, "observacao": "", "anotado_por": ""}
                          for id_, _, dado in itens])
    CHAVE.write_text(json.dumps({id_: chave for id_, chave, _ in itens}, ensure_ascii=False, indent=1) + "\n",
                     encoding="utf-8", newline="\n")
    fatias, a_conferir = act.ag.ferramentas.recursos()["fatias"], []
    for conjunto in ("dev", "verificacao", "regressao"):  # as 8 da regressão não têm resposta de referência
        a_conferir += [{
            "id": c["id"], "conjunto": conjunto, "caso": c["pergunta"], "data_hoje": c.get("data_hoje", ""),
            "resposta_esperada": c.get("resposta_esperada", "(pergunta da Etapa 2, sem resposta de referência)"),
            "fatias_esperadas": ", ".join(c["fatias_esperadas"]) or "(nenhuma: o certo é recusar)",
            "texto_das_fatias": "\n\n".join(f"[{i}] {fatias[i]['texto']}" for i in c["fatias_esperadas"]),
            "ferramentas_obrigatorias": ", ".join(c["ferramentas_obrigatorias"]),
            "ferramentas_proibidas": ", ".join(c["ferramentas_proibidas"]) or "(nenhuma)",
            "prazo": json.dumps(c["prazo"], ensure_ascii=False) if c.get("prazo") else "",
            "deve_escalar": "sim" if c["deve_escalar"] else "não",
            "gabarito_correto": "", "observacao": "", "conferido_por": ""} for c in av.casos(conjunto)]
    if not preenchida(GABARITO, ("gabarito_correto", "conferido_por")):  # a conferência já feita não se apaga
        gravar_csv(GABARITO, a_conferir)
    contagem = {p: sum(chave["parte"] == p for _, chave, _ in itens) for p in ("ajuste", "medida")}
    print(f"{len(itens)} respostas para anotar ({contagem['ajuste']} de ajuste, {contagem['medida']} de medida) "
          f"e {len(a_conferir)} casos para conferir")


def sem_mudanca():
    """A amostra da fonte, se ainda é a que a pessoa leu. Da planilha só se usam os rótulos."""
    itens, chaves = amostra(), json.loads(CHAVE.read_text(encoding="utf-8"))
    if {id_: chave for id_, chave, _ in itens} != chaves:
        raise SystemExit("os casos ou as execuções mudaram depois de a planilha ser gerada; gere e anote de novo")
    if {linha["id"] for linha in ler_csv(PLANILHA)} != set(chaves):
        raise SystemExit("a planilha não tem as mesmas linhas da chave; não apague nem acrescente linhas")
    return itens


def anotadas():
    """{id: {critério: "sim" ou "nao"}}. Recusa planilha incompleta: anotação pela metade vira amostra escolhida."""
    rotulos = {}
    for linha in ler_csv(PLANILHA):
        valores = {c: linha[c].strip().lower().replace("ã", "a") for c in CRITERIOS}
        if not linha["anotado_por"].strip() or set(valores.values()) - {"sim", "nao"}:
            raise SystemExit(f"{linha['id']} sem anotação completa (sim ou não nos dois critérios, e quem anotou); "
                             "o juiz não roda antes da pessoa")
        rotulos[linha["id"]] = valores
    return rotulos


# ---- o juiz ----

def corpo_do_juiz(linha):
    prompt = {parte: (ligacao.AQUI / "prompts" / f"juiz.{VERSAO}.{parte}.txt").read_text(encoding="utf-8") for parte in ("system", "user")}
    texto = prompt["user"]
    for campo, valor in (("caso", f"{linha['caso']}\nData de hoje: {linha['data_hoje'] or 'não se aplica'}"),
                         ("referencia", linha["referencia"]), ("evidencia", linha["evidencia"]),
                         ("resposta", f"{linha['resposta']}\nCitações: {linha['citacoes'] or 'nenhuma'}")):
        texto = texto.replace("{{" + campo + "}}", valor.strip())
    return {"model": MODELO, "max_tokens": MAX_TOKENS, "system": prompt["system"],
            "messages": [{"role": "user", "content": texto}], "output_config": {"format": SCHEMA}}


def esquecer(corpo):
    """Tira do cache a resposta cortada ou recusada; do contrário, rodar de novo devolveria a mesma."""
    corpo_em_hash = hashlib.sha256(json.dumps(corpo, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    (act.CACHE_MENSAGENS / corpo["model"] / f"{corpo_em_hash}-juiz-{VERSAO}.json").unlink(missing_ok=True)


def julgar(parte):
    anotadas()  # sem a pessoa, nada é pago
    itens = sem_mudanca()
    feitos = {j["id"] for j in av.ler_jsonl(JULGAMENTOS)} if JULGAMENTOS.exists() else set()
    ligacao.carregar_chaves()
    cofre = orc.TetoDiario(TETO_JUIZ_US, GASTO, dia=lambda: "juiz")  # um limite para todas as versões
    for id_, chave, linha in itens:
        if chave["parte"] != parte or id_ in feitos:
            continue
        corpo = corpo_do_juiz(linha)
        pior = orc.pior_chamada(MODELO, MAX_TOKENS, 0, json.dumps(corpo, ensure_ascii=False))
        dia, contas = cofre.abrir(pior), orc.OrcamentoRequisicao(pior)
        if dia is None:
            raise SystemExit("teto do juiz atingido; nada mais é chamado")
        try:
            resposta = act.chamar(corpo, f"juiz-{VERSAO}", contas, pior)
            contas.lancar(orc.custo_modelo(MODELO, resposta["usage"]))
        finally:
            cofre.fechar(dia, pior, contas.gasto)
        if resposta["stop_reason"] != "end_turn":
            esquecer(corpo)
            raise SystemExit(f"{id_}: parou em {resposta['stop_reason']}; sem julgamento, e não um 'falso'")
        dado = json.loads(next(b["text"] for b in resposta["content"] if b["type"] == "text"))
        with JULGAMENTOS.open("a", encoding="utf-8", newline="\n") as saida:
            saida.write(json.dumps({"id": id_, "parte": parte, **dado}, ensure_ascii=False) + "\n")


# ---- a calibração ----

def concordancia(pares):
    """pares: [(rótulo da pessoa, rótulo do juiz)]. Por classe da pessoa: em quantos o juiz disse o mesmo."""
    por_classe = {}
    for classe in ("sim", "nao"):
        do_juiz = [juiz for pessoa, juiz in pares if pessoa == classe]
        por_classe[classe] = (do_juiz.count(classe), len(do_juiz))
    return por_classe


def veredito(por_classe):
    if any(total < MINIMO_DE_CASOS for _, total in por_classe.values()):
        return "inconclusivo"
    return "aprovado" if all(iguais / total >= MINIMO[c] for c, (iguais, total) in por_classe.items()) else "reprovado"


def calibrar():
    pessoa, itens = anotadas(), sem_mudanca()
    juiz = {j["id"]: j for j in av.ler_jsonl(JULGAMENTOS) if j["parte"] == "medida"} if JULGAMENTOS.exists() else {}
    esperados = {id_ for id_, chave, _ in itens if chave["parte"] == "medida"}
    if set(juiz) != esperados:
        raise SystemExit("faltam julgamentos da parte medida; rode julgar medida")
    for criterio in CRITERIOS:
        por_classe = concordancia([(pessoa[i][criterio], "sim" if juiz[i][criterio] else "nao") for i in sorted(juiz)])
        partes = "; ".join(f"nos '{c}' da pessoa, {iguais} de {total}" for c, (iguais, total) in por_classe.items())
        print(f"{criterio}: {partes}: {veredito(por_classe)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    comando = sys.argv[1:]
    if comando == ["planilha"]:
        gerar_planilhas()
    elif comando[:1] == ["julgar"] and comando[1:] in (["ajuste"], ["medida"]):
        julgar(comando[1])
    elif comando == ["calibrar"]:
        calibrar()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
