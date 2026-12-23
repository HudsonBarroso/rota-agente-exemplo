"""orcamento.py: quanto custou, quanto pode custar e quando parar.

Quatro peças, sem rede e sem depender do agente:
- PRECOS e custo_modelo / custo_embedding / custo_rerank: do usage a dólares, com a data dos preços;
- percentil e distribuicao: p50, p95 e máximo de uma lista de custos;
- OrcamentoRequisicao: o teto de uma requisição, conferido com o pior caso do próximo passo pago;
- TetoDiario: o teto do dia, gravado em arquivo, que reserva o teto da requisição antes de aceitá-la.
Só biblioteca padrão.
"""

import datetime
import json
import math
import threading
from pathlib import Path

# US$ por milhão de tokens. Conferidos em 2026-12-22 em platform.claude.com/docs/en/about-claude/pricing
# e docs.voyageai.com/docs/pricing. Mudou o preço, muda a data.
PRECOS_EM = "2026-12-22"
PRECOS = {
    "claude-haiku-5-5": {"entrada": 0.10, "escrita_5m": 0.125, "escrita_1h": 0.20, "leitura": 0.01, "saida": 0.50},
    "claude-sonnet-5-5": {"entrada": 2.00, "escrita_5m": 2.50, "escrita_1h": 4.00, "leitura": 0.10, "saida": 10.00},
}
# O Haiku 5.5 cobra a requisição inteira por outra tabela quando o prompt, com o cache, passa do limite.
PROMPT_LONGO = {"claude-haiku-5-5": (100_000, {"entrada": 0.50, "escrita_5m": 0.625, "escrita_1h": 1.00,
                                               "leitura": 0.05, "saida": 2.50})}
PRECO_EMBEDDING = {"voyage-4": 0.06}
PRECO_RERANK = {"rerank-3": 0.05}
MILHAO = 1_000_000


# ---- 1. Do usage a dólares ----

def tabela_de(modelo, entrada_total):
    """A tabela que vale para esta chamada. Modelo sem preço é erro: custo zero esconderia o gasto."""
    if modelo not in PRECOS:
        raise KeyError(f"sem preço para {modelo}; confira a página de preços e acrescente com a data")
    limite, longa = PROMPT_LONGO.get(modelo, (math.inf, None))
    return longa if entrada_total > limite else PRECOS[modelo]


def entrada_total(usage):
    return (usage["input_tokens"] + usage.get("cache_creation_input_tokens", 0)
            + usage.get("cache_read_input_tokens", 0))


def custo_modelo(modelo, usage):
    """US$ de uma chamada: cada contador do usage pelo preço dele."""
    p = tabela_de(modelo, entrada_total(usage))
    escrita = usage.get("cache_creation_input_tokens", 0)
    escrita_1h = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens", 0)
    return (usage["input_tokens"] * p["entrada"]
            + (escrita - escrita_1h) * p["escrita_5m"] + escrita_1h * p["escrita_1h"]
            + usage.get("cache_read_input_tokens", 0) * p["leitura"]
            + usage["output_tokens"] * p["saida"]) / MILHAO


def custo_embedding(modelo, tokens):
    return tokens * PRECO_EMBEDDING[modelo] / MILHAO


def custo_rerank(modelo, tokens):
    return tokens * PRECO_RERANK[modelo] / MILHAO


# ---- 2. A distribuição ----

def percentil(valores, p):
    """Posto mais próximo: o menor valor da lista com pelo menos p% dos valores até ele."""
    if not valores:
        raise ValueError("sem valores não há percentil")
    ordenados = sorted(valores)
    return ordenados[max(math.ceil(p * len(ordenados) / 100), 1) - 1]


def distribuicao(custos):
    return {"n": len(custos), "media": sum(custos) / len(custos), "p50": percentil(custos, 50),
            "p95": percentil(custos, 95), "maximo": max(custos)}


# ---- 3. O pior caso do próximo passo ----

# Menos caracteres por token que o medido na 2.1 (2,5), para a estimativa errar para cima: nas 99 chamadas
# gravadas da 3.4, nenhuma entrada real passou da estimada.
CARACTERES_POR_TOKEN_MIN = 1.8
CANDIDATAS_DO_RERANK = 20
CARACTERES_MAX_DAS_CANDIDATAS = 28_800  # a soma das 20 maiores fatias do corpus; mudou o corpus, meça de novo


def pior_chamada(modelo, max_tokens, entrada_conhecida, texto_novo=""):
    """O máximo que a próxima chamada pode custar: toda a entrada escrita no cache e a saída até max_tokens.

    entrada_conhecida: entrada e saída da chamada anterior, do usage. texto_novo: o que ainda não foi contado.
    """
    entrada = entrada_conhecida + math.ceil(len(texto_novo) / CARACTERES_POR_TOKEN_MIN)
    p = tabela_de(modelo, entrada)
    return (entrada * p["escrita_5m"] + max_tokens * p["saida"]) / MILHAO


def tokens_max(caracteres):
    return math.ceil(caracteres / CARACTERES_POR_TOKEN_MIN)


def pior_busca(consulta):
    """O máximo de uma busca. O reranker cobra a consulta uma vez por candidata, e quem escreve a consulta é o
    modelo: uma reserva fixa seria furada por uma consulta longa."""
    da_consulta = tokens_max(len(consulta))
    return (custo_rerank("rerank-3", tokens_max(CARACTERES_MAX_DAS_CANDIDATAS) + CANDIDATAS_DO_RERANK * da_consulta)
            + custo_embedding("voyage-4", da_consulta))


class OrcamentoRequisicao:
    """O teto de uma requisição, em US$. Nada é pago sem antes caber no que falta."""

    def __init__(self, teto):
        self.teto, self.gasto = teto, 0.0

    def cabe(self, pior_caso):
        return self.gasto + pior_caso <= self.teto

    def lancar(self, custo):
        self.gasto += custo


# ---- 4. O teto do dia ----

def hoje_utc():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


class TetoDiario:
    """O teto do dia. abrir() reserva o teto da requisição inteira; fechar() troca a reserva pelo gasto real.

    Reservar antes é o que segura requisições simultâneas: sem a reserva, dez chegam juntas, as dez veem
    saldo e as dez gastam. Processo que morre no meio deixa a reserva presa até o fim do dia: erra para o
    lado de gastar menos. Use uma instância por processo e um processo só: a trava é da instância, e duas
    sobre o mesmo arquivo leem o mesmo saldo. Com vários processos, a reserva precisa ser uma operação atômica
    num banco (aula 3.8).
    """

    def __init__(self, limite, arquivo=None, dia=hoje_utc):
        self.limite, self.arquivo, self.dia = limite, Path(arquivo) if arquivo else None, dia
        self.trava, self.memoria = threading.Lock(), {}

    def _ler(self):
        if self.arquivo and self.arquivo.exists():
            return json.loads(self.arquivo.read_text(encoding="utf-8"))
        return dict(self.memoria)

    def _gravar(self, dias):
        self.memoria = dias
        if self.arquivo:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            novo = self.arquivo.with_suffix(".tmp")
            novo.write_text(json.dumps(dias, indent=1) + "\n", encoding="utf-8", newline="\n")
            novo.replace(self.arquivo)  # troca de uma vez: uma queda no meio não deixa meio arquivo

    def comprometido(self):
        """Gasto do dia mais as reservas abertas."""
        return self._ler().get(self.dia(), 0.0)

    def abrir(self, reserva):
        """O dia em que a reserva entrou, ou None se ela não cabe. None: nenhuma chamada paga acontece."""
        with self.trava:
            dias, dia = self._ler(), self.dia()
            if dias.get(dia, 0.0) + reserva > self.limite:
                return None
            self._gravar({**dias, dia: dias.get(dia, 0.0) + reserva})
            return dia

    def fechar(self, dia, reserva, gasto):
        with self.trava:
            dias = self._ler()
            self._gravar({**dias, dia: max(dias.get(dia, 0.0) - reserva + gasto, 0.0)})
