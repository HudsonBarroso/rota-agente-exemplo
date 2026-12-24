"""Hook Stop: o agente não encerra a vez com teste vermelho nem com reprovação nova na avaliação sem rede.

O Claude Code roda este arquivo quando o agente vai parar e manda um JSON pela entrada padrão. Sair com 2 impede a
parada, e o que está no stderr volta para o agente. Sem mudança pendente no git, não há o que conferir. Depois de
LIMITE bloqueios na mesma sessão, deixa parar e avisa a pessoa: um conserto que não sai é decisão dela, e cada volta
custa dinheiro. Só biblioteca padrão.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

LIMITE = 3
CONFERENCIAS = (("testes", ["-m", "unittest"]), ("avaliação sem rede", ["avaliar_sem_rede.py"]))
SEM_SAIDA = "http://127.0.0.1:9"  # um proxy que não existe: uma chamada pela urllib falha na hora


def ambiente():
    """O ambiente sem chave nenhuma e sem caminho para fora. CI=true: teste pulado vira erro."""
    limpo = {k: v for k, v in os.environ.items() if not k.upper().endswith(("_KEY", "_TOKEN", "_SECRET"))}
    return {**limpo, "HTTP_PROXY": SEM_SAIDA, "HTTPS_PROXY": SEM_SAIDA, "CI": "true", "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1"}


def rodar(comando, raiz):
    r = subprocess.run(comando, cwd=raiz, env=ambiente(), capture_output=True, text=True, encoding="utf-8")
    return r.returncode, (r.stdout + r.stderr).strip()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    entrada = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    raiz = os.environ.get("CLAUDE_PROJECT_DIR") or entrada["cwd"]
    codigo, mudancas = rodar(["git", "status", "--porcelain"], raiz)
    if codigo == 0 and not mudancas:
        return 0
    falhas = []
    for nome, args in CONFERENCIAS:
        codigo, saida = rodar([sys.executable, *args], raiz)
        if codigo:
            falhas.append(f"{nome}: vermelho\n{saida[-1500:]}")
    contador = Path(tempfile.gettempdir()) / f"conferir-{entrada['session_id']}.txt"
    if not falhas:
        contador.unlink(missing_ok=True)
        return 0
    bloqueios = int(contador.read_text()) + 1 if contador.exists() else 1
    contador.write_text(str(bloqueios))
    if bloqueios > LIMITE:
        print(json.dumps({"systemMessage": f"ATENÇÃO: parou com falha depois de {LIMITE} tentativas. Não aceite a mudança."}))
        return 0
    print("Você ainda não terminou. Conserte a causa, sem afrouxar teste nem avaliação.\n\n" + "\n\n".join(falhas),
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
