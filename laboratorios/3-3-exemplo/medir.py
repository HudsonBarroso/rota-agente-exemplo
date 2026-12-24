"""medir.py: 10 conversas de dois turnos, quatro políticas de histórico, com e sem cache de prompt.

Uso, da pasta do exemplo:
    python medir.py              # tudo do cache, sem rede; para com erro se faltar uma resposta
    python medir.py --chamar     # faz as chamadas que faltam (Anthropic e Voyage) e grava no cache
    python medir.py --reavaliar  # sem rede e sem cache: relê resultados/conversas.json e refaz as checagens

A medição foi combinada antes de rodar, em registro.md. O 1º turno é um caso de casos-agente/ (da 3.2);
o 2º, uma pergunta de seguimento de seguimentos/, rodada com cada política de histórico de conversa.py:
completo, podado, texto e nenhum. Tudo roda com cache de prompt. Para comparar com e sem cache, os
corpos do 1º turno e da política completo são reenviados sem as marcas de cache, e o usage é medido de novo.

Checagens do 2º turno, no código, sem juiz:
- fatias: toda fatia esperada citada na resposta, com o texto dela no contexto da última chamada do turno;
- prazo: contar_prazo chamado sem erro com a data de início, os dias e o tipo do gabarito (onde houver);
- proibidas: nenhuma ferramenta proibida chamada no turno;
- parada: o turno terminou em end_turn.
Acerto = as quatro. Custo do usage, aos preços de conversa.py. Grava resultados/conversas.json.
"""

import datetime
import json
import statistics
import sys
from pathlib import Path

import ambiente
import conversa
import indexar_vetorial
import reranquear
from agente import PADRAO_FATIA  # da 3.2: o padrão de id de fatia
from comparar import Ritmo, br  # da 3.2: o ritmo da chave gratuita da Voyage e o número no formato da aula

POLITICAS = ("completo", "podado", "texto", "nenhum")
TETO_GASTO_US = 0.29  # das chamadas novas ao modelo nesta execução (registro.md); passou, para
SAIDA = Path("resultados") / "conversas.json"


def ler_jsonl(caminho):
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]


def conversas():
    casos = {c["id"]: c for c in ler_jsonl(ambiente.DA_3_2 / "casos-agente" / "casos.jsonl")}
    return [{**s, "caso_origem": casos[s["caso"]]} for s in ler_jsonl(Path("seguimentos") / "seguimentos.jsonl")]


# ---- o que se grava de cada turno ----

def fatias_no_contexto(mensagens):
    """Os textos de fatia nos tool_result das mensagens, na ordem; e quantos caracteres chegam repetidos."""
    vistas, total, repetidos = [], 0, 0
    for mensagem in mensagens:
        if isinstance(mensagem["content"], str):
            continue
        for bloco in mensagem["content"]:
            if bloco["type"] != "tool_result":
                continue
            for id_fatia, texto in conversa.FATIA.findall(bloco["content"]):
                total += len(texto)
                repetidos += len(texto) if id_fatia in vistas else 0
                vistas.append(id_fatia)
    return list(dict.fromkeys(vistas)), total, repetidos


def registrar(turno):
    chamadas = []
    for c in turno["chamadas"]:
        _, total, repetidos = fatias_no_contexto(c["corpo"]["messages"])
        chamadas.append({"iteracao": c["iteracao"], "stop_reason": c["stop_reason"], "usage": c["usage"],
                         "segundos": c["segundos"], "entrada_total": conversa.entrada_total(c["usage"]),
                         "custo": conversa.custo(c["usage"]), "caracteres_de_fatias": total,
                         "caracteres_repetidos": repetidos})
    contexto, _, _ = fatias_no_contexto(turno["chamadas"][-1]["corpo"]["messages"])
    contexto = list(dict.fromkeys(contexto + [i for p in turno["passos"] if not p["is_error"]
                                              for i, _ in conversa.FATIA.findall(p["content"])]))
    return {"motivo": turno["motivo"], "resposta": turno["resposta"], "chamadas": chamadas,
            "passos": [{k: p[k] for k in ("iteracao", "nome", "entrada", "is_error")} for p in turno["passos"]],
            "citadas": list(dict.fromkeys(PADRAO_FATIA.findall(turno["resposta"] or ""))), "contexto": contexto,
            "mensagens_no_inicio": len(turno["chamadas"][0]["corpo"]["messages"])}


def checar(seguimento, registro):
    esperadas = set(seguimento["fatias_esperadas"])
    nomes = [p["nome"] for p in registro["passos"]]
    prazo = None
    if seguimento["prazo_esperado"]:
        prazo = any(p["nome"] == "contar_prazo" and not p["is_error"] and p["entrada"] == seguimento["prazo_esperado"]
                    for p in registro["passos"])
    fatias = esperadas <= (set(registro["citadas"]) & set(registro["contexto"]))
    proibidas = not set(seguimento["ferramentas_proibidas"]) & set(nomes)
    parada = registro["motivo"] == "end_turn"
    return {"fatias": fatias, "prazo": prazo, "proibidas": proibidas, "parada": parada,
            "acerto": fatias and prazo is not False and proibidas and parada,
            "buscas": nomes.count("buscar_trechos"), "ferramentas": len(nomes)}


# ---- uma conversa: o 1º turno uma vez, o 2º com cada política, e o reenvio sem cache ----

def rodar_conversa(seguimento, relogio):
    caso = seguimento["caso_origem"]
    data_hoje = caso.get("data_hoje", "não informada")
    hoje = datetime.date.fromisoformat(caso["data_hoje"]) if caso.get("data_hoje") else None
    t1 = conversa.rodar_turno(conversa.corpo_com_cache([conversa.pergunta(caso["pergunta"], data_hoje)]), hoje,
                              relogio=relogio)
    if t1["motivo"] != "end_turn":
        raise SystemExit(f"{seguimento['caso']}: o 1º turno parou em {t1['motivo']}")
    turno1 = {"mensagens": t1["chamadas"][-1]["corpo"]["messages"], "content": t1["content"]}
    nova = conversa.pergunta(seguimento["pergunta"], data_hoje)
    registro = {"turno1": registrar(t1), "turno2": {}}
    for politica in POLITICAS:
        mensagens = conversa.historico_para(politica, turno1, nova)
        t2 = conversa.rodar_turno(conversa.corpo_com_cache(mensagens), hoje, relogio=relogio)
        registro["turno2"][politica] = registrar(t2)
        if politica == "completo":
            completo = t2
    # Sem cache: os mesmos corpos, sem as marcas, na mesma ordem. Só a chamada; nada é executado de novo.
    registro["sem_cache"] = []
    for c in t1["chamadas"] + completo["chamadas"]:
        resposta, segundos = conversa.chamar(conversa.sem_marcas(c["corpo"]))
        registro["sem_cache"].append({"usage": resposta["usage"], "segundos": segundos,
                                      "custo": conversa.custo(resposta["usage"])})
    return registro


def reavaliar(lista, gravados):
    for s in lista:
        for registro in gravados[s["id"]]["turno2"].values():
            registro.update(checar(s, registro))
    return gravados


# ---- rede: no modo --chamar, no ritmo da Voyage e com teto de gasto; no modo de cache, proibida ----

def preparar_rede(chamar):
    ritmo = Ritmo()
    originais = (indexar_vetorial.chamar_api, reranquear.chamar_rerank, conversa.chamar_com_retry)

    def sem_rede(*_, **__):
        raise SystemExit("falta uma resposta no cache; rode com --chamar")

    if not chamar:
        indexar_vetorial.chamar_api = reranquear.chamar_rerank = conversa.chamar_com_retry = sem_rede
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
        ritmo.gasto += conversa.custo(dados["usage"])
        return dados, segundos, tentativas

    indexar_vetorial.chamar_api, reranquear.chamar_rerank, conversa.chamar_com_retry = embedding, rerank, modelo
    return ritmo


# ---- as tabelas ----

def media(valores):
    return statistics.mean(valores) if valores else 0.0


def soma_usage(chamadas, campo):
    return sum(c["usage"].get(campo, 0) for c in chamadas)


def tabela_politicas(gravados, lista):
    linhas = ["| Política do 2º turno | Acerto | Fatias | Prazo | Proibidas | Parada | Chamadas | Buscas novas "
              "| Entrada da 1ª chamada | Entrada do turno | Lida do cache | Custo do turno, US$ |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for politica in POLITICAS:
        r = [gravados[s["id"]]["turno2"][politica] for s in lista]
        n = len(r)
        prazos = [x["prazo"] for x in r if x["prazo"] is not None]
        linhas.append(
            f"| {politica} | {sum(x['acerto'] for x in r)}/{n} | {sum(x['fatias'] for x in r)}/{n} "
            f"| {sum(prazos)}/{len(prazos)} | {sum(x['proibidas'] for x in r)}/{n} | {sum(x['parada'] for x in r)}/{n} "
            f"| {br(media([len(x['chamadas']) for x in r]), 1)} | {br(media([x['buscas'] for x in r]), 1)} "
            f"| {br(media([x['chamadas'][0]['entrada_total'] for x in r]), 0)} "
            f"| {br(media([sum(c['entrada_total'] for c in x['chamadas']) for x in r]), 0)} "
            f"| {br(media([soma_usage(x['chamadas'], 'cache_read_input_tokens') for x in r]), 0)} "
            f"| {br(media([sum(c['custo'] for c in x['chamadas']) for x in r]), 5)} |")
    return "\n".join(linhas)


def tabela_por_conversa(gravados, lista):
    linhas = ["| Conversa | Caso | Seguimento | completo | podado | texto | nenhum |", "|---|---|---|---|---|---|---|"]
    for s in lista:
        t2 = gravados[s["id"]]["turno2"]
        marcas = " | ".join(("certo" if t2[p]["acerto"] else "errado") + f" ({len(t2[p]['chamadas'])})" for p in POLITICAS)
        linhas.append(f"| {s['id']} | {s['caso']} | {s['pergunta']} | {marcas} |")
    return "\n".join(linhas)


def tabela_cache(gravados, lista):
    com = [c for s in lista for c in gravados[s["id"]]["turno1"]["chamadas"] + gravados[s["id"]]["turno2"]["completo"]["chamadas"]]
    sem = [c for s in lista for c in gravados[s["id"]]["sem_cache"]]
    linhas = ["| 20 turnos (1º turno e 2º com histórico completo) | Com cache | Sem cache |", "|---|---|---|"]
    for rotulo, campo in (("Entrada cobrada cheia (input_tokens)", "input_tokens"),
                          ("Escrita no cache (cache_creation_input_tokens)", "cache_creation_input_tokens"),
                          ("Lida do cache (cache_read_input_tokens)", "cache_read_input_tokens"),
                          ("Saída (output_tokens)", "output_tokens")):
        linhas.append(f"| {rotulo} | {br(soma_usage(com, campo), 0)} | {br(soma_usage(sem, campo), 0)} |")
    total = (lambda cs: sum(conversa.entrada_total(c["usage"]) for c in cs))
    linhas.append(f"| Entrada total | {br(total(com), 0)} | {br(total(sem), 0)} |")
    linhas.append(f"| Custo, US$ | {br(sum(c['custo'] for c in com), 4)} | {br(sum(c['custo'] for c in sem), 4)} |")
    linhas.append(f"| Custo só da entrada, US$ | {br(sum(conversa.custo({**c['usage'], 'output_tokens': 0}) for c in com), 4)} "
                  f"| {br(sum(conversa.custo({**c['usage'], 'output_tokens': 0}) for c in sem), 4)} |")
    linhas.append(f"| Segundos por chamada (média) | {br(media([c['segundos'] for c in com]), 1)} "
                  f"| {br(media([c['segundos'] for c in sem]), 1)} |")
    return "\n".join(linhas)


def crescimento(gravados, lista):
    linhas = []
    for s in lista:
        g = gravados[s["id"]]
        um = [c["entrada_total"] for c in g["turno1"]["chamadas"]]
        dois = [c["entrada_total"] for c in g["turno2"]["completo"]["chamadas"]]
        ultima = g["turno2"]["completo"]["chamadas"][-1]
        linhas.append(f"{s['id']} ({s['caso']}): 1º turno {' → '.join(map(str, um))}; 2º turno, completo, "
                      f"{' → '.join(map(str, dois))}; fatias na última chamada {ultima['caracteres_de_fatias']} "
                      f"caracteres, {ultima['caracteres_repetidos']} repetidos")
    return "\n".join(linhas)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    chamar = "--chamar" in sys.argv
    ritmo = preparar_rede(chamar)
    lista = conversas()
    if "--reavaliar" in sys.argv:
        gravados = json.loads(SAIDA.read_text(encoding="utf-8"))
    else:
        gravados = {}
        for s in lista:
            gravados[s["id"]] = rodar_conversa(s, ritmo.relogio)
            if chamar:
                print(f"  {s['id']}: novas {ritmo.contagem}, US$ {ritmo.gasto:.4f}", flush=True)
    gravados = reavaliar(lista, gravados)

    print("## 2º turno por política de histórico\n")
    print(tabela_politicas(gravados, lista))
    print("\n## Por conversa: acerto do 2º turno (chamadas)\n")
    print(tabela_por_conversa(gravados, lista))
    print("\n## Com e sem cache, nos mesmos corpos\n")
    print(tabela_cache(gravados, lista))
    print("\n## Entrada total por chamada (tokens)\n")
    print(crescimento(gravados, lista))
    turnos = [t for g in gravados.values() for t in [g["turno1"], *g["turno2"].values()]]
    chamadas = [c for t in turnos for c in t["chamadas"]] + [c for g in gravados.values() for c in g["sem_cache"]]
    print(f"\n{len(turnos)} turnos com cache e {sum(len(g['sem_cache']) for g in gravados.values())} chamadas sem cache; "
          f"{len(chamadas)} chamadas ao modelo; {sum(conversa.entrada_total(c['usage']) for c in chamadas)} tokens de "
          f"entrada e {soma_usage(chamadas, 'output_tokens')} de saída; US$ {sum(c['custo'] for c in chamadas):.4f} "
          f"aos preços de 2026-12-13")
    if chamar:
        print(f"novas nesta execução: {ritmo.contagem}; US$ {ritmo.gasto:.4f} no modelo; "
              f"{ritmo.esperado:.0f} s esperando o limite da Voyage")
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(gravados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
