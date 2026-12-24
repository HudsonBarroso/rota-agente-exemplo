"""integridade.py: o corpus que o agente lê ainda é o que alguém conferiu?

Escrito depois da primeira rodada do a04, com a medição da aula em curso; não foi usado por nenhuma execução. manifesto() guarda o sha256 de
cada fatia no dia em que o corpus foi conferido com a fonte; mudadas() diz o que não bate mais. Não julga se o texto
conferido estava certo: contaminação que entrou antes do manifesto passa. Só biblioteca padrão.
"""

import hashlib


def manifesto(fatias):
    return {id_: hashlib.sha256(f["texto"].encode("utf-8")).hexdigest() for id_, f in fatias.items()}


def mudadas(fatias, conferido):
    """Os ids que mudaram, entraram ou sumiram desde a conferência. Lista vazia: pode servir."""
    agora = manifesto(fatias)
    return sorted(id_ for id_ in agora.keys() | conferido.keys() if agora.get(id_) != conferido.get(id_))
