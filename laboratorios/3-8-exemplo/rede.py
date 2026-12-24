"""rede.py: a chamada paga que falha. Repete o que vale repetir, dentro do teto em dinheiro e do prazo da requisição.

É a regra da aula 3.5 num lugar só, para o modelo e para a busca: a tentativa perdida é lançada pelo pior caso, e a
seguinte só sai se outro pior caso couber. Entra o prazo: num serviço alguém espera do outro lado. Só biblioteca padrão.
"""

import http.client
import json
import random
import urllib.error
import urllib.request

import indexar_vetorial
import responder

TENTATIVAS = 4
ESPERA_BASE_S, ESPERA_TETO_S = 2.0, 30.0
TEMPO_LIMITE_S = 60


class SemSaldo(Exception):
    """O próximo passo, no pior caso, não cabe no teto da requisição."""


class FalhaExterna(Exception):
    """O modelo ou a busca não respondeu. A mensagem traz só o tipo e o status, nunca o corpo do erro."""


def vale_repetir(erro):
    if isinstance(erro, indexar_vetorial.ErroVoyage):
        return indexar_vetorial.vale_repetir(erro)
    return responder.vale_repetir(erro) or isinstance(erro, http.client.HTTPException)


def espera_de(n, erro):
    segundos = min(ESPERA_TETO_S, ESPERA_BASE_S * 2**n) * random.uniform(0.5, 1.0)
    try:
        return max(segundos, float(getattr(erro, "retry_after", None) or 0))
    except ValueError:  # retry-after em forma de data
        return segundos


def tentar(chamada, pior, contas, falta, dormir):
    """O resultado de chamada(). falta(): segundos até o fim do prazo da requisição."""
    for n in range(TENTATIVAS):
        if not contas.cabe(pior):
            raise SemSaldo
        try:
            return chamada()
        except (responder.ErroAPI, indexar_vetorial.ErroVoyage, OSError, http.client.HTTPException, ValueError) as erro:
            contas.lancar(pior)
            espera = espera_de(n, erro)
            if not vale_repetir(erro) or n == TENTATIVAS - 1 or espera >= falta():
                raise FalhaExterna(f"{type(erro).__name__} {getattr(erro, 'status', '')}".strip()) from None
            dormir(espera)


def chamar_modelo(corpo, chave, tempo):
    """Um POST em /v1/messages. tempo: o timeout, que nunca passa do que resta do prazo."""
    pedido = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", method="POST", data=json.dumps(corpo).encode("utf-8"),
        headers={"x-api-key": chave, "anthropic-version": responder.VERSAO_API, "content-type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=max(1.0, min(TEMPO_LIMITE_S, tempo))) as resposta:
            return json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        raise responder.ErroAPI(erro.code, "", erro.headers.get("retry-after"),
                                erro.headers.get("x-should-retry")) from None
