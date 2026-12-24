"""montar_repositorio.py: junta numa pasta os arquivos do repositório público do exemplo. Só laboratório.

Uso: python montar_repositorio.py PASTA_DE_SAIDA     (não pode existir, ou tem de estar vazia)
A lista de arquivos é explícita: o que não está nela não sai daqui. Antes de copiar, confere cada texto: chave, caminho
de máquina, dado pessoal, nome de quem usa esta máquina (lido do git e do sistema, nunca escrito aqui nem mostrado) e
linha de solução de exercício fazem o script parar sem gravar nada. Não cria o repositório
nem publica. Só biblioteca padrão.
"""

import getpass
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
LABS = AQUI.parent
EXERCICIOS = AQUI / "exercicios"  # não vêm no pacote: aqui não há solução a procurar

DAS_AULAS = {
    "3-2-exemplo": ("ferramentas.py", "recuperar.py", "reranquear.py", "indexar_lexical.py", "indexar_vetorial.py",
                    "stopwords.txt", "prompts/agente.v1.user.txt", "fatias/v1/cdc.jsonl", "fatias/v1/lgpd.jsonl",
                    "indices/lexical/v1.json", "indices/vetorial/v1.json"),
    "3-4-exemplo": ("tracing.py",),
    "3-5-exemplo": ("orcamento.py",),
    "3-6-exemplo": ("checagens.py",),
    "3-7-exemplo": ("politica.py", "integridade.py", "prompts/agente.v4.system.txt"),
    "3-8-exemplo": ("api.py", "agente_servico.py", "banco.py", "config.py", "gerar_chave.py", "limitador.py", "porta.py",
                    "rede.py", "avaliar_sem_rede.py", "verificar_deploy.py", "medir_deploy.py", "test_api.py",
                    "test_servico.py", "avaliacao/gravacoes.json", "corpus-conferido.json", "requirements.txt",
                    "requirements-dev.txt", "Dockerfile", ".dockerignore", ".github/workflows/ci.yml"),
    "3-8-exemplo/repositorio": ("caminhos.py", "responder.py", "README.md", "LICENSE", "ORIGEM-DOS-TEXTOS.md"),
}
COM_OUTRO_NOME = {
    "avaliacao/casos.jsonl": "3-6-exemplo/casos-agente/casos.jsonl",
    ".gitignore": "3-8-exemplo/repositorio/gitignore",
    ".gitattributes": "3-8-exemplo/repositorio/gitattributes",
}
PROIBIDO = {
    "chave": re.compile(r"sk-ant-[\w-]{8}|\b(?:pa|al)-[\w-]{20}|[sp]k-lf-[\w-]{8}|\brota_[\w-]{40}|"
                        r"\bgh[pousr]_\w{20}|\bgithub_pat_\w{20}|\brnd_\w{20}"),
    "caminho de máquina": re.compile(r"[A-Za-z]:[\\/]+(?:Users|Projetos)|/home/\w+/"),
    "CPF": re.compile(r"\b(?!123\.456\.789-00)\d{3}\.\d{3}\.\d{3}-\d{2}\b"),  # o dos testes é inválido
    "e-mail": re.compile(r"\b[\w.+-]+@(?!(?:exemplo|example)\.)[\w-]+\.[a-z]{2,}"),
}


def lista():
    """{caminho no repositório: arquivo de origem}."""
    destinos = {nome: LABS / pasta / nome for pasta, nomes in DAS_AULAS.items() for nome in nomes}
    return destinos | {nome: LABS / origem for nome, origem in COM_OUTRO_NOME.items()}


def linhas_de_solucao():
    """{linha: exercício}: as linhas longas das soluções que o aluno não recebe de outro jeito."""
    linhas = {}
    for solucao in EXERCICIOS.glob("*/solucao.py"):
        publico = "".join((solucao.parent / nome).read_text(encoding="utf-8") for nome in ("inicial.py", "enunciado.mdx"))
        for linha in map(str.strip, solucao.read_text(encoding="utf-8").splitlines()):
            comum = linha.startswith(("#", '"""', "import ", "from ", "if isinstance("))
            if len(linha) >= 20 and not comum and linha not in publico:
                linhas[linha] = solucao.parent.name
    return linhas


def nomes_locais():
    """Pedaços do nome de quem usa esta máquina: do git (nome, e-mail, dono do repositório) e do usuário do sistema."""
    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=AQUI, capture_output=True, text=True, encoding="utf-8").stdout or ""
        except OSError:
            return ""
    dono = re.search(r"[:/]([\w.-]+)/[\w.-]+\s*$", git("remote", "get-url", "origin"))
    fontes = [git("config", "user.name"), git("config", "user.email").split("@")[0], dono[1] if dono else "",
              getpass.getuser(), Path.home().name]
    return {p.lower() for fonte in fontes for p in re.findall(r"[A-ZÀ-Ý]?[a-zà-ÿ]{4,}|[A-ZÀ-Ý]{5,}", fonte)}


def problemas(textos, nomes=None):
    """O que impede de publicar: uma linha por achado, com o arquivo e o tipo, sem repetir o valor."""
    achados, solucoes = [], linhas_de_solucao()
    nomes = nomes_locais() if nomes is None else nomes
    for nome, texto in textos.items():
        achados += [f"{nome}: {tipo}" for tipo, padrao in PROIBIDO.items() if padrao.search(texto)]
        if any(re.search(rf"(?<![a-zà-ÿ]){re.escape(n)}", texto, flags=re.I) for n in nomes):
            achados.append(f"{nome}: nome de quem usa esta máquina")
        if nome.endswith(".py"):
            achados += [f"{nome}: linha da solução de {solucoes[linha]}"
                        for linha in map(str.strip, texto.splitlines()) if linha in solucoes]
    return achados


def montar(saida):
    saida = Path(saida)
    if saida.exists() and any(saida.iterdir()):
        raise SystemExit("a pasta de saída não está vazia; escolha outra")
    textos = {nome: origem.read_text(encoding="utf-8") for nome, origem in lista().items()}
    achados = problemas(textos, nomes=())
    if achados:
        raise SystemExit("nada foi gravado:\n- " + "\n- ".join(achados))
    for nome, texto in textos.items():
        destino = saida / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8", newline="\n")
    return sorted(textos)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        raise SystemExit(__doc__.strip())
    nomes = montar(sys.argv[1])
    print("\n".join(nomes) + f"\n{len(nomes)} arquivos")


if __name__ == "__main__":
    main()
