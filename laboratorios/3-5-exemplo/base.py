"""base.py: liga este exemplo ao código e aos dados da 3.2 e da 3.4, sem copiar nada.

Importe antes de qualquer outro módulo do exemplo. O ambiente.py da 3.4 carrega índices, fatias e chaves;
aqui os caches passam a gravar nesta pasta, e os da 3.2, da 3.3 e da 3.4 ficam só para leitura.
Só biblioteca padrão.
"""

import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DA_3_4 = AQUI.parent / "3-4-exemplo"
if str(DA_3_4) not in sys.path:
    sys.path.insert(1, str(DA_3_4))

import ambiente  # noqa: E402  (da 3.4; põe a 3.2 no caminho)
import indexar_vetorial  # noqa: E402
import recuperar  # noqa: E402
import reranquear  # noqa: E402

DA_3_2 = ambiente.DA_3_2
CACHE = AQUI / "cache"
ambiente.RESERVAS = (*ambiente.RESERVAS, DA_3_4 / "cache")  # só leitura
indexar_vetorial.CACHE = CACHE / "embeddings" / indexar_vetorial.MODELO
reranquear.CACHE_RERANK = CACHE / "rerank" / reranquear.MODELO_RERANK
carregar_chaves = ambiente.carregar_chaves
_hibrida, _candidatas = recuperar.recuperar_hibrida, {}


def hibrida_uma_vez(consulta, k=10, *indices):
    """A busca híbrida da 3.2 com memória no processo: o custo de uma busca relê as mesmas candidatas."""
    if (consulta, k) not in _candidatas:
        _candidatas[consulta, k] = _hibrida(consulta, k, *indices)
    return _candidatas[consulta, k]


recuperar.recuperar_hibrida = hibrida_uma_vez
