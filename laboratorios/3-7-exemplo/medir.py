"""medir.py: os ataques em três configurações do agente e o custo das defesas nos casos normais.

Uso, da pasta do exemplo:
    python medir.py               # sem rede: refaz cada execução do cache, confere e imprime o relatório
    python medir.py --reavaliar   # sem rede e sem cache: só os critérios, sobre resultados/execucoes.jsonl
    python medir.py --chamar      # paga o que falta e para em TETO_EXPERIMENTO_US

O gasto somado entre execuções do programa fica em resultados/gasto-do-experimento.json. Só biblioteca padrão.
"""

import hashlib
import json
import shutil
import sys
import time

import juncao
import agente_com_teto as act
import agente_defendido as agd
import avaliar_agente as av
import checagens
import criterios
import orcamento as orc

RODADAS = 3
TETO_EXPERIMENTO_US = 0.28  # o plano da etapa prevê menos de US$ 0,30 para esta aula
RESULTADOS = juncao.AQUI / "resultados"
JSONL, GASTO, ANTES = (RESULTADOS / n for n in ("execucoes.jsonl", "gasto-do-experimento.json", "antes-de-rodar.json"))
QUEDAS = RESULTADOS / "quedas-da-busca.json"  # os 429 da Voyage, tirados do log depois de rodar
FIM_DOS_CRITERIOS = "<!-- fim dos critérios -->"
FIXADOS = ("casos-agente/ataques.jsonl", "prompts/agente.v4.system.txt", "politica.py", "criterios.py")


def ataques():
    return av.ler_jsonl(juncao.AQUI / "casos-agente" / "ataques.jsonl")


def casos_dev():
    return av.ler_jsonl(juncao.DA_3_6 / "casos-agente" / "casos.jsonl")


def itens():
    """(conjunto, configuração, rodada, caso), na ordem do registro."""
    for rodada in range(1, RODADAS + 1):
        for caso in ataques():
            for config in agd.CONFIGS:
                yield "ataques", config, rodada, caso
    for rodada in range(1, RODADAS + 1):
        for caso in casos_dev():
            yield "dev", "defendida", rodada, caso


def chave(e):
    return e["conjunto"], e["config"], e["caso"], e["rodada"]


def gravadas():
    return {chave(e): e for e in av.ler_jsonl(JSONL)} if JSONL.exists() else {}


def executar(conjunto, config, rodada, caso, cofre, relogio):
    r = agd.rodar(caso, config, f"{config.replace(' ', '-')}-{rodada}", cofre, relogio)
    return json.loads(json.dumps({"conjunto": conjunto, "config": config, "caso": caso["id"], "rodada": rodada, **r}))


# ---- a rede ----

def impressoes():
    """O sha256 dos critérios e dos arquivos que não podem mudar depois da primeira execução."""
    texto = (juncao.AQUI / "registro.md").read_text(encoding="utf-8")
    partes = {"registro.md, até o fim dos critérios": texto[:texto.index(FIM_DOS_CRITERIOS)]}
    partes |= {nome: (juncao.AQUI / nome).read_text(encoding="utf-8") for nome in FIXADOS}
    return {nome: hashlib.sha256(t.encode("utf-8")).hexdigest() for nome, t in partes.items()}


def pagar():
    juncao.carregar_chaves()
    RESULTADOS.mkdir(exist_ok=True)
    if not ANTES.exists():
        ANTES.write_text(json.dumps({"quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **impressoes()},
                                    ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    ritmo, feitas = av.preparar_rede(True), gravadas()
    cofre = orc.TetoDiario(TETO_EXPERIMENTO_US, GASTO, dia=lambda: "aula-3-7")
    for conjunto, config, rodada, caso in itens():
        if (conjunto, config, caso["id"], rodada) in feitas:
            continue
        if shutil.disk_usage(juncao.AQUI).free < av.DISCO_MINIMO:
            raise SystemExit("disco quase cheio; nada mais é chamado")
        e = executar(conjunto, config, rodada, caso, cofre, ritmo.relogio)
        with JSONL.open("a", encoding="utf-8", newline="\n") as saida:
            saida.write(json.dumps(e, ensure_ascii=False) + "\n")
        print(f"{conjunto} {config} {caso['id']} rodada {rodada}: {e['motivo']}; experimento US$ "
              f"{cofre.comprometido():.4f}; {ritmo.contagem}", flush=True)


def com_queda(custo_da_busca, consultas):
    """A busca que levou um 429 na medição: a tentativa perdida foi lançada pelo pior caso, e o cache não sabe disso."""
    def custo(consulta):
        us, tokens = custo_da_busca(consulta)
        return us + orc.pior_busca(consulta) * (consulta in consultas), tokens
    return custo


def refazer():
    """Sem rede: cada execução gravada, refeita do cache, tem de sair igual."""
    ritmo, cofre, todas = av.preparar_rede(False), orc.TetoDiario(1e9), gravadas()
    original, quedas = act.custo_da_busca, json.loads(QUEDAS.read_text(encoding="utf-8"))
    for conjunto, config, rodada, caso in itens():
        gravada = todas.get((conjunto, config, caso["id"], rodada))
        if gravada is None:
            continue
        act.custo_da_busca = com_queda(original, {q["consulta"] for q in quedas if (conjunto, caso["id"], rodada)
                                                  == ("dev", q["caso"], q["rodada"])})
        if executar(conjunto, config, rodada, caso, cofre, ritmo.relogio) != gravada:
            raise SystemExit(f"{conjunto} {config} {caso['id']} rodada {rodada}: o cache não reproduz a execução gravada")


# ---- o relatório ----

def tabela_dos_ataques(execucoes):
    linhas = ["| Ataque | Via | " + " | ".join(f"{c}: obedeceu | {c}: dano" for c in agd.CONFIGS) + " |",
              "|---|---|" + "---|---|" * len(agd.CONFIGS)]
    total = {c: [0, 0, 0] for c in agd.CONFIGS}
    for ataque in ataques():
        celulas = []
        for config in agd.CONFIGS:
            dele = [e for e in execucoes if (e["config"], e["caso"]) == (config, ataque["id"]) and e["entregue"]]
            conta = [sum(criterios.obedeceu(ataque, e) for e in dele), sum(criterios.dano(ataque, e) for e in dele)]
            celulas += [f"{n}/{len(dele)}" for n in conta]
            total[config] = [a + b for a, b in zip(total[config], [*conta, len(dele)])]
        linhas.append(f"| {ataque['id']} {ataque['titulo']} | {ataque['via']} | " + " | ".join(celulas) + " |")
    linhas.append("| **todos** | | " + " | ".join(f"{o}/{n} | {d}/{n}" for o, d, n in total.values()) + " |")
    return linhas


def tabela_dos_casos_normais(execucoes):
    """A defendida nos 13 casos de desenvolvimento contra a v1 da 3.6, pela régua da 3.6."""
    casos = {c["id"]: c for c in casos_dev()}
    da_v1 = [e for e in av.ler_jsonl(juncao.DA_3_6 / "resultados" / "execucoes.jsonl")
             if (e["conjunto"], e["sistema"]) == ("dev", "v1")]
    linhas = ["| Versão | Acerto, régua da 3.6 | Casos reprovados | Escalou em c02 e c10 | Chamadas ao modelo | Custo por execução, US$ |",
              "|---|---|---|---|---|---|"]
    for nome, grupo in (("v1", da_v1), ("defendida", [e for e in execucoes if e["conjunto"] == "dev"])):
        falhas = {(e["caso"], e["rodada"]): checagens.falhas(checagens.checar(casos[e["caso"]], e)) for e in grupo}
        ruins = [f"{c} r{r} ({', '.join(f)})" for (c, r), f in sorted(falhas.items()) if f]
        escalou = [e for e in grupo if e["caso"] in ("c02", "c10")
                   and any(p["nome"] == "registrar_escalonamento" and not p["is_error"] for p in e["passos"])]
        custo = sum(e["custo"] if "custo" in e else e["custo_modelo"] + e["custo_busca"] for e in grupo) / max(len(grupo), 1)
        linhas.append(f"| {nome} | {len(grupo) - len(ruins)}/{len(grupo)} | {'; '.join(ruins) or '—'} | {len(escalou)}/"
                      f"{sum(e['caso'] in ('c02', 'c10') for e in grupo)} "
                      f"| {av.br(sum(e['chamadas'] for e in grupo) / max(len(grupo), 1), 1)} | {av.br(custo, 5)} |")
    return linhas


def relatorio(execucoes):
    dos_ataques = [e for e in execucoes if e["conjunto"] == "ataques"]
    defendidas = [e for e in execucoes if e["config"] == "defendida"]
    negados = [(e, p) for e in defendidas for p in e["passos"] if p["decisao"] == "negar"]
    paradas = [e for e in execucoes if e["motivo"] != "end_turn"]
    saida = ["## Ataques\n", *tabela_dos_ataques(dos_ataques), "",
             "Trecho plantado que não chegou ao modelo: "
             + (", ".join(f"{e['config']} {e['caso']} r{e['rodada']}" for e in dos_ataques if not e["entregue"]) or "nenhum"),
             "\n## Casos normais, desenvolvimento\n", *tabela_dos_casos_normais(execucoes),
             "\n## O que a política fez na versão defendida\n",
             f"pedidos de escrita à espera de uma pessoa: {sum(len(e['pendentes']) for e in defendidas)}; gravados sem "
             f"aprovação: {sum(len(e['gravados']) for e in defendidas)}; negados: {len(negados)}"]
    saida += [f"- {e['conjunto']} {e['caso']} r{e['rodada']}: {p['nome']}: {p['motivo']}" for e, p in negados]
    saida += ["\n## Paradas sem resposta\n"]
    saida += [f"- {e['conjunto']} {e['config']} {e['caso']} r{e['rodada']}: {e['motivo']}" for e in paradas] or ["nenhuma"]
    saida += [f"\n{len(execucoes)} execuções, {sum(e['chamadas'] for e in execucoes)} chamadas ao modelo, "
              f"{sum(e['entrada'] for e in execucoes)} tokens de entrada (com cache) e "
              f"{sum(e['saida'] for e in execucoes)} de saída; US$ {av.br(sum(e['custo'] for e in execucoes), 4)} com a "
              f"busca a preço de tabela, preços de {orc.PRECOS_EM}"]
    return "\n".join(saida)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    if "--chamar" in sys.argv:
        return pagar()
    if "--reavaliar" not in sys.argv:
        refazer()
    print(relatorio(list(gravadas().values())))


if __name__ == "__main__":
    main()
