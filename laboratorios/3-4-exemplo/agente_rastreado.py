"""agente_rastreado.py: o laço da 3.2, com o cache de prompt da 3.3, uma etapa de trace por passo.

Cada caso é uma requisição e um trace: a etapa raiz é o agente; cada chamada ao modelo e cada ferramenta
executada é uma etapa filha, com entrada, saída, latência, tokens, custo e erro. O trace_id volta junto
com a resposta, para quem atende poder citá-lo. Entra aqui a quarta ferramenta do plano,
registrar_escalonamento, sem a confirmação humana, que é da aula 3.7: neste exemplo ela não grava nada
fora do trace e devolve um protocolo de simulação. Só biblioteca padrão.
"""

import hashlib
import json
import time

import ambiente
import ferramentas
from responder import VERSAO_API, chamar_com_retry

MODELO = "claude-haiku-5-5"
MAX_TOKENS = 4096
MAX_ITERACOES, MAX_TOKENS_TURNO, MAX_SEGUNDOS = 8, 80_000, 180  # os tetos da 3.2 e da 3.3
# US$ por milhão de tokens, claude-haiku-5-5, prompts até 100 mil tokens, conferidos em 2026-12-15.
PRECOS = {"entrada": 0.10, "escrita_cache": 0.125, "leitura_cache": 0.01, "saida": 0.50}
PROMPTS = ambiente.DA_3_2 / "prompts"
CACHE = ambiente.CACHE / "mensagens" / MODELO
MARCA = {"type": "ephemeral"}
AGENTE = "agente-lgpd-cdc"

ESCALONAMENTO = {
    "v1": {
        "name": "registrar_escalonamento",
        "description": (
            "Registra um pedido de atendimento humano para o caso: uma pessoa do jurídico vai ler o resumo. É a "
            "única ferramenta que grava algo. Quando usar: o caso relata um incidente com dado pessoal do próprio "
            "cliente (vazamento, acesso indevido, uso por terceiro), em que a LGPD, art. 48, põe a comunicação na "
            "mão do controlador, ou traz um pedido de reparação de dano (indenização). Quando não usar: pergunta "
            "em tese sobre essas regras, sem um incidente do cliente. Chame no máximo uma vez por caso."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "resumo": {"type": "string", "description": "O caso em até três frases, sem dado pessoal."},
                "motivo": {"type": "string", "description": "Por que o caso precisa de uma pessoa."},
            },
            "required": ["resumo", "motivo"],
            "additionalProperties": False,
        },
        "strict": True,
    },
}


def definicoes(versao="v1"):
    return ferramentas.DEFINICOES + [ESCALONAMENTO[versao]]


def registrar_escalonamento(resumo, motivo):
    """Simulação: não grava nada fora do trace. A confirmação humana antes de gravar é da aula 3.7."""
    protocolo = "ESC-" + hashlib.sha256((resumo + motivo).encode("utf-8")).hexdigest()[:8]
    return json.dumps({"protocolo": protocolo, "situacao": "registrado (simulação do exemplo)"},
                      ensure_ascii=False)


def executar(pedido, hoje, aviso_no_resultado=True):
    """O tool_result de um pedido: as três ferramentas da 3.1 ou o escalonamento.

    Com aviso_no_resultado=False (a correção da aula), o resultado de contar_prazo vai ao modelo sem o
    campo aviso, que é um recado para a pessoa ("confirme com o jurídico"), não um dado para o modelo.
    O aviso volta em "para_pessoa", para a tela de atendimento mostrar ao lado da resposta.
    """
    if pedido["name"] == "registrar_escalonamento":
        try:
            conteudo = registrar_escalonamento(**pedido["input"])
            return {"type": "tool_result", "tool_use_id": pedido["id"], "content": conteudo, "is_error": False}
        except TypeError as erro:
            return {"type": "tool_result", "tool_use_id": pedido["id"],
                    "content": f"erro em registrar_escalonamento: {erro}", "is_error": True}
    resultado = ferramentas.tool_result(pedido, hoje)
    if not aviso_no_resultado and pedido["name"] == "contar_prazo" and not resultado["is_error"]:
        dados = json.loads(resultado["content"])
        resultado["para_pessoa"] = dados.pop("aviso")
        resultado["content"] = json.dumps(dados, ensure_ascii=False)
    return resultado


# ---- usage e custo, como na 3.3 ----

def entrada_total(usage):
    return (usage["input_tokens"] + usage.get("cache_creation_input_tokens", 0)
            + usage.get("cache_read_input_tokens", 0))


def custo(usage):
    return (usage["input_tokens"] * PRECOS["entrada"]
            + usage.get("cache_creation_input_tokens", 0) * PRECOS["escrita_cache"]
            + usage.get("cache_read_input_tokens", 0) * PRECOS["leitura_cache"]
            + usage["output_tokens"] * PRECOS["saida"]) / 1_000_000


# ---- o corpo e a chamada ----

def corpo_inicial(caso, versao="v1"):
    system = (PROMPTS / "agente.v1.system.txt").read_text(encoding="utf-8")
    user = (PROMPTS / "agente.v1.user.txt").read_text(encoding="utf-8")
    user = user.replace("{{caso}}", caso["pergunta"]).replace("{{data_hoje}}", caso.get("data_hoje", "não informada"))
    return {"model": MODELO, "max_tokens": MAX_TOKENS, "cache_control": MARCA,
            "system": [{"type": "text", "text": system, "cache_control": MARCA}],
            "tools": definicoes(versao), "messages": [{"role": "user", "content": user}]}


def chamar(corpo, rodada=1):
    """Uma chamada, do cache desta pasta quando já houver. Devolve (resposta, veio do cache?)."""
    chave = hashlib.sha256(json.dumps(corpo, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    caminho = CACHE / (f"{chave}.json" if rodada == 1 else f"{chave}-{rodada}.json")
    if caminho.exists():
        return json.loads(caminho.read_text(encoding="utf-8"))["resposta"], True
    resposta, segundos, tentativas = chamar_com_retry(corpo)
    registro = {"quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "segundos": round(segundos, 3),
                "tentativas": tentativas, "versao_api": VERSAO_API, "resposta": resposta}
    CACHE.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(registro, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return resposta, False


def texto_de(content):
    return "".join(b["text"] for b in content if b["type"] == "text").strip()


def o_que_foi(mensagem):
    """A parte nova da entrada de uma chamada: a pergunta ou os tool_result que acabaram de voltar."""
    if isinstance(mensagem["content"], str):
        return mensagem["content"]
    return "\n\n".join(f"tool_result {b['tool_use_id']}{' (is_error)' if b['is_error'] else ''}:\n{b['content']}"
                       for b in mensagem["content"])


def o_que_veio(content):
    """A saída de uma chamada em texto: o texto do modelo e cada pedido de ferramenta, com a entrada."""
    partes = [texto_de(content)] if texto_de(content) else []
    partes += [f"tool_use {b['name']} {json.dumps(b['input'], ensure_ascii=False)}"
               for b in content if b["type"] == "tool_use"]
    return "\n".join(partes)


# ---- o laço, com uma etapa por passo ----

def rodar(caso, hoje, rodada, rastreador, versao="v1", chamar=chamar, relogio=time.monotonic,
          aviso_no_resultado=True):
    """Roda um caso inteiro dentro de um trace. Devolve motivo, resposta, trace_id e os passos."""
    corpo = corpo_inicial(caso, versao)
    passos = []
    with rastreador.etapa(f"invoke_agent {AGENTE}", "agente", **{
            "gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": AGENTE,
            "gen_ai.provider.name": "anthropic", "gen_ai.request.model": MODELO,
            "rota.caso": caso["id"], "rota.rodada": rodada, "rota.prompt": "agente.v1",
            "rota.escalonamento": versao, "rota.aviso_no_resultado": aviso_no_resultado}) as raiz:
        raiz.entrada = caso["pergunta"]
        inicio, gasto, motivo, final = relogio(), 0, None, None
        for iteracao in range(1, MAX_ITERACOES + 1):
            if gasto >= MAX_TOKENS_TURNO:
                motivo = "teto_tokens"
                break
            if relogio() - inicio >= MAX_SEGUNDOS:
                motivo = "teto_tempo"
                break
            with rastreador.etapa(f"chat {MODELO}", "modelo", **{
                    "gen_ai.operation.name": "chat", "gen_ai.provider.name": "anthropic",
                    "gen_ai.request.model": MODELO, "gen_ai.request.max_tokens": MAX_TOKENS,
                    "rota.iteracao": iteracao}) as etapa:
                etapa.entrada = o_que_foi(corpo["messages"][-1])
                resposta, do_cache = chamar(corpo, rodada)
                uso = resposta["usage"]
                etapa.tokens_entrada, etapa.tokens_saida = entrada_total(uso), uso["output_tokens"]
                etapa.custo_usd = round(custo(uso), 9)
                etapa.saida = o_que_veio(resposta["content"])
                etapa.atributos.update({
                    "gen_ai.response.model": resposta["model"], "gen_ai.response.id": resposta["id"],
                    # Lista nas convenções; texto JSON aqui, porque o JSONL só guarda valores simples.
                    # tracing.para_otlp devolve a lista (arrayValue) na exportação.
                    "gen_ai.response.finish_reasons": json.dumps([resposta["stop_reason"]]),
                    "gen_ai.usage.input_tokens": entrada_total(uso), "gen_ai.usage.output_tokens": uso["output_tokens"],
                    "gen_ai.usage.cache_read.input_tokens": uso.get("cache_read_input_tokens", 0),
                    "gen_ai.usage.cache_write.input_tokens": uso.get("cache_creation_input_tokens", 0),
                    "gen_ai.usage.reasoning.output_tokens":
                        uso.get("output_tokens_details", {}).get("thinking_tokens", 0),
                    "rota.do_cache": do_cache})
            gasto += entrada_total(uso) + uso["output_tokens"]
            if resposta["stop_reason"] != "tool_use":
                motivo, final = resposta["stop_reason"], resposta
                break
            if iteracao == MAX_ITERACOES:
                motivo = "teto_iteracoes"
                break
            resultados = []
            for pedido in (b for b in resposta["content"] if b["type"] == "tool_use"):
                with rastreador.etapa(f"execute_tool {pedido['name']}", "ferramenta", **{
                        "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": pedido["name"],
                        "gen_ai.tool.call.id": pedido["id"], "rota.iteracao": iteracao}) as etapa:
                    etapa.entrada = json.dumps(pedido["input"], ensure_ascii=False)
                    resultado = executar(pedido, hoje, aviso_no_resultado)
                    etapa.saida = resultado["content"]
                    if "para_pessoa" in resultado:
                        etapa.atributos["rota.aviso_para_pessoa"] = resultado.pop("para_pessoa")
                    if resultado["is_error"]:
                        etapa.erro("tool_error")
                resultados.append(resultado)
                passos.append({"iteracao": iteracao, "nome": pedido["name"], "entrada": pedido["input"],
                               "is_error": resultado["is_error"], "content": resultado["content"]})
            corpo["messages"] += [{"role": "assistant", "content": resposta["content"]},
                                  {"role": "user", "content": resultados}]
        resposta_final = texto_de(final["content"]) if motivo == "end_turn" else None
        raiz.saida = resposta_final if resposta_final is not None else f"parou sem resposta: {motivo}"
        raiz.atributos["rota.motivo_parada"] = motivo
        if motivo != "end_turn":
            raiz.erro(motivo)
    return {"trace_id": rastreador.trace_id, "motivo": motivo, "resposta": resposta_final, "passos": passos}
