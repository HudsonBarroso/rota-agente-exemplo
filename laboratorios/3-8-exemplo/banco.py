"""banco.py: o teto do dia e os pedidos de escrita, com a garantia dada pelo banco, e não por uma trava do processo.

As duas operações que não podem acontecer duas vezes são um UPDATE com a condição dentro. O banco roda um de cada vez,
venham de threads, de processos ou de máquinas diferentes. Aqui o banco é um arquivo SQLite, que no plano gratuito do
Render some quando o serviço reinicia: o que isso faz com o teto está no README. Num Postgres os UPDATEs são os mesmos,
com GREATEST no lugar de MAX. Só biblioteca padrão.
"""

import datetime
import hashlib
import json
import secrets
import sqlite3
from contextlib import contextmanager
from decimal import ROUND_CEILING, Decimal
from pathlib import Path

TABELAS = """
CREATE TABLE IF NOT EXISTS gasto (dia TEXT PRIMARY KEY, comprometido INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS pedidos (
  id TEXT PRIMARY KEY, trace_id TEXT NOT NULL, entrada TEXT NOT NULL, impressao TEXT NOT NULL,
  situacao TEXT NOT NULL DEFAULT 'pendente', decidido_por TEXT);
"""


def micro(dolares):
    """Milionésimos de dólar, arredondados para cima. Inteiro: a soma não erra na última casa."""
    return int((Decimal(str(dolares)) * 1_000_000).to_integral_value(ROUND_CEILING))


def dia_utc():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def impressao_de(entrada):
    """A da aula 3.7: muda se qualquer caractere do pedido mudar."""
    return hashlib.sha256(json.dumps(entrada, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


class PedidoInvalido(Exception):
    """A decisão não vale: pedido desconhecido, já decidido ou diferente do que a pessoa leu."""


class Banco:
    def __init__(self, arquivo, teto_diario, dia=dia_utc):
        self.arquivo, self.limite, self.dia = Path(arquivo), micro(teto_diario), dia
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        with self._conexao() as con:
            con.executescript(TABELAS)

    @contextmanager
    def _conexao(self):
        """Uma conexão por operação. Sai com commit; com exceção, desfaz tudo."""
        con = sqlite3.connect(self.arquivo, timeout=10)
        try:
            with con:
                yield con
        finally:
            con.close()

    # ---- o teto do dia ----

    def abrir(self, reserva):
        """O dia em que a reserva entrou, ou None se ela não cabe no teto."""
        dia, valor = self.dia(), micro(reserva)
        with self._conexao() as con:
            con.execute("INSERT INTO gasto VALUES (?, 0) ON CONFLICT DO NOTHING", (dia,))
            coube = con.execute("UPDATE gasto SET comprometido = comprometido + ? "
                                "WHERE dia = ? AND comprometido + ? <= ?", (valor, dia, valor, self.limite)).rowcount
        return dia if coube else None

    def fechar(self, dia, reserva, gasto):
        """Troca a reserva pelo gasto real."""
        with self._conexao() as con:
            con.execute("UPDATE gasto SET comprometido = MAX(comprometido - ? + ?, 0) WHERE dia = ?",
                        (micro(reserva), micro(gasto), dia))

    def comprometido(self):
        """US$ gastos hoje, mais as reservas abertas."""
        with self._conexao() as con:
            linha = con.execute("SELECT comprometido FROM gasto WHERE dia = ?", (self.dia(),)).fetchone()
        return (linha[0] if linha else 0) / 1_000_000

    # ---- a escrita em dois tempos ----

    def propor(self, trace_id, entrada):
        """Guarda o pedido como pendente e devolve o id. É o que a ferramenta do agente alcança."""
        id_pedido = f"PED-{secrets.token_hex(4)}"
        with self._conexao() as con:
            con.execute("INSERT INTO pedidos (id, trace_id, entrada, impressao) VALUES (?, ?, ?, ?)",
                        (id_pedido, trace_id, json.dumps(entrada, ensure_ascii=False), impressao_de(entrada)))
        return id_pedido

    def pendentes(self):
        with self._conexao() as con:
            linhas = con.execute("SELECT id, trace_id, entrada, impressao FROM pedidos "
                                 "WHERE situacao = 'pendente' ORDER BY rowid").fetchall()
        return [{"id": i, "trace_id": t, "entrada": json.loads(e), "impressao": h} for i, t, e, h in linhas]

    def decidir(self, id_pedido, impressao, pessoa, aprovado):
        """Muda de pendente para aprovado ou recusado, uma vez, se o texto ainda é o que a pessoa leu.

        A decisão e o registro são a mesma linha: não existe pedido aprovado sem registro, nem registro repetido.
        """
        if not pessoa or not isinstance(aprovado, bool):
            raise PedidoInvalido("falta quem decidiu, ou a decisão não é True nem False")
        situacao = "aprovado" if aprovado else "recusado"
        with self._conexao() as con:
            mudou = con.execute("UPDATE pedidos SET situacao = ?, decidido_por = ? "
                                "WHERE id = ? AND impressao = ? AND situacao = 'pendente'",
                                (situacao, pessoa, id_pedido, impressao)).rowcount
        if not mudou:
            raise PedidoInvalido("pedido desconhecido, já decidido ou diferente do que foi lido")
        return situacao
