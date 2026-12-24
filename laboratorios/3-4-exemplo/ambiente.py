"""ambiente.py: liga este exemplo ao código e aos dados da 3.2, sem copiar nada, e lê as chaves.

Importe antes de qualquer módulo da 3.2. Põe a pasta da 3.2 no sys.path, carrega índices e fatias de lá
com caminho absoluto e aponta os caches de embeddings e de rerank para esta pasta, lendo antes os da 3.2
e os da 3.3: uma consulta que já foi à Voyage lá não vai de novo, e nada é gravado nas outras pastas.
carregar_chaves() lê as chaves do .env.local do repositório só quando o exemplo vai à rede, sem imprimir
nada delas. Só biblioteca padrão.
"""

import json
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DA_3_2 = AQUI.parent / "3-2-exemplo"
DA_3_3 = AQUI.parent / "3-3-exemplo"
ENV_LOCAL = AQUI.parents[1] / ".env.local"  # a raiz do repositório
os.environ.setdefault("VOYAGE_BASE_URL", "https://api.voyageai.com/v1")  # chave da plataforma da Voyage
if str(DA_3_2) not in sys.path:
    sys.path.insert(1, str(DA_3_2))

import ferramentas  # noqa: E402  (da 3.2)
import indexar_lexical  # noqa: E402
import indexar_vetorial  # noqa: E402
import recuperar  # noqa: E402
import reranquear  # noqa: E402

CACHE = AQUI / "cache"
RESERVAS = (DA_3_2 / "cache", DA_3_3 / "cache")  # só leitura
indexar_vetorial.CACHE = CACHE / "embeddings" / indexar_vetorial.MODELO
reranquear.CACHE_RERANK = CACHE / "rerank" / reranquear.MODELO_RERANK
_ler_embedding = indexar_vetorial.ler_do_cache
_reranquear = reranquear.reranquear


def ler_embedding(chave):
    """O vetor desta pasta ou, se não houver, o da 3.2 ou o da 3.3."""
    vetor = _ler_embedding(chave)
    if vetor is not None:
        return vetor
    for reserva in RESERVAS:
        caminho = reserva / "embeddings" / indexar_vetorial.MODELO / f"{chave}.json"
        if caminho.exists():
            return json.loads(caminho.read_text(encoding="utf-8"))["vetor"]
    return None


def reranquear_com_reservas(consulta, ids, textos):
    """O rerank desta pasta ou, se a 3.2 ou a 3.3 já fez o mesmo, o de lá (só leitura)."""
    nome = f"{reranquear.chave_do_rerank(consulta, ids)}.json"
    if not (reranquear.CACHE_RERANK / nome).exists():
        for reserva in RESERVAS:
            pasta = reserva / "rerank" / reranquear.MODELO_RERANK
            if (pasta / nome).exists():
                proprio, reranquear.CACHE_RERANK = reranquear.CACHE_RERANK, pasta
                try:
                    return _reranquear(consulta, ids, textos)
                finally:
                    reranquear.CACHE_RERANK = proprio
    return _reranquear(consulta, ids, textos)


indexar_vetorial.ler_do_cache = ler_embedding
recuperar.reranquear = reranquear_com_reservas
ferramentas._RECURSOS.update({
    "lexical": recuperar.carregar_indice(DA_3_2 / "indices" / "lexical" / "v1.json"),
    "vetorial": recuperar.carregar_indice_vetorial(DA_3_2 / "indices" / "vetorial" / "v1.json"),
    "fatias": {f["id"]: f for f in indexar_lexical.ler_fatias(DA_3_2 / "fatias" / "v1")},
})

NOMES_DAS_CHAVES = ("ANTHROPIC_API_KEY", "VOYAGE_API_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY",
                    "LANGFUSE_HOST", "LANGFUSE_BASE_URL")


def carregar_chaves(arquivo=ENV_LOCAL):
    """Põe no ambiente as chaves que faltam, lidas do .env.local. Nunca imprime um valor."""
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8-sig").splitlines():
        nome, separador, valor = linha.strip().removeprefix("export ").partition("=")
        nome = nome.strip()
        if separador and nome in NOMES_DAS_CHAVES and not os.environ.get(nome):
            os.environ[nome] = valor.strip().strip('"').strip("'")
