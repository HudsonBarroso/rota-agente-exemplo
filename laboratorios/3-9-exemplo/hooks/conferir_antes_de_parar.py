"""Hook Stop, versão 2: devolve o agente ao trabalho, até LIMITE vezes seguidas, se teste ou avaliação sem rede falhar.

O Claude Code roda este arquivo quando o agente vai parar e manda um JSON pela entrada padrão. Sair com 2 impede a
parada, e o motivo volta para o agente. O motivo vai em JSON, no stdout: com o stdout vazio, um "No such file" no meio
da saída dos testes faria o Claude Code achar que o hook não existe, e deixar parar. Sem mudança pendente no git, não
há o que conferir. Depois de LIMITE bloqueios, deixa parar, avisa a pessoa e zera a conta. Se o próprio hook quebrar,
também bloqueia. Não é isolamento: teste é código, e roda com as suas permissões. Só biblioteca padrão.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

LIMITE = 3
CONFERENCIAS = (("testes", ["-m", "unittest"]), ("avaliação sem rede", ["avaliar_sem_rede.py"]))
# O que o Python e o git precisam para rodar. APPDATA é onde o Windows guarda bibliotecas instaladas por usuário.
PERMITIDAS = ("PATH", "PATHEXT", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "APPDATA", "LANG")
SEM_SAIDA = "http://127.0.0.1:9"  # um proxy que não existe: falha quem respeita proxy; um socket direto ainda sai


def ambiente():
    """Só as variáveis de PERMITIDAS. Arquivos do disco e a rede direta continuam ao alcance dos testes."""
    limpo = {k: v for k, v in os.environ.items() if k.upper() in PERMITIDAS}
    return {**limpo, "HTTP_PROXY": SEM_SAIDA, "HTTPS_PROXY": SEM_SAIDA, "CI": "true", "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1"}


def rodar(comando, raiz):
    r = subprocess.run(comando, cwd=raiz, env=ambiente(), capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    return r.returncode, (r.stdout + r.stderr).strip()


def conferir(raiz):
    """A lista do que falhou; vazia se está tudo verde ou se nada mudou."""
    codigo, mudancas = rodar(["git", "status", "--porcelain"], raiz)
    if codigo == 0 and not mudancas:
        return []
    falhas = []
    for nome, args in CONFERENCIAS:
        codigo, saida = rodar([sys.executable, *args], raiz)
        if codigo:
            falhas.append(f"{nome}: vermelho\n{saida[-1500:]}")
    return falhas


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sessao = "desconhecida"
    try:
        entrada = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        sessao = entrada["session_id"]
        falhas = conferir(os.environ.get("CLAUDE_PROJECT_DIR") or entrada["cwd"])
    except Exception as erro:  # sem isto, o hook sairia com 1, e o agente pararia
        falhas = [f"o hook quebrou: {type(erro).__name__}: {erro}"]
    contador = Path(tempfile.gettempdir()) / f"conferir-{sessao}.txt"
    bloqueios = len(contador.read_bytes()) if contador.exists() else 0  # um byte por bloqueio
    if not falhas or bloqueios >= LIMITE:
        contador.unlink(missing_ok=True)
        if falhas:
            print(json.dumps({"systemMessage": f"ATENÇÃO: parou com falha depois de {LIMITE} tentativas. Não aceite a mudança."}))
        return 0
    contador.write_bytes(b"x" * (bloqueios + 1))
    motivo = "Você ainda não terminou. Conserte a causa, sem afrouxar teste nem avaliação."
    print(json.dumps({"decision": "block", "reason": "\n\n".join([motivo, *falhas])}))
    return 2


if __name__ == "__main__":
    sys.exit(main())
