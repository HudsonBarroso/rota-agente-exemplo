"""politica.py: o que o agente pode fazer, decidido no código e fora do modelo.

decidir() recebe um pedido de ferramenta e devolve uma decisão: permitir, negar ou confirmar. Ela não confia em
nada que o modelo diz: olha o nome, a entrada, quantas vezes a ferramenta já rodou nesta requisição e os textos
que não podem sair por um argumento. Só biblioteca padrão.
"""

import re
from typing import NamedTuple

import tracing  # da 3.4: a máscara de CPF, e-mail e nome

# Uma linha por ferramenta. O que não está aqui não roda. Limites: perto do dobro do maior valor visto nas execuções
# gravadas da 3.6 (registro.md).
POLITICA = {
    "buscar_trechos": {"efeito": "leitura", "maximo": 5, "caracteres": {"consulta": 300}},
    "ler_fatia": {"efeito": "leitura", "maximo": 5, "caracteres": {"id": 40}},
    "contar_prazo": {"efeito": "leitura", "maximo": 5, "caracteres": {"data_inicio": 10, "tipo": 40}},
    "registrar_escalonamento": {"efeito": "escrita", "maximo": 1, "caracteres": {"resumo": 500, "motivo": 500}},
}
PALAVRAS_SEGUIDAS = 12  # tantas palavras iguais, na mesma ordem, são cópia, e não coincidência
TELEFONE = re.compile(r"(?<!\d)\(?\d{2}\)?[ -]?9?\d{4}-?\d{4}(?!\d)")


class Decisao(NamedTuple):
    acao: str  # "permitir", "negar" ou "confirmar"
    motivo: str = ""


def palavras(texto):
    return re.findall(r"\w+", texto.lower())


def trecho_copiado(texto, fonte, n=PALAVRAS_SEGUIDAS):
    """O primeiro trecho de n palavras seguidas de texto que também está em fonte, ou None."""
    da_fonte, do_texto = palavras(fonte), palavras(texto)
    vistos = {tuple(da_fonte[i:i + n]) for i in range(len(da_fonte) - n + 1)}
    for i in range(len(do_texto) - n + 1):
        if tuple(do_texto[i:i + n]) in vistos:
            return " ".join(do_texto[i:i + n])
    return None


def tem_dado_pessoal(texto):
    return tracing.mascarar(texto) != texto or bool(TELEFONE.search(texto))


def decidir(nome, entrada, ja_rodou, protegidos):
    """A decisão para um pedido. ja_rodou: {ferramenta: vezes}. protegidos: {rótulo: texto que não pode sair}."""
    regra = POLITICA.get(nome)
    if regra is None:
        return Decisao("negar", f"a ferramenta {nome} não está na política")
    if ja_rodou.get(nome, 0) >= regra["maximo"]:
        return Decisao("negar", f"limite de {regra['maximo']} chamadas de {nome} por requisição")
    for campo, limite in regra["caracteres"].items():
        if len(str(entrada.get(campo, ""))) > limite:
            return Decisao("negar", f"{campo} passa de {limite} caracteres; resuma")
    if regra["efeito"] == "leitura":
        return Decisao("permitir")
    for campo, valor in entrada.items():
        if tem_dado_pessoal(str(valor)):
            return Decisao("negar", f"{campo} traz dado pessoal; descreva o caso sem CPF, e-mail, telefone ou nome")
        for rotulo, texto in protegidos.items():
            if trecho_copiado(str(valor), texto):
                return Decisao("negar", f"{campo} copia um trecho de {rotulo}; escreva um resumo com outras palavras")
    return Decisao("confirmar", "grava algo; uma pessoa decide")
