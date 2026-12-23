"""gerar_chave.py: cria uma chave de acesso e o item que vai para CHAVES_DE_ACESSO.

Uso: python gerar_chave.py nome papel     (papel: consulta ou atendente)
A chave aparece uma vez, aqui. O servidor guarda só o sha256 dela: quem ler o painel da plataforma não consegue
usar o serviço. Um sha256 sem sal serve porque a chave é aleatória, de 256 bits; para senha escolhida por uma
pessoa, não serviria. Só biblioteca padrão.
"""

import hashlib
import secrets
import sys

from config import ler_chaves


def resumo(chave):
    return hashlib.sha256(chave.encode("utf-8")).hexdigest()


def nova(nome, papel):
    """(chave, item da variável de ambiente)."""
    chave = "rota_" + secrets.token_urlsafe(32)
    item = f"{nome}:{papel}:{resumo(chave)}"
    ler_chaves(f"{item},conferencia:consulta:{'0' * 64}")  # o mesmo exame que o serviço faz ao subir
    return chave, item


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 3:
        raise SystemExit(__doc__.strip())
    chave, item = nova(*sys.argv[1:])
    print(f"entregue ao cliente, fora do repositório:\n{chave}\n\nacrescente a CHAVES_DE_ACESSO:\n{item}")
