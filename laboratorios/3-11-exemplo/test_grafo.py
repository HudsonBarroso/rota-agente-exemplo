"""test_grafo.py: o que o grafo garante e o que a biblioteca esconde, sem rede e sem chave.

Rodar, da pasta do exemplo: python -m unittest test_grafo
As respostas vêm do cache da 3.4, de um modelo roteirizado ou de um servidor nesta máquina.
"""

import copy
import hashlib
import json
import operator
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Annotated, TypedDict
from unittest import mock

import ponte
import agente_com_teto as act
import comparar_grafo as cg
import ferramentas
import grafo
import grafo_mesma_chamada as g0
import modelo_gravado as mg
import orcamento as orc
import pausa
import servidor_local
import tracing
from confirmacao import PedidoInvalido
from langchain.tools import tool
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Command

ag = act.ag
CASO = {"id": "t01", "pergunta": "Comprei em 2026-12-03. Ainda posso desistir?", "data_hoje": "2026-12-12"}
HOJE = g0.hoje_de(CASO)
USO = {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
PRAZO = {"data_inicio": "2026-12-03", "dias": 7, "tipo": "arrependimento"}


def pedido(n, nome="contar_prazo", entrada=PRAZO):
    return {"type": "tool_use", "id": f"toolu_{n}", "name": nome, "input": entrada}


def resposta(*blocos, parada="tool_use", uso=USO):
    """Uma resposta no formato da API."""
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": act.HAIKU, "content": list(blocos),
            "stop_reason": parada, "stop_sequence": None, "usage": uso}


FINAL = resposta({"type": "text", "text": "O prazo venceu."}, parada="end_turn")


def do_cache_da_3_4(corpo, rodada=1):
    """O que o servidor local responde: a gravação da 3.4 para este corpo exato, ou 400."""
    texto = json.dumps(corpo, ensure_ascii=False, sort_keys=True)
    nome = hashlib.sha256(texto.encode("utf-8")).hexdigest() + (f"-{rodada}" if rodada > 1 else "")
    arquivo = ponte.ligacao.DA_3_4 / "cache" / "mensagens" / act.HAIKU / f"{nome}.json"
    if not arquivo.exists():
        return 400, {"type": "error", "error": {"type": "invalid_request_error", "message": "corpo diferente"}}
    return 200, json.loads(arquivo.read_text(encoding="utf-8"))["resposta"]


def nos_dois(roteiro, teto=act.TETO_REQUISICAO_US, relogio=None):
    """O mesmo roteiro de respostas no laço da 3.5 e no grafo. Devolve os dois resultados e as reservas de cada um."""
    saidas = []
    for versao in ("mao", "grafo"):
        reservas, tempo = [], iter(relogio) if relogio else None

        def chamar(_pedido, _serie, _contas, pior, reservas=reservas):
            reservas.append(round(pior, 9))
            r = roteiro(len(reservas))
            return r if versao == "mao" else pausa.como_mensagem(r)

        argumentos = {"teto": teto, "chamar": chamar, "relogio": (lambda: next(tempo)) if relogio else (lambda: 0.0)}
        rastreador, diario = tracing.Rastreador(None), orc.TetoDiario(1)
        rodar = act.rodar if versao == "mao" else grafo.rodar
        r = rodar(CASO, HOJE, "t", rastreador, diario, **argumentos)
        etapas = [(e["nome"], e["status"], e.get("custo_usd"), e.get("entrada"), e.get("saida")) for e in rastreador.fechadas]
        saidas.append({"motivo": r["motivo"], "resposta": r["resposta"], "custo": round(r["custo"], 9), "reservas": reservas,
                       "etapas": etapas, "diario": round(diario.comprometido(), 9)})
    return saidas


class TestPortaoG0(unittest.TestCase):
    def test_as_39_execucoes_saem_iguais_as_do_laco(self):
        linhas = g0.portao()
        self.assertEqual(len(linhas), 39)
        self.assertEqual([linha for linha in linhas if linha["difere"]], [])
        gravado = json.loads(g0.RESULTADO.read_text(encoding="utf-8"))
        self.assertEqual((gravado["iguais"], gravado["total"], gravado["execucoes"]), (39, 39, linhas))

    def test_o_portao_acusa_um_grafo_com_defeito(self):
        def sem_o_ultimo_passo(*args):
            r = g0.rodar(*args)
            return {**r, "passos": r["passos"][:-1]}

        with mock.patch.object(g0, "casos", return_value=g0.casos("dev")[:1]):
            self.assertTrue(all("passos" in linha["difere"] for linha in g0.portao(sem_o_ultimo_passo)))


class TestRedeFechada(unittest.TestCase):
    def test_falta_no_cache_do_modelo_levanta(self):
        caso = {**CASO, "pergunta": "pergunta que nunca foi feita"}
        with self.assertRaises(ponte.FaltaNoCache):
            g0.rodar(caso, HOJE, 1)
        with self.assertRaises(ponte.FaltaNoCache):
            grafo.rodar(caso, HOJE, "t", tracing.Rastreador(None), orc.TetoDiario(1), mg.ModeloGravado())
        with self.assertRaises(ponte.FaltaNoCache):
            act.rodar(caso, HOJE, "t", tracing.Rastreador(None), orc.TetoDiario(1))

    def test_falta_no_cache_da_busca_levanta_em_vez_de_virar_erro_de_ferramenta(self):
        nova = pedido(1, "buscar_trechos", {"consulta": "consulta que nunca foi feita", "k": 5})
        with self.assertRaises(ponte.FaltaNoCache):
            ag.executar(nova, HOJE)
        with self.assertRaises(ponte.FaltaNoCache):  # e atravessa o LangGraph
            grafo.rodar(CASO, HOJE, "t", tracing.Rastreador(None), orc.TetoDiario(1),
                        lambda *_: pausa.como_mensagem(resposta(nova)))

    def test_nenhuma_biblioteca_sai_desta_maquina(self):
        vivo = mg.chat("chave-de-mentira")  # o endereço de verdade
        with self.assertRaises(ponte.FaltaNoCache):
            vivo.invoke("oi")


class TestMesmosTetos(unittest.TestCase):
    """O mesmo roteiro no laço da 3.5 e no grafo: motivo, custo, reservas, trace e teto do dia iguais."""

    def iguais(self, motivo, chamadas, *args, **kwargs):
        mao, no_grafo = nos_dois(*args, **kwargs)
        self.assertEqual(mao, no_grafo)
        self.assertEqual((no_grafo["motivo"], len(no_grafo["reservas"])), (motivo, chamadas))

    def test_fim_normal(self):
        self.iguais("end_turn", 2, lambda n: resposta(pedido(n)) if n == 1 else FINAL)

    def test_teto_de_chamadas(self):
        self.iguais("teto_iteracoes", act.MAX_ITERACOES, lambda n: resposta(pedido(n)))

    def test_teto_de_tokens(self):
        grande = {**USO, "input_tokens": 0, "cache_read_input_tokens": 23_000}
        self.iguais("teto_tokens", 2, lambda n: resposta(pedido(n), uso=grande), teto=1)

    def test_teto_de_tempo(self):
        self.iguais("teto_tempo", 1, lambda n: resposta(pedido(n)), relogio=[0, 1, act.MAX_SEGUNDOS + 1])

    def test_teto_de_custo_antes_da_primeira_chamada(self):
        self.iguais("teto_custo", 0, lambda n: FINAL, teto=0.0001)

    def test_teto_de_custo_antes_de_executar_as_buscas(self):
        buscas = [pedido(i, "buscar_trechos", {"consulta": "x" * 100, "k": 5}) for i in range(6)]
        self.iguais("teto_custo", 1, lambda n: resposta(*buscas))

    def test_resposta_cortada_nao_executa_a_ferramenta(self):
        self.iguais("max_tokens", 1, lambda n: resposta(pedido(n), parada="max_tokens"))

    def test_recusa_do_modelo(self):
        self.iguais("refusal", 1, lambda n: resposta(parada="refusal"))

    def test_erro_de_ferramenta_volta_ao_modelo_com_status_error(self):
        errado = pedido(1, entrada={**PRAZO, "dias": 8})
        self.iguais("end_turn", 2, lambda n: resposta(errado) if n == 1 else FINAL)
        vistas = []

        def chamar(mensagens, *_):
            vistas.append(mensagens)
            return pausa.como_mensagem(resposta(errado) if len(vistas) == 1 else FINAL)

        r = grafo.rodar(CASO, HOJE, "t", tracing.Rastreador(None), orc.TetoDiario(1), chamar)
        self.assertEqual((vistas[1][-1].type, vistas[1][-1].status, r["passos"][0]["is_error"]), ("tool", "error", True))

    def test_teto_do_dia_recusa_antes_da_primeira_chamada(self):
        r = grafo.rodar(CASO, HOJE, "t", tracing.Rastreador(None), orc.TetoDiario(0.001), lambda *_: self.fail("chamou"))
        self.assertEqual(r["motivo"], "teto_diario")


class TestCorpoDaChamada(unittest.TestCase):
    def test_o_chat_anthropic_envia_o_corpo_do_laco_nas_39_execucoes(self):
        """O servidor acha a resposta pela impressão do corpo inteiro, como o cache da 3.4: um campo diferente dá 400.

        A impressão ordena as chaves; a ordem em que saem, que pode pesar no cache de prompt, é conferida à parte.
        """
        rodada = [1]

        total, primeira_igual, ordem_de_dentro = 0, 0, 0
        with servidor_local.servir(lambda corpo: do_cache_da_3_4(corpo, rodada[0])) as (endereco, recebidos):
            vivo = mg.chat("chave-de-mentira", endereco)
            for rodada[0] in (1, 2, 3):
                for caso in g0.casos("dev"):
                    recebidos.clear()
                    corpos = []

                    def anotar(corpo, rodada_, corpos=corpos):
                        corpos.append(copy.deepcopy(corpo))
                        return ag.chamar(corpo, rodada_)

                    mao = g0.rodar(caso, g0.hoje_de(caso), rodada[0], chamar=anotar)
                    r = grafo.rodar(caso, g0.hoje_de(caso), "t", tracing.Rastreador(None), orc.TetoDiario(1),
                                    lambda m, _s, contas, pior: mg.chamar_com_retry(vivo, m, contas, pior)[0])
                    with self.subTest(caso=caso["id"], rodada=rodada[0]):
                        self.assertEqual(recebidos, corpos)
                        for campo in ("motivo", "resposta", "passos", "usos"):
                            self.assertEqual(r[campo], mao[campo], campo)
                    total += len(recebidos)
                    primeira_igual += all(json.dumps(recebidos[0][c]) == json.dumps(corpos[0][c])
                                          for c in ("tools", "system", "messages"))
                    ordem_de_dentro += sum(self.sem_ordem_dos_campos(a) == self.sem_ordem_dos_campos(b)
                                           for a, b in zip(recebidos, corpos))
        # 96 corpos com o mesmo conteúdo. Dentro de tools, system e messages, a primeira chamada tem até a mesma ordem
        # de chaves; da segunda em diante muda só a ordem dos campos de cada bloco, não a de dentro de input.
        self.assertEqual((total, primeira_igual, ordem_de_dentro), (96, 39, 96))

    @staticmethod
    def sem_ordem_dos_campos(corpo):
        """O corpo como texto, com os campos de cada bloco em ordem alfabética e o resto na ordem em que saiu."""
        mensagens = [{"role": m["role"], "content": m["content"] if isinstance(m["content"], str) else
                      [dict(sorted(b.items())) for b in m["content"]]} for m in corpo["messages"]]
        return json.dumps([corpo["tools"], corpo["system"], mensagens])


class TestModeloGravado(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)

    def test_grava_uma_vez_e_rele_a_mesma_mensagem_sem_modelo(self):
        mensagens, contas = grafo.estado_inicial(CASO)["messages"], orc.OrcamentoRequisicao(1)
        with servidor_local.servir(lambda _: (200, resposta(pedido(1)))) as (endereco, recebidos):
            primeira = mg.ModeloGravado(mg.chat("x", endereco), self.pasta)(mensagens, "s-1", contas, 0.001)
            relida = mg.ModeloGravado(None, self.pasta)(mensagens, "s-1", contas, 0.001)
        self.assertEqual((primeira, len(recebidos)), (relida, 1))
        with self.assertRaises(ponte.FaltaNoCache):
            mg.ModeloGravado(None, self.pasta)(mensagens, "s-2", contas, 0.001)

    def test_nova_tentativa_passa_pelo_orcamento(self):
        erro = (529, {"type": "error", "error": {"type": "overloaded_error", "message": "cheio"}})
        mensagens = grafo.estado_inicial(CASO)["messages"]
        with mock.patch.object(act.time, "sleep"), servidor_local.servir(lambda _: erro) as (endereco, recebidos):
            contas = orc.OrcamentoRequisicao(0.005)
            with self.assertRaises(act.TetoNaRepeticao):
                mg.chamar_com_retry(mg.chat("x", endereco), mensagens, contas, 0.002)
        self.assertEqual((len(recebidos), contas.gasto), (2, 0.004))

    def test_erro_do_pedido_nao_se_repete(self):
        erro = (400, {"type": "error", "error": {"type": "invalid_request_error", "message": "ruim"}})
        with servidor_local.servir(lambda _: erro) as (endereco, recebidos), self.assertRaises(Exception):
            mg.chamar_com_retry(mg.chat("x", endereco), grafo.estado_inicial(CASO)["messages"], orc.OrcamentoRequisicao(1), 0.001)
        self.assertEqual(len(recebidos), 1)


class Contagem(TypedDict):
    voltas: Annotated[int, operator.add]


@tool
def quebra(x: int) -> str:
    """Levanta uma exceção."""
    raise RuntimeError("caiu")


def tool_node(ferramentas_, *chamadas):
    grafo_ = StateGraph(MessagesState)
    grafo_.add_node("tools", ToolNode(ferramentas_))
    grafo_.add_edge(START, "tools")
    return grafo_.compile().invoke({"messages": [AIMessage("", tool_calls=[
        {"name": n, "args": a, "id": f"id{i}", "type": "tool_call"} for i, (n, a) in enumerate(chamadas)])]})["messages"][1:]


class TestOQueABibliotecaEsconde(unittest.TestCase):
    """Os oito pontos do plano, um teste para cada."""

    def test_1_o_limite_padrao_e_de_10007_passos_e_cada_volta_gasta_dois(self):
        voltas = []
        g = StateGraph(Contagem)
        g.add_node("modelo", lambda e: voltas.append(1) or {"voltas": 1})
        g.add_node("ferramentas", lambda e: {"voltas": 0})
        g.add_edge(START, "modelo")
        g.add_edge("modelo", "ferramentas")
        g.add_edge("ferramentas", "modelo")
        with self.assertRaisesRegex(GraphRecursionError, "10007"):
            g.compile().invoke({"voltas": 0})
        self.assertEqual(len(voltas), 5004)  # 5.004 chamadas ao modelo, se fosse um de verdade
        voltas.clear()
        with self.assertRaises(GraphRecursionError):
            g.compile().invoke({"voltas": 0}, {"recursion_limit": 6})
        self.assertEqual(len(voltas), 3)

    def test_2_o_tools_condition_ignora_a_resposta_cortada(self):
        cortada = pausa.como_mensagem(resposta(pedido(1), parada="max_tokens"))
        self.assertEqual(tools_condition({"messages": [cortada]}), "tools")

    def test_3_o_tool_node_so_devolve_ao_modelo_o_erro_de_argumentos(self):
        [mensagem] = tool_node([quebra], ("quebra", {"x": "não é número"}))
        self.assertEqual(mensagem.status, "error")
        with self.assertRaisesRegex(RuntimeError, "caiu"):
            tool_node([quebra], ("quebra", {"x": 1}))

    def test_4_o_tool_node_executa_em_paralelo_e_o_no_da_aula_em_sequencia(self):
        encontro = threading.Barrier(2, timeout=10)

        @tool
        def esperar(x: int) -> str:
            """Só passa quando a outra chamada também chegou."""
            encontro.wait()
            return threading.current_thread().name

        a, b = tool_node([esperar], ("esperar", {"x": 1}), ("esperar", {"x": 2}))  # em sequência, o encontro falharia
        self.assertNotEqual(a.content, b.content)
        dentro, maximo = [], []

        def executar(p, _hoje):
            dentro.append(1)
            maximo.append(len(dentro))
            dentro.pop()
            return {"type": "tool_result", "tool_use_id": p["id"], "content": "ok", "is_error": False}

        respostas = iter([resposta(pedido(1), pedido(2), pedido(3)), FINAL])
        with mock.patch.object(ag, "executar", executar):
            r = grafo.rodar(CASO, HOJE, "t", tracing.Rastreador(None), orc.TetoDiario(1),
                            lambda *_: pausa.como_mensagem(next(respostas)))
        self.assertEqual((maximo, len(r["passos"])), ([1, 1, 1], 3))

    def test_5_o_chat_anthropic_repete_sozinho_duas_vezes(self):
        erro = (500, {"type": "error", "error": {"type": "api_error", "message": "caiu"}})
        for retries, esperados in (({}, 3), ({"max_retries": 0}, 1)):
            with servidor_local.servir(lambda _: erro) as (endereco, recebidos):
                with self.assertRaises(Exception):
                    ChatAnthropic(model=act.HAIKU, max_tokens=10, api_key="x", base_url=endereco, **retries).invoke("oi")
            self.assertEqual(len(recebidos), esperados)
        self.assertEqual(mg.chat("x").bound.max_retries, 0)

    def test_6_sem_max_tokens_vai_o_maximo_do_modelo(self):
        with servidor_local.servir(lambda _: (200, FINAL)) as (endereco, recebidos):
            ChatAnthropic(model=act.HAIKU, api_key="x", base_url=endereco).invoke("oi")
        self.assertEqual(recebidos[0]["max_tokens"], 128_000)

    def test_7_o_usage_metadata_ja_soma_o_cache(self):
        uso = {"input_tokens": 100, "output_tokens": 50, "cache_creation_input_tokens": 2000, "cache_read_input_tokens": 3000,
               "cache_creation": {"ephemeral_5m_input_tokens": 2000, "ephemeral_1h_input_tokens": 0}}
        with servidor_local.servir(lambda _: (200, {**FINAL, "usage": uso})) as (endereco, _):
            mensagem = mg.chat("x", endereco).invoke("oi")
        self.assertEqual(mensagem.usage_metadata["input_tokens"], 5100)
        detalhe = mensagem.usage_metadata["input_token_details"]
        self.assertEqual((detalhe["cache_creation"], detalhe["ephemeral_5m_input_tokens"]), (0, 2000))
        self.assertEqual(mg.uso_de(mensagem), uso)
        self.assertEqual(orc.custo_modelo(act.HAIKU, mg.uso_de(mensagem)), orc.custo_modelo(act.HAIKU, uso))

    def test_8_uma_variavel_de_ambiente_manda_a_conversa_para_o_langsmith(self):
        """Num processo à parte, com o endereço do LangSmith apontado para esta máquina."""
        codigo = ("from langchain_core.tracers.langchain import wait_for_all_tracers\n"
                  "from langgraph.graph import START, MessagesState, StateGraph\n"
                  "g = StateGraph(MessagesState)\n"
                  "g.add_node('n', lambda e: {'messages': [('ai', 'resposta')]})\n"
                  "g.add_edge(START, 'n')\n"
                  "g.compile().invoke({'messages': [('user', 'CPF de Fulana')]})\n"
                  "wait_for_all_tracers()\n")
        for ligado in ("true", "false"):
            with servidor_local.servir(lambda _: (200, {})) as (endereco, recebidos):
                ambiente = {**os.environ, "LANGSMITH_ENDPOINT": endereco, "LANGSMITH_API_KEY": "x", "LANGSMITH_TRACING": ligado}
                subprocess.run([sys.executable, "-c", codigo], env=ambiente, check=True, capture_output=True, timeout=120)
            self.assertEqual(bool(recebidos), ligado == "true")


class TestTracingDesligado(unittest.TestCase):
    def test_nenhuma_variavel_do_langsmith_esta_ligada(self):
        self.assertEqual(ponte.tracing_ligado(), [], "desligue antes de rodar: os casos falam de dado pessoal")

    def test_ligada_qualquer_uma_nada_roda(self):
        for nome in ponte.VARIAVEIS_DE_TRACING:
            with mock.patch.dict(os.environ, {nome: "true"}):
                for tentar in (lambda: g0.rodar(CASO, HOJE, 1), ponte.abrir_rede,
                               lambda: grafo.rodar(CASO, HOJE, "t", None, orc.TetoDiario(1), None)):
                    with self.assertRaisesRegex(SystemExit, nome):
                        tentar()
        self.assertFalse(ponte._rede["aberta"])


class TestPausa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.caso = next(c for c in g0.casos("dev") if c["id"] == "c02")
        cls.respostas = pausa.respostas_gravadas(cls.caso)

    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.livro = pausa.Livro(Path(temporaria.name) / "livro.sqlite")
        self.memoria = InMemorySaver()

    def atendimento(self, depois_da_escrita=lambda: None, chamar=None):
        return pausa.Atendimento(self.caso, self.memoria, self.livro, chamar or pausa.modelo_em_ordem(self.respostas),
                                 depois_da_escrita)

    def esperando(self, **kwargs):
        a = self.atendimento(**kwargs)
        a.pedir()
        return a, a.pendente()["impressao"]

    def test_para_antes_da_escrita_e_grava_uma_vez_depois_da_aprovacao(self):
        a, impressao = self.esperando()
        self.assertEqual((a.situacao(), self.livro.linhas()), ("esperando", []))
        r = a.decidir("Ana", True, impressao)
        self.assertEqual((a.situacao(), len(self.livro.linhas()), r["motivo"]), ("terminado", 1, "end_turn"))
        # Aprovada, a execução termina igual à que foi gravada sem pausa.
        sem_pausa = g0.rodar(self.caso, g0.hoje_de(self.caso), 1)
        self.assertEqual((r["passos"], grafo.resultado_de(r)["resposta"]), (sem_pausa["passos"], sem_pausa["resposta"]))

    def test_recusada_nada_e_gravado_e_o_modelo_fica_sabendo(self):
        a, impressao = self.esperando()
        r = a.decidir("Ana", False, impressao)
        self.assertEqual(self.livro.linhas(), [])
        self.assertEqual([m.status for m in r["messages"] if m.type == "tool" and m.name == grafo.ESCREVE], ["error"])

    def test_queda_depois_da_escrita_nao_duplica_e_a_decisao_nao_muda(self):
        class Queda(Exception):
            pass

        def cair():
            raise Queda

        a, impressao = self.esperando(depois_da_escrita=cair)
        with self.assertRaises(Queda):
            a.decidir("Ana", True, impressao)
        outro = self.atendimento()  # outro processo, mesma memória
        self.assertEqual((outro.situacao(), len(self.livro.linhas())), ("interrompido", 1))
        with self.assertRaises(PedidoInvalido):
            outro.decidir("Bia", False, impressao)
        outro.continuar()
        self.assertEqual((outro.situacao(), [p for _, p in self.livro.linhas()]), ("terminado", ["Ana"]))

    def test_a_biblioteca_guarda_o_primeiro_resume_e_ignora_o_segundo(self):
        """Por que decidir() confere antes: um valor inválido entregue à biblioteca trava a conversa."""
        a, impressao = self.esperando()
        certa = {"aprovado": True, "pessoa": "Ana", "impressao": impressao}
        for valor in ("sim", certa):
            with self.assertRaises(PedidoInvalido):
                a._invocar(Command(resume=valor))
        self.assertEqual(self.livro.linhas(), [])

    def test_decisao_sem_autor_sem_sim_ou_nao_ou_sobre_outro_texto(self):
        a, impressao = self.esperando()
        for pessoa, aprovado, lida in (("", True, impressao), ("Ana", "sim", impressao), ("Ana", True, "outra")):
            with self.assertRaises(PedidoInvalido):
                a.decidir(pessoa, aprovado, lida)
        self.assertEqual((a.situacao(), self.livro.linhas()), ("esperando", []))
        a.decidir("Ana", True, impressao)  # as tentativas inválidas não travaram nada

    def test_o_no_recomeca_do_inicio(self):
        entradas, original = [], grafo.pedidos_de

        def anotar(mensagem):
            if sys._getframe(1).f_code.co_name == "confirmar":
                entradas.append(1)
            return original(mensagem)

        with mock.patch.object(grafo, "pedidos_de", anotar):
            a, impressao = self.esperando()
            self.assertEqual(len(entradas), 1)
            a.decidir("Ana", True, impressao)
        self.assertEqual(len(entradas), 2)

    def test_leitura_e_escrita_no_mesmo_pedido_a_leitura_nao_roda_de_novo(self):
        escalar = pedido(2, grafo.ESCREVE, {"resumo": "r", "motivo": "m"})
        respostas = [pausa.como_mensagem(r) for r in (resposta(pedido(1), escalar), FINAL)]
        execucoes, original = [], ag.executar

        def executar(p, hoje):
            execucoes.append(p["name"])
            return original(p, hoje)

        with mock.patch.object(ag, "executar", executar):
            a, impressao = self.esperando(chamar=pausa.modelo_em_ordem(respostas))
            self.assertEqual(execucoes, ["contar_prazo"])
            r = a.decidir("Ana", True, impressao)
        self.assertEqual(execucoes, ["contar_prazo", grafo.ESCREVE])
        self.assertEqual({m.tool_call_id for m in r["messages"] if m.type == "tool"}, {"toolu_1", "toolu_2"})
        self.assertEqual(r["chamadas"], 2)  # os dois nós voltam juntos: uma chamada só

    def test_a_conta_continua_na_retomada(self):
        a, impressao = self.esperando()
        antes = a.grafo.get_state(a.config).values["gasto"]
        self.assertGreater(antes, 0)
        r = self.atendimento().decidir("Ana", True, impressao)
        self.assertAlmostEqual(r["gasto"], sum(orc.custo_modelo(act.HAIKU, u) for u in r["usos"])
                               + sum(act.custo_da_busca(p["entrada"]["consulta"])[0] for p in r["passos"] if p["nome"] == "buscar_trechos"))

    def test_em_processos_diferentes_com_queda_de_verdade(self):
        """pedir, aprovar com o processo morto logo após a escrita, continuar: três processos e uma linha gravada."""
        codigo = ("import sys, pathlib, pausa; pausa.PASTA = pathlib.Path(sys.argv.pop(1)); pausa.main()")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            def processo(*args):
                return subprocess.run([sys.executable, "-c", codigo, pasta, *args], cwd=ponte.AQUI, capture_output=True,
                                      text=True, encoding="utf-8", timeout=180, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            self.assertIn("situação: esperando; escalonamentos gravados: 0", processo("pedir", "c02").stdout)
            self.assertEqual(processo("aprovar", "c02", "Ana", "--cair").returncode, 3)
            fim = processo("continuar", "c02")
            self.assertIn("situação: terminado; escalonamentos gravados: 1", fim.stdout, fim.stderr)
            # O checkpoint é um arquivo com a conversa inteira.
            with SqliteSaver.from_conn_string(str(Path(pasta) / "memoria.sqlite")) as memoria:
                guardado = memoria.get({"configurable": {"thread_id": "caso-c02"}})["channel_values"]["messages"]
            self.assertIn(self.caso["pergunta"], guardado[1].content)


class TestResultadosGravados(unittest.TestCase):
    def test_as_tabelas_saem_do_cache_iguais_as_guardadas_e_o_registro_as_repete(self):
        saida = (ponte.AQUI / "saida-refazer-2026-12-28.txt").read_text(encoding="utf-8")
        self.assertEqual((len(cg.gravadas()), cg.refazer()), (128, 0))
        self.assertEqual(saida.split("\n", 1)[1].strip(), cg.tabelas().strip())
        registro = (ponte.AQUI / "registro.md").read_text(encoding="utf-8")
        for linha in saida.splitlines():
            if linha.startswith(("| ", "Regra:", "Gasto")):
                self.assertIn(linha, registro)

    def test_o_gasto_ficou_no_aprovado(self):
        gasto = json.loads(cg.GASTO.read_text(encoding="utf-8"))["aula-3-11"]
        self.assertLessEqual(gasto, cg.TETO_US)
        self.assertAlmostEqual(gasto, sum(e["custo_modelo"] + e["custo_busca"] for e in cg.gravadas().values()), places=6)


class TestComparacao(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        pasta = Path(temporaria.name)
        for nome, valor in (("RESULTADOS", pasta), ("JSONL", pasta / "e.jsonl"), ("GASTO", pasta / "g.json")):
            troca = mock.patch.object(cg, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    @staticmethod
    def execucao(etapa, sistema, caso, rodada, **mudancas):
        return {"conjunto": etapa, "sistema": sistema, "caso": caso, "rodada": rodada, "motivo": "end_turn",
                "entrada_por_chamada": [], "custo_modelo": 0.001, "custo_busca": 0.0, **mudancas}

    def test_o_gasto_para_no_teto_aprovado(self):
        """Uma API falsa que gasta quase o teto de cada requisição: a soma nunca passa de 0,25."""
        self.assertEqual(cg.TETO_US, 0.25)
        cofre, pagas = orc.TetoDiario(cg.TETO_US, cg.GASTO, dia=lambda: "aula-3-11"), []

        def cara(etapa, sistema, caso, rodada, cofre, *_):
            dia = cofre.abrir(act.TETO_REQUISICAO_US)
            if dia is None:
                raise SystemExit("teto")
            cofre.fechar(dia, act.TETO_REQUISICAO_US, 0.0059)
            pagas.append(1)
            return self.execucao(etapa, sistema, caso["id"], rodada)

        with self.assertRaisesRegex(SystemExit, "teto"), mock.patch("builtins.print"):
            cg.rodar_etapa("dev", {}, cofre, None, None, executar=cara)
        self.assertEqual(len(pagas), 42)
        self.assertLessEqual(cofre.comprometido(), 0.25)
        self.assertEqual(json.loads(cg.GASTO.read_text(encoding="utf-8"))["aula-3-11"], cofre.comprometido())

    def test_as_duas_versoes_param_quando_o_cofre_esta_cheio(self):
        cheio = orc.TetoDiario(0.001)
        for sistema in ("M2", "G1"):
            with self.assertRaisesRegex(SystemExit, "teto"):
                cg.executar("dev", sistema, CASO, 1, cheio, lambda *_: self.fail("chamou"), lambda: 0.0)

    def test_sem_a_opcao_pagar_a_rede_nao_abre(self):
        with mock.patch.object(ponte, "abrir_rede", side_effect=AssertionError), mock.patch("builtins.print"), \
                mock.patch.object(sys, "argv", ["comparar_grafo.py", "dev"]), mock.patch.object(sys, "stdout", mock.Mock()):
            cg.main()

    def test_a_ordem_das_etapas(self):
        with mock.patch.object(ponte, "abrir_rede", side_effect=AssertionError):
            for etapa in ("", "tudo", "dev", "verificacao", "regressao"):
                with self.assertRaises(SystemExit):
                    cg.pagar(etapa)
            feitas = {("piloto", s, "c02", 1): 1 for s in ("M2", "G1")}
            feitas |= {("dev", s, c["id"], r): 1 for s, c, r in cg.itens("dev")}
            cg.conferir_ordem("verificacao", feitas, False)
            with self.assertRaisesRegex(SystemExit, "uma vez"):
                cg.conferir_ordem("verificacao", {**feitas, ("verificacao", "G1", "c14", 1): 1}, False)

    def test_o_tamanho_e_a_alternancia_de_cada_etapa(self):
        self.assertEqual([len(list(cg.itens(e))) for e in cg.ETAPAS], [2, 78, 24, 24])
        primeiros = [s for s, _, _ in list(cg.itens("dev"))[::2]]
        self.assertEqual((primeiros.count("M2"), primeiros.count("G1")), (20, 19))

    def test_o_g1_e_o_m2_gravam_os_mesmos_numeros_com_as_mesmas_respostas(self):
        """O caminho inteiro da medição, com as respostas da 3.4 no lugar da API."""
        caso = next(c for c in g0.casos("dev") if c["id"] == "c02")
        em_ordem = pausa.modelo_em_ordem(pausa.respostas_gravadas(caso))
        with mock.patch.object(act, "CACHE_MENSAGENS", cg.RESULTADOS / "vazio"), \
                mock.patch.object(act, "chamar_com_retry", lambda corpo, contas, pior: (ag.chamar(corpo, 1)[0], 0.1, 1)):
            m2 = cg.executar("dev", "M2", caso, 1, orc.TetoDiario(1), None, lambda: 0.0)
        g1 = cg.executar("dev", "G1", caso, 1, orc.TetoDiario(1), em_ordem, lambda: 0.0)
        for campo in m2.keys() - {"sistema", "ms_modelo", "ms_fora"}:
            self.assertEqual(m2[campo], g1[campo], campo)
        gravada = g0.gravadas_na_3_6()["dev", "v1", "c02", 1]
        for campo in ("motivo", "resposta", "passos", "chamadas", "entrada", "saida", "custo_modelo", "custo_busca"):
            self.assertEqual(g1[campo], gravada[campo], campo)

    def test_o_caminho_pago_inteiro_com_a_api_de_mentira(self):
        """--pagar piloto do começo ao fim: grava, soma o gasto, fecha a rede, não paga de novo e se refaz do cache.

        A trava de conexão volta a fechar logo depois de abrir_rede(): só esta máquina atende.
        """
        chat, gravado = mg.chat, mg.ModeloGravado
        with servidor_local.servir(do_cache_da_3_4) as (endereco, recebidos), mock.patch("builtins.print"), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "de-mentira", "VOYAGE_API_KEY": "de-mentira"}), \
                mock.patch.object(ponte, "carregar_chaves", lambda: ponte._rede.update(aberta=False)), \
                mock.patch.object(act, "chamar_api", lambda corpo, _: do_cache_da_3_4(corpo)[1]), \
                mock.patch.object(act, "CACHE_MENSAGENS", cg.RESULTADOS / "mensagens"), \
                mock.patch.object(mg, "chat", lambda chave: chat(chave, endereco)), \
                mock.patch.object(mg, "ModeloGravado", lambda vivo=None: gravado(vivo, cg.RESULTADOS / "aimessages")):
            cg.pagar("piloto")
            chamadas = len(recebidos)
            self.assertIs(act.chamar_com_retry, ponte._sem_rede)
            m2, g1 = cg.gravadas().values()
            self.assertEqual((m2["sistema"], g1["sistema"], chamadas), ("M2", "G1", g1["chamadas"]))
            for campo in (*cg.A_CONFERIR, "entrada_por_chamada", "custo_modelo", "custo_busca"):
                self.assertEqual(m2[campo], g1[campo], campo)
            gasto = json.loads(cg.GASTO.read_text(encoding="utf-8"))["aula-3-11"]
            self.assertAlmostEqual(gasto, sum(e["custo_modelo"] + e["custo_busca"] for e in (m2, g1)), places=8)
            cg.pagar("piloto")
            self.assertEqual((len(recebidos), len(cg.gravadas())), (chamadas, 2))
            self.assertEqual(cg.refazer(), 0)
            self.assertEqual(len(recebidos), chamadas)

    def test_a_regra(self):
        def versao(acertos, custo=0.001):
            return [{"caso": c, "acerto": i < n, "custo": custo} for c, n in acertos.items() for i in range(3)]

        m2 = versao({"a": 3, "b": 3, "c": 3})
        self.assertTrue(cg.regra(m2, versao({"a": 2, "b": 2, "c": 2}))["nao_piorou"])
        self.assertFalse(cg.regra(m2, versao({"a": 1, "b": 3, "c": 3}))["nao_piorou"])
        self.assertFalse(cg.regra(m2, versao({"a": 2, "b": 2, "c": 1}))["nao_piorou"])
        self.assertTrue(cg.regra(m2, versao({"a": 3, "b": 3, "c": 3}, 0.0012))["investigar_custo"])

    def test_sem_medicao_o_relatorio_diz_x_e_nao_inventa(self):
        texto = cg.tabelas()
        self.assertIn("| Acerto | 35 de 39 | [X] | [X] |", texto)
        self.assertIn("Regra: [X], falta rodar.", texto)


if __name__ == "__main__":
    unittest.main()
