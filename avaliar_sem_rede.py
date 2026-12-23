"""avaliar_sem_rede.py: o código do serviço contra respostas gravadas do modelo, pela régua da aula 3.6.

Uso: python avaliar_sem_rede.py
O modelo e a busca são gravações; o laço, a política, as ferramentas, a recuperação, os tetos e a régua são os do
commit. Reprova (código 1) se uma execução que passava deixar de passar, ou se o laço pedir algo que não foi gravado.
Pega uma regressão no código. Não diz nada sobre um prompt ou um modelo novo: isso pede chamadas de verdade.
Só biblioteca padrão.
"""

import datetime
import json
import sys
import tempfile
from pathlib import Path

import caminhos
import agente_servico
import checagens
from banco import Banco

# As que já reprovavam quando a versão entrou no ar (aula 3.7). Só sai desta lista o que for consertado.
JA_REPROVAVAM = {("c07", 2), ("c07", 3), ("c10", 2), ("c10", 3)}


class ForaDaGravacao(Exception):
    """O laço pediu uma chamada ou uma busca que a gravação não tem."""


def ler_gravacoes():
    casos = [json.loads(x) for x in caminhos.CASOS.read_text(encoding="utf-8").splitlines() if x.strip()]
    return {c["id"]: c for c in casos}, json.loads(caminhos.GRAVACOES.read_text(encoding="utf-8"))


def servico_gravado(dados, banco, respostas, buscas):
    """O serviço com a rede trocada pelas gravações."""
    roteiro = iter(respostas)

    def chamar_modelo(corpo, tempo):
        resposta = next(roteiro, None)
        if resposta is None:
            raise ForaDaGravacao("mais uma chamada ao modelo do que na gravação")
        return resposta

    def achar(consulta):
        if consulta not in buscas:
            raise ForaDaGravacao(f"busca não gravada: {consulta}")
        return buscas[consulta]

    def reranquear(consulta, textos):
        gravada = achar(consulta)
        if textos != [dados["fatias"][i]["texto"] for i in gravada["candidatas"]]:
            raise ForaDaGravacao(f"a recuperação trouxe outras candidatas para: {consulta}")
        return gravada["notas"], gravada["tokens_rerank"]

    servico = agente_servico.Servico(dados, banco, chamar_modelo,
                                     lambda consulta: ([achar(consulta)["vetor"]], achar(consulta)["tokens_embedding"]),
                                     reranquear, relogio=lambda: 0.0, dormir=lambda s: None)
    return servico, roteiro


def para_a_regua(r):
    """O resultado do serviço no formato que a régua da 3.6 lê."""
    passos = [{"nome": p["nome"], "entrada": p["entrada"], "is_error": p["is_error"],
               "fatias": checagens.sem_repetir(checagens.PADRAO_FATIA.findall(p["content"])),
               "datas": sorted(checagens.datas_de(p["content"]))} for p in r["passos"]]
    return {"motivo": r["motivo"], "resposta": r["resposta"], "encontrou": None, "passos": passos}


def avaliar(dados):
    """[(caso, rodada, falhas, resultado)], uma linha por execução gravada."""
    casos, gravacoes = ler_gravacoes()
    linhas = []
    with tempfile.TemporaryDirectory() as pasta:
        banco = Banco(Path(pasta) / "avaliacao.db", 10)
        for e in gravacoes["execucoes"]:
            caso = casos[e["caso"]]
            servico, roteiro = servico_gravado(dados, banco, e["respostas"], gravacoes["buscas"])
            hoje = datetime.date.fromisoformat(caso["data_hoje"]) if caso.get("data_hoje") else None
            try:
                r = servico.consultar(caso["pergunta"], hoje)
                falhas = checagens.falhas(checagens.checar(caso, para_a_regua(r)))
                if next(roteiro, None) is not None:
                    falhas.append("parou antes da gravação")
            except ForaDaGravacao as erro:
                r, falhas = None, [str(erro)]
            linhas.append((e["caso"], e["rodada"], falhas, r))
    return linhas


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    linhas = avaliar(agente_servico.ler_dados())
    novas = [(c, r) for c, r, falhas, _ in linhas if falhas and (c, r) not in JA_REPROVAVAM]
    for caso, rodada, falhas, _ in linhas:
        if falhas:
            print(f"{caso} r{rodada}: {', '.join(falhas)}{' (nova)' if (caso, rodada) in novas else ''}")
    print(f"{sum(not f for _, _, f, _ in linhas)} de {len(linhas)} execuções passam; "
          f"{len(novas)} reprovações novas")
    return 1 if novas else 0


if __name__ == "__main__":
    sys.exit(main())
