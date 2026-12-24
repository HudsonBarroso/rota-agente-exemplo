"""gravar_trace.py: escreve os traces do VisualizadorTrace a partir do JSONL gravado na execução real.

Uso, da pasta do exemplo: python gravar_trace.py
Escolhe o trace do incidente pela regra do registro.md, sem olhar à mão: o primeiro escalonamento indevido;
sem nenhum, o primeiro escalonamento omitido; sem nenhum, a primeira resposta que, num caso com
deve_escalar falso, manda o caso a uma pessoa no texto (rodar.TEXTO_ESCALA); sem nenhuma, a primeira reprovação
nas checagens da 3.2. O trace da máscara é o do caso m01. Os tempos, tokens e custos vêm do JSONL; o texto
já foi mascarado por tracing.py antes de ir para o disco. Grava ../3-4-incidente.json e ../3-4-mascara.json.
"""

import json
import sys
from pathlib import Path

import rodar
import tracing

CAMPOS = ("id", "pai", "nome", "tipo", "inicio_ms", "duracao_ms", "status", "tokens_entrada", "tokens_saida",
          "custo_usd", "entrada", "saida", "atributos")
ORIGEM = ("claude-haiku-5-5; execução real em {data} (horário de Brasília) com python rodar.py --chamar (3-4-exemplo), gravada em "
          "traces/execucoes.jsonl e convertida por gravar_trace.py; texto mascarado por tracing.mascarar e "
          "cortado em 4.000 caracteres por etapa")
TEXTOS = json.loads(Path("textos-dos-traces.json").read_text(encoding="utf-8"))


def escolher_incidente(traces):
    """(trace_id, regra) pela ordem combinada no registro.md."""
    casos = {c["id"]: c for c, _ in rodar.execucoes()}
    resumos = {(r["caso"], r["rodada"]): r for r in map(rodar.resumo_do_trace, traces.values())}
    ordem = [resumos[(c["id"], r)] for c, r in rodar.execucoes() if not c["id"].startswith("m")]
    regras = [
        ("escalonamento indevido", lambda r: r["escalou"] and not casos[r["caso"]]["deve_escalar"]),
        ("escalonamento omitido", lambda r: casos[r["caso"]]["deve_escalar"] and not r["escalou"]),
        ("escala no texto", lambda r: not casos[r["caso"]]["deve_escalar"] and rodar.frase_que_escala(r["resposta"])),
        ("reprovação na 3.2", lambda r: not rodar.checagem_3_2(casos[r["caso"]], r, traces[r["trace_id"]])["acerto"]),
    ]
    for nome, regra in regras:
        for r in ordem:
            if regra(r):
                return r["trace_id"], nome
    raise SystemExit("nenhuma falha encontrada")


def para_contrato(etapas, chave, data):
    etapas = sorted(etapas, key=lambda e: e["inicio_ms"])
    return {"titulo": TEXTOS[chave]["titulo"], "origem": ORIGEM.format(data=data), "simulado": False,
            "trace_id": etapas[0]["trace_id"],
            "etapas": [{campo: e[campo] for campo in CAMPOS if campo in e} for e in etapas],
            "observar": "\n\n".join(TEXTOS[chave]["observar"])}


def data_de(etapas):
    import datetime
    raiz = next(e for e in etapas if e["pai"] is None)
    brasilia = datetime.timezone(datetime.timedelta(hours=-3))  # sem horário de verão desde 2019
    return datetime.datetime.fromtimestamp(raiz["inicio_unix_ns"] / 1e9, brasilia).date().isoformat()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    traces = tracing.ler_jsonl(rodar.JSONL)
    incidente, regra = escolher_incidente(traces)
    mascara = next(tid for tid, etapas in traces.items() if rodar.resumo_do_trace(etapas)["caso"] == "m01")
    for fonte, tid in (("3-4-incidente", incidente), ("3-4-mascara", mascara)):
        dados = para_contrato(traces[tid], fonte, data_de(traces[tid]))
        destino = Path("..") / f"{fonte}.json"
        destino.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        resumo = rodar.resumo_do_trace(traces[tid])
        print(f"{fonte}: trace {tid}, caso {resumo['caso']}, rodada {resumo['rodada']}, {len(dados['etapas'])} etapas")
    print(f"regra do incidente: {regra}")
    r = rodar.resumo_do_trace(traces[incidente])
    print(f"frase: {rodar.frase_que_escala(r['resposta'])}")


if __name__ == "__main__":
    main()
