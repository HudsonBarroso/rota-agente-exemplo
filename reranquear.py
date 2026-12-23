"""reranquear.py: reordena fatias candidatas com o reranker da Voyage AI, com cache e novas tentativas.

Uso como módulo: reranquear(consulta, ids, textos) devolve [(id, relevance_score)] do mais relevante
ao menos relevante, mais o uso da chamada. A chave e o endereço são os do indexar_vetorial.py
(VOYAGE_API_KEY, VOYAGE_BASE_URL), lidos do ambiente ou do .env e nunca impressos.
Cada resultado fica em cache/rerank/<modelo>/<sha256>.json: a mesma pergunta com os mesmos
candidatos não volta à API. Só biblioteca padrão.
"""

import hashlib
import json
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

from indexar_vetorial import (ESPERA_BASE_S, ESPERA_TETO_S, TEMPO_LIMITE_S, TENTATIVAS, URL_BASE,
                              ErroVoyage, ler_chave, vale_repetir)

MODELO_RERANK = "rerank-3"  # o recomendado na documentação da Voyage em 11/12/2026; o lite é o rerank-3-lite
CACHE_RERANK = Path("cache") / "rerank" / MODELO_RERANK


def chave_do_rerank(consulta, ids):
    """Modelo, pergunta e ids dos candidatos, na ordem. Os ids são das fatias v1: o id fixa o texto."""
    return hashlib.sha256(f"{MODELO_RERANK}|{consulta}|{'|'.join(ids)}".encode("utf-8")).hexdigest()


def chamar_rerank(consulta, textos, chave):
    """Uma requisição ao endpoint de reranking. Devolve (data da resposta, total_tokens)."""
    corpo = {
        "query": consulta,
        "documents": textos,
        "model": MODELO_RERANK,
        "truncation": False,  # fatia grande demais vira erro 400, não corte silencioso
    }  # sem top_k: a resposta traz a pontuação de todos os candidatos, que a aula analisa
    pedido = urllib.request.Request(
        f"{URL_BASE}/rerank",
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Authorization": f"Bearer {chave}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE_S) as resposta:
            dados = json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode("utf-8", "replace")[:200]
        raise ErroVoyage(erro.code, detalhe, erro.headers.get("retry-after")) from None
    if sorted(item["index"] for item in dados["data"]) != list(range(len(textos))):
        raise ValueError("a resposta não traz uma pontuação para cada candidato")
    return dados["data"], dados["usage"]["total_tokens"]


def chamar_com_retry(consulta, textos, chave):
    """Como na aula 2.4: só 429, 5xx e falhas de rede se repetem, com espera que dobra e sorteio.

    Devolve (data, total_tokens, segundos da tentativa que deu certo, segundos esperando entre tentativas).
    """
    esperado = 0.0
    for n in range(TENTATIVAS):
        inicio = time.perf_counter()
        try:
            data, tokens = chamar_rerank(consulta, textos, chave)
            return data, tokens, time.perf_counter() - inicio, esperado
        except (ErroVoyage, urllib.error.URLError, TimeoutError, ConnectionError) as erro:
            if not vale_repetir(erro) or n == TENTATIVAS - 1:
                raise
            segundos = min(ESPERA_TETO_S, ESPERA_BASE_S * 2**n) * random.uniform(0.5, 1.0)
            try:
                segundos = max(segundos, float(getattr(erro, "retry_after", None) or 0))
            except ValueError:
                pass
            print(f"  tentativa {n + 1}: {erro}; nova tentativa em {segundos:.1f} s")
            time.sleep(segundos)
            esperado += segundos


def reranquear(consulta, ids, textos):
    """Os candidatos reordenados pelo reranker, como [(id, relevance_score)], e o uso da chamada.

    uso = {"da_api": bool, "tokens": usage.total_tokens, "segundos": a chamada que deu certo,
    "espera": segundos perdidos em novas tentativas}. Do cache, vêm os números da chamada original.
    """
    if len(ids) != len(textos) or len(set(ids)) != len(ids):
        raise ValueError("um texto por id, sem ids repetidos")
    caminho = CACHE_RERANK / f"{chave_do_rerank(consulta, ids)}.json"
    if caminho.exists():
        gravado = json.loads(caminho.read_text(encoding="utf-8"))
        uso = {"da_api": False, "tokens": gravado["tokens"], "segundos": gravado["segundos"], "espera": 0.0}
    else:
        data, tokens, segundos, espera = chamar_com_retry(consulta, textos, ler_chave())
        gravado = {"modelo": MODELO_RERANK, "consulta": consulta, "ids": ids, "data": data,
                   "tokens": tokens, "segundos": round(segundos, 3),
                   "quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        CACHE_RERANK.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(gravado, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        uso = {"da_api": True, "tokens": tokens, "segundos": segundos, "espera": espera}
    # Empate de pontuação: a ordem de entrada decide, que é a ordem da fusão.
    ordem = sorted(gravado["data"], key=lambda item: (-item["relevance_score"], item["index"]))
    return [(ids[item["index"]], item["relevance_score"]) for item in ordem], uso
