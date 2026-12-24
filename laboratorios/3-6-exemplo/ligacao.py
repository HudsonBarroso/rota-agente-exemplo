"""ligacao.py: liga este exemplo ao agente com teto da 3.5 e, por ela, à 3.4 e à 3.2, sem copiar nada.

Importe antes de qualquer outro módulo do exemplo. Os caches passam a gravar nesta pasta; os das aulas
anteriores ficam só para leitura. Só biblioteca padrão.
"""

import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DA_3_5 = AQUI.parent / "3-5-exemplo"
if str(DA_3_5) not in sys.path:
    sys.path.insert(1, str(DA_3_5))

import base  # noqa: E402  (da 3.5; põe a 3.4 e a 3.2 no caminho)
import agente_com_teto as act  # noqa: E402
import indexar_vetorial  # noqa: E402
import reranquear  # noqa: E402
import responder  # noqa: E402

DA_3_2, DA_3_4 = base.DA_3_2, base.DA_3_4
CACHE = AQUI / "cache"
base.ambiente.RESERVAS = (*base.ambiente.RESERVAS, DA_3_5 / "cache")  # só leitura
indexar_vetorial.CACHE = CACHE / "embeddings" / indexar_vetorial.MODELO
reranquear.CACHE_RERANK = CACHE / "rerank" / reranquear.MODELO_RERANK
act.CACHE_MENSAGENS = CACHE / "mensagens"
responder.reranquear = base.ambiente.reranquear_com_reservas  # a linha de base também lê os caches antigos
carregar_chaves = base.carregar_chaves
