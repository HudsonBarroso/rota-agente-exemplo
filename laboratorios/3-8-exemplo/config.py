"""config.py: a configuração do serviço, lida das variáveis de ambiente e conferida antes de abrir a porta.

O que falta ou está errado vira ErroDeConfiguracao, com todos os problemas de uma vez e sem mostrar nenhum valor.
O serviço não sobe: uma URL pública sem chave de acesso, ou sem teto de gasto, é pior que uma URL fora do ar.
Só biblioteca padrão.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

TETO_REQUISICAO_USD = Decimal("0.006")  # o da aula 3.5
TETO_DIARIO_MAX_USD = Decimal("1.00")  # um zero a mais no painel não vira uma conta dez vezes maior
PAPEIS = ("consulta", "atendente")  # quem pergunta e quem aprova uma escrita
VOYAGE = ("https://api.voyageai.com/v1", "https://ai.mongodb.com/v1")  # a chave de um não serve no outro


class ErroDeConfiguracao(Exception):
    """A configuração está incompleta ou errada: o serviço não deve subir."""


@dataclass(frozen=True)
class Cliente:
    nome: str
    papel: str


@dataclass(frozen=True)
class Config:
    chave_modelo: str = field(repr=False)
    chave_busca: str = field(repr=False)
    chaves: dict = field(repr=False)  # sha256 da chave de acesso -> Cliente
    teto_diario: Decimal
    por_minuto: int
    modelo_ligado: bool
    exporta_traces: bool
    banco: str
    versao: str


def ler_chaves(texto):
    """{sha256: Cliente} de "nome:papel:sha256, nome:papel:sha256". ValueError se algum item estiver errado."""
    chaves = {}
    for item in filter(None, (parte.strip() for parte in texto.split(","))):
        nome, papel, resumo = [*item.split(":"), "", ""][:3]
        if item.count(":") != 2 or not re.fullmatch(r"[\w-]{1,40}", nome) or papel not in PAPEIS:
            raise ValueError("cada item é nome:papel:sha256, com papel consulta ou atendente")
        if not re.fullmatch(r"[0-9a-f]{64}", resumo):
            raise ValueError(f"o item {nome} não traz um sha256; use gerar_chave.py")
        if resumo in chaves or nome in {c.nome for c in chaves.values()}:
            raise ValueError(f"o item {nome} repete um nome ou uma chave")
        chaves[resumo] = Cliente(nome, papel)
    if "consulta" not in {c.papel for c in chaves.values()}:
        raise ValueError("falta ao menos uma chave com papel consulta")
    return chaves


def ler_teto(texto):
    try:
        teto = Decimal(texto)
    except InvalidOperation:
        raise ValueError("escreva em dólares, com ponto, como 0.10") from None
    if not teto.is_finite() or not TETO_REQUISICAO_USD <= teto <= TETO_DIARIO_MAX_USD:
        raise ValueError(f"deve ficar entre {TETO_REQUISICAO_USD} e {TETO_DIARIO_MAX_USD}")
    return teto


def ler_por_minuto(texto):
    if not texto.isdecimal() or not 1 <= int(texto) <= 60:
        raise ValueError("deve ser um inteiro de 1 a 60")
    return int(texto)


def carregar(ambiente):
    """A Config, ou ErroDeConfiguracao com a lista do que consertar. ambiente: os.environ, no serviço."""
    problemas = []

    def ler(nome, padrao=""):
        return ambiente.get(nome, "").strip() or padrao

    def conferir(nome, funcao, padrao=""):
        valor = ler(nome, padrao)
        if not valor:
            problemas.append(f"{nome}: é obrigatória")
            return None
        try:
            return funcao(valor)
        except ValueError as erro:
            problemas.append(nome + ": " + str(erro))

    chave_modelo = conferir("ANTHROPIC_API_KEY", str)
    chave_busca = conferir("VOYAGE_API_KEY", str)
    chaves = conferir("CHAVES_DE_ACESSO", ler_chaves)
    teto = conferir("TETO_DIARIO_USD", ler_teto)
    por_minuto = conferir("POR_MINUTO", ler_por_minuto, "6")
    if ler("VOYAGE_BASE_URL") not in VOYAGE:
        problemas.append(f"VOYAGE_BASE_URL: use {' ou '.join(VOYAGE)}, conforme a origem da chave")
    langfuse = [bool(ler(nome)) for nome in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")]
    if any(langfuse) != all(langfuse):
        problemas.append("LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY: as duas, ou nenhuma")
    if problemas:
        raise ErroDeConfiguracao("o serviço não sobe:\n- " + "\n- ".join(problemas))
    return Config(chave_modelo=chave_modelo, chave_busca=chave_busca, chaves=chaves, teto_diario=teto,
                  por_minuto=por_minuto, modelo_ligado=ler("MODELO_LIGADO", "sim") == "sim",
                  exporta_traces=all(langfuse), banco=ler("BANCO", "dados/servico.db"),
                  versao=ler("RENDER_GIT_COMMIT", "local")[:12])
