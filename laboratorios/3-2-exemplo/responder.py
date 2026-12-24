"""responder.py: monta o contexto com as fatias do reranker, pede a resposta com citações e valida as citações.

Uso, da raiz do projeto: python responder.py "sua pergunta"
Recupera com a híbrida + rerank-3 da aula 2.6 (recuperar.py e reranquear.py, sem alteração), recusa
antes de chamar o modelo quando o 1º lugar fica abaixo do LIMIAR, monta o contexto dentro do orçamento,
chama o modelo com saída estruturada e confere cada citação contra as fatias enviadas.
A chave vem de ANTHROPIC_API_KEY, no ambiente ou no .env, e nunca é impressa. Cada resposta fica em
cache/respostas/<modelo>/<sha256>.json, com o usage e o tempo da chamada. Só biblioteca padrão.
"""

import hashlib
import json
import math
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import recuperar as rec
from indexar_vetorial import embedar
from reranquear import reranquear

MODELO = "claude-haiku-5-5"  # versão fixada (aula 1.2)
VERSAO_API = "2026-10-21"
PROMPT = "responder.v1"
LIMIAR = 0.55  # relevance_score do 1º lugar; abaixo dele, recusa sem chamar o modelo (medido no dev)
K_CONTEXTO = 10  # as 10 primeiras das 20 candidatas reordenadas (decisão da aula 2.6)
ORCAMENTO_TOKENS = 5000  # teto, em tokens estimados, para o bloco de fatias; no dev, cabem as 10
CARACTERES_POR_TOKEN = 2.5  # medido na aula 2.1: 151.285 caracteres das duas leis, 60.439 tokens
MAX_TOKENS = 2048  # o raciocínio também conta aqui; cortada, repete uma vez com o dobro (aula 1.4)
TENTATIVAS = 4  # a primeira chamada e até 3 novas, só para erros passageiros (aula 1.7)
ESPERA_BASE_S = 2.0
ESPERA_TETO_S = 60.0
TEMPO_LIMITE_S = 60
CACHE_RESPOSTAS = Path("cache") / "respostas" / MODELO
SCHEMA = {
    "type": "object",
    "properties": {
        "citacoes": {"type": "array", "items": {"type": "string"}},
        "resposta": {"type": "string"},
        "encontrou": {"type": "boolean"},
    },
    "required": ["citacoes", "resposta", "encontrou"],
    "additionalProperties": False,
}


# ---- 1. Montar o contexto: dedupe, ordem, orçamento e um id por fatia ----

def estimar_tokens(texto):
    """Estimativa sem rede, arredondada para cima. Para o número exato, o endpoint de contagem."""
    return math.ceil(len(texto) / CARACTERES_POR_TOKEN)


def escapar(texto):
    """Escape de texto XML (aula 1.3): a fatia não abre nem fecha uma tag do prompt."""
    return texto.replace("&", "&amp;").replace("<", "&lt;")


def fonte(fatia):
    """Lei, artigo e parte, para a fatia que começa no meio do artigo, como um § 1º, não ficar sem dono."""
    lei = Path(fatia["meta"]["origem"]).stem.upper()
    numero, total = fatia["meta"]["parte"].split("/")
    parte = f", parte {numero} de {total}" if total != "1" else ""
    return f"{lei}, {fatia['meta']['artigo']}{parte}"


def montar_contexto(fatias, orcamento_tokens=ORCAMENTO_TOKENS):
    """As fatias na ordem recebida (a do reranker), sem repetir id, até o orçamento.

    Para na primeira fatia que não cabe: pular para uma menor trocaria relevância por tamanho.
    Devolve (texto do bloco, ids incluídos, ids que ficaram fora, tokens estimados).
    """
    blocos, incluidos, fora, usados = [], [], [], 0
    for fatia in fatias:
        if fatia["id"] in incluidos:
            continue
        bloco = f'<fatia id="{fatia["id"]}" fonte="{fonte(fatia)}">\n{escapar(fatia["texto"])}\n</fatia>'
        tokens = estimar_tokens(bloco)
        if fora or usados + tokens > orcamento_tokens:
            fora.append(fatia["id"])
            continue
        blocos.append(bloco)
        incluidos.append(fatia["id"])
        usados += tokens
    return "\n".join(blocos), incluidos, fora, usados


def montar_prompt(contexto, pergunta):
    """system e mensagem do usuário, com os marcadores trocados e a pergunta escapada (aula 1.3)."""
    system = Path(f"prompts/{PROMPT}.system.txt").read_text(encoding="utf-8")
    user = Path(f"prompts/{PROMPT}.user.txt").read_text(encoding="utf-8")
    user = user.replace("{{fatias}}", contexto).replace("{{pergunta}}", escapar(pergunta))
    for tag in ("<fatias>", "</fatias>", "<pergunta>", "</pergunta>", "<instrucoes>", "</instrucoes>"):
        if user.count(tag) != 1:  # delimitador repetido ou ausente: erro do código, antes de pagar
            raise ValueError(f"o prompt montado tem {user.count(tag)} vezes {tag}")
    return system, user


# ---- 2. Chamar o modelo: saída estruturada, timeout, retry só do passageiro, cache por hash ----

def ler_chave(arquivo=Path(".env")):
    chave = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not chave and arquivo.exists():
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            nome, _, valor = linha.strip().partition("=")
            if nome.strip() == "ANTHROPIC_API_KEY":
                chave = valor.strip().strip('"').strip("'")
    if not chave:
        raise SystemExit("ANTHROPIC_API_KEY não encontrada no ambiente nem no .env")
    return chave


class ErroAPI(Exception):
    def __init__(self, status, detalhe, retry_after=None, deve_repetir=None):
        super().__init__(f"HTTP {status}: {detalhe}")
        self.status = status
        self.retry_after = retry_after
        self.deve_repetir = deve_repetir  # cabeçalho x-should-retry, quando vem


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


def chamar_api(corpo, chave):
    pedido = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(corpo).encode("utf-8"), method="POST",
        headers={"x-api-key": chave, "anthropic-version": VERSAO_API, "content-type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE_S) as resposta:
            return json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode("utf-8", "replace")[:300]
        raise ErroAPI(erro.code, detalhe, erro.headers.get("retry-after"), erro.headers.get("x-should-retry")) from None


def chamar_com_retry(corpo):
    """Espera que dobra, com teto e sorteio; respeita o retry-after. Devolve (dados, segundos, tentativas)."""
    chave = ler_chave()
    for n in range(TENTATIVAS):
        inicio = time.perf_counter()
        try:
            return chamar_api(corpo, chave), time.perf_counter() - inicio, n + 1
        except (ErroAPI, urllib.error.URLError, TimeoutError, ConnectionError) as erro:
            if not vale_repetir(erro) or n == TENTATIVAS - 1:
                raise
            segundos = min(ESPERA_TETO_S, ESPERA_BASE_S * 2**n) * random.uniform(0.5, 1.0)
            try:
                segundos = max(segundos, float(getattr(erro, "retry_after", None) or 0))
            except ValueError:
                pass
            print(f"  tentativa {n + 1}: {erro}; nova tentativa em {segundos:.1f} s")
            time.sleep(segundos)


def gerar(system, user, teto=MAX_TOKENS, schema=SCHEMA, rodada=1):
    """Uma chamada, do cache quando já houver. A chave do cache leva tudo o que muda a resposta.

    rodada > 1 repete a mesma chamada com outro arquivo de cache, para medir a variação da geração.
    """
    corpo = {"model": MODELO, "max_tokens": teto, "system": system,
             "messages": [{"role": "user", "content": user}]}
    if schema is not None:
        corpo["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    chave_cache = hashlib.sha256(json.dumps(corpo, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    caminho = CACHE_RESPOSTAS / (f"{chave_cache}.json" if rodada == 1 else f"{chave_cache}-{rodada}.json")
    if caminho.exists():
        return json.loads(caminho.read_text(encoding="utf-8")), False
    dados, segundos, tentativas = chamar_com_retry(corpo)
    registro = {"modelo": dados["model"], "prompt": PROMPT if schema is not None else "sem schema",
                "max_tokens": teto, "stop_reason": dados["stop_reason"],
                "texto": "".join(b.get("text", "") for b in dados["content"] if b.get("type") == "text"),
                "usage": dados["usage"], "segundos": round(segundos, 3), "tentativas": tentativas,
                "quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    CACHE_RESPOSTAS.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(registro, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return registro, True


# ---- 3. Validar: a forma, e cada citação contra as fatias que foram no contexto ----

def validar_citacoes(citacoes, ids_no_contexto):
    """(válidas, inválidas), sem repetição e na ordem em que o modelo citou."""
    raise NotImplementedError("escreva a sua: é o exercício montar-contexto, da aula 2.7")


# validar_citacoes, acima, separa as citações válidas das inválidas; escrevê-la é o exercício da aula.
def decidir(registro, ids_no_contexto, ids_do_corpus):
    """status, motivo e o dado lido. O schema garante a forma; quem garante a citação é este código."""
    if registro["stop_reason"] != "end_turn":
        return "falhou", f"stop_reason={registro['stop_reason']}", None
    try:
        dado = json.loads(registro["texto"])
    except json.JSONDecodeError:  # não deveria acontecer com saída estruturada (aula 1.4)
        return "falhou", "resposta não é JSON", None
    validas, invalidas = validar_citacoes(dado["citacoes"], ids_no_contexto)
    dado.update(validas=validas, invalidas=invalidas)
    if not dado["encontrou"]:
        motivo = f"citou {', '.join(dado['citacoes'])} mesmo recusando" if dado["citacoes"] else None
        return "recusada_pelo_modelo", motivo, dado
    if invalidas:
        tipos = [f"{i} ({'existe no corpus, fora do contexto' if i in ids_do_corpus else 'não existe'})"
                 for i in invalidas]
        return "citacao_invalida", "; ".join(tipos), dado
    if not validas:
        return "citacao_invalida", "respondeu sem citar", dado
    return "respondida", None, dado


# ---- 4. Responder: recuperar, limiar, montar, gerar, validar, com o tempo de cada etapa ----

def carregar_recursos():
    return rec.carregar_indice(), rec.carregar_indice_vetorial(), {f["id"]: f for f in rec.ler_fatias()}


def responder(pergunta, recursos=None, limiar=LIMIAR, rodada=1):
    """O resultado completo de uma pergunta: status, resposta, citações, tokens e latência por etapa.

    status: respondida, recusada_antes, recusada_pelo_modelo, citacao_invalida ou falhou.
    limiar=None desliga a primeira camada (para medir a segunda sozinha); rodada vai para gerar().
    """
    lexical, vetorial, fatias = recursos or carregar_recursos()
    inicio = time.perf_counter()
    [vetor], uso_emb = embedar([pergunta], "query", mostrar=False)
    candidatas = rec.recuperar_hibrida(pergunta, rec.CANDIDATOS, lexical, vetorial, vetor)
    ms_busca = (time.perf_counter() - inicio) * 1000
    ids = [i for i, _ in candidatas]
    ordenadas, uso_rr = reranquear(pergunta, ids, [fatias[i]["texto"] for i in ids])
    resultado = {"pergunta": pergunta, "limiar": limiar, "primeiro": ordenadas[0],
                 "embedding_da_api": bool(uso_emb["chamadas"]), "rerank_da_api": uso_rr["da_api"],
                 "latencia_ms": {"busca": round(ms_busca, 1), "rerank": round(uso_rr["segundos"] * 1000, 1),
                                 "geracao": 0.0}}
    if limiar is not None and ordenadas[0][1] < limiar:  # camada 1: nada relevante o bastante
        resultado.update(status="recusada_antes", motivo=f"1º lugar {ordenadas[0][1]:.3f} < {limiar}",
                         resposta="Não encontrei nas leis consultadas um trecho que responda a essa pergunta.",
                         citacoes=[], contexto=[], usage=[])
    else:
        contexto, incluidos, fora, tokens = montar_contexto([fatias[i] for i, _ in ordenadas[:K_CONTEXTO]])
        system, user = montar_prompt(contexto, pergunta)
        registros = []
        for teto in (MAX_TOKENS, MAX_TOKENS * 2):  # cortada por max_tokens: repete uma vez com o dobro
            registro, da_api = gerar(system, user, teto, rodada=rodada)
            registros.append(registro)
            if registro["stop_reason"] != "max_tokens":
                break
        status, motivo, dado = decidir(registro, incluidos, fatias)  # camada 2 e validação
        resultado.update(status=status, motivo=motivo, resposta=dado and dado["resposta"],
                         citacoes=dado["citacoes"] if dado else [], contexto=incluidos, fora_do_orcamento=fora,
                         tokens_estimados_contexto=tokens, usage=[r["usage"] for r in registros],
                         geracao_da_api=da_api)
        resultado["latencia_ms"]["geracao"] = round(sum(r["segundos"] for r in registros) * 1000, 1)
    resultado["latencia_ms"]["total"] = round(sum(resultado["latencia_ms"].values()), 1)
    return resultado


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    r = responder(sys.argv[1])
    print(f"pergunta: {r['pergunta']}")
    print(f"1º lugar do reranker: {r['primeiro'][0]} ({r['primeiro'][1]:.3f}); limiar {r['limiar']}")
    print(f"status: {r['status']}" + (f" ({r['motivo']})" if r.get("motivo") else ""))
    if r["contexto"]:
        print(f"contexto: {len(r['contexto'])} fatias, {r['tokens_estimados_contexto']} tokens estimados; "
              f"fora do orçamento: {', '.join(r['fora_do_orcamento']) or 'nenhuma'}")
    print(f"resposta: {r['resposta']}")
    print(f"citações: {', '.join(r['citacoes']) or 'nenhuma'}")
    for uso in r["usage"]:
        print(f"usage: {uso['input_tokens']} de entrada, {uso['output_tokens']} de saída")
    print("latência, ms: " + ", ".join(f"{etapa} {ms:.0f}" for etapa, ms in r["latencia_ms"].items()))


if __name__ == "__main__":
    main()
