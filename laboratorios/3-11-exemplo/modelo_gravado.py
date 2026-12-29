"""modelo_gravado.py: a chamada ao Claude pelo LangChain, gravada em disco e relida sem rede nem chave.

chat() monta o ChatAnthropic com os parâmetros da etapa. ModeloGravado procura cada AIMessage no cache e, se faltar,
só chama a API quando recebeu um modelo vivo; sem ele, levanta FaltaNoCache. A política de novas tentativas é uma só,
a da 3.5, com o orçamento dentro: o ChatAnthropic não repete nada por conta própria.
"""

import hashlib
import json
import time

import ponte
import agente_com_teto as act
import responder
import anthropic
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import message_to_dict, messages_from_dict

ag = act.ag
API = "https://api.anthropic.com"
PASTA = ponte.CACHE / "aimessages" / act.HAIKU


def chat(chave, base_url=API):
    """O modelo com as ferramentas. Cada argumento fixa um padrão da biblioteca que mudaria a conta."""
    modelo = ChatAnthropic(
        model=act.HAIKU,
        max_tokens=act.MAX_TOKENS,  # sem ele, vale o máximo do modelo, e a reserva do pior caso perde o sentido
        max_retries=0,  # o padrão é 2, fora do orçamento; quem repete é chamar_com_retry, abaixo
        timeout=responder.TEMPO_LIMITE_S,  # o padrão do SDK é 10 minutos
        base_url=base_url,  # explícito: variáveis de ambiente podem apontar para outro endereço
        api_key=chave)
    # As definições vão no formato da Anthropic, as mesmas do laço à mão. cache_control é a marca automática da 3.3.
    return modelo.bind_tools(ag.definicoes(), cache_control=ag.MARCA)


def uso_de(mensagem):
    """O usage da API. O usage_metadata do LangChain já soma o cache na entrada: usá-lo no custo contaria em dobro."""
    return {k: v for k, v in mensagem.response_metadata["usage"].items() if v is not None}


def como_erro_da_etapa(erro):
    """O erro do SDK nas classes que a regra de repetição da 2.7 conhece."""
    if isinstance(erro, anthropic.APIStatusError):
        cabecalhos = erro.response.headers
        return responder.ErroAPI(erro.status_code, str(erro)[:300], cabecalhos.get("retry-after"),
                                 cabecalhos.get("x-should-retry"))
    return ConnectionError(str(erro))


def chamar_com_retry(vivo, mensagens, contas, pior):
    """O chamar_com_retry da 3.5 em volta do invoke. Devolve (AIMessage, segundos, tentativas)."""
    for n in range(responder.TENTATIVAS):
        if n and not contas.cabe(pior):
            raise act.TetoNaRepeticao
        inicio = time.perf_counter()
        try:
            return vivo.invoke(mensagens), time.perf_counter() - inicio, n + 1
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as original:
            contas.lancar(pior)  # sem usage: a resposta pode ter sido gerada, e cobrada
            erro = como_erro_da_etapa(original)
            if not responder.vale_repetir(erro) or n == responder.TENTATIVAS - 1:
                raise
            act.esperar(n, erro)


def chave_do_pedido(mensagens, serie):
    """Tudo o que muda a resposta entra na chave. O id da mensagem fica fora: o LangGraph sorteia um a cada execução."""
    pedido = {"model": act.HAIKU, "max_tokens": act.MAX_TOKENS, "cache_control": ag.MARCA, "tools": ag.definicoes(),
              "messages": [[m.type, m.content, getattr(m, "tool_call_id", None), getattr(m, "status", None)]
                           for m in mensagens]}
    texto = json.dumps(pedido, ensure_ascii=False, sort_keys=True)
    return f"{hashlib.sha256(texto.encode('utf-8')).hexdigest()}-{serie}"


class ModeloGravado:
    def __init__(self, vivo=None, pasta=PASTA):
        self.vivo, self.pasta = vivo, pasta

    def __call__(self, mensagens, serie, contas, pior):
        caminho = self.pasta / f"{chave_do_pedido(mensagens, serie)}.json"
        if caminho.exists():
            return messages_from_dict([json.loads(caminho.read_text(encoding="utf-8"))["mensagem"]])[0]
        if self.vivo is None:
            raise ponte.FaltaNoCache(f"falta a resposta da série {serie}")
        mensagem, segundos, tentativas = chamar_com_retry(self.vivo, mensagens, contas, pior)
        self.pasta.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps({"quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                       "segundos": round(segundos, 3), "tentativas": tentativas,
                                       "mensagem": message_to_dict(mensagem)}, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8", newline="\n")
        return mensagem
