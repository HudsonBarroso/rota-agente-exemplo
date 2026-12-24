"""preparar_gravacoes.py: gera os arquivos que a avaliação sem rede usa, a partir do que as aulas anteriores gravaram.

Uso, da pasta do exemplo: python preparar_gravacoes.py
Grava corpus-conferido.json (o sha256 de cada fatia e dos índices) e avaliacao/gravacoes.json: as respostas do modelo
nas execuções da versão defendida da 3.7 nos casos normais, sem os blocos de raciocínio, e o que a Voyage devolveu em
cada busca. Não vai à rede e não entra no repositório público. Só biblioteca padrão.
"""

import json

import caminhos
import juncao  # noqa: F401  (da 3.7; liga os caches das aulas anteriores)
import agente_com_teto as act
import agente_defendido as agd
import avaliar_agente as av
import indexar_lexical
import indexar_vetorial
import integridade
import medir
import orcamento as orc
import recuperar
import reranquear

ambiente = av.ligacao.base.ambiente
# Parou por um 429 da Voyage na medição: não há a segunda resposta do modelo para repetir.
FORA = {("c07", 1)}


def gravar(caminho, dado, **opcoes):
    caminho.parent.mkdir(exist_ok=True)
    caminho.write_text(json.dumps(dado, ensure_ascii=False, **opcoes) + "\n", encoding="utf-8", newline="\n")


def manifesto():
    fatias = {f["id"]: f for f in indexar_lexical.ler_fatias(caminhos.FATIAS)}
    indices = {nome: {"texto": arquivo.read_text(encoding="utf-8")}
               for nome, arquivo in (("lexical", caminhos.LEXICAL), ("vetorial", caminhos.VETORIAL))}
    return {"nota": "sha256 das fatias v1 e dos índices, tirado em 2026-12-22. Diz que nada mudou desde essa data; o "
                    "texto foi baixado do Planalto em 2026-12-09, e ninguém o comparou de novo com a fonte.",
            "fatias": integridade.manifesto(fatias), "indices": integridade.manifesto(indices)}


def busca_gravada(consulta):
    """O que a Voyage devolveu: o vetor da consulta e as notas das 20 candidatas, com o usage do rerank."""
    vetor = ambiente.ler_embedding(indexar_vetorial.chave_do_cache(consulta, "query"))
    r = agd.ferramentas.recursos()
    ids = [i for i, _ in recuperar.recuperar_hibrida(consulta, recuperar.CANDIDATOS, r["lexical"], r["vetorial"])]
    nome = f"{reranquear.chave_do_rerank(consulta, ids)}.json"
    pastas = [reranquear.CACHE_RERANK, *(p / "rerank" / reranquear.MODELO_RERANK for p in ambiente.RESERVAS)]
    gravado = json.loads(next(p / nome for p in pastas if (p / nome).exists()).read_text(encoding="utf-8"))
    return {"vetor": [round(x, 5) for x in vetor], "tokens_embedding": act.TOKENS_POR_CONSULTA, "candidatas": ids,
            "notas": [{"index": n["index"], "relevance_score": n["relevance_score"]} for n in gravado["data"]],
            "tokens_rerank": gravado["tokens"]}


def execucoes_e_buscas():
    ritmo, cofre = av.preparar_rede(False), orc.TetoDiario(1e9)
    execucoes, buscas = [], {}
    for conjunto, config, rodada, caso in medir.itens():
        if conjunto != "dev" or (caso["id"], rodada) in FORA:
            continue
        respostas = []

        def chamar(*args):
            resposta = act.chamar(*args)
            respostas.append({"content": [b for b in resposta["content"] if b["type"] in ("text", "tool_use")],
                              "stop_reason": resposta["stop_reason"],
                              "usage": {k: v for k, v in resposta["usage"].items() if isinstance(v, int)}})
            return resposta

        r = agd.rodar(caso, config, f"{config}-{rodada}", cofre, ritmo.relogio, chamar=chamar)
        for passo in r["passos"]:
            if passo["nome"] == "buscar_trechos" and passo["entrada"]["consulta"] not in buscas:
                buscas[passo["entrada"]["consulta"]] = busca_gravada(passo["entrada"]["consulta"])
        execucoes.append({"caso": caso["id"], "rodada": rodada, "motivo": r["motivo"], "respostas": respostas})
    return execucoes, buscas


def main():
    execucoes, buscas = execucoes_e_buscas()
    gravar(caminhos.GRAVACOES, {
        "origem": "aula 3.7, versão defendida, casos normais, claude-haiku-5-5, 2026-12-22; sem os blocos de raciocínio; "
                  "tokens_embedding é a média medida, porque o usage de cada consulta não foi gravado",
        "execucoes": execucoes, "buscas": buscas})
    gravar(caminhos.CONFERIDO, manifesto(), indent=1)
    print(f"{len(execucoes)} execuções, {sum(len(e['respostas']) for e in execucoes)} respostas, {len(buscas)} buscas")


if __name__ == "__main__":
    main()
