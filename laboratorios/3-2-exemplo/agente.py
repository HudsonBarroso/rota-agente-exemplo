"""agente.py: o laço do agente sobre a API de Mensagens, com tetos e o motivo de parada.

Uso, da pasta do exemplo: python agente.py [id do caso] [rodada]   (padrão: c02, rodada 1)
Enquanto o stop_reason for tool_use, executa cada tool_use em ferramentas.py e devolve todos os
tool_result numa mensagem user, na ordem dos pedidos; o content do modelo volta como veio. Para em
end_turn ou num teto (iterações, tokens acumulados, tempo); max_tokens e refusal também param, com o
motivo. Devolve sempre o motivo de parada e o usage de cada chamada. A chamada e o cache são os do
exemplo_ferramentas.py (aula 3.1): com o cache, nada vai à rede. Só biblioteca padrão.
"""

import datetime
import json
import re
import sys
import time

import exemplo_ferramentas as ex
import ferramentas

MAX_ITERACOES = 8  # chamadas ao modelo por caso; a 8ª que ainda pede ferramenta encerra o laço
MAX_TOKENS_ACUMULADOS = 80_000  # entrada + saída de todas as chamadas do caso
MAX_SEGUNDOS = 180  # tempo do laço, conferido antes de cada chamada; a chamada em curso tem o timeout dela
PADRAO_FATIA = re.compile(r"\b(?:cdc|lgpd)-art-[0-9a-z]+-p\d+\b")


def custo(usage):
    """US$ de uma chamada, a partir do usage e dos preços do Haiku 5.5 (exemplo_ferramentas.py)."""
    return (usage["input_tokens"] * ex.PRECO_ENTRADA + usage["output_tokens"] * ex.PRECO_SAIDA) / 1_000_000


def chamar_modelo(corpo, rodada):
    """A chamada da 3.1, com cache. Devolve (resposta, segundos da chamada gravados no cache)."""
    resposta, _ = ex.chamar(corpo, rodada)
    registro = json.loads(ex.caminho_do_cache(corpo, rodada).read_text(encoding="utf-8"))
    return resposta, registro["segundos"]


def texto_de(resposta):
    return "".join(b["text"] for b in resposta["content"] if b["type"] == "text").strip()


def rodar(corpo, hoje, rodada=1, chamar=chamar_modelo, relogio=time.monotonic, max_iteracoes=MAX_ITERACOES,
          max_tokens=MAX_TOKENS_ACUMULADOS, max_segundos=MAX_SEGUNDOS):
    """Roda o laço a partir do corpo da 1ª chamada. Nunca levanta exceção por causa do modelo ou das ferramentas.

    Devolve motivo (end_turn, max_tokens, refusal, teto_iteracoes, teto_tokens, teto_tempo ou outro
    stop_reason), a resposta final em texto (só com end_turn), as chamadas com o usage de cada uma e os
    passos (cada ferramenta executada, com a entrada e o resultado).
    """
    corpo = {**corpo, "messages": list(corpo["messages"])}  # o corpo recebido não muda
    inicio = relogio()
    chamadas, passos = [], []

    def fim(motivo, resposta=None):
        return {"motivo": motivo, "resposta": texto_de(resposta) if motivo == "end_turn" else None,
                "chamadas": chamadas, "passos": passos, "mensagens": corpo["messages"],
                "stop_details": resposta.get("stop_details") if resposta else None}

    for iteracao in range(1, max_iteracoes + 1):
        # Os tetos são conferidos antes de pagar a próxima chamada.
        if sum(c["usage"]["input_tokens"] + c["usage"]["output_tokens"] for c in chamadas) >= max_tokens:
            return fim("teto_tokens")
        if relogio() - inicio >= max_segundos:
            return fim("teto_tempo")

        resposta, segundos = chamar(corpo, rodada)
        chamadas.append({"iteracao": iteracao, "stop_reason": resposta["stop_reason"],
                         "usage": resposta["usage"], "segundos": segundos})
        if resposta["stop_reason"] != "tool_use":
            # end_turn é a resposta final. max_tokens corta a resposta, às vezes no meio de um tool_use:
            # nada dela é executado. refusal traz stop_details. Qualquer outro também encerra, com o nome.
            return fim(resposta["stop_reason"], resposta)
        if iteracao == max_iteracoes:
            return fim("teto_iteracoes")  # o teto vem antes de executar: nada roda sem o modelo ler depois

        pedidos = [b for b in resposta["content"] if b["type"] == "tool_use"]
        resultados = [ferramentas.tool_result(pedido, hoje) for pedido in pedidos]
        for pedido, resultado in zip(pedidos, resultados):
            passos.append({"iteracao": iteracao, "nome": pedido["name"], "entrada": pedido["input"],
                           "is_error": resultado["is_error"], "content": resultado["content"]})
        corpo["messages"] += [
            {"role": "assistant", "content": resposta["content"]},  # como veio, com thinking e signature
            {"role": "user", "content": resultados},  # só os tool_result, um por pedido, na ordem
        ]
    raise AssertionError("inalcançável: o laço sai por um return")


def resumo(resultado):
    """Tokens, custo e segundos do caso inteiro, somados das chamadas."""
    usos = [c["usage"] for c in resultado["chamadas"]]
    return {"chamadas": len(usos), "entrada": sum(u["input_tokens"] for u in usos),
            "saida": sum(u["output_tokens"] for u in usos), "custo": sum(custo(u) for u in usos),
            "segundos_modelo": sum(c["segundos"] for c in resultado["chamadas"])}


def fatias_citadas(resposta):
    """Os ids de fatia que aparecem na resposta, sem repetição, na ordem."""
    return list(dict.fromkeys(PADRAO_FATIA.findall(resposta or "")))


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    caso = ex.ler_caso(sys.argv[1] if len(sys.argv) > 1 else "c02")
    rodada = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    hoje = datetime.date.fromisoformat(caso["data_hoje"]) if caso.get("data_hoje") else None
    print(f"caso {caso['id']}, rodada {rodada}: {caso['pergunta']}")
    print(f"{ex.MODELO}, prompts/{ex.PROMPT}.*.txt; tetos: {MAX_ITERACOES} iterações, "
          f"{MAX_TOKENS_ACUMULADOS} tokens, {MAX_SEGUNDOS} s\n")

    resultado = rodar(ex.primeiro_pedido(caso), hoje, rodada)
    for chamada in resultado["chamadas"]:
        uso = chamada["usage"]
        print(f"chamada {chamada['iteracao']}: stop_reason {chamada['stop_reason']}; {uso['input_tokens']} "
              f"de entrada, {uso['output_tokens']} de saída; US$ {custo(uso):.5f}")
        for passo in (p for p in resultado["passos"] if p["iteracao"] == chamada["iteracao"]):
            entrada = json.dumps(passo["entrada"], ensure_ascii=False)
            print(f"  {passo['nome']} {entrada}\n    -> {ex.resumir(passo)}")
    total = resumo(resultado)
    print(f"\nmotivo de parada: {resultado['motivo']}")
    print(f"resposta: {resultado['resposta']}")
    print(f"fatias citadas: {', '.join(fatias_citadas(resultado['resposta'])) or 'nenhuma'}")
    print(f"{total['chamadas']} chamadas: {total['entrada']} tokens de entrada, {total['saida']} de saída; "
          f"US$ {total['custo']:.5f} aos preços de 2026-12-12")


if __name__ == "__main__":
    main()
