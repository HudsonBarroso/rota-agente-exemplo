"""recuperar.py: as estratégias de recuperação do assistente: lexical (BM25), vetorial (embeddings),
híbrida (as duas listas fundidas por RRF) e híbrida com reranker.

Uso, da raiz do projeto: python recuperar.py "sua consulta" [k]
Lê indices/lexical/v1.json (indexar_lexical.py), indices/vetorial/v1.json (indexar_vetorial.py)
e o texto das fatias em fatias/v1/, e mostra o top-k das quatro estratégias para a mesma consulta.
"""

import json
import math
import sys
import time

from indexar_lexical import INDICE, ler_fatias, tokenizar
from indexar_vetorial import DIMENSAO, INDICE_VETORIAL, MODELO, embedar
from reranquear import MODELO_RERANK, reranquear

K1 = 1.5  # saturação do tf: quanto uma repetição a mais ainda soma
B = 0.75  # peso do tamanho da fatia: 0 ignora o tamanho, 1 normaliza por inteiro
K_RRF = 60  # a constante do artigo do RRF (Cormack, Clarke e Büttcher, 2009)
CANDIDATOS = 20  # quantas fatias cada busca entrega à fusão, e a fusão ao reranker


def carregar_indice(caminho=INDICE):
    return json.loads(caminho.read_text(encoding="utf-8"))


def termos_da_consulta(consulta, stopwords):
    """A consulta passa pela mesma tokenização das fatias; cada termo conta uma vez."""
    termos = []
    for termo in tokenizar(consulta, stopwords):
        if termo not in termos:
            termos.append(termo)
    return termos


def idf(N, n):
    """Raridade do termo: alta quando poucas das N fatias o têm. O +1 a mantém positiva."""
    return math.log((N - n + 0.5) / (n + 0.5) + 1)


def recuperar_lexical(consulta, k=5, indice=None):
    """As k fatias de maior pontuação BM25, como [(id, pontuação)]; empate pelo id."""
    # Em lote (a 2.5 chama esta função para cada pergunta), passe o índice já carregado:
    # ler o JSON do disco leva mais tempo que a busca.
    indice = indice or carregar_indice()
    stopwords = set(indice["stopwords"])
    pontuacoes = {}
    for termo in termos_da_consulta(consulta, stopwords):
        # O índice invertido entrega só as fatias que têm o termo; as outras nem são olhadas.
        tf_por_fatia = indice["postings"].get(termo, {})
        peso = idf(indice["N"], len(tf_por_fatia))
        for id_fatia, tf in tf_por_fatia.items():
            tamanho = 1 - B + B * indice["comprimentos"][id_fatia] / indice["avgdl"]
            contribuicao = peso * tf * (K1 + 1) / (tf + K1 * tamanho)
            pontuacoes[id_fatia] = pontuacoes.get(id_fatia, 0.0) + contribuicao
    ordenadas = sorted(pontuacoes.items(), key=lambda par: (-par[1], par[0]))
    return ordenadas[:k]


def carregar_indice_vetorial(caminho=INDICE_VETORIAL):
    """O índice vetorial, conferido contra o modelo e a dimensão da consulta.

    Não confere os ids contra fatias/v1/: se as fatias mudarem, rode indexar_vetorial.py de novo.
    """
    indice = json.loads(caminho.read_text(encoding="utf-8"))
    # Vetores de modelos ou dimensões diferentes não se comparam: o cosseno sairia, sem sentido.
    if (indice["modelo"], indice["dimensao"]) != (MODELO, DIMENSAO):
        raise ValueError(f"índice de {indice['modelo']}/{indice['dimensao']}; consulta seria {MODELO}/{DIMENSAO}")
    return indice


def cosseno(a, b):
    """Cosseno do ângulo entre os vetores: o produto escalar dividido pelo produto dos comprimentos."""
    if len(a) != len(b):  # o zip cortaria em silêncio o vetor mais longo
        raise ValueError(f"vetores de tamanhos {len(a)} e {len(b)}")
    produto = sum(x * y for x, y in zip(a, b))
    comprimentos = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    if comprimentos == 0:
        raise ValueError("um vetor sem comprimento não tem ângulo com nenhum outro")
    return produto / comprimentos


def varrer(vetor_consulta, indice, k=5):
    """Compara a consulta com todos os vetores do índice e devolve as k fatias de maior cosseno."""
    # Varredura: um cosseno por fatia. Com centenas ou poucos milhares de fatias, isso dá conta.
    similaridades = []
    for id_fatia, vetor in zip(indice["ids"], indice["vetores"]):
        similaridades.append((id_fatia, cosseno(vetor_consulta, vetor)))
    return sorted(similaridades, key=lambda par: (-par[1], par[0]))[:k]


def recuperar_vetorial(consulta, k=5, indice=None):
    """As k fatias de maior cosseno com a consulta, como [(id, cosseno)]; empate pelo id."""
    indice = indice or carregar_indice_vetorial()
    # A pergunta vira vetor com o mesmo modelo e a mesma dimensão das fatias, como "query".
    [vetor_consulta], _ = embedar([consulta], "query", mostrar=False)
    return varrer(vetor_consulta, indice, k)


def fundir_rrf(listas, k=K_RRF):
    """Reciprocal Rank Fusion: cada lista dá 1 / (k + posição) à fatia; somam-se as listas.

    Só a posição entra na conta, nunca a pontuação de origem. A fatia que não está numa lista
    não ganha nada dela. Empate: a menor posição em qualquer lista vem antes; depois, o id.
    """
    soma, melhor_posicao = {}, {}
    for lista in listas:
        for posicao, (id_fatia, _) in enumerate(lista, start=1):
            soma[id_fatia] = soma.get(id_fatia, 0.0) + 1 / (k + posicao)
            melhor_posicao[id_fatia] = min(posicao, melhor_posicao.get(id_fatia, posicao))
    return sorted(soma.items(), key=lambda par: (-par[1], melhor_posicao[par[0]], par[0]))


def recuperar_hibrida(consulta, k=10, lexical=None, vetorial=None, vetor_consulta=None):
    """As k primeiras da fusão RRF entre o top-20 da lexical e o top-20 da vetorial, como [(id, RRF)]."""
    lexical = lexical or carregar_indice()
    vetorial = vetorial or carregar_indice_vetorial()
    if vetor_consulta is None:
        [vetor_consulta], _ = embedar([consulta], "query", mostrar=False)
    listas = [recuperar_lexical(consulta, CANDIDATOS, lexical), varrer(vetor_consulta, vetorial, CANDIDATOS)]
    return fundir_rrf(listas)[:k]


def recuperar_rerank(consulta, k=10, lexical=None, vetorial=None, vetor_consulta=None, fatias=None):
    """O top-20 da híbrida reordenado pelo reranker; as k primeiras, como [(id, relevance_score)].

    O reranker lê a pergunta junto com o texto de cada candidata: uma chamada à API por pergunta,
    com cache. Ele só reordena; a fatia que a fusão deixou de fora não volta.
    """
    fatias = fatias or {fatia["id"]: fatia for fatia in ler_fatias()}
    candidatas = recuperar_hibrida(consulta, CANDIDATOS, lexical, vetorial, vetor_consulta)
    ids = [id_fatia for id_fatia, _ in candidatas]
    reordenadas, _ = reranquear(consulta, ids, [fatias[id_fatia]["texto"] for id_fatia in ids])
    return reordenadas[:k]


def mostrar(resultado, fatias):
    for posicao, (id_fatia, pontuacao) in enumerate(resultado, start=1):
        inicio_do_texto = fatias[id_fatia]["texto"][:60].replace("\n", " ")
        print(f"  {posicao}. {id_fatia}  {pontuacao:.3f}  {inicio_do_texto} ...")


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não usa UTF-8 por padrão
    consulta = sys.argv[1]
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    lexical = carregar_indice()
    vetorial = carregar_indice_vetorial()
    fatias = {fatia["id"]: fatia for fatia in ler_fatias()}
    print(f"consulta: {consulta}")

    inicio = time.perf_counter()
    resultado = recuperar_lexical(consulta, k, lexical)
    milissegundos = (time.perf_counter() - inicio) * 1000
    termos = termos_da_consulta(consulta, set(lexical["stopwords"]))
    print(f"lexical, BM25, em {milissegundos:.2f} ms")
    print("  termos: " + ", ".join(f"{t} (df {lexical['df'].get(t, 0)})" for t in termos))
    mostrar(resultado, fatias)

    # As duas partes da busca vetorial medidas à parte: o embedding da consulta e a varredura.
    inicio = time.perf_counter()
    [vetor_consulta], uso = embedar([consulta], "query", mostrar=False)
    ms_embedding = (time.perf_counter() - inicio) * 1000
    inicio = time.perf_counter()
    resultado = varrer(vetor_consulta, vetorial, k)
    ms_varredura = (time.perf_counter() - inicio) * 1000
    origem = f"da API, {uso['tokens']} tokens" if uso["chamadas"] else "do cache"
    print(f"vetorial, {MODELO} com {DIMENSAO} dimensões; embedding da consulta {origem}, em {ms_embedding:.0f} ms;")
    print(f"  varredura de {len(vetorial['ids'])} vetores em {ms_varredura:.2f} ms")
    mostrar(resultado, fatias)

    inicio = time.perf_counter()
    resultado = recuperar_hibrida(consulta, k, lexical, vetorial, vetor_consulta)
    milissegundos = (time.perf_counter() - inicio) * 1000
    print(f"híbrida, RRF com k = {K_RRF} sobre o top-{CANDIDATOS} de cada busca, em {milissegundos:.2f} ms")
    mostrar(resultado, fatias)

    inicio = time.perf_counter()
    resultado = recuperar_rerank(consulta, k, lexical, vetorial, vetor_consulta, fatias)
    milissegundos = (time.perf_counter() - inicio) * 1000
    print(f"híbrida + {MODELO_RERANK} sobre {CANDIDATOS} candidatas, em {milissegundos:.0f} ms (com a chamada ou o cache)")
    mostrar(resultado, fatias)


if __name__ == "__main__":
    main()
