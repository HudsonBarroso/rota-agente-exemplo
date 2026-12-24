"""porta.py: o que roda antes da rota e antes de ler o corpo: chave de acesso, limite por cliente e tamanho.

Também pega o que nenhuma rota tratou: responde 500 e deixa no log o tipo do erro e a linha, sem a mensagem dele, que
pode repetir texto do cliente. É um middleware ASGI escrito à mão. A ordem importa: quem não tem chave recebe 401 pelo cabeçalho, sem que o serviço
leia um byte do corpo. Só biblioteca padrão.
"""

import hashlib
import hmac
import json
import traceback

CORPO_MAX = 16_384  # bytes; a pergunta tem até 2.000 caracteres
LIVRES = ("/saude",)  # não gasta nada e não diz nada além da versão


def identificar(autorizacao, chaves):
    """O Cliente dono da chave em "Bearer <chave>", ou None. Compara com todas, em tempo constante."""
    esquema, _, chave = autorizacao.partition(" ")
    if esquema.lower() != "bearer" or not chave:
        return None
    recebida, achado = hashlib.sha256(chave.strip().encode("utf-8")).hexdigest(), None
    for resumo, cliente in chaves.items():
        if hmac.compare_digest(resumo, recebida):
            achado = cliente
    return achado


async def ler_corpo(receive, maximo):
    """O corpo inteiro, ou None se passar do máximo. Conta o que chega, sem confiar no content-length."""
    partes, total = [], 0
    while True:
        mensagem = await receive()
        if mensagem["type"] != "http.request":  # o cliente desistiu
            return b""
        parte = mensagem.get("body", b"")
        total += len(parte)
        if total > maximo:
            return None
        partes.append(parte)
        if not mensagem.get("more_body"):
            return b"".join(partes)


async def recusar(send, status, erro, **cabecalhos):
    corpo = json.dumps({"erro": erro}, ensure_ascii=False).encode("utf-8")
    lista = [(b"content-type", b"application/json"), (b"content-length", str(len(corpo)).encode())]
    lista += [(nome.replace("_", "-").encode(), str(valor).encode()) for nome, valor in cabecalhos.items()]
    await send({"type": "http.response.start", "status": status, "headers": lista})
    await send({"type": "http.response.body", "body": corpo})


async def proteger(app, scope, receive, send):
    """Chama a aplicação; um erro que ela não tratou vira 500 e uma linha de log sem conteúdo."""
    comecou = False

    async def enviar(mensagem):
        nonlocal comecou
        comecou = True
        await send(mensagem)
    try:
        await app(scope, receive, enviar)
    except Exception as erro:
        onde = traceback.extract_tb(erro.__traceback__)[-1]
        print(json.dumps({"erro": type(erro).__name__, "onde": f"{onde.name}:{onde.lineno}", "rota": scope["path"]}),
              flush=True)
        if not comecou:
            await recusar(send, 500, "erro interno")


class Porta:
    def __init__(self, app, chaves, janela, corpo_max=CORPO_MAX):
        self.app, self.chaves, self.janela, self.corpo_max = app, chaves, janela, corpo_max

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] == "http" and scope["path"] in LIVRES:
            return await proteger(self.app, scope, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})
        cabecalhos = {nome.lower(): valor.decode("latin-1") for nome, valor in scope["headers"]}
        cliente = identificar(cabecalhos.get(b"authorization", ""), self.chaves)
        if cliente is None:
            return await recusar(send, 401, "chave de acesso ausente ou desconhecida", www_authenticate="Bearer")
        espera = self.janela.espera(cliente.nome)
        if espera:
            return await recusar(send, 429, "limite por minuto atingido", retry_after=espera)
        corpo = await ler_corpo(receive, self.corpo_max)
        if corpo is None:
            return await recusar(send, 413, f"o corpo passa de {self.corpo_max} bytes", connection="close")
        entregue = False

        async def receber():
            nonlocal entregue
            if entregue:
                return await receive()
            entregue = True
            return {"type": "http.request", "body": corpo, "more_body": False}

        await proteger(self.app, {**scope, "cliente": cliente}, receber, send)
