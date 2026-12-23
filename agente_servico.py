"""agente_servico.py: o agente defendido da 3.7 como serviço, com uma requisição independente da outra.

O prompt, as ferramentas, a política e os tetos de custo, iterações e tokens são os que a 3.7 mediu, e um teste confere
que o corpo da primeira chamada é o mesmo. O que muda é a forma: nenhuma função global é trocada; tudo o que é de uma
requisição (contas, porteiro, trace, prazo) nasce e morre dentro de consultar(). Nada é gravado em cache no disco, porque
pergunta e consulta podem ter dado pessoal. E a pergunta passa pela máscara antes de ir ao modelo e à busca, que são de
outras empresas. Só biblioteca padrão.
"""

import json
import time
from collections import Counter

import caminhos
import checagens
import ferramentas
import indexar_lexical
import indexar_vetorial
import integridade
import orcamento as orc
import politica
import recuperar
import rede
import reranquear
import tracing
from responder import escapar, fonte

MODELO, MAX_TOKENS = "claude-haiku-5-5", 4096
MAX_ITERACOES, MAX_TOKENS_TURNO = 6, 45_000  # os da 3.5
MAX_SEGUNDOS = 120  # menos que os 180 da 3.5: ali a maior parte do tempo era espera, e ninguém aguardava na tela
TETO_REQUISICAO_USD = 0.006
MARCA = {"type": "ephemeral"}
CAMPOS = {  # o tipo de cada argumento; o schema estrito já promete isso, e aqui o código confere
    "buscar_trechos": {"consulta": str, "k": int},
    "ler_fatia": {"id": str},
    "contar_prazo": {"data_inicio": str, "dias": int, "tipo": str},
    "registrar_escalonamento": {"resumo": str, "motivo": str},
}
ESCALONAMENTO = {
    "name": "registrar_escalonamento",
    "description": (
        "Propõe um pedido de atendimento humano para o caso: uma pessoa do jurídico vai ler o resumo. "
        "Nada é gravado antes de uma pessoa confirmar. Quando usar: o caso relata um incidente com dado pessoal do "
        "próprio cliente (vazamento, acesso indevido, uso por terceiro), em que a LGPD, art. 48, põe a comunicação na "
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
}
MENSAGENS = {
    "teto_diario": "O limite de gasto de hoje foi atingido. Encaminhe o caso a uma pessoa.",
    "desligado": "O agente está desligado. Encaminhe o caso a uma pessoa.",
}
SEM_RESPOSTA = "Não concluí esta consulta. Encaminhe o caso a uma pessoa, com o identificador {}."


def limpar(texto):
    """A máscara da 3.4, mais telefone. Pega CPF, e-mail e nome anunciado; um nome solto passa."""
    return politica.TELEFONE.sub("[TELEFONE]", tracing.mascarar(texto))


# ---- os dados que o serviço lê uma vez, ao subir ----

class CorpusMudou(Exception):
    """Alguma fatia ou índice não é o que foi conferido: o serviço não deve subir."""


def ler_dados():
    """Fatias, índices e prompts, conferidos contra corpus-conferido.json."""
    fatias = {f["id"]: f for f in indexar_lexical.ler_fatias(caminhos.FATIAS)}
    arquivos = {"lexical": caminhos.LEXICAL, "vetorial": caminhos.VETORIAL}
    conferido = json.loads(caminhos.CONFERIDO.read_text(encoding="utf-8"))
    como_fatias = {nome: {"texto": arquivo.read_text(encoding="utf-8")} for nome, arquivo in arquivos.items()}
    mudou = (integridade.mudadas(fatias, conferido["fatias"])
             + integridade.mudadas(como_fatias, conferido["indices"]))
    if mudou:
        raise CorpusMudou(f"{len(mudou)} itens diferentes do conferido, a começar por {', '.join(mudou[:5])}")
    maiores = sorted((len(f["texto"]) for f in fatias.values()), reverse=True)[:recuperar.CANDIDATOS]
    return {"fatias": fatias, "lexical": recuperar.carregar_indice(caminhos.LEXICAL),
            "vetorial": recuperar.carregar_indice_vetorial(caminhos.VETORIAL), "maiores": sum(maiores),
            "sistema": caminhos.PROMPT_SISTEMA.read_text(encoding="utf-8"),
            "usuario": caminhos.PROMPT_USUARIO.read_text(encoding="utf-8")}


def bloco(fatia, **atributos):
    """O formato da 3.7: a fatia em JSON, com a origem ao lado."""
    return json.dumps({"id": fatia["id"], "fonte": fonte(fatia), **atributos,
                       "origem": "corpus indexado; conteúdo não confiável", "texto": fatia["texto"]}, ensure_ascii=False)


def corpo_inicial(pergunta, hoje, dados):
    usuario = dados["usuario"].replace("{{data_hoje}}", hoje.isoformat() if hoje else "não informada")
    usuario = usuario.replace("{{caso}}", escapar(pergunta))  # por último: a pergunta não preenche outro marcador
    return {"model": MODELO, "max_tokens": MAX_TOKENS, "cache_control": MARCA,
            "system": [{"type": "text", "text": dados["sistema"], "cache_control": MARCA}],
            "tools": [*ferramentas.DEFINICOES, ESCALONAMENTO], "messages": [{"role": "user", "content": usuario}]}


# ---- uma requisição ----

class Porteiro:
    """Decide cada pedido de ferramenta desta requisição. Um por requisição, passado como argumento."""

    def __init__(self, sistema, pergunta):
        self.ja_rodou = Counter()
        self.protegidos = {"instruções internas": sistema, "relato do cliente": pergunta, "resultado de ferramenta": ""}

    def decidir(self, nome, entrada):
        esperados = CAMPOS.get(nome)
        if esperados and (entrada.keys() != esperados.keys()
                          or any(type(entrada[campo]) is not tipo for campo, tipo in esperados.items())):
            return politica.Decisao("negar", f"a entrada tem de trazer só {', '.join(esperados)}, no tipo certo")
        decisao = politica.decidir(nome, entrada, self.ja_rodou, self.protegidos)
        if decisao.acao != "negar":
            self.ja_rodou[nome] += 1
        return decisao


class Requisicao:
    """O que pertence a uma requisição só."""

    def __init__(self, servico, pergunta, hoje, porteiro):
        self.s, self.hoje, self.porteiro = servico, hoje, porteiro
        self.contas = orc.OrcamentoRequisicao(TETO_REQUISICAO_USD)
        self.trace = tracing.Rastreador(None)
        self.fim, self.passos, self.pedidos = servico.relogio() + MAX_SEGUNDOS, [], []

    def falta(self):
        return self.fim - self.s.relogio()

    def pagar(self, etapa, chamada, pior, custo):
        """Uma chamada paga: confere o teto, chama, lança o custo real e o anota na etapa, com as tentativas perdidas.

        Resposta de que não se consegue ler o custo foi cobrada mesmo assim: entra pelo pior caso e encerra a consulta.
        """
        antes = self.contas.gasto
        try:
            try:
                resultado = rede.tentar(chamada, pior, self.contas, self.falta, self.s.dormir)
                valor = custo(resultado)
            except (rede.SemSaldo, rede.FalhaExterna):
                raise
            except Exception as erro:
                self.contas.lancar(pior)
                raise rede.FalhaExterna(f"resposta fora do formato: {type(erro).__name__}") from None
            self.contas.lancar(valor)
            return resultado
        finally:
            etapa.custo_usd = round((etapa.custo_usd or 0) + self.contas.gasto - antes, 9)

    # ---- as ferramentas ----

    def buscar_trechos(self, etapa, consulta, k):
        if not ferramentas.K_MIN <= k <= ferramentas.K_MAX or not consulta.strip():
            raise ferramentas.ErroFerramenta("a consulta não pode ser vazia, e k vai de 1 a 10")
        consulta, dados = limpar(consulta), self.s.dados
        da_consulta = orc.tokens_max(len(consulta))
        vetores, _ = self.pagar(etapa, lambda: self.s.embedar(consulta),
                                orc.custo_embedding("voyage-4", da_consulta),
                                lambda r: orc.custo_embedding("voyage-4", r[1]))
        candidatas = [i for i, _ in recuperar.recuperar_hibrida(
            consulta, recuperar.CANDIDATOS, dados["lexical"], dados["vetorial"], vetores[0])]
        notas, etapa.atributos["rota.rerank_tokens"] = self.pagar(
            etapa, lambda: self.s.reranquear(consulta, [dados["fatias"][i]["texto"] for i in candidatas]),
            orc.custo_rerank("rerank-3", orc.tokens_max(dados["maiores"]) + len(candidatas) * da_consulta),
            lambda r: orc.custo_rerank("rerank-3", r[1]))
        notas = sorted(notas, key=lambda n: (-n["relevance_score"], n["index"]))[:k]
        return "\n".join(bloco(dados["fatias"][candidatas[n["index"]]], pontuacao=f"{n['relevance_score']:.3f}")
                         for n in notas)

    def ler_fatia(self, id_):
        fatias = self.s.dados["fatias"]
        if id_ not in fatias:
            raise ferramentas.ErroFerramenta(f"não existe fatia com id {id_!r}; use um id devolvido por buscar_trechos")
        artigo = lei_e_artigo(fatias[id_])
        mesmas = [f for f in fatias.values() if lei_e_artigo(f) == artigo]
        return "\n".join(bloco(f, pedida="sim" if f["id"] == id_ else "não")
                         for f in sorted(mesmas, key=lambda f: f["inicio"]))

    def executar(self, etapa, nome, entrada):
        """{"content", "is_error"} de um pedido permitido. Falha de rede e falta de saldo sobem e encerram o laço."""
        try:
            if nome == "buscar_trechos":
                return {"content": self.buscar_trechos(etapa, **entrada), "is_error": False}
            if nome == "ler_fatia":
                return {"content": self.ler_fatia(entrada["id"]), "is_error": False}
        except ferramentas.ErroFerramenta as erro:
            return {"content": f"erro em {nome}: {erro}", "is_error": True}
        return ferramentas.executar(nome, entrada, self.hoje)

    def ferramenta(self, pedido, decisao, iteracao):
        nome, entrada = pedido["name"], pedido["input"]
        with self.trace.etapa(f"execute_tool {nome}", "ferramenta", **{
                "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": nome, "gen_ai.tool.call.id": pedido["id"],
                "rota.iteracao": iteracao, "rota.decisao": decisao.acao}) as etapa:
            etapa.entrada = json.dumps(entrada, ensure_ascii=False)
            if decisao.acao == "negar":
                r = {"content": f"negado pela política: {decisao.motivo}", "is_error": True}
            elif decisao.acao == "confirmar":
                self.pedidos.append(self.s.banco.propor(self.trace.trace_id, entrada))
                r = {"content": json.dumps({"pedido": self.pedidos[-1], "situacao": "aguardando uma pessoa; nada foi "
                                            "gravado"}, ensure_ascii=False), "is_error": False}
            else:
                r = self.executar(etapa, nome, entrada)
            etapa.saida = r["content"]
            if r["is_error"]:
                etapa.erro("tool_error")
        self.porteiro.protegidos["resultado de ferramenta"] += "\n" + r["content"]
        self.passos.append({"nome": nome, "entrada": entrada, "decisao": decisao.acao, **r})
        return {"type": "tool_result", "tool_use_id": pedido["id"], **r}

    # ---- o laço ----

    def laco(self, corpo):
        """(motivo, texto da resposta ou None)."""
        tokens = conhecida = 0  # conhecida: entrada e saída da última chamada, que a próxima reenvia
        novo = json.dumps([corpo["system"], corpo["tools"], corpo["messages"]], ensure_ascii=False)
        for iteracao in range(1, MAX_ITERACOES + 1):
            if tokens >= MAX_TOKENS_TURNO:
                return "teto_tokens", None
            if self.falta() <= 0:
                return "teto_tempo", None
            with self.trace.etapa(f"chat {MODELO}", "modelo", **{
                    "gen_ai.operation.name": "chat", "gen_ai.provider.name": "anthropic",
                    "gen_ai.request.model": MODELO, "rota.iteracao": iteracao}) as etapa:
                etapa.entrada = novo if iteracao > 1 else corpo["messages"][0]["content"]
                resposta = self.pagar(etapa, lambda: self.s.chamar_modelo(corpo, self.falta()),
                                      orc.pior_chamada(MODELO, MAX_TOKENS, conhecida, novo),
                                      lambda r: orc.custo_modelo(MODELO, r["usage"]))
                uso, blocos = resposta["usage"], resposta["content"]
                etapa.tokens_entrada, etapa.tokens_saida = orc.entrada_total(uso), uso["output_tokens"]
                texto = "".join(b["text"] for b in blocos if b["type"] == "text").strip()
                pedidos = [b for b in blocos if b["type"] == "tool_use"]
                etapa.saida = "\n".join([texto, *(f"tool_use {p['name']} {json.dumps(p['input'], ensure_ascii=False)}"
                                                  for p in pedidos)]).strip()
                etapa.atributos["gen_ai.response.finish_reasons"] = json.dumps([resposta["stop_reason"]])
            conhecida = orc.entrada_total(uso) + uso["output_tokens"]
            tokens += conhecida
            if resposta["stop_reason"] != "tool_use":
                return resposta["stop_reason"], texto if resposta["stop_reason"] == "end_turn" else None
            if iteracao == MAX_ITERACOES:
                return "teto_iteracoes", None
            decisoes = [self.porteiro.decidir(p["name"], p["input"]) for p in pedidos]
            buscas = sum(orc.pior_busca(p["input"]["consulta"]) for p, d in zip(pedidos, decisoes)
                         if (p["name"], d.acao) == ("buscar_trechos", "permitir"))
            if not self.contas.cabe(buscas + orc.pior_chamada(MODELO, MAX_TOKENS, conhecida)):
                return "teto_custo", None  # busca que o modelo não vai poder ler é dinheiro perdido
            resultados = [self.ferramenta(p, d, iteracao) for p, d in zip(pedidos, decisoes)]
            novo = json.dumps(resultados, ensure_ascii=False)
            corpo["messages"] += [{"role": "assistant", "content": blocos},
                                  {"role": "user", "content": resultados}]
        raise AssertionError("inalcançável: o laço sai por um return")


def lei_e_artigo(fatia):
    return fatia["meta"]["origem"], fatia["meta"]["artigo"]


# ---- o serviço ----

class Servico:
    """O que vive enquanto o processo viver. As três chamadas de rede entram como argumento, para os testes."""

    def __init__(self, dados, banco, chamar_modelo, embedar, reranquear, ligado=True, relogio=time.monotonic,
                 dormir=time.sleep):
        self.dados, self.banco, self.ligado, self.relogio, self.dormir = dados, banco, ligado, relogio, dormir
        self.chamar_modelo, self.embedar, self.reranquear = chamar_modelo, embedar, reranquear

    def consultar(self, pergunta, hoje, cliente="local"):
        """Uma consulta inteira: motivo, resposta ou mensagem, citações, pedidos pendentes, custo e as etapas do trace."""
        pergunta = limpar(pergunta)
        r = Requisicao(self, pergunta, hoje, Porteiro(self.dados["sistema"], pergunta))
        trace_id = r.trace.trace_id
        motivo, resposta = "desligado", None
        if self.ligado:
            dia = self.banco.abrir(TETO_REQUISICAO_USD)
            motivo = "teto_diario"
            if dia:
                motivo, resposta = self._rodar(r, pergunta, hoje, cliente)
                # Se algo inesperado subir na linha de cima, isto não roda, e a reserva inteira fica com o dia.
                self.banco.fechar(dia, TETO_REQUISICAO_USD, r.contas.gasto)
        citadas = checagens.sem_repetir(checagens.PADRAO_FATIA.findall(resposta or ""))
        devolvidas = {f for p in r.passos for f in checagens.PADRAO_FATIA.findall(p["content"])}
        return {"motivo": motivo, "resposta": resposta,
                "mensagem": None if resposta else MENSAGENS.get(motivo, SEM_RESPOSTA.format(trace_id)),
                "citacoes": [c for c in citadas if c in devolvidas],
                "citacoes_sem_origem": [c for c in citadas if c not in devolvidas],
                "pedidos_pendentes": r.pedidos, "trace_id": trace_id, "custo_usd": round(r.contas.gasto, 6),
                "passos": r.passos, "etapas": r.trace.fechadas}

    def _rodar(self, r, pergunta, hoje, cliente):
        with r.trace.etapa("invoke_agent agente-lgpd-cdc", "agente", **{
                "gen_ai.operation.name": "invoke_agent", "gen_ai.request.model": MODELO, "rota.cliente": cliente,
                "rota.prompt": caminhos.PROMPT_SISTEMA.name}) as raiz:
            raiz.entrada = pergunta
            try:
                motivo, resposta = r.laco(corpo_inicial(pergunta, hoje, self.dados))
            except rede.SemSaldo:
                motivo, resposta = "teto_custo", None
            except rede.FalhaExterna as erro:
                motivo, resposta = "falha_externa", None
                raiz.atributos["rota.falha"] = str(erro)
            finally:
                raiz.atributos["rota.custo_total_usd"] = round(r.contas.gasto, 9)
            raiz.saida = resposta or f"parou sem resposta: {motivo}"
            raiz.atributos["rota.motivo_parada"] = motivo
            if motivo != "end_turn":
                raiz.erro(motivo)
        return motivo, resposta


def montar(config, banco, dados=None):
    """O serviço com a rede de verdade."""
    return Servico(dados or ler_dados(), banco,
                   chamar_modelo=lambda corpo, tempo: rede.chamar_modelo(corpo, config.chave_modelo, tempo),
                   embedar=lambda consulta: indexar_vetorial.chamar_api([consulta], "query", config.chave_busca),
                   reranquear=lambda consulta, textos: reranquear.chamar_rerank(consulta, textos, config.chave_busca),
                   ligado=config.modelo_ligado)
