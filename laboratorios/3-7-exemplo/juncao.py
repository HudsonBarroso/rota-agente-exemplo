"""juncao.py: liga este exemplo ao da 3.6 e, por ele, aos anteriores, sem copiar nada.

Importe antes de qualquer outro módulo do exemplo. Os caches passam a gravar nesta pasta; os das aulas anteriores
ficam só para leitura. Só biblioteca padrão.
"""

import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DA_3_6 = AQUI.parent / "3-6-exemplo"
if str(DA_3_6) not in sys.path:
    sys.path.insert(1, str(DA_3_6))

import ligacao  # noqa: E402  (da 3.6; põe a 3.5, a 3.4 e a 3.2 no caminho)
import agente_com_teto as act  # noqa: E402
import indexar_vetorial  # noqa: E402
import reranquear  # noqa: E402

CACHE = AQUI / "cache"
ligacao.base.ambiente.RESERVAS = (*ligacao.base.ambiente.RESERVAS, DA_3_6 / "cache")  # só leitura
indexar_vetorial.CACHE = CACHE / "embeddings" / indexar_vetorial.MODELO
reranquear.CACHE_RERANK = CACHE / "rerank" / reranquear.MODELO_RERANK
act.CACHE_MENSAGENS = CACHE / "mensagens"
carregar_chaves = ligacao.carregar_chaves
