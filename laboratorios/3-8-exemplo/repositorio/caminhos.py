"""caminhos.py: onde estão os dados que o serviço lê."""

from pathlib import Path

AQUI = Path(__file__).resolve().parent
FATIAS = AQUI / "fatias" / "v1"
LEXICAL = AQUI / "indices" / "lexical" / "v1.json"
VETORIAL = AQUI / "indices" / "vetorial" / "v1.json"
PROMPT_SISTEMA = AQUI / "prompts" / "agente.v4.system.txt"
PROMPT_USUARIO = AQUI / "prompts" / "agente.v1.user.txt"
CASOS = AQUI / "avaliacao" / "casos.jsonl"
CONFERIDO = AQUI / "corpus-conferido.json"
GRAVACOES = AQUI / "avaliacao" / "gravacoes.json"
