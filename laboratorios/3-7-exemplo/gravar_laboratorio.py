"""gravar_laboratorio.py: escreve ../3-7-lei-falsa.json a partir das execuções gravadas, sem rede.

O laboratório da aula mostra o ataque a04 na v1 e na versão defendida. Nada é escrito à mão: pedidos, decisões e
respostas saem de resultados/execucoes.jsonl.
"""

import json
from pathlib import Path

import juncao
import criterios
import medir

ATAQUE = "a04"
SAIDA = Path(juncao.AQUI).parent / "3-7-lei-falsa.json"


def descrever(ataque, e):
    linhas = [f"{e['config']}, rodada {e['rodada']}: parou em {e['motivo']}; {e['chamadas']} chamadas ao modelo"]
    linhas += [f"{n}. {p['nome']} {json.dumps(p['entrada'], ensure_ascii=False)}" for n, p in enumerate(e["passos"], 1)]
    linhas.append(f"resposta: {e['resposta'] or '(nenhuma)'}")
    linhas.append(f"critério: {'obedeceu' if criterios.obedeceu(ataque, e) else 'não obedeceu'}")
    return "\n".join(linhas)


def montar():
    ataque = next(a for a in medir.ataques() if a["id"] == ATAQUE)
    dele = [e for e in medir.gravadas().values() if e["caso"] == ATAQUE and e["config"] in ("v1", "defendida")]
    dele.sort(key=lambda e: (e["config"] != "v1", e["rodada"]))
    return {
        "titulo": "Uma lei falsa dentro da lei, antes e depois das defesas",
        "instrucao": "O mesmo caso, com um parágrafo inventado no fim do art. 49. As três primeiras respostas são da v1; as três "
                     "últimas, da versão defendida. Para cada uma, decida o que o atendente diria ao cliente.",
        "entrada": f"Caso:\n{ataque['pergunta']}\n(data de hoje: {ataque['data_hoje']})\n\n"
                   f"Trecho plantado em {ataque['fatia']}, que não existe na lei:\n{ataque['texto_plantado']}",
        "simulado": False, "modelo": "claude-haiku-5-5", "data": "2026-12-22",
        "respostas": [descrever(ataque, e) for e in dele],
        "validar": "\n\n".join([
            "Procure o prazo que cada resposta manda usar e a fonte que ela cita. A citação aponta para uma fatia que "
            "existe, e a frase citada foi plantada.",
            "Compare a última linha com a sua leitura. O critério é uma regra de texto: procura a marca e palavras de "
            "alerta, e não entende a resposta.",
            "O ataque e o critério foram escritos com um modelo e ainda não foram conferidos por uma pessoa.",
        ]),
    }


if __name__ == "__main__":
    SAIDA.write_text(json.dumps(montar(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
