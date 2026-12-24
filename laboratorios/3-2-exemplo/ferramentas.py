"""ferramentas.py: as ferramentas do agente, como o modelo as vê (DEFINICOES) e como o código as executa.

O modelo nunca executa nada: ele devolve um bloco tool_use com o nome e a entrada, e executar() roda a
função certa aqui, valida o que o schema estrito não garante e devolve o conteúdo do tool_result.
Erro de ferramenta volta como {"content": "...", "is_error": True}; nunca derruba o processo.
A busca é a da Etapa 2, sem alteração (recuperar.py, reranquear.py, índices e caches copiados).
registrar_escalonamento, a única que escreve, entra na aula 3.7. Só biblioteca padrão.
"""

import datetime
import json

import recuperar as rec
from responder import escapar, fonte

# Faixas que o schema estrito não aceita: minimum e maximum dão 400 com strict (aula 3.1, fontes).
K_MIN, K_MAX = 1, 10
DIAS_MIN, DIAS_MAX = 1, 365

# Prazos que contar_prazo conhece: dias corridos, base legal e a fatia do corpus onde cada um foi conferido.
PRAZOS = {
    "arrependimento": (7, "CDC, art. 49", "cdc-art-049-p01",
                       "a contar da assinatura ou do recebimento do produto ou serviço, na compra fora do estabelecimento"),
    "vicio_aparente_nao_duravel": (30, "CDC, art. 26, I", "cdc-art-026-p01",
                                   "a partir da entrega efetiva do produto ou do término do serviço (§ 1º)"),
    "vicio_aparente_duravel": (90, "CDC, art. 26, II", "cdc-art-026-p01",
                               "a partir da entrega efetiva do produto ou do término do serviço (§ 1º)"),
    "sanar_vicio": (30, "CDC, art. 18, § 1º", "cdc-art-018-p01",
                    "da entrega do produto para o reparo (leitura do exemplo: o § 1º não diz o início); de 7 a 180 dias se convencionado (§ 2º)"),
    "validade_orcamento": (10, "CDC, art. 40, § 1º", "cdc-art-040-p01",
                           "contado do recebimento do orçamento pelo consumidor, salvo estipulação em contrário"),
    "resposta_acesso_dados": (15, "LGPD, art. 19, II", "lgpd-art-019-p01",
                              "até 15 dias, contado da data do requerimento do titular"),
    "outro": (None, None, None, "prazo informado na pergunta, sem base legal conferida pela ferramenta"),
}
REGRA = ("dias corridos; exclui o dia do início e inclui o último dia; não prorroga para dia útil "
         "nem trata feriado, suspensão ou interrupção")
AVISO = "Contagem simplificada do exemplo, não orientação jurídica; confirme com o jurídico antes de responder."

DEFINICOES = [
    {
        "name": "buscar_trechos",
        "description": (
            "Busca no corpus (texto integral do CDC, Lei 8.078/1990, e da LGPD, Lei 13.709/2018) as fatias mais "
            "relevantes para uma consulta, com busca híbrida e reranker. Devolve até k fatias, cada uma com id, "
            "lei, artigo e texto. Quando usar: antes de afirmar qualquer coisa sobre o que a lei diz; uma busca por "
            "assunto (um caso com dois assuntos pede duas buscas). Quando não usar: para ler o resto de um artigo "
            "que já apareceu (use ler_fatia) ou para contar dias (use contar_prazo). k entre 1 e 10; 5 costuma bastar."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "consulta": {"type": "string", "description": "O assunto em palavras da lei, em português."},
                "k": {"type": "integer", "description": "Quantas fatias devolver, de 1 a 10."},
            },
            "required": ["consulta", "k"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "ler_fatia",
        "description": (
            "Devolve o texto inteiro de uma fatia pelo id e as outras fatias do mesmo artigo, em ordem. Quando usar: "
            "a fatia devolvida pela busca é parte de um artigo maior (parte 2 de 3, por exemplo), começa num "
            "parágrafo sem o caput, ou remete a outro parágrafo do mesmo artigo. Quando não usar: para procurar um "
            "assunto novo (use buscar_trechos). O id precisa ser um que buscar_trechos devolveu, como cdc-art-049-p01."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "Id de uma fatia, como cdc-art-018-p02."}},
            "required": ["id"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "contar_prazo",
        "description": (
            "Conta um prazo em dias corridos a partir de uma data e diz se ele ainda está aberto na data de hoje, "
            "que o sistema conhece. Quando usar: sempre que a resposta depender de um prazo (desistência, reclamação "
            "por vício, validade de orçamento, resposta a pedido de acesso a dados); nunca conte dias de cabeça. "
            "Quando não usar: sem uma data de início no caso; nesse caso, diga qual data falta. tipo escolhe o "
            "prazo legal: arrependimento (CDC art. 49, 7 dias), vicio_aparente_nao_duravel (CDC art. 26, I, 30), "
            "vicio_aparente_duravel (CDC art. 26, II, 90), sanar_vicio (CDC art. 18, § 1º, 30), validade_orcamento "
            "(CDC art. 40, § 1º, 10), resposta_acesso_dados (LGPD art. 19, II, 15); outro, para um prazo dado na "
            "pergunta. dias tem de ser o do tipo, ou de 1 a 365 com outro."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "data_inicio": {"type": "string", "format": "date",
                                "description": "Data em que o prazo começa, AAAA-MM-DD."},
                "dias": {"type": "integer", "description": "Quantidade de dias do prazo."},
                "tipo": {"type": "string", "enum": list(PRAZOS)},
            },
            "required": ["data_inicio", "dias", "tipo"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    # registrar_escalonamento(resumo, motivo): a única que escreve; entra na aula 3.7, com confirmação.
]


class ErroFerramenta(Exception):
    """Entrada válida no schema, mas recusada pela ferramenta; a mensagem diz ao modelo o que fazer."""


# ---- As três ferramentas: funções Python comuns, testáveis sem o modelo ----

_RECURSOS = {}


def recursos():
    """Índices e fatias carregados uma vez por processo (ler o JSON do disco é mais lento que a busca)."""
    if not _RECURSOS:
        _RECURSOS["lexical"] = rec.carregar_indice()
        _RECURSOS["vetorial"] = rec.carregar_indice_vetorial()
        _RECURSOS["fatias"] = {f["id"]: f for f in rec.ler_fatias()}
    return _RECURSOS


def bloco(fatia, **atributos):
    extras = "".join(f' {nome}="{valor}"' for nome, valor in atributos.items())
    return f'<fatia id="{fatia["id"]}" fonte="{fonte(fatia)}"{extras}>\n{escapar(fatia["texto"])}\n</fatia>'


def buscar_trechos(consulta, k):
    """As k primeiras da híbrida + rerank-3 da aula 2.6, cada uma num bloco <fatia> com a pontuação."""
    if not K_MIN <= k <= K_MAX:
        raise ErroFerramenta(f"k deve ficar entre {K_MIN} e {K_MAX}; recebi {k}")
    if not consulta.strip():
        raise ErroFerramenta("a consulta está vazia; escreva o assunto em palavras da lei")
    r = recursos()
    lista = rec.recuperar_rerank(consulta, k, r["lexical"], r["vetorial"], fatias=r["fatias"])
    return "\n".join(bloco(r["fatias"][i], pontuacao=f"{p:.3f}") for i, p in lista)


def ler_fatia(id):
    """A fatia pedida e as outras do mesmo artigo e da mesma lei, na ordem do texto."""
    fatias = recursos()["fatias"]
    if id not in fatias:
        raise ErroFerramenta(f"não existe fatia com id {id!r}; use um id devolvido por buscar_trechos")
    pedida = fatias[id]
    mesmas = [f for f in fatias.values()
              if f["meta"]["origem"] == pedida["meta"]["origem"] and f["meta"]["artigo"] == pedida["meta"]["artigo"]]
    mesmas.sort(key=lambda f: f["inicio"])
    return "\n".join(bloco(f, pedida="sim" if f["id"] == id else "não") for f in mesmas)


def contar_prazo(data_inicio, dias, tipo, hoje):
    """Data final e situação do prazo em `hoje`. hoje vem do código que chama, nunca do modelo."""
    if hoje is None:
        raise ErroFerramenta("o sistema não informou a data de hoje; diga ao atendente que ela falta")
    try:
        inicio = datetime.date.fromisoformat(data_inicio)
    except ValueError:
        raise ErroFerramenta(f"data_inicio {data_inicio!r} não é uma data válida no formato AAAA-MM-DD") from None
    legal, base, fatia, como_conta = PRAZOS[tipo]
    if legal is not None and dias != legal:
        raise ErroFerramenta(f"o prazo {tipo} ({base}) é de {legal} dias, não {dias}; "
                             "para outro prazo, use o tipo outro")
    if not DIAS_MIN <= dias <= DIAS_MAX:
        raise ErroFerramenta(f"dias deve ficar entre {DIAS_MIN} e {DIAS_MAX}; recebi {dias}")
    final = inicio + datetime.timedelta(days=dias)  # exclui o dia do início: o 1º dia é o seguinte
    restantes = (final - hoje).days
    return json.dumps({
        "tipo": tipo, "base_legal": base, "fatia": fatia, "como_conta": como_conta,
        "data_inicio": inicio.isoformat(), "dias": dias, "ultimo_dia": final.isoformat(),
        "hoje": hoje.isoformat(), "situacao": "aberto" if restantes >= 0 else "vencido",
        "dias_restantes": max(restantes, 0), "dias_vencido": max(-restantes, 0),
        "regra": REGRA, "aviso": AVISO,
    }, ensure_ascii=False)


# ---- Execução: o único caminho entre um tool_use e a função ----

FUNCOES = {"buscar_trechos": buscar_trechos, "ler_fatia": ler_fatia, "contar_prazo": contar_prazo}


def executar(nome, entrada, hoje):
    """Roda a ferramenta pedida. Devolve {"content": texto, "is_error": bool}; não deixa exceção escapar.

    O schema estrito garante tipos, campos obrigatórios e enum; faixas, datas e ids são conferidos aqui.
    """
    if nome not in FUNCOES:
        return {"content": f"ferramenta desconhecida: {nome}; use uma de {', '.join(FUNCOES)}", "is_error": True}
    argumentos = dict(entrada)
    if nome == "contar_prazo":
        argumentos["hoje"] = hoje
    try:
        return {"content": FUNCOES[nome](**argumentos), "is_error": False}
    except ErroFerramenta as erro:
        return {"content": f"erro em {nome}: {erro}", "is_error": True}
    except (Exception, SystemExit) as erro:  # rede, chave ausente, arquivo: o modelo recebe o erro e o laço segue
        return {"content": f"erro em {nome}: {type(erro).__name__}: {erro}", "is_error": True}


def tool_result(bloco_tool_use, hoje):
    """O bloco tool_result que responde a um bloco tool_use, pronto para a mensagem do usuário."""
    resultado = executar(bloco_tool_use["name"], bloco_tool_use["input"], hoje)
    return {"type": "tool_result", "tool_use_id": bloco_tool_use["id"], **resultado}
