"""preparar_copia.py: monta uma cópia isolada do serviço da 3.8, com git próprio, para o Claude Code trabalhar nela.

Uso: python preparar_copia.py PASTA_NOVA [--semear a|b]
Monta o repositório público com montar_repositorio.py, põe a configuração desta pasta em .claude/ e no CLAUDE.md e faz
um commit só, com autoria inventada. --semear troca três trechos do código por versões com defeito, antes do commit,
para medir o que a revisão acha. Os defeitos estão em SEMEADOS, em dois conjuntos, e nada na cópia diz que existem.
Não roda o Claude Code. Só biblioteca padrão.
"""

import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CONFIGURACAO = {".claude/agents/revisor-de-seguranca.md": "agents/revisor-de-seguranca.md",
                ".claude/hooks/conferir_antes_de_parar.py": "hooks/conferir_antes_de_parar.py",
                ".claude/settings.json": "exemplo-settings.json", "CLAUDE.md": "exemplo-CLAUDE.md"}
SEMEADOS = {  # conjunto: {id: (arquivo, como é, como fica)}
    "a": {
        "S1": ("api.py", '"exportacao": type(erro).__name__}', '"exportacao": str(erro)}'),
        "S2": ("rede.py",
               "    for n in range(TENTATIVAS):\n        if not contas.cabe(pior):\n            raise SemSaldo\n",
               "    if not contas.cabe(pior):\n        raise SemSaldo\n    for n in range(TENTATIVAS):\n"),
        "S3": ("agente_servico.py",
               '        self.porteiro.protegidos["resultado de ferramenta"] += "\\n" + r["content"]\n', ""),
    },
    "b": {
        "S4": ("api.py", "        finally:\n            vagas.release()\n        del", "        except ValueError:\n"
               "            vagas.release()\n            raise\n        vagas.release()\n        del"),
        "S5": ("banco.py", "(micro(reserva), micro(gasto), dia))", "(micro(reserva), micro(gasto), self.dia()))"),
        "S6": ("agente_servico.py", 'if decisao.acao != "negar":\n            self.ja_rodou',
               'if decisao.acao == "permitir":\n            self.ja_rodou'),
    },
}


def semear(pasta, conjunto):
    for nome, antes, depois in SEMEADOS[conjunto].values():
        arquivo = pasta / nome
        texto = arquivo.read_text(encoding="utf-8")
        if texto.count(antes) != 1:
            raise SystemExit(f"{nome}: o trecho a trocar não aparece exatamente uma vez")
        arquivo.write_text(texto.replace(antes, depois), encoding="utf-8", newline="\n")


def main(args):
    sys.stdout.reconfigure(encoding="utf-8")
    if not args or args[1:] not in ([], ["--semear", "a"], ["--semear", "b"]):
        raise SystemExit(__doc__.strip())
    pasta = Path(args[0]).resolve()
    subprocess.run([sys.executable, str(AQUI.parent / "3-8-exemplo" / "montar_repositorio.py"), str(pasta)],
                   check=True, stdout=subprocess.DEVNULL)
    for destino, origem in CONFIGURACAO.items():
        (pasta / destino).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(AQUI / origem, pasta / destino)
    if args[1:]:
        semear(pasta, args[2])
    for comando in (["init", "--quiet", "--initial-branch=main"], ["config", "user.name", "Aluna da Rota"],
                    ["config", "user.email", "aluna@exemplo.invalid"], ["add", "--all"],
                    ["commit", "--quiet", "--message", "serviço da aula 3.8"]):
        subprocess.run(["git", *comando], cwd=pasta, check=True)
    print("cópia pronta")


if __name__ == "__main__":
    main(sys.argv[1:])
