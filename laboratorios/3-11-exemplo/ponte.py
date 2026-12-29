"""ponte.py: liga este exemplo ao da 3.6 e, por ele, aos anteriores, sem copiar nada, e mantém a rede fechada.

Importe antes de qualquer outro módulo do exemplo. Os caches antigos são só para leitura; o que este exemplo gravar
fica aqui. O nome não é ligacao.py nem comparar.py porque a 3.6 e a 3.2 já têm módulos com esses nomes, e aqui os dois
são importados.

A rede nasce fechada. Falta de cache levanta FaltaNoCache, que herda de BaseException de propósito: o executar() da 3.1
transforma Exception e SystemExit em resultado de ferramenta com erro, e a falta passaria por resposta. Um gancho de
auditoria do Python recusa, além disso, toda conexão que não seja com esta máquina, venha de que biblioteca vier.
Só abrir_rede() muda isso, e só comparar_grafo.py --pagar a chama.
"""

import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DA_3_6 = AQUI.parent / "3-6-exemplo"
DA_3_7 = AQUI.parent / "3-7-exemplo"
if str(DA_3_6) not in sys.path:
    sys.path.insert(1, str(DA_3_6))
if str(DA_3_7) not in sys.path:
    sys.path.append(str(DA_3_7))  # no fim: daqui só sai confirmacao.py

import ligacao  # noqa: E402  (da 3.6; põe a 3.5, a 3.4 e a 3.2 no caminho)
import agente_com_teto as act  # noqa: E402
import indexar_vetorial  # noqa: E402
import reranquear  # noqa: E402
import responder  # noqa: E402

CACHE = AQUI / "cache"
ligacao.base.ambiente.RESERVAS = (*ligacao.base.ambiente.RESERVAS, DA_3_6 / "cache")  # só leitura
indexar_vetorial.CACHE = CACHE / "embeddings" / indexar_vetorial.MODELO
reranquear.CACHE_RERANK = CACHE / "rerank" / reranquear.MODELO_RERANK
act.CACHE_MENSAGENS = CACHE / "mensagens"
carregar_chaves = ligacao.carregar_chaves


# ---- a rede, fechada por padrão ----

class FaltaNoCache(BaseException):
    """O cache não tem a resposta pedida, e a rede está fechada."""


_LOCAIS = ("127.0.0.1", "::1", "localhost")
_rede = {"aberta": False}


def _vigia(evento, argumentos):
    if _rede["aberta"] or evento not in ("socket.connect", "socket.getaddrinfo"):
        return
    destino = argumentos[1] if evento == "socket.connect" else argumentos[0]
    maquina = destino[0] if isinstance(destino, tuple) else destino
    if maquina is not None and maquina not in _LOCAIS:
        raise FaltaNoCache(f"a rede está fechada; alguém tentou falar com {maquina}")


sys.addaudithook(_vigia)


def _sem_rede(*_, **__):
    raise FaltaNoCache("falta uma resposta no cache, e a rede está fechada")


# Quem vai à rede, e quem lê a chave antes de ir: sem a chave, o erro seria um SystemExit, que vira tool_result.
_PORTAS = [(indexar_vetorial, "chamar_api"), (indexar_vetorial, "ler_chave"), (reranquear, "chamar_rerank"),
           (reranquear, "ler_chave"), (act, "chamar_com_retry"), (act.ag, "chamar_com_retry"),
           (responder, "chamar_com_retry"), (responder, "ler_chave")]
_ORIGINAIS = [(modulo, nome, getattr(modulo, nome)) for modulo, nome in _PORTAS]


def fechar_rede():
    _rede["aberta"] = False
    for modulo, nome in _PORTAS:
        setattr(modulo, nome, _sem_rede)


def abrir_rede():
    """Só para o caminho pago."""
    exigir_sem_tracing()
    _rede["aberta"] = True
    for modulo, nome, original in _ORIGINAIS:
        setattr(modulo, nome, original)


# ---- o LangSmith, desligado ----

# O langchain-core instala o langsmith junto. Qualquer uma destas liga o envio de entrada e saída de cada passo.
VARIAVEIS_DE_TRACING = ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2")


def tracing_ligado():
    return [n for n in VARIAVEIS_DE_TRACING if os.environ.get(n, "").strip().lower() not in ("", "false", "0")]


def exigir_sem_tracing():
    if ligadas := tracing_ligado():
        raise SystemExit(f"desligue {', '.join(ligadas)}: os casos falam de dado pessoal e iriam para o LangSmith")


fechar_rede()
