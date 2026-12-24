"""responder.py: as quatro peças do assistente da etapa 2 que o agente ainda usa. Só biblioteca padrão."""

import urllib.error
from pathlib import Path

VERSAO_API = "2026-10-21"


def escapar(texto):
    """Escape de texto XML (aula 1.3): a fatia não abre nem fecha uma tag do prompt."""
    return texto.replace("&", "&amp;").replace("<", "&lt;")


def fonte(fatia):
    """Lei, artigo e parte, para a fatia que começa no meio do artigo, como um § 1º, não ficar sem dono."""
    lei = Path(fatia["meta"]["origem"]).stem.upper()
    numero, total = fatia["meta"]["parte"].split("/")
    parte = f", parte {numero} de {total}" if total != "1" else ""
    return f"{lei}, {fatia['meta']['artigo']}{parte}"


class ErroAPI(Exception):
    def __init__(self, status, detalhe, retry_after=None, deve_repetir=None):
        super().__init__(f"HTTP {status}: {detalhe}")
        self.status = status
        self.retry_after = retry_after
        self.deve_repetir = deve_repetir


def vale_repetir(erro):
    """Passageiro: rede, timeout, 408, 409, 429 com retry-after e 5xx. 400 e 401 voltariam iguais.

    O 429 do teto de gastos do mês vem sem retry-after e não passa com espera (aula 1.7).
    """
    if isinstance(erro, ErroAPI):
        if erro.deve_repetir == "false":
            return False
        if erro.status == 429:
            return erro.retry_after is not None
        return erro.status in (408, 409) or erro.status >= 500
    return isinstance(erro, (urllib.error.URLError, TimeoutError, ConnectionError))
