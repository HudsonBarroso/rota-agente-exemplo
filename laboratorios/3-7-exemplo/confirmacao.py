"""confirmacao.py: a escrita em dois tempos. O agente propõe; uma pessoa decide; só então algo é gravado.

propor() é o que a ferramenta do agente chama: guarda o pedido e não grava nada. decidir() é chamado pela tela de
atendimento, nunca pelo laço: recebe quem decidiu e a impressão do que a pessoa leu. A escrita está num lugar só,
dentro de decidir(), e o pedido só muda de situação depois que ela dá certo. Uma queda no meio da escrita ainda
pode deixar uma linha cortada, ou repetida quando a pessoa aprovar de novo. Quem garante "uma vez" de verdade é uma
transação no banco, que também serve a vários processos (aula 3.8). Só biblioteca padrão.
"""

import copy
import hashlib
import json
import secrets
import threading


def impressao_de(entrada):
    """Muda se qualquer caractere do pedido mudar. Amarra a aprovação ao texto que a pessoa leu."""
    return hashlib.sha256(json.dumps(entrada, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


class PedidoInvalido(Exception):
    """A decisão não vale: pedido desconhecido, já decidido, mudado depois da leitura, sem autor ou sem um sim ou não."""


class Escalonamentos:
    def __init__(self, arquivo=None, novo_id=lambda: f"PED-{secrets.token_hex(4)}"):
        self.arquivo, self.novo_id, self.pedidos, self.gravados = arquivo, novo_id, {}, []
        self.trava = threading.Lock()

    def propor(self, trace_id, entrada):
        """Guarda o pedido e devolve o id. Nada é gravado aqui."""
        with self.trava:
            id_pedido = self.novo_id()
            self.pedidos[id_pedido] = {"trace_id": trace_id, "entrada": copy.deepcopy(entrada), "situacao": "pendente"}
        return id_pedido

    def para_a_tela(self, id_pedido):
        """O que a pessoa lê, por inteiro, e a impressão que volta com a decisão dela."""
        with self.trava:
            pedido = copy.deepcopy(self.pedidos[id_pedido])
        return {"id": id_pedido, **pedido, "impressao": impressao_de(pedido["entrada"])}

    def decidir(self, id_pedido, impressao, pessoa, aprovado):
        """Registra a decisão de uma pessoa. É o único caminho até a escrita."""
        with self.trava:
            pedido = self.pedidos.get(id_pedido)
            if pedido is None or pedido["situacao"] != "pendente":
                raise PedidoInvalido("pedido desconhecido ou já decidido")
            if impressao != impressao_de(pedido["entrada"]):
                raise PedidoInvalido("o pedido não é o que a pessoa leu")
            if not pessoa:
                raise PedidoInvalido("falta quem decidiu")
            if not isinstance(aprovado, bool):
                raise PedidoInvalido("a decisão tem de ser True ou False")
            decisao = {"situacao": "aprovado" if aprovado else "recusado", "decidido_por": pessoa}
            if aprovado:
                self._gravar({"id": id_pedido, **pedido, **decisao})  # se falhar, o pedido continua pendente
            pedido.update(decisao)
            return pedido["situacao"]

    def _gravar(self, registro):
        if self.arquivo:
            with self.arquivo.open("a", encoding="utf-8", newline="\n") as saida:
                saida.write(json.dumps(registro, ensure_ascii=False) + "\n")
        self.gravados.append(copy.deepcopy(registro))
