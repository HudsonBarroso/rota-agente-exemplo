"""indexar_lexical.py v1: constrói o índice invertido da busca lexical (BM25) a partir das fatias.

Uso, da raiz do projeto: python indexar_lexical.py
Lê fatias/v1/*.jsonl (aula 2.2) e stopwords.txt, grava indices/lexical/v1.json.
Só biblioteca padrão. Rode de novo sempre que as fatias ou as stopwords mudarem.
"""

import json
import re
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path

VERSAO = "v1"
FATIAS = Path("fatias") / VERSAO
STOPWORDS = Path("stopwords.txt")
INDICE = Path("indices") / "lexical" / f"{VERSAO}.json"
# Separador: tudo o que não é letra nem dígito. \W não pega o "_", por isso ele entra à parte.
SEPARADOR = re.compile(r"[\W_]+")


def normalizar(texto):
    """Minúsculas e sem acentos: o NFKD separa a letra do acento, e as marcas (categoria M) saem."""
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.category(c).startswith("M"))


def ler_stopwords(caminho=STOPWORDS):
    """Uma palavra por linha; linhas com # são comentário. Normalizadas como o texto."""
    linhas = [linha.strip() for linha in caminho.read_text(encoding="utf-8").splitlines()]
    return {normalizar(linha) for linha in linhas if linha and not linha.startswith("#")}


def tokenizar(texto, stopwords):
    """Os tokens que contam: normalizados, sem stopwords e sem tokens de 1 caractere."""
    return [t for t in SEPARADOR.split(normalizar(texto)) if len(t) > 1 and t not in stopwords]


def ler_fatias(pasta=FATIAS):
    """Todas as fatias da versão, de todos os documentos, na ordem dos arquivos."""
    fatias = []
    for arquivo in sorted(pasta.glob("*.jsonl")):
        with arquivo.open(encoding="utf-8") as entrada:
            fatias.extend(json.loads(linha) for linha in entrada if linha.strip())
    return fatias


def construir(fatias, stopwords):
    """O índice invertido: para cada termo, as fatias em que ele aparece e quantas vezes (tf)."""
    postings = {}      # termo -> {id da fatia: tf}
    comprimentos = {}  # id da fatia -> |d|, em tokens depois da filtragem
    for fatia in fatias:
        tokens = tokenizar(fatia["texto"], stopwords)  # só o texto; o caminho fica em meta
        comprimentos[fatia["id"]] = len(tokens)
        for termo, tf in Counter(tokens).items():
            postings.setdefault(termo, {})[fatia["id"]] = tf
    vocabulario = sorted(postings)
    return {
        "versao": VERSAO,
        "fatias": FATIAS.as_posix(),
        "stopwords": sorted(stopwords),
        "N": len(comprimentos),
        "avgdl": sum(comprimentos.values()) / len(comprimentos),
        "vocabulario": vocabulario,
        "df": {termo: len(postings[termo]) for termo in vocabulario},
        "comprimentos": comprimentos,
        "postings": {termo: postings[termo] for termo in vocabulario},
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    inicio = time.perf_counter()
    indice = construir(ler_fatias(), ler_stopwords())
    INDICE.parent.mkdir(parents=True, exist_ok=True)
    INDICE.write_text(json.dumps(indice, ensure_ascii=False), encoding="utf-8", newline="\n")
    segundos = time.perf_counter() - inicio
    ocorrencias = sum(len(fatias) for fatias in indice["postings"].values())
    print(f"{indice['N']} fatias de {FATIAS.as_posix()}; {len(indice['stopwords'])} stopwords")
    print(f"vocabulário: {len(indice['vocabulario'])} termos; {ocorrencias} pares termo-fatia")
    print(f"|d| médio (avgdl): {indice['avgdl']:.1f} tokens; maior: {max(indice['comprimentos'].values())}")
    um_so = sum(1 for n in indice["df"].values() if n == 1)
    print(f"termos que aparecem em uma fatia só: {um_so}")
    print("os 5 termos de maior df:")
    for termo in sorted(indice["df"], key=lambda t: (-indice["df"][t], t))[:5]:
        print(f"  {termo}: {indice['df'][termo]}")
    print(f"gravado: {INDICE.as_posix()}, {INDICE.stat().st_size} bytes, em {segundos:.2f} s")


if __name__ == "__main__":
    main()
