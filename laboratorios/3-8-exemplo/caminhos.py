"""caminhos.py: onde estão os módulos e os dados das aulas anteriores, sem copiar nada.

Importe antes de qualquer outro módulo do exemplo. No repositório público (montar_repositorio.py) este arquivo é
trocado por outro, em que tudo está na mesma pasta. Só biblioteca padrão.
"""

import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
LABS = AQUI.parent
for pasta in ("3-7-exemplo", "3-6-exemplo", "3-5-exemplo", "3-4-exemplo", "3-2-exemplo"):
    if str(LABS / pasta) not in sys.path:
        sys.path.append(str(LABS / pasta))  # no fim: os módulos desta pasta vêm antes

FATIAS = LABS / "3-2-exemplo" / "fatias" / "v1"
LEXICAL = LABS / "3-2-exemplo" / "indices" / "lexical" / "v1.json"
VETORIAL = LABS / "3-2-exemplo" / "indices" / "vetorial" / "v1.json"
PROMPT_SISTEMA = LABS / "3-7-exemplo" / "prompts" / "agente.v4.system.txt"
PROMPT_USUARIO = LABS / "3-2-exemplo" / "prompts" / "agente.v1.user.txt"
CASOS = LABS / "3-6-exemplo" / "casos-agente" / "casos.jsonl"
CONFERIDO = AQUI / "corpus-conferido.json"
GRAVACOES = AQUI / "avaliacao" / "gravacoes.json"
