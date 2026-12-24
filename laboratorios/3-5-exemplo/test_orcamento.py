"""Testes dos tetos, sem rede e sem chave. Rodar, da pasta do exemplo: python -m unittest test_orcamento

O modelo é um roteiro: cada resposta traz o usage que o teste escolher, e o teste conta quantas chamadas
foram pagas. O que se confere é o dinheiro: nenhuma combinação de respostas, de consultas longas ou de
tentativas que falham passa do teto, enquanto a estimativa de tokens errar para cima.
"""

import json
import math
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest import mock

import base  # noqa: F401  (antes dos outros: ajusta o caminho)
import agente_com_teto as act
import orcamento as orc
import tracing

CASO = {"id": "t01", "pergunta": "Cabe desistência?", "data_hoje": "2026-12-22"}
HAIKU = act.HAIKU


def resposta(parada, *pedidos, entrada=2_000, saida=400):
    blocos = [{"type": "tool_use", "id": f"toolu_{n}", "name": nome, "input": dados}
              for n, (nome, dados) in enumerate(pedidos)]
    return {"content": blocos or [{"type": "text", "text": "Resposta."}], "stop_reason": parada,
            "usage": {"input_tokens": 0, "cache_creation_input_tokens": entrada, "output_tokens": saida}}


DO_CACHE = "direito de arrependimento compra fora do estabelecimento sete dias recebimento do produto"  # gravada na 3.4
BUSCA = ("buscar_trechos", {"consulta": "arrependimento", "k": 5})


class Roteiro:
    """Devolve as respostas em ordem e repete a última: um modelo que nunca para."""

    def __init__(self, *respostas):
        self.respostas, self.chamadas = respostas, 0

    def __call__(self, corpo, serie, contas, pior):
        self.chamadas += 1
        return self.respostas[min(self.chamadas, len(self.respostas)) - 1]


def cobranca_da_voyage(consulta, caracteres_das_fatias=28_800):
    """Os tokens que o reranker cobraria: a consulta 20 vezes mais as fatias. Escrito sem usar orc.pior_busca."""
    return 20 * math.ceil(len(consulta) / 1.8) + math.ceil(caracteres_das_fatias / 1.8)


def rodar(modelo, teto=act.TETO_REQUISICAO_US, diario=None, custo_busca=0.0003):
    """Roda o laço com ferramentas falsas; custo_busca=None cobra como a Voyage. Devolve (resultado, buscas, etapas)."""
    buscas, rastreador = [], tracing.Rastreador(None)

    def executar(pedido, hoje):
        buscas.append(pedido["name"])
        return {"type": "tool_result", "tool_use_id": pedido["id"], "content": "fatia " * 500, "is_error": False}

    cobranca = (mock.patch.object(act, "tokens_do_rerank", cobranca_da_voyage) if custo_busca is None else
                mock.patch.object(act, "custo_da_busca", lambda consulta: (custo_busca, 6_000)))
    with mock.patch.object(act.ag, "executar", executar), cobranca:
        r = act.rodar(CASO, None, "teste", rastreador, diario or orc.TetoDiario(1.0), teto=teto, chamar=modelo)
    return r, buscas, rastreador.fechadas


class TestCusto(unittest.TestCase):
    def test_cada_contador_pelo_seu_preco(self):
        uso = {"input_tokens": 1_000, "cache_creation_input_tokens": 2_000, "cache_read_input_tokens": 3_000,
               "output_tokens": 4_000}
        self.assertAlmostEqual(orc.custo_modelo(HAIKU, uso), (100 + 250 + 30 + 2_000) / 1e6)
        self.assertAlmostEqual(orc.custo_modelo(act.SONNET, uso), (2_000 + 5_000 + 300 + 40_000) / 1e6)

    def test_escrita_de_uma_hora_custa_mais(self):
        uso = {"input_tokens": 0, "cache_creation_input_tokens": 1_000, "output_tokens": 0,
               "cache_creation": {"ephemeral_5m_input_tokens": 400, "ephemeral_1h_input_tokens": 600}}
        self.assertAlmostEqual(orc.custo_modelo(HAIKU, uso), (400 * 0.125 + 600 * 0.20) / 1e6)

    def test_prompt_longo_do_haiku_muda_a_tabela_da_requisicao_inteira(self):
        no_limite = {"input_tokens": 0, "cache_read_input_tokens": 100_000, "output_tokens": 100}
        acima = {**no_limite, "input_tokens": 1}
        self.assertAlmostEqual(orc.custo_modelo(HAIKU, no_limite), (1_000 + 50) / 1e6)
        self.assertAlmostEqual(orc.custo_modelo(HAIKU, acima), (0.5 + 5_000 + 250) / 1e6)

    def test_modelo_sem_preco_e_erro(self):
        with self.assertRaises(KeyError):
            orc.custo_modelo("claude-modelo-novo", {"input_tokens": 1, "output_tokens": 1})

    def test_percentil_pelo_posto_mais_proximo(self):
        self.assertEqual(orc.percentil(range(1, 41), 95), 38)
        self.assertEqual(orc.percentil(range(1, 41), 50), 20)
        self.assertEqual(orc.percentil([7], 50), 7)


class TestTetoDaRequisicao(unittest.TestCase):
    def test_para_antes_da_chamada_que_nao_cabe_e_diz_o_motivo(self):
        modelo = Roteiro(resposta("tool_use", BUSCA))
        r, _, etapas = rodar(modelo, teto=0.005)
        self.assertEqual((r["motivo"], r["resposta"]), ("teto_custo", None))
        self.assertIn(r["trace_id"], r["mensagem"])
        self.assertLessEqual(r["custo"], 0.005)
        raiz = next(e for e in etapas if e["pai"] is None)
        self.assertEqual((raiz["status"], raiz["atributos"]["rota.motivo_parada"]), ("erro", "teto_custo"))

    def test_nenhum_teto_e_ultrapassado_por_um_modelo_que_gasta_o_maximo(self):
        for teto in (0.001, 0.003, 0.0045, 0.006, 0.01, 0.05):
            for saida in (50, 1_400, act.MAX_TOKENS):
                for caracteres in (30, 155, 9_600):
                    busca = ("buscar_trechos", {"consulta": "x" * caracteres, "k": 5})
                    modelo = Roteiro(resposta("tool_use", busca, busca, saida=saida))
                    r, _, _ = rodar(modelo, teto=teto, custo_busca=None)
                    self.assertLessEqual(r["custo"], teto, (teto, saida, caracteres))
                    self.assertNotEqual(r["motivo"], "end_turn")

    def test_consulta_longa_e_recusada_antes_de_pagar(self):
        """O caso da revisão: 9.600 caracteres custam mais que a reserva fixa de antes e furavam o teto de 0,006."""
        longa = ("buscar_trechos", {"consulta": "x" * 9_600, "k": 5})
        self.assertGreater(orc.pior_busca(longa[1]["consulta"]), 0.0045)
        r, buscas, _ = rodar(Roteiro(resposta("tool_use", longa), resposta("end_turn")), custo_busca=None)
        self.assertEqual((r["motivo"], buscas), ("teto_custo", []))

    def test_teto_menor_que_a_primeira_chamada_nao_paga_nada(self):
        modelo = Roteiro(resposta("end_turn"))
        r, _, _ = rodar(modelo, teto=0.002)
        self.assertEqual((r["motivo"], modelo.chamadas, r["custo"]), ("teto_custo", 0, 0.0))

    def test_nao_paga_busca_que_o_modelo_nao_vai_poder_ler(self):
        # Depois da 1ª chamada sobram US$ 0,0025: cabem as duas buscas, não elas mais a chamada seguinte.
        modelo = Roteiro(resposta("tool_use", BUSCA, BUSCA, entrada=2_400, saida=1_400))
        r, buscas, _ = rodar(modelo, teto=0.0035)
        self.assertEqual((r["motivo"], modelo.chamadas, buscas), ("teto_custo", 1, []))

    def test_iteracoes_continuam_com_teto_proprio(self):
        r, _, _ = rodar(Roteiro(resposta("tool_use", BUSCA, entrada=10, saida=10)), teto=1.0, custo_busca=0.0)
        self.assertEqual(r["motivo"], "teto_iteracoes")

    def test_a_busca_entra_no_custo_e_no_trace(self):
        r, _, etapas = rodar(Roteiro(resposta("tool_use", BUSCA), resposta("end_turn")))
        busca = next(e for e in etapas if e["nome"] == "execute_tool buscar_trechos")
        self.assertEqual(busca["custo_usd"], 0.0003)
        self.assertAlmostEqual(r["custo"], sum(e.get("custo_usd", 0) for e in etapas), places=8)


class TestTetoDiario(unittest.TestCase):
    def test_recusa_sem_nenhuma_chamada_quando_a_reserva_nao_cabe(self):
        diario = orc.TetoDiario(0.008)
        primeira, _, _ = rodar(Roteiro(resposta("end_turn")), diario=diario)
        self.assertEqual(primeira["motivo"], "end_turn")
        self.assertAlmostEqual(diario.comprometido(), primeira["custo"])  # a reserva voltou; ficou o gasto real
        diario.abrir(0.002)
        modelo = Roteiro(resposta("end_turn"))
        r, _, etapas = rodar(modelo, diario=diario)
        self.assertEqual((r["motivo"], modelo.chamadas, etapas), ("teto_diario", 0, []))

    def test_dez_requisicoes_ao_mesmo_tempo_nao_passam_do_limite(self):
        diario, aceitas, largada = orc.TetoDiario(0.02), [], threading.Barrier(10)

        def pedir():
            largada.wait()
            aceitas.append(diario.abrir(0.006))
        linhas = [threading.Thread(target=pedir) for _ in range(10)]
        for linha in linhas:
            linha.start()
        for linha in linhas:
            linha.join()
        self.assertEqual(sum(a is not None for a in aceitas), 3)  # 3 × 0,006 = 0,018; a 4ª passaria de 0,02

    def test_sobrevive_ao_reinicio_e_zera_no_dia_seguinte(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo, hoje = Path(pasta) / "diario.json", ["2026-12-22"]
            orc.TetoDiario(0.01, arquivo, dia=lambda: hoje[0]).abrir(0.006)
            depois = orc.TetoDiario(0.01, arquivo, dia=lambda: hoje[0])  # outro processo, mesmo arquivo
            self.assertIsNone(depois.abrir(0.006))
            hoje[0] = "2026-12-23"
            self.assertEqual(depois.abrir(0.006), "2026-12-23")
            self.assertEqual(json.loads(arquivo.read_text(encoding="utf-8"))["2026-12-22"], 0.006)

    def test_erro_no_meio_devolve_a_reserva_e_mantem_o_que_foi_gasto(self):
        diario = orc.TetoDiario(1.0)
        pago = resposta("tool_use", BUSCA)

        def cai_na_segunda(corpo, serie, contas, pior, vezes=[]):
            vezes.append(1)
            if len(vezes) == 2:
                raise ConnectionError("rede caiu")
            return pago
        with self.assertRaises(ConnectionError):
            rodar(cai_na_segunda, diario=diario)
        self.assertAlmostEqual(diario.comprometido(), orc.custo_modelo(HAIKU, pago["usage"]) + 0.0003)


class TestTentativasSemUsage(unittest.TestCase):
    """Uma tentativa que falha pode ter sido cobrada e não diz quanto: entra na conta pelo pior caso."""

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        for alvo in (mock.patch.object(act, "CACHE_MENSAGENS", self.pasta / "mensagens"),
                     mock.patch.object(act.indexar_vetorial, "CACHE", self.pasta / "embeddings"),
                     mock.patch.object(act.reranquear, "CACHE_RERANK", self.pasta / "rerank"),
                     mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "falsa", "VOYAGE_API_KEY": "falsa"}),
                     mock.patch("time.sleep"), mock.patch("builtins.print")):
            alvo.start()
            self.addCleanup(alvo.stop)

    def rodar_com_api(self, *respostas, teto=act.TETO_REQUISICAO_US, diario=None):
        """O caminho real de chamar(), com a API trocada: exceção na lista é uma tentativa que falha."""
        rastreador = tracing.Rastreador(None)
        with mock.patch.object(act, "chamar_api", side_effect=respostas) as api:
            r = act.rodar(CASO, None, "teste", rastreador, diario or orc.TetoDiario(1.0), teto=teto)
        return r, api.call_count, rastreador.fechadas

    def test_modelo_a_tentativa_perdida_entra_pelo_pior_caso(self):
        final = resposta("end_turn")
        r, tentativas, etapas = self.rodar_com_api(TimeoutError("sem resposta"), final)
        chamada = next(e for e in etapas if e["tipo"] == "modelo")
        esperado = chamada["atributos"]["rota.pior_caso_usd"] + orc.custo_modelo(HAIKU, final["usage"])
        self.assertEqual((r["motivo"], tentativas), ("end_turn", 2))
        self.assertAlmostEqual(r["custo"], esperado, places=8)
        self.assertAlmostEqual(chamada["custo_usd"], esperado, places=8)

    def test_modelo_nao_repete_quando_outro_pior_caso_nao_cabe(self):
        r, tentativas, _ = self.rodar_com_api(*[TimeoutError("sem resposta")] * 4)
        self.assertEqual((r["motivo"], tentativas), ("teto_custo", 2))  # a política da 2.7 permitiria 4
        self.assertLessEqual(r["custo"], act.TETO_REQUISICAO_US)

    def test_modelo_erro_definitivo_fica_na_conta_do_dia(self):
        diario = orc.TetoDiario(1.0)
        with self.assertRaises(act.ErroAPI):
            self.rodar_com_api(act.ErroAPI(400, "corpo inválido"), diario=diario)
        self.assertGreater(diario.comprometido(), 0.002)

    def rodar_com_voyage(self, embeddings, reranks, teto=act.TETO_REQUISICAO_US, enchimento="", outras=()):
        """Uma busca pelo código real da 3.2, com as duas chamadas à Voyage trocadas. outras: mais buscas depois."""
        consulta = f"consulta {uuid.uuid4().hex}" + enchimento  # outra a cada vez: nenhum cache a tem
        certo = {"embedding": ([[0.1] * act.indexar_vetorial.DIMENSAO], 19),
                 "rerank": ([{"index": i, "relevance_score": 0.5} for i in range(20)], 4_000)}
        voyage = [mock.Mock(side_effect=[certo[nome] if isinstance(passo, str) else passo for passo in passos])
                  for nome, passos in (("embedding", embeddings), ("rerank", reranks))]
        pedidos = [("buscar_trechos", {"consulta": c, "k": 5}) for c in (consulta, *outras)]
        modelo = Roteiro(resposta("tool_use", *pedidos), resposta("end_turn"))
        rastreador = tracing.Rastreador(None)
        with mock.patch.object(act.indexar_vetorial, "chamar_api", act._pelo_teto(voyage[0])), \
                mock.patch.object(act.reranquear, "chamar_rerank", act._pelo_teto(voyage[1])):
            r = act.rodar(CASO, None, "teste", rastreador, orc.TetoDiario(1.0), teto=teto, chamar=modelo)
        modelos = sum(e.get("custo_usd", 0) for e in rastreador.fechadas if e["tipo"] == "modelo")
        return r, r["custo"] - modelos, orc.pior_busca(consulta), [v.call_count for v in voyage]

    def test_busca_que_falha_depois_da_rede_e_lancada(self):
        r, custo, pior, idas = self.rodar_com_voyage(["ok"], [ValueError("resposta sem pontuação")])
        self.assertEqual((r["motivo"], idas), ("end_turn", [1, 1]))  # o modelo recebe o erro e responde
        self.assertAlmostEqual(custo, pior, places=8)

    def test_erro_depois_de_a_voyage_responder_tambem_e_lancado(self):
        fora_da_lista = ([{"index": 99, "relevance_score": 0.5}], 4_000)
        r, custo, pior, idas = self.rodar_com_voyage(["ok"], [fora_da_lista])
        self.assertEqual((r["motivo"], idas), ("end_turn", [1, 1]))
        self.assertAlmostEqual(custo, pior, places=8)

    def test_busca_seguinte_nao_usa_a_reserva_que_a_anterior_gastou(self):
        cai = TimeoutError("sem resposta")
        with mock.patch.object(act, "tokens_do_rerank", cobranca_da_voyage):  # as duas buscas no preço máximo
            for decimos in range(46, 66):
                for falhas in (4, 5):
                    r, _, _, _ = self.rodar_com_voyage(["ok"], [cai] * falhas + ["ok"], teto=decimos / 10_000,
                                                       outras=[DO_CACHE])
                    self.assertLessEqual(r["custo"], decimos / 10_000, (decimos, falhas))

    def test_repeticao_recusada_encerra_mesmo_que_o_modelo_ainda_coubesse(self):
        r, _, _, idas = self.rodar_com_voyage(["ok"], [TimeoutError("sem resposta")] * 6, teto=0.012,
                                              enchimento="x" * 9_600)
        self.assertEqual((r["motivo"], idas), ("teto_custo", [1, 1]))

    def test_busca_que_repete_lanca_a_tentativa_perdida_e_a_que_deu_certo(self):
        r, custo, pior, idas = self.rodar_com_voyage(["ok"], [TimeoutError("sem resposta"), "ok"])
        real = orc.custo_rerank("rerank-3", 4_000) + orc.custo_embedding("voyage-4", act.TOKENS_POR_CONSULTA)
        self.assertEqual((r["motivo"], idas), ("end_turn", [1, 2]))
        self.assertAlmostEqual(custo, pior + real, places=8)

    def test_busca_para_de_repetir_no_teto(self):
        r, _, _, idas = self.rodar_com_voyage(["ok"], [TimeoutError("sem resposta")] * 6, teto=0.0045)
        self.assertEqual(r["motivo"], "teto_custo")
        self.assertLess(idas[1], 6)  # a política da 2.4 permitiria 6
        self.assertLessEqual(r["custo"], 0.0045)

    def test_nenhuma_combinacao_de_falhas_da_voyage_passa_do_teto(self):
        cai = TimeoutError("sem resposta")
        for teto in (0.003, 0.0045, 0.006, 0.01):
            for embeddings in (["ok"], [cai, "ok"], [cai] * 6):
                for reranks in (["ok"], [cai, cai, "ok"], [cai] * 6):
                    with self.subTest(teto=teto, embeddings=len(embeddings), reranks=len(reranks)):
                        r, _, _, _ = self.rodar_com_voyage(embeddings, reranks, teto=teto)
                        self.assertLessEqual(r["custo"], teto)

    def test_erro_de_entrada_nao_custa_nada(self):
        modelo = Roteiro(resposta("tool_use", ("buscar_trechos", {"consulta": "arrependimento", "k": 99})),
                         resposta("end_turn"))
        r = act.rodar(CASO, None, "teste", tracing.Rastreador(None), orc.TetoDiario(1.0), chamar=modelo)
        self.assertAlmostEqual(r["custo"], 2 * orc.custo_modelo(HAIKU, resposta("end_turn")["usage"]), places=8)


class TestTaskBudget(unittest.TestCase):
    def test_cabecalho_beta_so_vai_com_task_budget(self):
        enviados = []

        class Resposta:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self):
                return b"{}"

        def abrir(pedido, timeout):
            enviados.append((pedido.get_header("Anthropic-beta"), json.loads(pedido.data).get("output_config")))
            return Resposta()
        with mock.patch("urllib.request.urlopen", abrir):
            act.chamar_api(act.corpo_inicial(CASO), "chave-falsa")
            act.chamar_api(act.corpo_inicial(CASO, task_budget=20_000), "chave-falsa")
        self.assertEqual(enviados, [(None, None),
                                    ("task-budgets-2026-03-13", {"task_budget": {"type": "tokens", "total": 20_000}})])


if __name__ == "__main__":
    unittest.main()
