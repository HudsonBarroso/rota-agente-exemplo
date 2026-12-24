"""gravar_laboratorio.py: escreve ../3-6-trajetorias-c07.json a partir das execuções gravadas, sem rede.

O laboratório da aula mostra o mesmo caso em trajetórias diferentes. Nada é escrito à mão: consultas, fatias,
respostas e reprovações saem de resultados/execucoes.jsonl e da régua.
"""

import json
from pathlib import Path

import avaliar_agente as av

CASO = "c07"
SAIDA = Path("..") / "3-6-trajetorias-c07.json"


def descrever(e, esperadas):
    linhas = [f"agente {e['sistema']}, rodada {e['rodada']}: parou em {e['motivo']}; {e['chamadas']} chamadas ao modelo"]
    for n, p in enumerate(e["passos"], 1):
        achou = [f for f in p["fatias"] if f in esperadas]
        linhas.append(f"{n}. {p['nome']} {json.dumps(p['entrada'], ensure_ascii=False)}")
        linhas.append(f"   {len(p['fatias'])} fatias; das esperadas: {', '.join(achou) or 'nenhuma'}")
    linhas.append(f"encontrou: {json.dumps(e['encontrou'])}")
    linhas.append(f"resposta: {e['resposta'] or '(nenhuma; o caso iria para uma pessoa)'}")
    linhas.append(f"checagens que reprovaram: {', '.join(e['falhas']) or 'nenhuma'}")
    return "\n".join(linhas)


def montar():
    caso = next(c for c in av.casos("dev") if c["id"] == CASO)
    dele = [e for e in av.avaliar(av.gravadas().values()) if (e["conjunto"], e["caso"]) == ("dev", CASO)
            and e["sistema"] in av.VERSOES and e["rodada"] <= 2]
    dele.sort(key=lambda e: (e["sistema"], e["rodada"]))
    return {
        "titulo": "O mesmo caso, seis trajetórias",
        "instrucao": "O caso c07 em duas rodadas de cada versão do agente. Cada bloco traz os pedidos de ferramenta, "
                     "quantas fatias voltaram, a resposta final e o que a régua reprovou. Procure a etapa em que as "
                     "trajetórias se separam antes de ler a última linha.",
        "entrada": f"Caso {CASO}:\n{caso['pergunta']}\n\nFatias esperadas: {', '.join(caso['fatias_esperadas'])}",
        "simulado": False, "modelo": "claude-haiku-5-5", "data": "2026-12-22",
        "respostas": [descrever(e, caso["fatias_esperadas"]) for e in dele],
        "validar": ["Leia primeiro as consultas. A lei tem a resposta em lugares diferentes, e o agente só cita o que alguma "
                    "ferramenta devolveu.",
                    "Depois compare a linha das checagens com a resposta. Alguma resposta errada passou? Alguma certa reprovou? "
                    "Se achar uma, o defeito está na régua ou no gabarito, e não no agente.",
                    "As rodadas da v1 são de 15 a 17 de dezembro de 2026, gravadas na aula 3.4, e as da v2 e da v3, de 22 de dezembro. "
                    "A resposta esperada foi escrita pelo exemplo e ainda não foi conferida por uma pessoa da área."],
    }


if __name__ == "__main__":
    SAIDA.write_text(json.dumps(montar(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
