"""exemplo_ferramentas.py: uma rodada de tool use, sem laço: o modelo pede, o código executa, o modelo lê.

Uso, da pasta do exemplo: python exemplo_ferramentas.py [id do caso]   (padrão: c02, o caso da abertura)
1. Chama o modelo com as ferramentas de ferramentas.py e o caso.
2. Executa no código cada bloco tool_use da resposta (ferramentas.tool_result).
3. Chama de novo com a resposta inteira do modelo e todos os tool_result numa mensagem só.
Mostra os blocos, o stop_reason e o usage das duas chamadas. Se a segunda ainda pedir ferramentas, para
ali: o laço é a aula 3.2. A chamada é a do responder.py da aula 2.7 (urllib, timeout, retry só do erro
passageiro, versão da API fixada), sem pacote a instalar; a chave vem de ANTHROPIC_API_KEY, no ambiente ou
no .env, e nunca é impressa. Cada resposta fica em cache/mensagens/<modelo>/<sha256>.json.
"""

import datetime
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import ferramentas
from responder import VERSAO_API, chamar_com_retry

MODELO = "claude-haiku-5-5"  # versão fixada; raciocínio adaptativo ligado por padrão, esforço padrão medium
PROMPT = "agente.v1"
MAX_TOKENS = 4096  # o raciocínio também conta aqui
PRECO_ENTRADA, PRECO_SAIDA = 0.10, 0.50  # US$ por milhão de tokens, prompts até 100 mil; preços em 2026-12-12
CACHE = Path("cache") / "mensagens" / MODELO
CONJUNTOS = (Path("casos-agente") / "casos.jsonl", Path("casos-agente-verificacao") / "casos.jsonl")
CAMPOS_REENVIO = {"text": ("text",), "thinking": ("thinking", "signature"), "redacted_thinking": ("data",),
                  "tool_use": ("id", "name", "input")}


def ler_caso(id_caso):
    for conjunto in CONJUNTOS:
        for linha in conjunto.read_text(encoding="utf-8").splitlines():
            if linha.strip() and json.loads(linha)["id"] == id_caso:
                return json.loads(linha)
    raise SystemExit(f"caso {id_caso} não encontrado em {', '.join(map(str, CONJUNTOS))}")


def primeiro_pedido(caso):
    """O corpo da 1ª chamada: ferramentas, system versionado e o caso com a data de hoje."""
    system = Path(f"prompts/{PROMPT}.system.txt").read_text(encoding="utf-8")
    user = Path(f"prompts/{PROMPT}.user.txt").read_text(encoding="utf-8")
    user = user.replace("{{caso}}", caso["pergunta"]).replace("{{data_hoje}}", caso.get("data_hoje", "não informada"))
    return {"model": MODELO, "max_tokens": MAX_TOKENS, "system": system, "tools": ferramentas.DEFINICOES,
            "messages": [{"role": "user", "content": user}]}


def caminho_do_cache(corpo, rodada=1):
    """Tudo o que muda a resposta está no corpo; rodada > 1 é a mesma chamada repetida, noutro arquivo."""
    chave = hashlib.sha256(json.dumps(corpo, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return CACHE / (f"{chave}.json" if rodada == 1 else f"{chave}-{rodada}.json")


def chamar(corpo, rodada=1):
    """Uma chamada, do cache quando já houver. Devolve (a mensagem como dict, veio da API?)."""
    caminho = caminho_do_cache(corpo, rodada)
    if caminho.exists():
        return json.loads(caminho.read_text(encoding="utf-8"))["resposta"], False
    resposta, segundos, tentativas = chamar_com_retry(corpo)  # o corpo vai como está: tools, system, messages
    registro = {"quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "segundos": round(segundos, 3),
                "tentativas": tentativas, "versao_api": VERSAO_API, "resposta": resposta}
    CACHE.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(registro, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return registro["resposta"], True


def para_reenviar(bloco):
    """O bloco como volta na próxima chamada: o mesmo tipo e os mesmos campos, sem os que a resposta acrescenta."""
    return {"type": bloco["type"], **{campo: bloco[campo] for campo in CAMPOS_REENVIO[bloco["type"]]}}


def mostrar(numero, resposta):
    tokens = resposta["usage"]
    print(f"chamada {numero}: stop_reason {resposta['stop_reason']}; "
          f"{tokens['input_tokens']} tokens de entrada, {tokens['output_tokens']} de saída")
    for bloco in resposta["content"]:
        if bloco["type"] == "thinking":
            print(f"  [thinking] {len(bloco['thinking'])} caracteres visíveis (o padrão do modelo omite o texto)")
        elif bloco["type"] == "text":
            print(f"  [text] {bloco['text']}")
        elif bloco["type"] == "tool_use":
            print(f"  [tool_use {bloco['id']}] {bloco['name']} {json.dumps(bloco['input'], ensure_ascii=False)}")
        else:
            print(f"  [{bloco['type']}]")


def resumir(resultado):
    """Uma linha por tool_result: os ids das fatias, ou a situação do prazo, ou o erro."""
    if resultado["is_error"]:
        return f"is_error: {resultado['content']}"
    ids = re.findall(r'<fatia id="([^"]+)"', resultado["content"])
    if ids:
        return f"{len(ids)} fatias: {', '.join(ids)}"
    prazo = json.loads(resultado["content"])
    return (f"{prazo['base_legal']}: de {prazo['data_inicio']} a {prazo['ultimo_dia']}, {prazo['situacao']} "
            f"em {prazo['hoje']} ({prazo['dias_restantes']} restantes, {prazo['dias_vencido']} vencido)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    caso = ler_caso(sys.argv[1] if len(sys.argv) > 1 else "c02")
    hoje = datetime.date.fromisoformat(caso["data_hoje"]) if caso.get("data_hoje") else None
    print(f"caso {caso['id']}: {caso['pergunta']}")
    print(f"{MODELO}, prompts/{PROMPT}.*.txt, ferramentas: {', '.join(d['name'] for d in ferramentas.DEFINICOES)}\n")

    # 1. O modelo recebe as definições e o caso, e devolve pedidos: blocos tool_use.
    corpo = primeiro_pedido(caso)
    resposta, _ = chamar(corpo)
    mostrar(1, resposta)
    pedidos = [b for b in resposta["content"] if b["type"] == "tool_use"]
    if resposta["stop_reason"] != "tool_use":
        print("\nsem pedido de ferramenta: nada a executar")
        return

    # 2. O código executa cada pedido. Um tool_result por tool_use, todos numa mensagem só.
    print(f"\nexecutando {len(pedidos)} pedido(s) no código:")
    resultados = [ferramentas.tool_result(pedido, hoje) for pedido in pedidos]
    for pedido, resultado in zip(pedidos, resultados):
        print(f"  {pedido['name']} -> {resumir(resultado)}")

    # 3. A resposta do modelo volta inteira, como assistant; os resultados vão como user.
    corpo["messages"] += [{"role": "assistant", "content": [para_reenviar(b) for b in resposta["content"]]},
                          {"role": "user", "content": resultados}]
    segunda, _ = chamar(corpo)
    print()
    mostrar(2, segunda)
    mais = [b["name"] for b in segunda["content"] if b["type"] == "tool_use"]
    if mais:
        print(f"\na 2ª resposta ainda pede {len(mais)} ferramenta(s) ({', '.join(mais)}): repetir isso até o fim é o laço da aula 3.2")

    entrada = sum(r["usage"]["input_tokens"] for r in (resposta, segunda))
    saida = sum(r["usage"]["output_tokens"] for r in (resposta, segunda))
    custo = (entrada * PRECO_ENTRADA + saida * PRECO_SAIDA) / 1_000_000
    print(f"\n2 chamadas: {entrada} tokens de entrada, {saida} de saída; US$ {custo:.5f} aos preços de 2026-12-12")


if __name__ == "__main__":
    main()
