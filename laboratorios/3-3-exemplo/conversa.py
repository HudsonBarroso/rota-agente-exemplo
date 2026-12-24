"""conversa.py: o agente da 3.2 em conversa de vários turnos, com cache de prompt e histórico com teto.

O servidor não guarda conversa: o cliente manda o histórico a cada pergunta, e historico_para() decide
o que vai ao modelo (completo, podado, só texto ou nada). rodar_turno() é o laço da 3.2 com duas mudanças:
o corpo leva as marcas de cache, e o teto de tokens soma a entrada inteira, porque com cache o
input_tokens deixa de ser a entrada toda. Só biblioteca padrão; a chamada e as ferramentas são as da 3.2.
"""

import copy
import hashlib
import json
import re
import time

import ambiente  # noqa: F401  (liga este exemplo à pasta da 3.2)
import ferramentas
from responder import VERSAO_API, chamar_com_retry, estimar_tokens

MODELO = "claude-haiku-5-5"
MAX_TOKENS = 4096
MAX_ITERACOES, MAX_TOKENS_TURNO, MAX_SEGUNDOS = 8, 80_000, 180  # os tetos da 3.2, agora por turno
ORCAMENTO_HISTORICO = 2_500  # tokens estimados (2,5 caracteres por token, aula 2.7) do histórico podado
# US$ por milhão de tokens, claude-haiku-5-5, prompts até 100 mil tokens, conferidos em 2026-12-13.
PRECOS = {"entrada": 0.10, "escrita_cache": 0.125, "leitura_cache": 0.01, "saida": 0.50}
PROMPTS = ambiente.DA_3_2 / "prompts"
CACHE = ambiente.CACHE / "mensagens" / MODELO
MARCA = {"type": "ephemeral"}  # cache de 5 minutos
FATIA = re.compile(r'<fatia id="([^"]+)"[^>]*>(.*?)</fatia>', re.S)


# ---- usage e custo: com cache, a entrada se divide em três contadores ----

def entrada_total(usage):
    """Toda a entrada da chamada: a cobrada cheia, a escrita no cache e a lida do cache."""
    return (usage["input_tokens"] + usage.get("cache_creation_input_tokens", 0)
            + usage.get("cache_read_input_tokens", 0))


def custo(usage):
    """US$ de uma chamada, com escrita e leitura de cache a preços próprios."""
    return (usage["input_tokens"] * PRECOS["entrada"]
            + usage.get("cache_creation_input_tokens", 0) * PRECOS["escrita_cache"]
            + usage.get("cache_read_input_tokens", 0) * PRECOS["leitura_cache"]
            + usage["output_tokens"] * PRECOS["saida"]) / 1_000_000


# ---- o corpo: tools e system fixos, com marca de cache; a conversa só cresce no fim ----

def pergunta(texto, data_hoje):
    """A mensagem do usuário no formato do prompt agente.v1 (o mesmo da 3.1 e da 3.2)."""
    modelo = (PROMPTS / "agente.v1.user.txt").read_text(encoding="utf-8")
    return {"role": "user", "content": modelo.replace("{{caso}}", texto).replace("{{data_hoje}}", data_hoje)}


def corpo_com_cache(mensagens):
    """Marca explícita no fim do system (cobre tools e system) e marca automática no nível de cima,
    que a API põe no último bloco e move a cada chamada. O texto do system é o da 3.1, sem mudança."""
    system = (PROMPTS / "agente.v1.system.txt").read_text(encoding="utf-8")
    return {"model": MODELO, "max_tokens": MAX_TOKENS, "cache_control": MARCA,
            "system": [{"type": "text", "text": system, "cache_control": MARCA}],
            "tools": ferramentas.DEFINICOES, "messages": list(mensagens)}


def sem_marcas(corpo):
    """O mesmo corpo sem nenhuma marca de cache: a mesma entrada, para medir sem cache."""
    corpo = copy.deepcopy(corpo)
    corpo.pop("cache_control", None)
    for bloco in corpo["system"]:
        bloco.pop("cache_control", None)
    return corpo


# ---- o laço da 3.2, com o teto de tokens sobre a entrada total ----

def chamar(corpo, rodada=1):
    """Uma chamada, do cache desta pasta quando já houver. Devolve (resposta, segundos)."""
    chave = hashlib.sha256(json.dumps(corpo, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    caminho = CACHE / (f"{chave}.json" if rodada == 1 else f"{chave}-{rodada}.json")
    if not caminho.exists():
        resposta, segundos, tentativas = chamar_com_retry(corpo)
        registro = {"quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "segundos": round(segundos, 3),
                    "tentativas": tentativas, "versao_api": VERSAO_API, "resposta": resposta}
        CACHE.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(registro, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    registro = json.loads(caminho.read_text(encoding="utf-8"))
    return registro["resposta"], registro["segundos"]


def rodar_turno(corpo, hoje, chamar=chamar, relogio=time.monotonic):
    """Um turno do agente: chama, executa, devolve os resultados e repete até um motivo de parada.

    Devolve motivo, resposta (texto, só com end_turn), o content final, as chamadas (usage, segundos
    e o corpo de cada uma) e os passos. O corpo recebido não muda.
    """
    corpo = {**corpo, "messages": list(corpo["messages"])}
    inicio, chamadas, passos = relogio(), [], []

    def fim(motivo, resposta=None):
        texto = "".join(b["text"] for b in resposta["content"] if b["type"] == "text").strip() if resposta else ""
        return {"motivo": motivo, "resposta": texto if motivo == "end_turn" else None,
                "content": resposta["content"] if resposta else None, "chamadas": chamadas, "passos": passos}

    for iteracao in range(1, MAX_ITERACOES + 1):
        if sum(entrada_total(c["usage"]) + c["usage"]["output_tokens"] for c in chamadas) >= MAX_TOKENS_TURNO:
            return fim("teto_tokens")  # com cache, input_tokens sozinho subestimaria o turno
        if relogio() - inicio >= MAX_SEGUNDOS:
            return fim("teto_tempo")
        resposta, segundos = chamar(corpo)
        chamadas.append({"iteracao": iteracao, "stop_reason": resposta["stop_reason"], "usage": resposta["usage"],
                         "segundos": segundos, "corpo": {**corpo, "messages": list(corpo["messages"])}})
        if resposta["stop_reason"] != "tool_use":
            return fim(resposta["stop_reason"], resposta)
        if iteracao == MAX_ITERACOES:
            return fim("teto_iteracoes", resposta)
        pedidos = [b for b in resposta["content"] if b["type"] == "tool_use"]
        resultados = [ferramentas.tool_result(p, hoje) for p in pedidos]
        passos += [{"iteracao": iteracao, "nome": p["name"], "entrada": p["input"], "is_error": r["is_error"],
                    "content": r["content"]} for p, r in zip(pedidos, resultados)]
        corpo["messages"] += [{"role": "assistant", "content": resposta["content"]},  # como veio
                              {"role": "user", "content": resultados}]
    raise AssertionError("inalcançável: o laço sai por um return")


# ---- o histórico que o servidor monta para a pergunta nova ----

def tokens_estimados(mensagens):
    """Tokens estimados do histórico: o texto de cada bloco, à razão da aula 2.7."""
    total = 0
    for mensagem in mensagens:
        blocos = mensagem["content"]
        if isinstance(blocos, str):
            total += estimar_tokens(blocos)
            continue
        for bloco in blocos:
            if bloco["type"] == "text":
                total += estimar_tokens(bloco["text"])
            elif bloco["type"] == "tool_use":
                total += estimar_tokens(bloco["name"] + json.dumps(bloco["input"], ensure_ascii=False))
            elif bloco["type"] == "tool_result":
                total += estimar_tokens(bloco["content"])
    return total


def podar(mensagens, orcamento=ORCAMENTO_HISTORICO):
    """Cabe o histórico no orçamento sem quebrar pares tool_use/tool_result e sem tocar na última pergunta.

    Tira todo thinking (o código mudou o histórico: o raciocínio antigo deixaria de valer) e troca o
    conteúdo dos tool_result, do mais antigo para o mais novo, por um marcador com os ids das fatias.
    Devolve uma lista nova; a recebida não muda.
    """
    if tokens_estimados(mensagens) <= orcamento:
        return copy.deepcopy(mensagens)
    podadas = []
    for mensagem in mensagens:
        blocos = mensagem["content"]
        if mensagem["role"] == "assistant" and not isinstance(blocos, str):
            blocos = [b for b in blocos if b["type"] not in ("thinking", "redacted_thinking")]
        podadas.append({**mensagem, "content": copy.deepcopy(blocos)})
    resultados = [bloco for m in podadas[:-1] if not isinstance(m["content"], str)
                  for bloco in m["content"] if bloco["type"] == "tool_result"]
    for bloco in resultados:  # na ordem do histórico: o mais antigo primeiro
        if tokens_estimados(podadas) <= orcamento:
            break
        ids = [i for i, _ in FATIA.findall(bloco["content"])]
        bloco["content"] = ("[conteúdo removido do histórico para caber no orçamento"
                            + (f"; fatias: {', '.join(ids)}]" if ids else "]"))
    return podadas


def historico_para(politica, turno1, nova):
    """As mensagens do 2º turno. turno1: mensagens da última chamada do 1º turno e o content final."""
    completo = turno1["mensagens"] + [{"role": "assistant", "content": turno1["content"]}, nova]
    if politica == "completo":
        return completo  # só acrescenta: thinking e cache continuam valendo
    if politica == "podado":
        return podar(completo)
    if politica == "texto":
        texto = [b for b in turno1["content"] if b["type"] == "text"]
        return [turno1["mensagens"][0], {"role": "assistant", "content": texto}, nova]
    if politica == "nenhum":
        return [nova]
    raise ValueError(f"política desconhecida: {politica}")
