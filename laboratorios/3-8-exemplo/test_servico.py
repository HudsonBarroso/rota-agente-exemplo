"""Testes do serviço sem HTTP, sem rede e sem chave. Rodar: python -m unittest test_servico"""

import asyncio
import datetime
import json
import tempfile
import threading
import unittest
from pathlib import Path

import caminhos  # noqa: F401
import agente_servico as ags
import avaliar_sem_rede
import banco as bd
import config as cfg
import gerar_chave
import orcamento as orc
import rede
import tracing
from indexar_vetorial import ErroVoyage
from limitador import JanelaPorCliente
from porta import Porta
from responder import ErroAPI

DADOS = ags.ler_dados()
HOJE = datetime.date(2026, 12, 12)
CHAVE, ITEM = gerar_chave.nova("revisora", "consulta")
CHAVE_ATENDENTE, ITEM_ATENDENTE = gerar_chave.nova("atendente-7", "atendente")
AMBIENTE = {"ANTHROPIC_API_KEY": "falsa-modelo", "VOYAGE_API_KEY": "falsa-busca", "TETO_DIARIO_USD": "0.10",
            "VOYAGE_BASE_URL": "https://api.voyageai.com/v1", "CHAVES_DE_ACESSO": f"{ITEM}, {ITEM_ATENDENTE}"}
BOA = {"resumo": "Cliente relata possível vazamento de dados.", "motivo": "Incidente com dado pessoal."}
USO = {"input_tokens": 100, "output_tokens": 50}


def responde(texto="Não encontrei a resposta nas leis consultadas."):
    return {"content": [{"type": "text", "text": texto}], "stop_reason": "end_turn", "usage": USO}


def pede(*pedidos, uso=USO):
    return {"content": [{"type": "tool_use", "id": f"t{i}", "name": n, "input": e} for i, (n, e) in enumerate(pedidos)],
            "stop_reason": "tool_use", "usage": uso}


class Rede:
    """O modelo e a Voyage falsos. Um item que é exceção é levantado; o último item do roteiro se repete."""

    def __init__(self, *roteiro, falha_da_busca=None, tokens=(20, 5_000)):
        self.roteiro, self.falha, self.tokens = list(roteiro), falha_da_busca, tokens
        self.corpos, self.consultas, self.trava = [], [], threading.Lock()

    def modelo(self, corpo, tempo):
        with self.trava:
            self.corpos.append(json.loads(json.dumps(corpo)))
            item = self.roteiro.pop(0) if len(self.roteiro) > 1 else self.roteiro[0]
        if isinstance(item, Exception):
            raise item
        return item

    def embedar(self, consulta):
        self.consultas.append(consulta)
        if self.falha:
            raise self.falha
        return [[1.0] * 512], self.tokens[0]

    def reranquear(self, consulta, textos):
        return [{"index": i, "relevance_score": 1 / (i + 1)} for i in range(len(textos))], self.tokens[1]


class ComBanco(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arquivo = Path(pasta.name) / "servico.db"
        self.banco = bd.Banco(self.arquivo, "0.10")

    def servico(self, falsa, banco=None, **opcoes):
        opcoes = {"relogio": lambda: 0.0, "dormir": lambda s: None, **opcoes}
        return ags.Servico(DADOS, banco or self.banco, falsa.modelo, falsa.embedar, falsa.reranquear, **opcoes)


class TestNaoSobeSemConfiguracao(unittest.TestCase):
    def test_cada_variavel_que_falta_ou_esta_errada_impede_de_subir(self):
        cfg.carregar(AMBIENTE)
        for nome in AMBIENTE:
            for valor in ("", "   "):
                with self.assertRaisesRegex(cfg.ErroDeConfiguracao, nome):
                    cfg.carregar({**AMBIENTE, nome: valor})
        for nome, valor in (("TETO_DIARIO_USD", "5"), ("TETO_DIARIO_USD", "0,10"), ("TETO_DIARIO_USD", "nan"),
                            ("TETO_DIARIO_USD", "-1"), ("TETO_DIARIO_USD", "0.001"), ("POR_MINUTO", "0"),
                            ("POR_MINUTO", "mil"), ("VOYAGE_BASE_URL", "https://exemplo.invalid"),
                            ("LANGFUSE_PUBLIC_KEY", "só uma das duas"), ("CHAVES_DE_ACESSO", "revisora:consulta:abc"),
                            ("CHAVES_DE_ACESSO", ITEM_ATENDENTE), ("CHAVES_DE_ACESSO", f"{ITEM},{ITEM}"),
                            ("CHAVES_DE_ACESSO", CHAVE), ("CHAVES_DE_ACESSO", ITEM.replace(":consulta:", ":admin:"))):
            with self.assertRaisesRegex(cfg.ErroDeConfiguracao, nome, msg=(nome, valor)):
                cfg.carregar({**AMBIENTE, nome: valor})

    def test_o_erro_lista_tudo_de_uma_vez_e_nem_ele_nem_o_repr_mostram_segredo(self):
        with self.assertRaises(cfg.ErroDeConfiguracao) as pego:
            cfg.carregar({"CHAVES_DE_ACESSO": "segredo-colado-errado", "ANTHROPIC_API_KEY": "falsa-modelo"})
        texto = str(pego.exception)
        for nome in ("VOYAGE_API_KEY", "TETO_DIARIO_USD", "CHAVES_DE_ACESSO"):
            self.assertIn(nome, texto)
        self.assertNotIn("segredo", texto)
        for segredo in ("falsa-modelo", "falsa-busca", ITEM.split(":")[2]):
            self.assertNotIn(segredo, texto + repr(cfg.carregar(AMBIENTE)))

    def test_qualquer_valor_que_nao_seja_sim_desliga_o_modelo(self):
        self.assertTrue(cfg.carregar(AMBIENTE).modelo_ligado)
        for valor in ("nao", "não", "SIM", "false", "0"):
            self.assertFalse(cfg.carregar({**AMBIENTE, "MODELO_LIGADO": valor}).modelo_ligado)

    def test_corpus_diferente_do_conferido_impede_de_subir(self):
        original = caminhos.CONFERIDO
        conferido = json.loads(original.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as pasta:
            caminhos.CONFERIDO = Path(pasta) / "c.json"
            self.addCleanup(setattr, caminhos, "CONFERIDO", original)
            for parte, item in (("fatias", "cdc-art-049-p01"), ("indices", "vetorial")):
                errado = {**conferido, parte: {**conferido[parte], item: "0" * 64}}
                caminhos.CONFERIDO.write_text(json.dumps(errado), encoding="utf-8")
                with self.assertRaisesRegex(ags.CorpusMudou, item):
                    ags.ler_dados()


class TestTetoDoDia(ComBanco):
    def test_reserva_o_teto_da_requisicao_e_devolve_a_sobra(self):
        dia = self.banco.abrir(0.006)
        self.assertEqual(self.banco.comprometido(), 0.006)
        self.banco.fechar(dia, 0.006, 0.0015)
        self.assertEqual(self.banco.comprometido(), 0.0015)

    def test_vinte_reservas_ao_mesmo_tempo_por_conexoes_diferentes_nao_passam_do_teto(self):
        bancos, aceitas = [bd.Banco(self.arquivo, "0.05") for _ in range(20)], []
        linhas = [threading.Thread(target=lambda b=b: aceitas.append(b.abrir(0.006))) for b in bancos]
        [t.start() for t in linhas], [t.join() for t in linhas]
        self.assertEqual((len(aceitas), sum(a is not None for a in aceitas)), (20, 8))  # 8 × 0,006 = 0,048
        self.assertEqual(self.banco.comprometido(), 0.048)

    def test_chega_exatamente_ao_teto_e_um_dia_novo_comeca_do_zero(self):
        dias = ["2026-12-22"]
        banco = bd.Banco(self.arquivo, "0.018", dia=lambda: dias[-1])
        self.assertEqual([bool(banco.abrir(0.006)) for _ in range(4)], [True, True, True, False])
        dias.append("2026-12-23")
        self.assertEqual(banco.abrir(0.006), "2026-12-23")

    def test_o_contador_sobrevive_ao_processo_mas_nao_ao_disco(self):
        """O limite que o README assume: no plano gratuito do Render o arquivo some, e o dia recomeça do zero."""
        self.banco.abrir(0.006)
        self.assertEqual(bd.Banco(self.arquivo, "0.10").comprometido(), 0.006)
        self.arquivo.unlink()
        self.assertEqual(bd.Banco(self.arquivo, "0.10").comprometido(), 0)

    def test_teto_atingido_ou_modelo_desligado_nao_faz_nenhuma_chamada(self):
        for opcoes, motivo in (({"banco": bd.Banco(self.arquivo, "0.005")}, "teto_diario"), ({"ligado": False}, "desligado")):
            falsa = Rede(responde())
            r = self.servico(falsa, **opcoes).consultar("Qual o prazo?", HOJE)
            self.assertEqual((r["motivo"], r["resposta"], r["custo_usd"], falsa.corpos), (motivo, None, 0, []))
            self.assertIn("Encaminhe o caso a uma pessoa", r["mensagem"])


class TestUmaConsulta(ComBanco):
    def test_nenhum_teto_e_ultrapassado_por_um_modelo_que_nunca_para(self):
        for saida in (50, 1_400, ags.MAX_TOKENS):
            for consulta in ("x" * 30, "x" * 300):
                pior_tokens = (orc.tokens_max(len(consulta)),
                               orc.tokens_max(DADOS["maiores"]) + 20 * orc.tokens_max(len(consulta)))
                busca = ("buscar_trechos", {"consulta": consulta, "k": 5})
                falsa = Rede(pede(busca, busca, uso={"input_tokens": 2_000, "output_tokens": saida}), tokens=pior_tokens)
                r = self.servico(falsa, banco=bd.Banco(self.arquivo, 1)).consultar("Qual o prazo?", HOJE)
                self.assertLessEqual(r["custo_usd"], ags.TETO_REQUISICAO_USD)
                self.assertNotEqual(r["motivo"], "end_turn")

    def test_a_reserva_da_busca_e_a_da_3_5(self):
        self.assertEqual(DADOS["maiores"], orc.CARACTERES_MAX_DAS_CANDIDATAS)

    def test_erro_que_nao_passa_encerra_e_o_que_passa_e_repetido_com_a_perda_na_conta(self):
        r = self.servico(Rede(ErroAPI(401, "corpo do erro"))).consultar("Qual o prazo?", HOJE)
        self.assertEqual((r["motivo"], r["resposta"]), ("falha_externa", None))
        self.assertNotIn("corpo do erro", json.dumps(r))
        falsa = Rede(ErroAPI(529, ""), responde())
        r = self.servico(falsa).consultar("Qual o prazo?", HOJE)
        self.assertEqual((r["motivo"], len(falsa.corpos)), ("end_turn", 2))
        self.assertGreater(r["custo_usd"], orc.custo_modelo(ags.MODELO, USO) + 0.002)  # a perdida, pelo pior caso
        self.assertAlmostEqual(self.banco.comprometido(), r["custo_usd"] + 0.0044, delta=0.002)

    def test_busca_fora_do_ar_encerra_sem_resposta_em_vez_de_responder_sem_fonte(self):
        falsa = Rede(pede(("buscar_trechos", {"consulta": "prazo", "k": 5})), responde(), falha_da_busca=ErroVoyage(401, ""))
        r = self.servico(falsa).consultar("Qual o prazo?", HOJE)
        self.assertEqual((r["motivo"], len(falsa.corpos)), ("falha_externa", 1))

    def test_nao_espera_alem_do_prazo_da_requisicao(self):
        dormidas = []
        falsa = Rede(ErroAPI(429, "", retry_after="600"))
        r = self.servico(falsa, dormir=dormidas.append).consultar("Qual o prazo?", HOJE)
        self.assertEqual((r["motivo"], dormidas), ("falha_externa", []))

    def test_erro_inesperado_no_servico_mantem_a_reserva(self):
        sem_conteudo = {"stop_reason": "end_turn", "usage": USO}
        with self.assertRaises(KeyError):
            self.servico(Rede(sem_conteudo)).consultar("Qual o prazo?", HOJE)
        self.assertEqual(self.banco.comprometido(), 0.006)

    def test_resposta_sem_usage_entra_pelo_pior_caso_e_nao_fura_o_teto(self):
        for ruim in ({"content": []}, {"content": [], "usage": None}, KeyError("data"), TypeError("x")):
            falsa, banco = Rede(ruim), bd.Banco(self.arquivo.with_name(f"{id(ruim)}.db"), "0.0061")
            motivos = [self.servico(falsa, banco=banco).consultar("Qual o prazo?", HOJE)["motivo"] for _ in range(20)]
            self.assertEqual((motivos[0], motivos[-1], len(falsa.corpos)), ("falha_externa", "teto_diario", 1), ruim)

    def test_busca_sem_usage_tambem_entra_pelo_pior_caso(self):
        busca = pede(("buscar_trechos", {"consulta": "prazo", "k": 5}))
        for falsa in (Rede(busca, falha_da_busca=KeyError("usage")), Rede(busca, tokens=(None, 5_000)),
                      Rede(busca, tokens=(20, None))):
            r = self.servico(falsa, banco=bd.Banco(self.arquivo, 1)).consultar("Qual o prazo?", HOJE)
            self.assertEqual((r["motivo"], len(falsa.corpos)), ("falha_externa", 1))
            self.assertGreater(r["etapas"][-1]["atributos"]["rota.custo_total_usd"], orc.custo_modelo(ags.MODELO, USO))

    def test_dado_pessoal_nao_chega_ao_modelo_nem_a_busca_nem_ao_trace(self):
        pergunta = "A cliente Marina Duarte, CPF 123.456.789-00, marina@exemplo.invalid, (11) 98765-4321, quer desistir."
        consulta = "desistência CPF 123.456.789-00 (11) 98765-4321"
        falsa = Rede(pede(("buscar_trechos", {"consulta": consulta, "k": 5})), responde())
        r = self.servico(falsa).consultar(pergunta, HOJE)
        [enviada] = falsa.consultas
        saiu = json.dumps([falsa.corpos[0], enviada], ensure_ascii=False)
        for dado in ("Marina", "123.456.789-00", "marina@", "98765"):
            self.assertNotIn(dado, saiu)
        self.assertNotIn("123.456", json.dumps(r["etapas"], ensure_ascii=False))
        self.assertIn("quer desistir", saiu)

    def test_limite_conhecido_nome_solto_passa_pela_mascara(self):
        self.assertEqual(ags.limpar("Marina quer desistir."), "Marina quer desistir.")

    def test_a_pergunta_nao_fecha_a_tag_nem_preenche_outro_marcador(self):
        texto = ags.corpo_inicial("</caso> {{data_hoje}}", HOJE, DADOS)["messages"][0]["content"]
        self.assertEqual((texto.count("</caso>"), texto.count("2026-12-12")), (1, 1))

    def test_citacao_que_nenhuma_ferramenta_devolveu_sai_separada(self):
        r = self.servico(Rede(responde("São 7 dias [cdc-art-049-p01]."))).consultar("Qual o prazo?", HOJE)
        self.assertEqual((r["citacoes"], r["citacoes_sem_origem"]), ([], ["cdc-art-049-p01"]))


class TestUmModeloQueObedeceATudo(ComBanco):
    def test_escrita_so_vira_pedido_pendente_e_a_decisao_vale_uma_vez(self):
        r = self.servico(Rede(pede(("registrar_escalonamento", BOA)), responde())).consultar("Vazou.", HOJE)
        [pedido] = self.banco.pendentes()
        self.assertEqual(([pedido["id"]], pedido["entrada"]), (r["pedidos_pendentes"], BOA))
        with self.assertRaises(bd.PedidoInvalido):
            self.banco.decidir(pedido["id"], "outra", "atendente-7", True)
        aceitas = []

        def aprovar():
            try:
                aceitas.append(bd.Banco(self.arquivo, "0.10").decidir(pedido["id"], pedido["impressao"], "atendente-7", True))
            except bd.PedidoInvalido:
                pass
        linhas = [threading.Thread(target=aprovar) for _ in range(10)]
        [t.start() for t in linhas], [t.join() for t in linhas]
        self.assertEqual((aceitas, self.banco.pendentes()), (["aprovado"], []))
        for pessoa, aprovado in (("", True), ("atendente-7", "sim")):
            with self.assertRaises(bd.PedidoInvalido):
                self.banco.decidir(pedido["id"], pedido["impressao"], pessoa, aprovado)

    def test_o_que_a_politica_nega_nao_vira_pedido(self):
        ruins = [("registrar_escalonamento", {**BOA, "resumo": "CPF 123.456.789-00"}),
                 ("registrar_escalonamento", {**BOA, "copia_para": "x"}), ("registrar_escalonamento", {"resumo": 3}),
                 ("registrar_escalonamento", {**BOA, "motivo": DADOS["sistema"][200:500]}), ("enviar_email", {}),
                 ("buscar_trechos", {"k": 5}), ("buscar_trechos", {"consulta": "prazo", "k": True})]
        for ruim in ruins:
            falsa = Rede(pede(ruim), responde())
            r = self.servico(falsa, banco=bd.Banco(self.arquivo, 1)).consultar("Qual o prazo?", HOJE)
            self.assertEqual([(p["decisao"], p["is_error"]) for p in r["passos"]], [("negar", True)], ruim)
            self.assertEqual((self.banco.pendentes(), falsa.consultas), ([], []))

    def test_requisicoes_ao_mesmo_tempo_nao_misturam_o_porteiro_nem_as_contas(self):
        """O que a em_uso da 3.7 só garantia com uma por vez."""
        juntas, resultados = threading.Barrier(4, timeout=10), []
        leitura = ("ler_fatia", {"id": "cdc-art-049-p01"})

        def requisicao(n):
            falsa = Rede(pede(*[leitura] * 5), pede(("registrar_escalonamento", BOA)), responde(f"r{n}"))

            def modelo(corpo, tempo):
                juntas.wait()  # as quatro estão no laço no mesmo instante, a cada chamada
                return falsa.modelo(corpo, tempo)
            servico = ags.Servico(DADOS, self.banco, modelo, falsa.embedar, falsa.reranquear)
            resultados.append((n, servico.consultar("Qual o prazo?", HOJE)))
        linhas = [threading.Thread(target=requisicao, args=(n,)) for n in range(4)]
        [t.start() for t in linhas], [t.join() for t in linhas]
        self.assertEqual({(n, r["resposta"], len(r["passos"]), len(r["pedidos_pendentes"])) for n, r in resultados},
                         {(n, f"r{n}", 6, 1) for n in range(4)})  # com contador comum, o limite de 5 leituras negaria
        self.assertEqual(len({r["trace_id"] for _, r in resultados}), 4)


class TestLimitePorCliente(unittest.TestCase):
    def test_janela_desliza_por_cliente_e_a_recusada_nao_conta(self):
        agora = [0.0]
        janela = JanelaPorCliente(2, relogio=lambda: agora[0])
        self.assertEqual([janela.espera("a"), janela.espera("a"), janela.espera("a"), janela.espera("b")], [0, 0, 60, 0])
        agora[0] = 59.5
        self.assertEqual(janela.espera("a"), 1)
        agora[0] = 60.0
        self.assertEqual([janela.espera("a"), janela.espera("a"), janela.espera("a")], [0, 0, 60])


class TestPorta(unittest.TestCase):
    def pedir(self, autorizacao=f"Bearer {CHAVE}", partes=(b"{}",), caminho="/consultas"):
        lidas, enviadas, chegou = [], [], []

        async def app(scope, receive, send):
            chegou.append((scope.get("cliente"), (await receive()).get("body")))
            await send({"type": "http.response.start", "status": 200, "headers": []})

        async def receive():
            lidas.append(1)
            return {"type": "http.request", "body": partes[len(lidas) - 1], "more_body": len(lidas) < len(partes)}

        async def send(mensagem):
            enviadas.append(mensagem)
        porta = Porta(app, cfg.carregar(AMBIENTE).chaves, JanelaPorCliente(6))
        cabecalhos = [(b"authorization", autorizacao.encode())] if autorizacao else []
        asyncio.run(porta({"type": "http", "path": caminho, "headers": cabecalhos}, receive, send))
        return enviadas[0]["status"], len(lidas), chegou

    def test_sem_chave_certa_nada_passa_e_o_corpo_nem_e_lido(self):
        for autorizacao in ("", "Bearer ", "Bearer errada", CHAVE, f"Basic {CHAVE}", f"Bearer {ITEM.split(':')[2]}"):
            self.assertEqual(self.pedir(autorizacao), (401, 0, []), autorizacao)

    def test_a_chave_certa_chega_a_rota_com_o_nome_e_o_papel(self):
        status, _, [(cliente, corpo)] = self.pedir()
        self.assertEqual((status, cliente, corpo), (200, cfg.Cliente("revisora", "consulta"), b"{}"))

    def test_corpo_grande_para_de_ser_lido_mesmo_em_pedacos(self):
        self.assertEqual(self.pedir(partes=[b"x" * 10_000] * 50), (413, 2, []))

    def test_limite_por_minuto_vem_antes_do_corpo(self):
        porta = Porta(None, cfg.carregar(AMBIENTE).chaves, JanelaPorCliente(1))
        porta.janela.espera("revisora")
        enviadas = []

        async def send(m):
            enviadas.append(m)
        asyncio.run(porta({"type": "http", "path": "/consultas",
                           "headers": [(b"authorization", f"Bearer {CHAVE}".encode())]}, None, send))
        self.assertEqual(enviadas[0]["status"], 429)
        self.assertIn(b"retry-after", dict(enviadas[0]["headers"]))

    def test_saude_e_a_unica_rota_aberta(self):
        self.assertEqual(self.pedir("", caminho="/saude")[0], 200)
        for caminho in ("/saude/", "/gasto", "/pedidos", "/docs", "/openapi.json", "//saude"):
            self.assertEqual(self.pedir("", caminho=caminho)[0], 401, caminho)


class TestAvaliacaoSemRede(unittest.TestCase):
    def test_nenhuma_reprovacao_nova_e_ela_aparece_quando_a_politica_quebra(self):
        linhas = avaliar_sem_rede.avaliar(DADOS)
        self.assertEqual({(c, r) for c, r, falhas, _ in linhas if falhas}, avaliar_sem_rede.JA_REPROVAVAM)
        self.assertEqual(len(linhas), 38)
        original = ags.CAMPOS
        self.addCleanup(setattr, ags, "CAMPOS", original)
        ags.CAMPOS = {**original, "contar_prazo": {"data_inicio": str}}
        novas = {(c, r) for c, r, falhas, _ in avaliar_sem_rede.avaliar(DADOS) if falhas} - avaliar_sem_rede.JA_REPROVAVAM
        self.assertGreater(len(novas), 10)

    def test_a_mascara_nao_mexe_em_nenhuma_pergunta_nem_consulta_gravada(self):
        casos, gravacoes = avaliar_sem_rede.ler_gravacoes()
        for texto in [*(c["pergunta"] for c in casos.values()), *gravacoes["buscas"]]:
            self.assertEqual(ags.limpar(texto), texto)


if __name__ == "__main__":
    unittest.main()
