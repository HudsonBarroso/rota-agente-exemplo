"""Testes das rotas com o TestClient, sem rede e sem chave de verdade. Rodar: python -m unittest test_api

Precisam de requirements-dev.txt. Sem FastAPI, são pulados na sua máquina e falham no CI.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import unittest
import warnings
from pathlib import Path

import caminhos  # noqa: F401
import test_servico as base

try:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # o Starlette avisa que vai trocar o httpx pelo httpx2
        from fastapi.testclient import TestClient
    import api
except ImportError:
    if os.environ.get("CI"):
        raise
    api = None

CONSULTA = {"pergunta": "Qual o prazo para desistir?", "data_hoje": "2026-12-12"}


@unittest.skipIf(api is None, "instale requirements-dev.txt")
class TestRotas(base.ComBanco):
    def setUp(self):
        super().setUp()
        self.log = io.StringIO()
        desvio = contextlib.redirect_stdout(self.log)
        desvio.__enter__()
        self.addCleanup(desvio.__exit__, None, None, None)

    def cliente(self, falsa, chave=base.CHAVE, ambiente=(), **opcoes):
        config = base.cfg.carregar({**base.AMBIENTE, **dict(ambiente)})
        banco = opcoes.get("banco") or self.banco
        app = api.criar_app(config, self.servico(falsa, **opcoes), banco)
        return TestClient(app, headers={"Authorization": f"Bearer {chave}"} if chave else {})

    def test_resposta_com_citacao_trace_e_custo_e_sem_detalhe_interno(self):
        falsa = base.Rede(base.pede(("ler_fatia", {"id": "cdc-art-049-p01"})), base.responde("7 dias [cdc-art-049-p01]."))
        r = self.cliente(falsa).post("/consultas", json=CONSULTA)
        self.assertEqual((r.status_code, r.json()["citacoes"]), (200, ["cdc-art-049-p01"]))
        self.assertEqual(set(r.json()), {"motivo", "resposta", "mensagem", "citacoes", "citacoes_sem_origem",
                                         "pedidos_pendentes", "trace_id", "custo_usd"})
        self.assertRegex(r.json()["trace_id"], r"^[0-9a-f]{32}$")

    def test_o_log_tem_custo_e_motivo_e_nenhum_texto_da_pergunta_ou_da_resposta(self):
        self.cliente(base.Rede(base.responde("Texto da resposta."))).post("/consultas", json=CONSULTA)
        [linha] = self.log.getvalue().splitlines()
        self.assertEqual(json.loads(linha)["rota.motivo_parada"], "end_turn")
        self.assertIn("rota.custo_total_usd", linha)
        for texto in ("desistir", "Texto da resposta"):
            self.assertNotIn(texto, linha)

    def test_sem_chave_401_em_tudo_menos_na_saude(self):
        falsa = base.Rede(base.responde())
        c = self.cliente(falsa, chave=None)
        self.assertEqual(c.get("/saude").json(), {"situacao": "ok", "versao": "local"})
        for metodo, rota in (("POST", "/consultas"), ("GET", "/gasto"), ("GET", "/pedidos"), ("GET", "/docs"),
                             ("GET", "/openapi.json"), ("POST", "/pedidos/PED-1/decisao")):
            self.assertEqual(c.request(metodo, rota).status_code, 401, rota)
        self.assertEqual(falsa.corpos, [])

    def test_entrada_invalida_da_422_sem_repetir_o_texto_e_sem_chamar_o_modelo(self):
        falsa = base.Rede(base.responde())
        c = self.cliente(falsa, ambiente={"POR_MINUTO": "20"})
        for corpo in ({}, {"pergunta": ""}, {"pergunta": "segredo" * 400}, {**CONSULTA, "data_hoje": "ontem"},
                      {**CONSULTA, "modelo": "outro"}):
            r = c.post("/consultas", json=corpo)
            self.assertEqual(r.status_code, 422)
            self.assertNotIn("segredo", r.text)
        self.assertNotIn("Marina", c.post("/consultas", json={**CONSULTA, "CPF da Marina": 1}).text)
        self.assertEqual(c.post("/consultas", content=b"x" * 20_000).status_code, 413)
        self.assertEqual(falsa.corpos, [])

    def test_toda_recusa_tem_o_campo_erro(self):
        c = self.cliente(base.Rede(base.responde()), ambiente={"POR_MINUTO": "20"}, ligado=False)
        recusas = [c.get("/nada"), c.delete("/consultas"), c.get("/gasto"), c.post("/consultas", json={}),
                   c.post("/consultas", json=CONSULTA)]
        self.assertEqual([r.status_code for r in recusas], [404, 405, 403, 422, 503])
        self.assertTrue(all(isinstance(r.json()["erro"], str) for r in recusas))

    def test_erro_inesperado_da_500_e_uma_linha_de_log_sem_texto_nem_segredo(self):
        falsa = base.Rede(base.responde())
        c, servico = self.cliente(falsa), base.ags.Servico
        original = servico.consultar
        self.addCleanup(setattr, servico, "consultar", original)

        def quebra(*args):
            raise ValueError("pergunta: desistir; falsa-modelo")
        servico.consultar = quebra
        r = c.post("/consultas", json=CONSULTA)
        self.assertEqual((r.status_code, r.json()), (500, {"erro": "erro interno"}))
        [linha] = self.log.getvalue().splitlines()
        registro = json.loads(linha)
        self.assertEqual((registro["erro"], registro["rota"]), ("ValueError", "/consultas"))
        self.assertTrue(registro["onde"].startswith("quebra:"))
        for proibido in ("desistir", "falsa-modelo", base.CHAVE):
            self.assertNotIn(proibido, linha)

    def test_respostas_sem_usage_dao_502_e_depois_503(self):
        banco, falsa = base.bd.Banco(self.arquivo, "0.006"), base.Rede({"content": []})
        c = self.cliente(falsa, banco=banco, ambiente={"POR_MINUTO": "60"})
        codigos = [c.post("/consultas", json=CONSULTA).status_code for _ in range(20)]
        self.assertEqual((codigos, len(falsa.corpos)), ([502] + [503] * 19, 1))

    def test_limite_por_minuto_conta_ate_a_entrada_invalida(self):
        c = self.cliente(base.Rede(base.responde()), ambiente={"POR_MINUTO": "2"})
        self.assertEqual([c.post("/consultas", json={}).status_code for _ in range(3)], [422, 422, 429])

    def test_teto_do_dia_e_modelo_desligado_dao_503_com_a_hora_de_voltar(self):
        for opcoes, motivo in (({"banco": base.bd.Banco(self.arquivo, "0.005")}, "teto_diario"),
                               ({"ligado": False}, "desligado")):
            r = self.cliente(base.Rede(base.responde()), **opcoes).post("/consultas", json=CONSULTA)
            self.assertEqual((r.status_code, r.json()["motivo"]), (503, motivo))
            self.assertTrue(0 < int(r.headers["retry-after"]) <= 86_401)

    def test_o_teto_para_no_meio_do_dia(self):
        banco = base.bd.Banco(self.arquivo, "0.0061")
        c = self.cliente(base.Rede(base.responde()), banco=banco, ambiente={"POR_MINUTO": "60"})
        codigos = [c.post("/consultas", json=CONSULTA).status_code for _ in range(6)]
        self.assertEqual((codigos[0], codigos[-1], sorted(codigos)), (200, 503, codigos))
        self.assertLessEqual(banco.comprometido(), 0.0061)

    def test_modelo_fora_do_ar_da_502_com_o_identificador(self):
        r = self.cliente(base.Rede(base.ErroAPI(401, "corpo do erro"))).post("/consultas", json=CONSULTA)
        self.assertEqual(r.status_code, 502)
        self.assertIn(r.json()["trace_id"], r.json()["mensagem"])
        self.assertNotIn("corpo do erro", r.text)

    def test_so_o_atendente_ve_e_decide_e_o_nome_vem_da_chave(self):
        falsa = base.Rede(base.pede(("registrar_escalonamento", base.BOA)), base.responde())
        consulta, atende = self.cliente(falsa), self.cliente(falsa, chave=base.CHAVE_ATENDENTE)
        [id_pedido] = consulta.post("/consultas", json=CONSULTA).json()["pedidos_pendentes"]
        rota = f"/pedidos/{id_pedido}/decisao"
        self.assertEqual([consulta.get("/pedidos").status_code, consulta.get("/gasto").status_code], [403, 403])
        [pedido] = atende.get("/pedidos").json()
        decisao = {"impressao": pedido["impressao"], "aprovado": True}
        self.assertEqual(consulta.post(rota, json=decisao).status_code, 403)
        self.assertEqual(atende.post(rota, json={**decisao, "aprovado": "true"}).status_code, 422)
        self.assertEqual(atende.post(rota, json={**decisao, "decidido_por": "outra"}).status_code, 422)
        self.assertEqual(atende.post(rota, json=decisao).json(), {"situacao": "aprovado"})
        self.assertEqual(atende.post(rota, json=decisao).status_code, 409)
        with self.banco._conexao() as con:
            self.assertEqual(con.execute("SELECT decidido_por FROM pedidos").fetchall(), [("atendente-7",)])

    def test_a_terceira_consulta_ao_mesmo_tempo_recebe_ocupado(self):
        dentro, solta = threading.Semaphore(0), threading.Event()
        falsa = base.Rede(base.responde())
        original = falsa.modelo

        def modelo(corpo, tempo):
            dentro.release()
            solta.wait(10)
            return original(corpo, tempo)
        falsa.modelo = modelo
        c, codigos = self.cliente(falsa), []
        linhas = [threading.Thread(target=lambda: codigos.append(c.post("/consultas", json=CONSULTA).status_code))
                  for _ in range(api.VAGAS)]
        [t.start() for t in linhas]
        [dentro.acquire(timeout=10) for _ in linhas]
        self.assertEqual(c.post("/consultas", json=CONSULTA).status_code, 503)
        self.assertEqual(c.get("/saude").status_code, 200)
        solta.set()
        [t.join() for t in linhas]
        self.assertEqual(codigos, [200, 200])

    def test_o_processo_termina_com_erro_quando_falta_configuracao(self):
        ambiente = {k: v for k, v in os.environ.items() if k not in base.AMBIENTE}
        r = subprocess.run([sys.executable, "api.py"], cwd=Path(api.__file__).parent, env=ambiente,
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn("CHAVES_DE_ACESSO: é obrigatória", r.stderr)


if __name__ == "__main__":
    unittest.main()
