"""indexar_vetorial.py v1: embeddings das fatias pela API da Voyage AI, com cache, e o índice vetorial.

Uso, da raiz do projeto: python indexar_vetorial.py
Lê fatias/v1/*.jsonl (aula 2.2) e grava indices/vetorial/v1.json. A chave vem de VOYAGE_API_KEY,
no ambiente ou numa linha VOYAGE_API_KEY=... do arquivo .env, e nunca é impressa.
Cada vetor fica em cache/embeddings/<modelo>/<sha256>.json: rodar de novo só chama a API
para o texto que ainda não tem vetor. Só biblioteca padrão.
"""

import hashlib
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from indexar_lexical import FATIAS, VERSAO, ler_fatias

# Chave criada no MongoDB Atlas (AI Model APIs): https://ai.mongodb.com/v1, o padrão.
# Chave da plataforma da Voyage AI: https://api.voyageai.com/v1. Uma não funciona no endereço da outra.
URL_BASE = os.environ.get("VOYAGE_BASE_URL", "https://ai.mongodb.com/v1")
MODELO = "voyage-4"
DIMENSAO = 512  # o voyage-4 aceita 256, 512, 1024 (padrão) e 2048
INDICE_VETORIAL = Path("indices") / "vetorial" / f"{VERSAO}.json"
CACHE = Path("cache") / "embeddings" / MODELO
# Conta de teste, sem forma de pagamento: 3 requisições e 10 mil tokens por minuto. No corpus
# padrão, um lote de até 20 mil caracteres fica abaixo de 10 mil tokens, e a pausa de 60 s
# entre lotes respeita o limite por minuto. Com forma de pagamento, a pausa pode cair.
LOTE_MAX_TEXTOS = 128  # a API aceita até 1.000 textos por requisição
LOTE_MAX_CARACTERES = 20_000
PAUSA_ENTRE_LOTES_S = 60
TEMPO_LIMITE_S = 30  # por operação de rede (conectar, cada leitura), não pela chamada inteira
# Com 6 tentativas, as 5 esperas somam pelo menos 2 + 4 + 8 + 16 + 30 = 60 s: uma janela inteira
# do limite por minuto, mesmo no pior sorteio.
TENTATIVAS = 6
ESPERA_BASE_S = 4
ESPERA_TETO_S = 60


class ErroVoyage(Exception):
    """Resposta de erro da API, com o status HTTP. A mensagem nunca leva a chave."""

    def __init__(self, status, detalhe, retry_after=None):
        super().__init__(f"HTTP {status}: {detalhe}")
        self.status = status
        self.retry_after = retry_after  # o cabeçalho retry-after, em segundos, se a API mandar


def ler_chave(arquivo=Path(".env")):
    """VOYAGE_API_KEY do ambiente ou do .env. O valor nunca vai para a tela nem para o log."""
    chave = os.environ.get("VOYAGE_API_KEY", "").strip()
    if not chave and arquivo.exists():
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            nome, _, valor = linha.strip().partition("=")
            if nome.strip() == "VOYAGE_API_KEY":
                chave = valor.strip().strip('"').strip("'")
    if not chave:
        raise SystemExit("VOYAGE_API_KEY não encontrada no ambiente nem no .env")
    return chave


def chave_do_cache(texto, tipo):
    """Tudo o que muda o vetor entra na chave: tipo de entrada, dimensão e texto. O modelo é a pasta."""
    return hashlib.sha256(f"{tipo}|{DIMENSAO}|{texto}".encode("utf-8")).hexdigest()


def ler_do_cache(chave):
    caminho = CACHE / f"{chave}.json"
    return json.loads(caminho.read_text(encoding="utf-8"))["vetor"] if caminho.exists() else None


def gravar_no_cache(chave, tipo, vetor):
    CACHE.mkdir(parents=True, exist_ok=True)
    registro = {"modelo": MODELO, "dimensao": DIMENSAO, "input_type": tipo, "vetor": vetor}
    (CACHE / f"{chave}.json").write_text(json.dumps(registro), encoding="utf-8")


def chamar_api(textos, tipo, chave):
    """Uma requisição ao endpoint de embeddings. Devolve (vetores na ordem dos textos, total_tokens)."""
    corpo = {
        "input": textos,
        "model": MODELO,
        "input_type": tipo,
        "output_dimension": DIMENSAO,
        "truncation": False,  # texto maior que a janela do modelo vira erro 400, não corte silencioso
    }
    pedido = urllib.request.Request(
        f"{URL_BASE}/embeddings",
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Authorization": f"Bearer {chave}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE_S) as resposta:
            dados = json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode("utf-8", "replace")[:200]
        raise ErroVoyage(erro.code, detalhe, erro.headers.get("retry-after")) from None
    vetores = [item["embedding"] for item in sorted(dados["data"], key=lambda item: item["index"])]
    if len(vetores) != len(textos) or any(len(v) != DIMENSAO for v in vetores):
        raise ValueError("a resposta não tem um vetor de DIMENSAO números por texto")
    return vetores, dados["usage"]["total_tokens"]


def vale_repetir(erro):
    """Passageiro: 429, 5xx, tempo esgotado e conexão. 400, 401 e 403 não passam com espera."""
    if isinstance(erro, ErroVoyage):
        return erro.status == 429 or erro.status >= 500
    return isinstance(erro, (urllib.error.URLError, TimeoutError, ConnectionError))


def chamar_com_retry(textos, tipo, chave):
    """Repete só o que vale repetir, com espera que dobra até um teto, sorteio e limite de tentativas.

    Se a resposta trouxer retry-after, espera pelo menos o que ela pede.
    """
    for n in range(TENTATIVAS):
        try:
            return chamar_api(textos, tipo, chave)
        except (ErroVoyage, urllib.error.URLError, TimeoutError, ConnectionError) as erro:
            if not vale_repetir(erro) or n == TENTATIVAS - 1:
                raise
            segundos = min(ESPERA_TETO_S, ESPERA_BASE_S * 2**n) * random.uniform(0.5, 1.0)
            try:
                segundos = max(segundos, float(getattr(erro, "retry_after", None) or 0))
            except ValueError:
                pass  # retry-after em formato de data: fica a espera calculada
            print(f"  tentativa {n + 1}: {erro}; nova tentativa em {segundos:.1f} s")
            time.sleep(segundos)


def lotes(textos):
    """Agrupa os textos em lotes de até LOTE_MAX_TEXTOS textos e LOTE_MAX_CARACTERES caracteres."""
    lote, tamanho = [], 0
    for texto in textos:
        if lote and (len(lote) == LOTE_MAX_TEXTOS or tamanho + len(texto) > LOTE_MAX_CARACTERES):
            yield lote
            lote, tamanho = [], 0
        lote.append(texto)
        tamanho += len(texto)
    if lote:
        yield lote


def embedar(textos, tipo, mostrar=True):
    """Os vetores dos textos, na ordem. Só o que falta no cache vai à API.

    tipo é o input_type da Voyage: "document" para as fatias, "query" para a pergunta.
    Devolve (vetores, uso), com uso = chamadas, tokens (soma de usage.total_tokens),
    textos que foram à API, textos que vieram do cache e segundos esperando a API.
    """
    chaves = [chave_do_cache(texto, tipo) for texto in textos]
    achados = {chave: ler_do_cache(chave) for chave in chaves}
    faltam = list(dict.fromkeys(t for t, c in zip(textos, chaves) if achados[c] is None))
    uso = {"chamadas": 0, "tokens": 0, "da_api": len(faltam), "do_cache": len(textos) - len(faltam), "segundos_api": 0.0}
    chave_api = ler_chave() if faltam else None
    for numero, lote in enumerate(lotes(faltam), start=1):
        if numero > 1:
            time.sleep(PAUSA_ENTRE_LOTES_S)  # o limite é por minuto: espaçar os lotes evita o 429
        inicio = time.perf_counter()
        vetores, tokens = chamar_com_retry(lote, tipo, chave_api)
        segundos = time.perf_counter() - inicio
        for texto, vetor in zip(lote, vetores):
            chave = chave_do_cache(texto, tipo)
            gravar_no_cache(chave, tipo, vetor)
            achados[chave] = vetor
        uso["chamadas"] += 1
        uso["tokens"] += tokens
        uso["segundos_api"] += segundos
        if mostrar:
            caracteres = sum(len(texto) for texto in lote)
            print(f"  lote {numero}: {len(lote)} textos, {caracteres} caracteres, {tokens} tokens, {segundos:.2f} s")
    return [achados[chave] for chave in chaves], uso


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    inicio = time.perf_counter()
    fatias = ler_fatias()
    # Só o texto, como no índice lexical: a comparação da 2.5 mede estratégias, não entradas diferentes.
    vetores, uso = embedar([fatia["texto"] for fatia in fatias], "document")
    indice = {
        "versao": VERSAO,
        "fatias": FATIAS.as_posix(),
        "modelo": MODELO,
        "dimensao": DIMENSAO,
        "input_type": "document",
        "ids": [fatia["id"] for fatia in fatias],
        "vetores": [[round(x, 6) for x in vetor] for vetor in vetores],  # 6 casas: JSON menor
    }
    INDICE_VETORIAL.parent.mkdir(parents=True, exist_ok=True)
    INDICE_VETORIAL.write_text(json.dumps(indice), encoding="utf-8", newline="\n")
    segundos = time.perf_counter() - inicio
    print(f"{len(fatias)} fatias de {FATIAS.as_posix()}; modelo {MODELO}, {DIMENSAO} dimensões")
    print(f"do cache: {uso['do_cache']} fatias; da API: {uso['da_api']} fatias em {uso['chamadas']} chamadas")
    print(f"usage.total_tokens somado: {uso['tokens']}; tempo esperando a API: {uso['segundos_api']:.2f} s")
    print(f"gravado: {INDICE_VETORIAL.as_posix()}, {INDICE_VETORIAL.stat().st_size} bytes, em {segundos:.1f} s no total")


if __name__ == "__main__":
    main()
