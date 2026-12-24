"""tracing.py: um trace por requisição, com etapas pai e filho, dado pessoal mascarado e exportação.

Camada 1, sem rede: Rastreador grava cada etapa (span) numa linha de um JSONL quando ela termina, com
tempos relativos ao início do trace, tokens, custo, entrada, saída e atributos gen_ai.*. Tudo o que é
texto passa por mascarar() antes de ir para o disco: CPF, e-mail e nome nunca chegam ao arquivo.
Camada 2, com rede: para_otlp() converte as etapas de um trace no formato OTLP/JSON do OpenTelemetry, e
exportar_langfuse() envia por HTTP ao endpoint OTLP do Langfuse. Num projeto, o caminho normal é o SDK do
OpenTelemetry com um exportador OTLP; aqui o envio é feito à mão, com urllib, porque o exemplo não
instala pacotes, e porque ver o JSON que sai ensina o que o SDK faria por você. Só biblioteca padrão.
"""

import base64
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from contextlib import contextmanager

LIMITE_TEXTO = 4_000  # caracteres de entrada e de saída por etapa; o resto é cortado, com aviso
CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
# Nome depois de uma palavra que costuma anunciar um: pega "a cliente Marina Duarte", não pega tudo.
NOME_ANUNCIADO = re.compile(
    r"\b((?:[Cc]liente|[Cc]onsumidor(?:a)?|[Tt]itular|[Ss]r\.|[Ss]ra\.|[Ss]enhor(?:a)?|[Nn]ome:?)\s+)"
    r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]+(?:\s+(?:d[aeo]s?\s+)?[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]+)*)")


def mascarar(texto, nomes=()):
    """O texto com CPF, e-mail e nomes trocados por marcadores. nomes: os que o sistema já conhece."""
    texto = CPF.sub("[CPF]", texto)
    texto = EMAIL.sub("[EMAIL]", texto)
    for nome in sorted(nomes, key=len, reverse=True):  # o nome inteiro antes das partes dele
        for parte in [nome, *nome.split()]:
            if len(parte) > 2:
                texto = re.sub(rf"\b{re.escape(parte)}\b", "[NOME]", texto)
    return NOME_ANUNCIADO.sub(lambda m: m.group(1) + "[NOME]", texto)


def cortar(texto, limite=LIMITE_TEXTO):
    if len(texto) <= limite:
        return texto
    return texto[:limite] + f"\n[... cortado: {len(texto) - limite} caracteres a mais]"


class Etapa:
    """Uma etapa aberta. O código preenche tokens, custo, saída e atributos antes de ela fechar."""

    def __init__(self, nome, tipo, pai, inicio_ms):
        self.id, self.pai, self.nome, self.tipo = secrets.token_hex(8), pai, nome, tipo
        self.inicio_ms, self.status = inicio_ms, "ok"
        self.tokens_entrada = self.tokens_saida = self.custo_usd = None
        self.entrada = self.saida = None
        self.atributos = {}

    def erro(self, tipo_do_erro):
        self.status = "erro"
        self.atributos["error.type"] = tipo_do_erro


class Rastreador:
    """Um trace: uma requisição do começo ao fim. etapa() abre uma etapa filha da que está aberta."""

    def __init__(self, arquivo, nomes=(), relogio=time.perf_counter):
        self.trace_id = secrets.token_hex(16)  # 32 caracteres hexadecimais, como no OpenTelemetry
        self.arquivo, self.nomes, self.relogio = arquivo, tuple(nomes), relogio
        self.inicio, self.inicio_unix_ns = relogio(), time.time_ns()
        self.abertas, self.fechadas = [], []

    def agora_ms(self):
        return round((self.relogio() - self.inicio) * 1000, 3)

    def limpo(self, valor):
        """O que vai para o disco: texto mascarado e cortado; número e booleano como vieram."""
        if isinstance(valor, str):
            return cortar(mascarar(valor, self.nomes))
        if isinstance(valor, (bool, int, float)):
            return valor
        return cortar(mascarar(json.dumps(valor, ensure_ascii=False), self.nomes))

    @contextmanager
    def etapa(self, nome, tipo, **atributos):
        pai = self.abertas[-1].id if self.abertas else None
        etapa = Etapa(nome, tipo, pai, self.agora_ms())
        etapa.atributos.update(atributos)
        self.abertas.append(etapa)
        try:
            yield etapa
        except BaseException as erro:
            etapa.erro(type(erro).__name__)  # a exceção é registrada e segue para quem chamou
            raise
        finally:
            self.abertas.pop()
            self.fechar(etapa)

    def fechar(self, etapa):
        registro = {"trace_id": self.trace_id, "id": etapa.id, "pai": etapa.pai, "nome": etapa.nome,
                    "tipo": etapa.tipo, "inicio_ms": etapa.inicio_ms,
                    "duracao_ms": round(self.agora_ms() - etapa.inicio_ms, 3), "status": etapa.status,
                    "inicio_unix_ns": self.inicio_unix_ns + round(etapa.inicio_ms * 1_000_000)}
        for campo in ("tokens_entrada", "tokens_saida", "custo_usd"):
            if getattr(etapa, campo) is not None:
                registro[campo] = getattr(etapa, campo)
        for campo in ("entrada", "saida"):
            if getattr(etapa, campo) is not None:
                registro[campo] = self.limpo(getattr(etapa, campo))
        registro["atributos"] = {chave: self.limpo(valor) for chave, valor in etapa.atributos.items()}
        self.fechadas.append(registro)
        if self.arquivo is not None:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            with self.arquivo.open("a", encoding="utf-8", newline="\n") as saida:
                saida.write(json.dumps(registro, ensure_ascii=False) + "\n")


def ler_jsonl(arquivo):
    """As etapas gravadas, agrupadas por trace_id, na ordem em que os traces começaram."""
    traces = {}
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        if linha.strip():
            etapa = json.loads(linha)
            traces.setdefault(etapa["trace_id"], []).append(etapa)
    return traces


# ---- Camada 2: OpenTelemetry (OTLP/JSON) e o Langfuse ----

TIPO_LANGFUSE = {"agente": "agent", "modelo": "generation", "ferramenta": "tool", "outro": "span"}
KIND = {"agente": 1, "modelo": 3, "ferramenta": 1, "outro": 1}  # 1 INTERNAL, 3 CLIENT (SpanKind do OTLP)
# Atributos que as convenções definem como lista. No JSONL vão como texto JSON, porque o contrato do
# VisualizadorTrace só aceita texto, número e booleano; no OTLP voltam a ser lista (arrayValue).
LISTAS = {"gen_ai.response.finish_reasons"}


def valor_otlp(valor):
    if isinstance(valor, list):
        return {"arrayValue": {"values": [valor_otlp(v) for v in valor]}}
    if isinstance(valor, bool):
        return {"boolValue": valor}
    if isinstance(valor, int):
        return {"intValue": str(valor)}  # no OTLP/JSON, inteiros de 64 bits vão como texto
    if isinstance(valor, float):
        return {"doubleValue": valor}
    return {"stringValue": str(valor)}


def para_otlp(etapas, servico="agente-lgpd-cdc"):
    """O corpo de um POST /v1/traces em OTLP/JSON, com as etapas de um ou mais traces."""
    spans = []
    for e in etapas:
        atributos = dict(e["atributos"])
        for chave in LISTAS & atributos.keys():  # texto JSON no JSONL, lista no OTLP
            atributos[chave] = json.loads(atributos[chave])
        atributos["langfuse.observation.type"] = TIPO_LANGFUSE[e["tipo"]]
        if "entrada" in e:
            atributos["langfuse.observation.input"] = e["entrada"]
        if "saida" in e:
            atributos["langfuse.observation.output"] = e["saida"]
        if "custo_usd" in e:
            atributos["langfuse.observation.cost_details"] = json.dumps({"total": e["custo_usd"]})
        inicio = e["inicio_unix_ns"]
        span = {"traceId": e["trace_id"], "spanId": e["id"], "name": e["nome"], "kind": KIND[e["tipo"]],
                "startTimeUnixNano": str(inicio), "endTimeUnixNano": str(inicio + round(e["duracao_ms"] * 1e6)),
                "attributes": [{"key": k, "value": valor_otlp(v)} for k, v in atributos.items()],
                "status": {"code": 2 if e["status"] == "erro" else 1}}  # 1 OK, 2 ERROR
        if e["pai"]:
            span["parentSpanId"] = e["pai"]
        spans.append(span)
    recurso = {"attributes": [{"key": "service.name", "value": {"stringValue": servico}}]}
    return {"resourceSpans": [{"resource": recurso,
                               "scopeSpans": [{"scope": {"name": "rota.tracing"}, "spans": spans}]}]}


def langfuse_host():
    return (os.environ.get("LANGFUSE_HOST") or os.environ.get("LANGFUSE_BASE_URL")
            or "https://us.cloud.langfuse.com").rstrip("/")


def _abrir(pedido, tempo_limite=30):
    try:
        with urllib.request.urlopen(pedido, timeout=tempo_limite) as resposta:
            return resposta.status, resposta.read()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read()


def id_do_projeto():
    """O id do projeto Langfuse das chaves, pela API pública (autenticação Basic com as duas chaves)."""
    par = f"{os.environ['LANGFUSE_PUBLIC_KEY']}:{os.environ['LANGFUSE_SECRET_KEY']}".encode()
    pedido = urllib.request.Request(langfuse_host() + "/api/public/projects",
                                    headers={"Authorization": "Basic " + base64.b64encode(par).decode()})
    status, corpo = _abrir(pedido)
    if status != 200:
        raise SystemExit(f"Langfuse respondeu {status} ao pedir o projeto")
    return json.loads(corpo)["data"][0]["id"]


def exportar_langfuse(etapas, projeto=None):
    """Envia as etapas ao endpoint OTLP do Langfuse, em JSON. Devolve o status HTTP; nunca imprime chave."""
    pedido = urllib.request.Request(
        langfuse_host() + "/api/public/otel/v1/traces", method="POST",
        data=json.dumps(para_otlp(etapas)).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + os.environ["LANGFUSE_SECRET_KEY"],
                 "langfuse-project-id": projeto or id_do_projeto(),
                 "x-langfuse-ingestion-version": "4"})  # sem ele, a ingestão pode atrasar até 10 minutos
    status, corpo = _abrir(pedido)
    if status >= 300:
        raise SystemExit(f"Langfuse recusou a exportação: {status} {corpo[:300]!r}")
    return status
