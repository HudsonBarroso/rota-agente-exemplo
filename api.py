"""api.py: o agente atrás de HTTP. A regra está nos outros módulos; aqui ficam as rotas.

    GET  /saude                  aberta; não gasta nada
    POST /consultas              uma pergunta ao agente
    GET  /gasto                  papel atendente: o comprometido do dia e há quanto tempo o processo está no ar
    GET  /pedidos                papel atendente: os pedidos de escrita à espera de uma decisão
    POST /pedidos/{id}/decisao   papel atendente: aprova ou recusa o que leu

Uso: python api.py, com as variáveis do README. Sem elas, o processo termina com a lista do que falta.
"""

import datetime
import json
import os
import sys
import threading
import time

import caminhos  # noqa: F401  (põe os módulos no caminho; vem antes dos outros)
import uvicorn
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from starlette.exceptions import HTTPException as ErroHTTP

import agente_servico
import config as cfg
import tracing
from banco import Banco, PedidoInvalido
from limitador import JanelaPorCliente
from porta import Porta

VAGAS = 2  # consultas ao mesmo tempo; a instância gratuita tem 0,1 CPU e 512 MB
BRASILIA = datetime.timezone(datetime.timedelta(hours=-3))  # sem horário de verão desde 2019


class Consulta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pergunta: str = Field(min_length=1, max_length=2_000)
    data_hoje: datetime.date | None = None


class Decisao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    impressao: str = Field(max_length=64)
    aprovado: StrictBool


def segundos_ate_a_virada():
    agora = datetime.datetime.now(datetime.timezone.utc)
    amanha = (agora + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((amanha - agora).total_seconds()) + 1


class Traces:
    """Manda o trace para fora depois da resposta: uma linha de resumo no log e, com as chaves, tudo no Langfuse."""

    def __init__(self, exporta):
        self.exporta, self.projeto = exporta, None

    def enviar(self, etapas):
        if not etapas:
            return
        raiz = etapas[-1]
        print(json.dumps({"trace_id": raiz["trace_id"], "ms": raiz["duracao_ms"], **raiz["atributos"]},
                         ensure_ascii=False), flush=True)
        if self.exporta:
            try:
                self.projeto = self.projeto or tracing.id_do_projeto()
                tracing.exportar_langfuse(etapas, self.projeto)
            except (Exception, SystemExit) as erro:  # sem o trace, a consulta já respondida continua valendo
                print(json.dumps({"trace_id": raiz["trace_id"], "exportacao": type(erro).__name__}), flush=True)


def criar_app(config, servico, banco):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Porta, chaves=config.chaves, janela=JanelaPorCliente(config.por_minuto))
    vagas, traces, inicio = threading.BoundedSemaphore(VAGAS), Traces(config.exporta_traces), time.monotonic()

    def so_atendente(request: Request):
        if request.scope["cliente"].papel != "atendente":
            raise HTTPException(403, "esta chave não tem o papel atendente")
        return request.scope["cliente"]

    @app.exception_handler(RequestValidationError)
    def entrada_invalida(request, erro):
        """Sem repetir nada do que chegou: nem o valor, nem o nome de um campo que não existe."""
        campos = [{"campo": "campo desconhecido" if e["type"] == "extra_forbidden" else ".".join(map(str, e["loc"][1:])),
                   "motivo": e["type"]} for e in erro.errors()]
        return JSONResponse({"erro": "entrada inválida", "campos": campos}, 422)

    @app.exception_handler(ErroHTTP)
    def recusa(request, erro):  # 403, 404, 405 e 409 no formato das outras recusas
        return JSONResponse({"erro": erro.detail}, erro.status_code, erro.headers)

    @app.get("/saude")
    def saude():
        return {"situacao": "ok", "versao": config.versao}

    @app.post("/consultas")
    def consultar(consulta: Consulta, request: Request):
        if not vagas.acquire(blocking=False):
            return JSONResponse({"erro": "ocupado"}, 503, {"Retry-After": "10"})
        try:
            hoje = consulta.data_hoje or datetime.datetime.now(BRASILIA).date()
            r = servico.consultar(consulta.pergunta, hoje, request.scope["cliente"].nome)
        finally:
            vagas.release()
        del r["passos"]
        status, cabecalhos = {"falha_externa": 502}.get(r["motivo"], 200), {}
        if r["motivo"] in ("teto_diario", "desligado"):
            status, cabecalhos = 503, {"Retry-After": str(segundos_ate_a_virada())}
        if status != 200:
            r["erro"] = r["motivo"]
        depois = BackgroundTasks()
        depois.add_task(traces.enviar, r.pop("etapas"))
        return JSONResponse(r, status, cabecalhos, background=depois)

    @app.get("/gasto")
    def gasto(_=Depends(so_atendente)):
        return {"comprometido_usd": banco.comprometido(), "teto_usd": float(config.teto_diario),
                "no_ar_ha_s": round(time.monotonic() - inicio)}

    @app.get("/pedidos")
    def pedidos(_=Depends(so_atendente)):
        return banco.pendentes()

    @app.post("/pedidos/{id_pedido}/decisao")
    def decidir(id_pedido: str, decisao: Decisao, atendente=Depends(so_atendente)):
        try:  # quem decidiu vem da chave, não do corpo
            return {"situacao": banco.decidir(id_pedido, decisao.impressao, atendente.nome, decisao.aprovado)}
        except PedidoInvalido as erro:
            raise HTTPException(409, str(erro)) from None

    return app


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        config = cfg.carregar(os.environ)
        dados = agente_servico.ler_dados()
    except (cfg.ErroDeConfiguracao, agente_servico.CorpusMudou) as erro:
        raise SystemExit(str(erro)) from None
    banco = Banco(config.banco, config.teto_diario)
    app = criar_app(config, agente_servico.montar(config, banco, dados), banco)
    # Sem o log de acesso: o do serviço já traz uma linha por consulta, e a verificação do Render encheria o resto.
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "10000")), workers=1, access_log=False)


if __name__ == "__main__":
    main()
