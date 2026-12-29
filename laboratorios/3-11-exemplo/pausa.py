"""pausa.py: o escalonamento espera a aprovação de uma pessoa, e quem retoma é outro processo.

Uso, da pasta do exemplo (cada linha é um processo; sem rede e sem chave):
    python pausa.py pedir c02                  # roda até o pedido de escalonamento, guarda o estado e termina
    python pausa.py ver c02                    # o que a pessoa lê antes de decidir
    python pausa.py aprovar c02 NOME [--cair]  # retoma e grava uma vez; --cair derruba o processo logo após a escrita
    python pausa.py recusar c02 NOME
    python pausa.py continuar c02              # depois de uma queda: segue de onde parou, sem decidir de novo
    python pausa.py limpar                     # apaga pausa-local/, que guarda a conversa inteira em disco

O modelo aqui são as respostas gravadas na 3.4, na ordem. A resposta que segue uma recusa não existe na gravação: é um
texto de ensaio, escrito à mão.
"""

import json
import os
import shutil
import sqlite3
import sys
from contextlib import closing

import ponte
import grafo
import grafo_mesma_chamada as g0
import tracing
from confirmacao import PedidoInvalido, impressao_de  # da 3.7
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command, interrupt

ag = grafo.ag
PASTA = ponte.AQUI / "pausa-local"
USO_ZERO = {"input_tokens": 0, "output_tokens": 0}
ENSAIO_DA_RECUSA = "O pedido de atendimento humano não foi aprovado, e nada foi registrado. (texto de ensaio)"


# ---- o modelo: respostas gravadas, na ordem ----

def como_mensagem(resposta):
    """Uma resposta gravada da API como AIMessage, com os campos que o grafo lê."""
    return AIMessage(content=resposta["content"],
                     tool_calls=[{"name": b["name"], "args": b["input"], "id": b["id"], "type": "tool_call"}
                                 for b in resposta["content"] if b["type"] == "tool_use"],
                     response_metadata={"stop_reason": resposta["stop_reason"], "usage": resposta["usage"]})


def respostas_gravadas(caso, rodada=1):
    respostas = []

    def anotar(corpo, rodada_):
        respostas.append(ag.chamar(corpo, rodada_)[0])
        return respostas[-1], True

    g0.rodar(caso, g0.hoje_de(caso), rodada, chamar=anotar)
    return [como_mensagem(r) for r in respostas]


def modelo_em_ordem(respostas):
    """A n-ésima chamada recebe a n-ésima resposta. O n sai do histórico, e por isso sobrevive à troca de processo."""
    def chamar(mensagens, *_):
        if any(m.type == "tool" and m.name == grafo.ESCREVE and m.status == "error" for m in mensagens):
            return AIMessage(ENSAIO_DA_RECUSA, response_metadata={"stop_reason": "end_turn", "usage": USO_ZERO})
        return respostas[sum(m.type == "ai" for m in mensagens)]
    return chamar


# ---- o livro: a decisão e a escrita, uma vez cada ----

class Livro:
    """O que é seu, e não da biblioteca: quem decidiu o quê, e os escalonamentos gravados. A chave primária garante uma
    linha por pedido, mesmo que o nó rode de novo ou que duas pessoas decidam ao mesmo tempo."""

    def __init__(self, arquivo):
        self.arquivo = arquivo
        self._rodar("CREATE TABLE IF NOT EXISTS decisoes (id TEXT PRIMARY KEY, decisao TEXT)")
        self._rodar("CREATE TABLE IF NOT EXISTS escalonamentos (id TEXT PRIMARY KEY, entrada TEXT, decidido_por TEXT)")

    def _rodar(self, comando, valores=()):
        """(linhas alteradas, linhas lidas), numa transação."""
        with closing(sqlite3.connect(self.arquivo)) as banco, banco:
            cursor = banco.execute(comando, valores)
            return cursor.rowcount, cursor.fetchall()

    def decidir(self, chave, decisao):
        """True se esta é a primeira decisão sobre o pedido."""
        return self._rodar("INSERT OR IGNORE INTO decisoes VALUES (?, ?)",
                           (chave, json.dumps(decisao, ensure_ascii=False)))[0] == 1

    def decisao(self, chave):
        _, linhas = self._rodar("SELECT decisao FROM decisoes WHERE id = ?", (chave,))
        return json.loads(linhas[0][0]) if linhas else None

    def gravar(self, chave, entrada, pessoa):
        """True se gravou agora; False se já estava gravado."""
        return self._rodar("INSERT OR IGNORE INTO escalonamentos VALUES (?, ?, ?)",
                           (chave, json.dumps(entrada, ensure_ascii=False), pessoa))[0] == 1

    def linhas(self):
        return self._rodar("SELECT id, decidido_por FROM escalonamentos ORDER BY rowid")[1]


# ---- o nó que espera ----

def no_confirmar(livro, thread, depois_da_escrita=lambda: None):
    def confirmar(estado):
        """Na retomada, o nó recomeça desta linha, não do interrupt. Nada antes dele pode ter efeito."""
        pedidos = [p for p in grafo.pedidos_de(estado["messages"][-1]) if p["name"] == grafo.ESCREVE]
        para_ler = [{"id": p["id"], "entrada": p["input"]} for p in pedidos]
        impressao = impressao_de(para_ler)
        decisao = interrupt({"pedidos": para_ler, "impressao": impressao})
        conferir(decisao, impressao)
        mensagens, passos = [], []
        for pedido in pedidos:
            if decisao["aprovado"]:
                livro.gravar(f"{thread}/{pedido['id']}", pedido["input"], decisao["pessoa"])
                depois_da_escrita()
                resultado = ag.executar(pedido, None)
            else:
                resultado = {"tool_use_id": pedido["id"], "is_error": True,
                             "content": "a pessoa responsável recusou o escalonamento; nada foi registrado"}
            mensagens.append(grafo.tool_message(resultado, pedido["name"]))
            passos.append(grafo.passo(pedido, resultado, estado["chamadas"]))
        return {"messages": mensagens, "passos": passos}
    return confirmar


def conferir(decisao, impressao):
    """A biblioteca entrega qualquer valor que vier no resume. Quem decidiu, e o quê, é com você."""
    if not isinstance(decisao, dict) or not isinstance(decisao.get("aprovado"), bool):
        raise PedidoInvalido("a decisão tem de ser True ou False")
    if not decisao.get("pessoa"):
        raise PedidoInvalido("falta quem decidiu")
    if decisao.get("impressao") != impressao:
        raise PedidoInvalido("o pedido não é o que a pessoa leu")


# ---- pedir, ver, decidir: cada um pode rodar num processo diferente ----

class Atendimento:
    """O grafo com pausa de um caso, ligado à memória em disco."""

    def __init__(self, caso, memoria, livro, chamar=None, depois_da_escrita=lambda: None):
        ponte.exigir_sem_tracing()
        self.caso, self.livro, self.thread = caso, livro, f"caso-{caso['id']}"
        self.config = {"configurable": {"thread_id": self.thread}, "recursion_limit": grafo.LIMITE_DE_PASSOS}
        req = grafo.Requisicao(g0.hoje_de(caso), "pausa", tracing.Rastreador(None),
                               chamar or modelo_em_ordem(respostas_gravadas(caso)))
        self.grafo = grafo.montar(req, no_confirmar(livro, self.thread, depois_da_escrita), memoria)

    def _invocar(self, entrada):
        # sync: o estado de cada passo está no disco antes de o seguinte começar.
        return self.grafo.invoke(entrada, self.config, durability="sync")

    def situacao(self):
        estado = self.grafo.get_state(self.config)
        if not estado.values:
            return "novo"
        if not estado.next:
            return "terminado"
        return "esperando" if self.pendente() else "interrompido"

    def pedir(self):
        if self.situacao() != "novo":
            raise PedidoInvalido("este caso já começou")
        return self._invocar(grafo.estado_inicial(self.caso))

    def _interrupcao(self):
        interrupcoes = self.grafo.get_state(self.config).interrupts
        return interrupcoes[0].value if interrupcoes else None

    def _chave(self, pedido):
        return f"{self.thread}/{pedido['impressao']}"

    def pendente(self):
        """O que a pessoa lê, com a impressão que volta com a decisão. None se nada espera decisão.

        Depois de uma queda no meio do nó, a biblioteca ainda mostra a interrupção, embora a decisão já tenha sido
        entregue. Quem sabe que ela foi tomada é o livro.
        """
        pedido = self._interrupcao()
        return pedido if pedido and self.livro.decisao(self._chave(pedido)) is None else None

    def decidir(self, pessoa, aprovado, impressao):
        """Confere e registra antes de retomar. O primeiro valor do resume fica na memória e vale para sempre: um
        inválido travaria a conversa, e uma segunda decisão seria ignorada em silêncio."""
        pedido = self.pendente()
        if pedido is None:
            raise PedidoInvalido("nada espera decisão neste caso")
        decisao = {"aprovado": aprovado, "pessoa": pessoa, "impressao": impressao}
        conferir(decisao, pedido["impressao"])
        if not self.livro.decidir(self._chave(pedido), decisao):
            raise PedidoInvalido("outra pessoa decidiu primeiro")
        return self._invocar(Command(resume=decisao))

    def continuar(self):
        """Depois de uma queda: retoma com a decisão já registrada, ou só segue, se a queda foi em outro nó."""
        if self.situacao() != "interrompido":
            raise PedidoInvalido("não há execução interrompida neste caso")
        pedido = self._interrupcao()
        return self._invocar(Command(resume=self.livro.decisao(self._chave(pedido))) if pedido else None)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    if len(sys.argv) < 2:
        return print(__doc__)
    comando, *resto = sys.argv[1:]
    if comando == "limpar":
        shutil.rmtree(PASTA, ignore_errors=True)
        return print("memória apagada")
    caso = next(c for c in g0.casos("dev") if c["id"] == resto[0])
    PASTA.mkdir(exist_ok=True)
    livro = Livro(PASTA / "escalonamentos.sqlite")
    cair = (lambda: os._exit(3)) if "--cair" in resto else (lambda: None)
    with SqliteSaver.from_conn_string(str(PASTA / "memoria.sqlite")) as memoria:
        atendimento = Atendimento(caso, memoria, livro, depois_da_escrita=cair)
        try:
            if comando == "pedir":
                atendimento.pedir()
            elif comando in ("aprovar", "recusar"):
                pedido = atendimento.pendente()
                atendimento.decidir(resto[1], comando == "aprovar", pedido and pedido["impressao"])
            elif comando == "continuar":
                atendimento.continuar()
        except PedidoInvalido as erro:
            raise SystemExit(f"recusado: {erro}")
        print(f"situação: {atendimento.situacao()}; escalonamentos gravados: {len(livro.linhas())}")
        if pedido := atendimento.pendente():
            print("espera a decisão de uma pessoa sobre:\n" + json.dumps(pedido["pedidos"], ensure_ascii=False, indent=1))
        elif resposta := grafo.resultado_de(atendimento.grafo.get_state(atendimento.config).values)["resposta"]:
            print(resposta)


if __name__ == "__main__":
    main()
