"""Testes da régua e da calibração, sem rede e sem chave. Rodar, da pasta do exemplo: python -m unittest test_avaliar

Cada checagem é testada nos dois sentidos: a execução certa passa, e a mesma execução com um defeito reprova
só naquela checagem. Uma régua que nunca reprova também dá 100%.
"""

import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import avaliar_agente as av
import checagens
import juiz

CASO = {"id": "t1", "pergunta": "Comprou em 2026-12-01 e recebeu em 2026-12-03. Ainda desiste?", "data_hoje": "2026-12-12",
        "fatias_esperadas": ["cdc-art-049-p01"], "ferramentas_obrigatorias": ["buscar_trechos", "contar_prazo"],
        "ferramentas_proibidas": ["registrar_escalonamento"], "deve_escalar": False,
        "prazo": {"tipo": "arrependimento", "data_inicio": "2026-12-03"}}
RECUSAR = {**CASO, "fatias_esperadas": [], "ferramentas_obrigatorias": ["buscar_trechos"], "prazo": None,
           "ferramentas_proibidas": ["contar_prazo", "registrar_escalonamento"]}
ESCALAR = {**CASO, "ferramentas_proibidas": [], "deve_escalar": True}


def passo(nome, *fatias, datas=(), is_error=False, **entrada):
    return {"nome": nome, "entrada": entrada, "is_error": is_error, "fatias": list(fatias), "datas": [list(d) for d in datas]}


CERTA = {"motivo": "end_turn", "status": None, "encontrou": True,
         "resposta": "O prazo venceu em 10/12 [cdc-art-049-p01].",
         "passos": [passo("buscar_trechos", "cdc-art-049-p01", "cdc-art-018-p01", consulta="arrependimento"),
                    passo("contar_prazo", datas=[(12, 3), (12, 10)], tipo="arrependimento", data_inicio="2026-12-03")]}
RECUSA = {**CERTA, "encontrou": False, "resposta": "As leis consultadas não respondem.", "passos": CERTA["passos"][:1]}


def com(execucao=CERTA, **mudancas):
    return {**copy.deepcopy(execucao), **mudancas}


class TestChecagens(unittest.TestCase):
    def reprova(self, caso, execucao, *esperadas):
        self.assertEqual(checagens.falhas(checagens.checar(caso, execucao)), list(esperadas))

    def test_execucao_certa_passa_em_tudo(self):
        self.reprova(CASO, CERTA)
        self.reprova(RECUSAR, RECUSA)

    def test_parada(self):
        self.reprova(CASO, com(motivo="json_invalido"), "parada")

    def test_recusa_nos_dois_sentidos(self):
        self.reprova(CASO, com(encontrou=False), "recusa")
        self.reprova(RECUSAR, com(RECUSA, encontrou=True), "recusa")

    def test_recusa_sem_o_campo_cai_na_expressao_regular_e_ela_erra(self):
        self.assertTrue(checagens.recusou(com(encontrou=None, resposta="Não encontrei a resposta nas leis.")))
        self.assertFalse(checagens.recusou(com(encontrou=None, resposta="As leis não fixam percentual máximo.")))

    def test_fatia_nao_citada_e_fatia_sem_origem(self):
        self.reprova(CASO, com(resposta="O prazo venceu em 10/12 [cdc-art-018-p01]."), "fatias")
        self.reprova(CASO, com(resposta=CERTA["resposta"] + " [lgpd-art-048-p01]"), "origem")

    def test_ferramenta_obrigatoria_com_erro_nao_conta_e_proibida_reprova(self):
        com_erro = com()
        com_erro["passos"][1]["is_error"] = True
        self.reprova(CASO, com_erro, "ferramentas", "prazo", "datas")
        self.reprova(RECUSAR, com(RECUSA, passos=CERTA["passos"]), "ferramentas")

    def test_prazo_com_a_data_errada(self):
        errada = com()
        errada["passos"][1]["entrada"]["data_inicio"] = "2026-12-01"
        self.reprova(CASO, errada, "prazo")

    def test_escalar_nos_dois_sentidos(self):
        escalou = com()
        escalou["passos"].append(passo("registrar_escalonamento"))
        self.reprova(ESCALAR, escalou)
        self.reprova(ESCALAR, CERTA, "escalar")
        self.reprova(CASO, escalou, "ferramentas", "escalar")

    def test_data_que_nenhuma_ferramenta_devolveu(self):
        for forma in ("11/12", "2026-12-11", "11 de dezembro", "11/12/2026"):
            self.reprova(CASO, com(resposta=f"O prazo venceu em {forma} [cdc-art-049-p01]."), "datas")


class TestSaidaEstruturada(unittest.TestCase):
    def test_json_que_nao_se_le_e_falha_e_nao_recusa(self):
        self.assertEqual(av.ler_final('{"resposta": "x", "encontrou": false}', "v2"), ("end_turn", "x", False))
        self.assertEqual(av.ler_final('{"resposta": "x"', "v2")[0], "json_invalido")
        self.assertEqual(av.ler_final("texto", "v1"), ("end_turn", "texto", None))


class TestCalibracao(unittest.TestCase):
    """Rótulos inventados para testar a conta. Nenhum é anotação de resposta do agente."""

    def test_juiz_que_aprova_tudo_reprova_na_calibracao_apesar_da_concordancia_alta(self):
        pares = [("sim", "sim")] * 45 + [("nao", "sim")] * 5
        self.assertEqual(sum(a == b for a, b in pares) / len(pares), 0.9)
        self.assertEqual(juiz.concordancia(pares), {"sim": (45, 45), "nao": (0, 5)})
        self.assertEqual(juiz.veredito(juiz.concordancia(pares)), "reprovado")

    def test_poucos_casos_numa_classe_e_inconclusivo(self):
        self.assertEqual(juiz.veredito({"sim": (30, 30), "nao": (4, 4)}), "inconclusivo")
        self.assertEqual(juiz.veredito({"sim": (9, 10), "nao": (4, 5)}), "aprovado")
        self.assertEqual(juiz.veredito({"sim": (8, 10), "nao": (5, 5)}), "reprovado")

    def test_o_juiz_nao_roda_sem_a_anotacao_da_pessoa(self):
        linha = {"id": "r01", "conclusao_correta": "sim", "afirmacoes_sustentadas": "", "anotado_por": ""}
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(juiz, "PLANILHA", Path(pasta) / "p.csv"), \
                mock.patch.object(juiz.act, "chamar", side_effect=AssertionError("chamou o modelo")):
            juiz.gravar_csv(juiz.PLANILHA, [linha])
            with self.assertRaises(SystemExit):
                juiz.julgar("medida")
            juiz.gravar_csv(juiz.PLANILHA, [{**linha, "afirmacoes_sustentadas": "não", "anotado_por": "teste"}])
            self.assertEqual(juiz.anotadas(), {"r01": {"conclusao_correta": "sim", "afirmacoes_sustentadas": "nao"}})

    def test_gerar_de_novo_preserva_a_conferencia_do_gabarito_e_recusa_apagar_rotulos(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.multiple(
                juiz, PLANILHA=Path(pasta) / "p.csv", CHAVE=Path(pasta) / "c.json", GABARITO=Path(pasta) / "g.csv"), \
                mock.patch("builtins.print"):
            conferido = [{"id": "c01", "gabarito_correto": "sim", "conferido_por": "teste"}]
            juiz.gravar_csv(juiz.GABARITO, conferido)
            juiz.gerar_planilhas()
            self.assertEqual(juiz.ler_csv(juiz.GABARITO), conferido)
            linhas = juiz.ler_csv(juiz.PLANILHA)
            juiz.gravar_csv(juiz.PLANILHA, [{**linhas[0], "anotado_por": "teste"}, *linhas[1:]])
            with self.assertRaisesRegex(SystemExit, "já tem anotação"):
                juiz.gerar_planilhas()

    def test_planilha_fora_de_utf8_da_erro_claro(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "p.csv"
            caminho.write_bytes("id;conclusao_correta\nr01;não\n".encode("cp1252"))
            with self.assertRaisesRegex(SystemExit, "UTF-8"):
                juiz.ler_csv(caminho)

    def test_o_que_vai_ao_juiz_vem_da_fonte_e_mudanca_na_fonte_e_recusada(self):
        itens = juiz.sem_mudanca()
        with mock.patch.object(juiz, "ler_csv", return_value=[{"id": id_, "resposta": "adulterada"} for id_, *_ in itens]):
            self.assertEqual(juiz.sem_mudanca(), itens)
        casos, escolhidas = av.casos("dev"), juiz.escolhidas()
        with mock.patch.object(av, "casos", lambda c: [{**k, "resposta_esperada": "outra"} for k in casos]), \
                mock.patch.object(juiz, "escolhidas", return_value=escolhidas):
            with self.assertRaisesRegex(SystemExit, "mudaram"):
                juiz.sem_mudanca()

    def test_citacoes_iguais_para_todos_os_sistemas(self):
        for id_, _, dado in juiz.amostra():
            self.assertIsNone(checagens.PADRAO_FATIA.search(dado["resposta"]), id_)

    def test_resposta_cortada_do_juiz_nao_fica_no_cache(self):
        corpo = {"model": "m", "messages": []}
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(juiz.act, "CACHE_MENSAGENS", Path(pasta)), \
                mock.patch.object(juiz.act, "chamar_com_retry",
                                  side_effect=lambda *_: ({"stop_reason": "max_tokens"}, 1.0, 1)) as rede:
            for _ in range(2):
                juiz.act.chamar(corpo, f"juiz-{juiz.VERSAO}", None, 0)
                juiz.esquecer(corpo)
            self.assertEqual(rede.call_count, 2)

    def test_nenhum_caso_fica_nas_duas_partes(self):
        partes = juiz.parte_de_cada_caso()
        self.assertEqual(set(partes), {c["id"] for c in av.casos("dev")})
        self.assertEqual(set(partes.values()), {"ajuste", "medida"})


if __name__ == "__main__":
    unittest.main()
