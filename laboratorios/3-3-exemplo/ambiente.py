"""ambiente.py: liga este exemplo ao código e aos dados do exemplo da 3.2, sem copiar nada.

Importe antes de qualquer módulo da 3.2. Põe a pasta da 3.2 no sys.path, carrega índices e fatias de lá
com caminho absoluto e aponta os caches de embeddings e de rerank para esta pasta, lendo primeiro os da
3.2: uma consulta já embedada ou reranqueada lá não vai de novo à Voyage, e nada é gravado na pasta da 3.2.
Só biblioteca padrão.
"""

import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DA_3_2 = AQUI.parent / "3-2-exemplo"
if str(DA_3_2) not in sys.path:
    sys.path.insert(1, str(DA_3_2))

import ferramentas  # noqa: E402  (da 3.2)
import indexar_lexical  # noqa: E402
import indexar_vetorial  # noqa: E402
import recuperar  # noqa: E402
import reranquear  # noqa: E402

CACHE = AQUI / "cache"
indexar_vetorial.CACHE = CACHE / "embeddings" / indexar_vetorial.MODELO
reranquear.CACHE_RERANK = CACHE / "rerank" / reranquear.MODELO_RERANK
_ler_embedding = indexar_vetorial.ler_do_cache
_reranquear = reranquear.reranquear


def ler_embedding(chave):
    """O vetor desta pasta ou, se não houver, o da 3.2."""
    vetor = _ler_embedding(chave)
    if vetor is not None:
        return vetor
    caminho = DA_3_2 / "cache" / "embeddings" / indexar_vetorial.MODELO / f"{chave}.json"
    return json.loads(caminho.read_text(encoding="utf-8"))["vetor"] if caminho.exists() else None


def reranquear_com_cache_da_3_2(consulta, ids, textos):
    """O rerank desta pasta ou, se a 3.2 já fez o mesmo, o de lá (só leitura)."""
    nome = f"{reranquear.chave_do_rerank(consulta, ids)}.json"
    da_3_2 = DA_3_2 / "cache" / "rerank" / reranquear.MODELO_RERANK
    if not (reranquear.CACHE_RERANK / nome).exists() and (da_3_2 / nome).exists():
        proprio, reranquear.CACHE_RERANK = reranquear.CACHE_RERANK, da_3_2
        try:
            return _reranquear(consulta, ids, textos)
        finally:
            reranquear.CACHE_RERANK = proprio
    return _reranquear(consulta, ids, textos)


indexar_vetorial.ler_do_cache = ler_embedding
recuperar.reranquear = reranquear_com_cache_da_3_2
ferramentas._RECURSOS.update({
    "lexical": recuperar.carregar_indice(DA_3_2 / "indices" / "lexical" / "v1.json"),
    "vetorial": recuperar.carregar_indice_vetorial(DA_3_2 / "indices" / "vetorial" / "v1.json"),
    "fatias": {f["id"]: f for f in indexar_lexical.ler_fatias(DA_3_2 / "fatias" / "v1")},
})
