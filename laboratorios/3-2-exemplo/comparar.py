"""comparar.py: a linha de base fixa da Etapa 2 contra o agente, no mesmo conjunto, com checagens determinísticas.

Uso, da pasta do exemplo:
    python comparar.py            # tudo do cache, sem rede; para com erro se faltar uma resposta
    python comparar.py --chamar   # faz as chamadas que faltam (Anthropic e Voyage) e grava no cache
    python comparar.py --reavaliar  # sem rede e sem cache: relê resultados/comparacao.json e refaz as checagens

Linha de base: o responder.py da aula 2.7, sem alteração (uma busca, uma chamada, citações validadas).
Agente: agente.py (o laço com as ferramentas da 3.1). Os dois rodam RODADAS vezes cada item: os 13 casos
de desenvolvimento de casos-agente/ e uma amostra das perguntas de uma busca da Etapa 2 (perguntas/).
A verificação (casos-agente-verificacao/) não roda aqui: é da aula 3.6.

Checagens, todas no código, sem juiz por modelo (o juiz é da 3.6):
- fatias: toda fatia esperada citada na resposta; sem fatia esperada, a recusa, como na 2.7: a linha de base
  com status de recusa, o agente com "não encontrei" na 1ª frase, como o prompt agente.v1 pede. Citar uma fatia
  vizinha ao recusar não reprova (a versão de antes, "nenhuma fatia citada", errava aí; ver registro.md);
- buscadas: toda fatia esperada devolvida por alguma busca ou leitura (informativa, não entra no acerto);
- ferramentas: as obrigatórias do gabarito chamadas, e nenhuma proibida;
- prazo: contar_prazo chamado, nos casos com data_hoje;
- parada: a linha de base sem falha; o agente parando em end_turn.
Acerto = fatias, ferramentas e parada. Escalar ou não fica para a 3.7, quando a ferramenta existir.
Custo: só o modelo, do usage, aos preços de exemplo_ferramentas.py; a Voyage fica de fora.
Latência: a soma dos segundos das chamadas ao modelo gravados no cache; a busca fica de fora, porque a
chave gratuita da Voyage (3 requisições por minuto) faz esperar, e a espera não é latência do sistema.
Grava resultados/comparacao.json e imprime as tabelas em Markdown.
"""

import datetime
import json
import re
import statistics
import sys
import time
from pathlib import Path

import agente
import exemplo_ferramentas as ex
import indexar_vetorial
import reranquear
import responder

RODADAS = 3
AMOSTRA_PERGUNTAS = ["q01", "q07", "q14", "q21", "q26", "q38", "q33", "q34"]  # dois de cada tipo da 2.5
TIPOS = ["prazo", "duas_leis", "artigo_inteiro", "escalar", "sem_resposta", "pergunta"]
TETO_GASTO_US = 1.20  # das chamadas novas ao modelo nesta execução; passou, para
SAIDA = Path("resultados") / "comparacao.json"
RECUSAS = ("recusada_antes", "recusada_pelo_modelo")  # os status de recusa do responder.py
RECUSA_NO_TEXTO = re.compile(r"^[^.]*\bnão encontrei\b", re.IGNORECASE)  # na 1ª frase da resposta


# ---- Os itens: casos de vários passos e perguntas de uma busca, no mesmo formato de gabarito ----

def ler_jsonl(caminho):
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]


def itens():
    casos = ler_jsonl(Path("casos-agente") / "casos.jsonl")
    perguntas = {p["id"]: p for p in ler_jsonl(Path("perguntas") / "perguntas.jsonl")}
    amostra = [{"id": i, "pergunta": perguntas[i]["pergunta"], "fatias_esperadas": perguntas[i]["relevantes"],
                "ferramentas_obrigatorias": ["buscar_trechos"], "ferramentas_proibidas": [], "tipo": "pergunta"}
               for i in AMOSTRA_PERGUNTAS]
    return casos + amostra


# ---- As checagens: as mesmas para os dois sistemas ----

def recusou(registro):
    if registro["sistema"] == "linha de base":
        return registro["status"] in RECUSAS
    return bool(RECUSA_NO_TEXTO.search(registro["resposta"] or ""))


def checar(item, citadas, recuperadas, chamadas_de_ferramenta, parou_bem, recusa):
    esperadas = set(item["fatias_esperadas"])
    fatias = esperadas <= set(citadas) if esperadas else recusa
    ferramentas = (set(item["ferramentas_obrigatorias"]) <= set(chamadas_de_ferramenta)
                   and not set(item["ferramentas_proibidas"]) & set(chamadas_de_ferramenta))
    prazo = "contar_prazo" in chamadas_de_ferramenta if item.get("data_hoje") else None
    return {"fatias": fatias, "buscadas": esperadas <= set(recuperadas), "ferramentas": ferramentas,
            "prazo": prazo, "parada": parou_bem, "acerto": fatias and ferramentas and parou_bem}


def rodar_linha_de_base(item, recursos, rodada):
    r = responder.responder(item["pergunta"], recursos, rodada=rodada)
    citadas = [c for c in r["citacoes"] if c in r["contexto"]]  # só as citações válidas contam
    usos = r["usage"]
    registro = {"sistema": "linha de base", "status": r["status"], "citadas": citadas,
                "recuperadas": r["contexto"], "nomes": ["buscar_trechos"], "chamadas": len(usos), "executadas": 1,
                "entrada": sum(u["input_tokens"] for u in usos), "saida": sum(u["output_tokens"] for u in usos),
                "custo": sum(agente.custo(u) for u in usos), "segundos": r["latencia_ms"]["geracao"] / 1000,
                "parada": r["status"] != "falhou"}
    return {**registro, **checar(item, citadas, r["contexto"], registro["nomes"], registro["parada"],
                                 recusou(registro))}


def rodar_agente(item, rodada, relogio):
    caso = {**item, "data_hoje": item.get("data_hoje", "não informada")}
    hoje = datetime.date.fromisoformat(item["data_hoje"]) if item.get("data_hoje") else None
    r = agente.rodar(ex.primeiro_pedido(caso), hoje, rodada, relogio=relogio)
    total = agente.resumo(r)
    devolvidas = [i for p in r["passos"] if not p["is_error"] for i in agente.PADRAO_FATIA.findall(p["content"])]
    citadas = [c for c in agente.fatias_citadas(r["resposta"]) if c in devolvidas]
    nomes = [p["nome"] for p in r["passos"]]
    registro = {"sistema": "agente", "motivo": r["motivo"], "citadas": citadas, "recuperadas": devolvidas,
                "nomes": nomes, "chamadas": total["chamadas"], "executadas": len(nomes),
                "erros_de_ferramenta": sum(p["is_error"] for p in r["passos"]), "entrada": total["entrada"],
                "saida": total["saida"], "custo": total["custo"], "segundos": total["segundos_modelo"],
                "resposta": r["resposta"], "parada": r["motivo"] == "end_turn"}
    return {**registro, **checar(item, citadas, devolvidas, nomes, registro["parada"], recusou(registro))}


def reavaliar(lista):
    """Sem rede e sem cache: refaz as checagens sobre o que comparacao.json gravou de cada execução."""
    gravados = json.loads(SAIDA.read_text(encoding="utf-8"))
    for item in lista:
        for registro in (e for lado in gravados[item["id"]].values() for e in lado):
            registro.update(checar(item, registro["citadas"], registro["recuperadas"], registro["nomes"],
                                   registro["parada"], recusou(registro)))
    return gravados


# ---- Rede: no modo --chamar, no ritmo da chave gratuita da Voyage; no modo de cache, proibida ----

class Ritmo:
    """Espaça as requisições à Voyage: 3 por minuto, e reranks de ~4.700 tokens dentro de 10 mil por minuto."""

    def __init__(self):
        self.ultima, self.ultimo_rerank, self.esperado = 0.0, 0.0, 0.0
        self.contagem = {"embeddings": 0, "reranks": 0, "modelo": 0}
        self.gasto = 0.0

    def esperar(self, rerank):
        alvo = max(self.ultima + 21, self.ultimo_rerank + 35 if rerank else 0)
        if (falta := alvo - time.monotonic()) > 0:
            time.sleep(falta)
            self.esperado += falta
        self.ultima = time.monotonic()
        if rerank:
            self.ultimo_rerank = self.ultima

    def relogio(self):
        """O relógio do teto de tempo do agente, sem a espera imposta pelo limite da Voyage."""
        return time.monotonic() - self.esperado


def preparar_rede(chamar):
    ritmo = Ritmo()
    originais = (indexar_vetorial.chamar_api, reranquear.chamar_rerank, responder.chamar_com_retry)

    def sem_rede(*_, **__):
        raise SystemExit("falta uma resposta no cache; rode com --chamar")

    if not chamar:
        indexar_vetorial.chamar_api = reranquear.chamar_rerank = sem_rede
        responder.chamar_com_retry = ex.chamar_com_retry = sem_rede
        return ritmo

    def embedding(*args):
        ritmo.esperar(rerank=False)
        ritmo.contagem["embeddings"] += 1
        return originais[0](*args)

    def rerank(*args):
        ritmo.esperar(rerank=True)
        ritmo.contagem["reranks"] += 1
        return originais[1](*args)

    def modelo(corpo):
        if ritmo.gasto > TETO_GASTO_US:
            raise SystemExit(f"teto de gasto desta execução atingido: US$ {ritmo.gasto:.4f}")
        dados, segundos, tentativas = originais[2](corpo)
        ritmo.contagem["modelo"] += 1
        ritmo.gasto += agente.custo(dados["usage"])
        return dados, segundos, tentativas

    indexar_vetorial.chamar_api, reranquear.chamar_rerank = embedding, rerank
    responder.chamar_com_retry = ex.chamar_com_retry = modelo
    return ritmo


# ---- As tabelas ----

def br(valor, casas):
    """Número no formato da aula: milhar com ponto, decimal com vírgula."""
    return f"{valor:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def media(valores):
    return statistics.mean(valores) if valores else 0.0


def linha(rotulo, sistema, execucoes):
    n = len(execucoes)
    acertos = sum(e["acerto"] for e in execucoes)
    prazos = [e["prazo"] for e in execucoes if e["prazo"] is not None]
    prazo = f"{sum(prazos)}/{len(prazos)}" if prazos else "—"
    return (f"| {rotulo} | {sistema} | {acertos}/{n} | {sum(e['fatias'] for e in execucoes)}/{n} "
            f"| {sum(e['buscadas'] for e in execucoes)}/{n} | {sum(e['ferramentas'] for e in execucoes)}/{n} "
            f"| {prazo} | {br(media([e['chamadas'] for e in execucoes]), 1)} "
            f"| {br(media([e['executadas'] for e in execucoes]), 1)} "
            f"| {br(media([e['entrada'] + e['saida'] for e in execucoes]), 0)} "
            f"| {br(media([e['custo'] for e in execucoes]), 5)} | {br(media([e['segundos'] for e in execucoes]), 1)} |")


def tabela(resultados, lista):
    cabecalho = ("| Tipo (itens × rodadas) | Sistema | Acerto | Fatias citadas | Fatias buscadas | Ferramentas "
                 "| Prazo contado | Chamadas ao modelo | Ferramentas executadas | Tokens | Custo, US$ "
                 "| Latência do modelo, s |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    linhas = [cabecalho]
    grupos = [(t, [i for i in lista if i["tipo"] == t]) for t in TIPOS]
    grupos.append(("todos os casos", [i for i in lista if i["tipo"] != "pergunta"]))
    for nome, grupo in grupos:
        if not grupo:
            continue
        rotulo = f"{nome} ({len(grupo)} × {RODADAS})"
        for sistema in ("linha de base", "agente"):
            execucoes = [e for i in grupo for e in resultados[i["id"]][sistema]]
            linhas.append(linha(rotulo, sistema, execucoes))
    return "\n".join(linhas)


def variacao(resultados, lista):
    linhas = ["| Item | Tipo | Linha de base | Agente | Chamadas do agente por rodada | Motivos de parada |",
              "|---|---|---|---|---|---|"]
    for item in lista:
        base, ag = resultados[item["id"]]["linha de base"], resultados[item["id"]]["agente"]
        linhas.append(f"| {item['id']} | {item['tipo']} | {sum(e['acerto'] for e in base)}/{RODADAS} "
                      f"| {sum(e['acerto'] for e in ag)}/{RODADAS} | {' / '.join(str(e['chamadas']) for e in ag)} "
                      f"| {' / '.join(sorted(set(e['motivo'] for e in ag)))} |")
    return "\n".join(linhas)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    chamar = "--chamar" in sys.argv
    ritmo = preparar_rede(chamar)
    lista = itens()
    if "--reavaliar" in sys.argv:
        resultados = reavaliar(lista)
    else:
        recursos = responder.carregar_recursos()
        resultados = {}
        for item in lista:
            resultados[item["id"]] = {"linha de base": [], "agente": []}
            for rodada in range(1, RODADAS + 1):
                resultados[item["id"]]["linha de base"].append(rodar_linha_de_base(item, recursos, rodada))
                resultados[item["id"]]["agente"].append(rodar_agente(item, rodada, ritmo.relogio))
                if chamar:
                    print(f"  {item['id']} rodada {rodada}: novas {ritmo.contagem}, US$ {ritmo.gasto:.4f}",
                          flush=True)

    print("## Por tipo de item\n")
    print(tabela(resultados, lista))
    print("\n## Por item: acertos nas rodadas\n")
    print(variacao(resultados, lista))
    todos = [e for r in resultados.values() for lado in r.values() for e in lado]
    print(f"\n{len(todos)} execuções; {sum(e['chamadas'] for e in todos)} chamadas ao modelo; "
          f"{sum(e['entrada'] for e in todos)} tokens de entrada e {sum(e['saida'] for e in todos)} de saída; "
          f"US$ {sum(e['custo'] for e in todos):.4f} aos preços de 2026-12-12")
    if chamar:
        print(f"novas nesta execução: {ritmo.contagem}; US$ {ritmo.gasto:.4f} no modelo; "
              f"{ritmo.esperado:.0f} s esperando o limite da Voyage")
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(resultados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
