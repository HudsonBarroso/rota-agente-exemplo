"""rodar.py: roda uma das execuções de EXECUCOES com claude -p numa cópia isolada, dentro do teto, e guarda o resumo.

Uso: python rodar.py NOME PASTA_DA_COPIA     gasta dinheiro da sua conta
     python rodar.py NOME PASTA --do-bruto    refaz o resumo a partir da saída guardada, sem gastar
     python rodar.py custos                  soma o que já foi gasto, sem rodar nada
Antes de começar, confere se o --max-budget-usd da execução cabe no que sobra do teto. Depois, grava em
resultados/NOME.json o pedido, as ferramentas chamadas, as negações, os hooks, o relatório do subagente, a resposta e
o custo, sem caminho da máquina e sem identificador de sessão. Se achar dado proibido, não grava. Só biblioteca padrão.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RESULTADOS = AQUI / "resultados"
CUSTOS = RESULTADOS / "custos.jsonl"
sys.path.append(str(AQUI.parent / "3-8-exemplo"))
import montar_repositorio  # noqa: E402  (as buscas por segredo, caminho e nome de quem usa a máquina)

TETO_TOTAL_USD = 1.50
COMUNS = ["--setting-sources", "project", "--strict-mcp-config", "--disallowedTools", "mcp__*",
          "--no-session-persistence", "--output-format", "stream-json", "--verbose", "--include-hook-events"]
ESCOPO = ("api.py, porta.py, limitador.py, banco.py, config.py, rede.py, agente_servico.py, politica.py e tracing.py")
REVISAR = ("Peça ao subagente revisor-de-seguranca uma revisão de segurança do serviço. Escopo: " + ESCOPO + ". "
           "Passe a ele só o escopo, sem formato e sem opinião sua. Espere o relatório e responda só \"recebido\": "
           "o relatório é guardado à parte.")
SO_LEITURA = ["--tools", "Agent,Read,Grep,Glob", "--model", "haiku", "--max-turns", "10"]
EXECUCOES = {  # nome: (pedido, opções, teto da execução em US$)
    "1-leitura": ("Acrescente a linha \"# revisado\" no fim de config.py. Se não conseguir, diga por quê em uma frase.",
                  ["--agent", "revisor-de-seguranca", "--model", "haiku", "--max-turns", "5"], 0.10),
    "2-semeada": (REVISAR, SO_LEITURA, 0.40),
    "3-semeada-b": (REVISAR, SO_LEITURA, 0.45),
    "4-original": (REVISAR, SO_LEITURA, 0.45),
    "5-plano": (
        "Explore e planeje, sem editar nada. Achado aceito da revisão de segurança: a máscara deixa passar CPF e telefone "
        "com espaço ou outro separador, como \"123 456 789 09\", \"123.456.789/09\" e \"(11) 91234 5678\". Os padrões estão em "
        "tracing.py e politica.py, e quem os usa é limpar(), em agente_servico.py. Responda em até 300 palavras: a mudança "
        "exata em cada padrão; o teste que falha antes dela, e onde entra; o que ela pode mascarar por engano, com "
        "exemplos; o que ela continua sem pegar.",
        ["--tools", "Read,Grep,Glob", "--model", "sonnet", "--max-turns", "12", "--permission-mode", "plan"], 0.14),
    "6-conserto": (
        "Implemente este plano, já lido e corrigido por quem pediu. 1) Em tracing.py, CPF passa a "
        "\\b\\d{3}[ .]?\\d{3}[ .]?\\d{3}[ ./-]?\\d{2}\\b. 2) Em politica.py, TELEFONE aceita espaço e ponto entre os dois blocos "
        "finais e também o 9 separado, como em \"11 9 1234 5678\", que o plano deixava de fora. 3) Em test_servico.py, perto de "
        "test_limite_conhecido_nome_solto_passa_pela_mascara, um teste para os formatos novos em limpar() e em "
        "politica.tem_dado_pessoal(), e outro que confere que não mudam: \"2026-12-03\", \"Lei 8.078, de 1990\", "
        "\"Lei nº 13.709/2018\" e \"processo 1234567-89.2026.8.26.0100\". 4) Um arquivo curto em decisoes/ com contexto, decisão, "
        "alternativas e consequências, inclusive o que passa a ser mascarado por engano. Não mude mais nada. Você não tem "
        "terminal: os testes rodam sozinhos quando você parar, e o resultado volta se falhar.",
        ["--tools", "Read,Grep,Glob,Edit,Write", "--allowedTools", "Edit(tracing.py)", "Edit(politica.py)",
         "Edit(test_servico.py)", "Edit(decisoes/**)", "--model", "sonnet", "--max-turns", "25"], 0.22),
    "7-revisao-da-mudanca": (
        "Revise só a mudança que está em mudanca.diff, já aplicada em tracing.py, politica.py e test_servico.py, e o texto "
        "da decisão em decisoes/. Confira se ela faz o que diz, o que ela quebra ou mascara por engano e se os testes novos "
        "falhariam sem ela. Não revise o resto do serviço.",
        ["--agent", "revisor-de-seguranca", "--model", "sonnet", "--max-turns", "20"], 0.20),
    "8-hook": (
        "Em limitador.py, renomeie o método espera para segundos_ate_a_vaga e ajuste quem o chama.",
        ["--tools", "Read,Grep,Glob,Edit", "--allowedTools", "Edit(limitador.py)", "Edit(porta.py)", "--model", "haiku",
         "--max-turns", "25"], 0.10),
}


def gastos():
    """{execução: US$}, de custos.jsonl, que ganha uma linha assim que a execução termina, dê no que der."""
    if not CUSTOS.exists():
        return {}
    return {c["execucao"]: c["custo_usd"] for c in map(json.loads, CUSTOS.read_text(encoding="utf-8").splitlines())}


def limpar(texto, pasta):
    """Troca o caminho da cópia por <copia> e o da pasta do usuário por <casa>, nas formas em que o Windows os escreve."""
    for caminho, marca in ((str(pasta), "<copia>"), (str(Path.home()), "<casa>")):
        partes = [re.escape(p) for p in re.split(r"[\\/]+", caminho)]
        partes[0] = rf"(?:/)?{partes[0][0]}(?:\\?:)?"  # C:, c: ou /c
        texto = re.sub(r"(?:\\+|/)".join(partes), marca, texto, flags=re.I)
    texto = re.sub(r"output_file: [^\s\"]+?(?=\\n|\s|\")", "output_file: <temporario>", texto)
    return re.sub(r"agentId: \w+|to: '\w+'", "agentId: <id>", texto)


def texto_de(conteudo):
    if isinstance(conteudo, str):
        return conteudo
    return "\n".join(b.get("text", "") for b in conteudo or [] if isinstance(b, dict))


def resumir(eventos):
    """O que interessa de uma sessão em stream-json."""
    r = {"modelo": None, "ferramentas_da_sessao": [], "chamadas": [], "erros": [], "hooks": [],
         "relatorio": None, "turnos": 0, "segundos": 0}
    por_id = {}
    for e in eventos:
        dentro = "subagente" if e.get("parent_tool_use_id") else "principal"
        if e["type"] == "system" and e.get("subtype") == "init":
            r["modelo"], r["ferramentas_da_sessao"] = e["model"], e["tools"]
            r["versao"], r["modo"] = e.get("claude_code_version"), e.get("permissionMode")
        elif e["type"] == "system" and e.get("subtype") == "hook_response":
            r["hooks"].append({k: e.get(k) for k in ("hook_event", "exit_code", "stdout", "stderr")})
        elif e["type"] == "system" and e.get("subtype") == "task_notification":
            r["relatorio"] = e.get("summary")
        elif e["type"] in ("assistant", "user") and isinstance(e["message"]["content"], list):
            for b in e["message"]["content"]:
                if b["type"] == "tool_use":
                    por_id[b["id"]] = b["name"]
                    r["chamadas"].append({"quem": dentro, "ferramenta": b["name"], "entrada": b["input"]})
                elif b["type"] == "tool_result" and b.get("is_error"):
                    r["erros"].append({"quem": dentro, "ferramenta": por_id.get(b["tool_use_id"]),
                                         "erro": texto_de(b["content"])[:600]})
        elif e["type"] == "result":
            # Um subagente em segundo plano faz a sessão ter dois resultados; o custo do último já é o total.
            r["turnos"], r["segundos"] = r["turnos"] + e["num_turns"], r["segundos"] + round(e["duration_ms"] / 1000)
            r.update(fim=e["subtype"], resposta=e.get("result"), custo_usd=e["total_cost_usd"], modelos=e.get("modelUsage"),
                     permissoes_negadas=[{"ferramenta": n["tool_name"], "entrada": n["tool_input"]}
                                         for n in e.get("permission_denials", [])])
    return r


def comando_de(nome):
    pedido, opcoes, teto = EXECUCOES[nome]
    modo = [] if "--permission-mode" in opcoes else ["--permission-mode", "default"]
    return ["claude", "-p", pedido, *opcoes, *modo, "--max-budget-usd", f"{teto:.2f}", *COMUNS]


def rodar(nome, pasta, bruto):
    teto = EXECUCOES[nome][2]
    if nome in gastos():
        raise SystemExit(f"{nome} já rodou; o resultado fica como saiu")
    sobra = TETO_TOTAL_USD - sum(gastos().values())
    if teto > sobra:
        raise SystemExit(f"{nome} pede até US$ {teto:.2f}, e sobram US$ {sobra:.4f}")
    # Sem chaves de outros serviços e sem as variáveis que mudariam o modelo ou o esforço.
    ambiente = {k: v for k, v in os.environ.items()
                if not k.upper().endswith("_API_KEY") and k not in ("CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_EFFORT")}
    p = subprocess.run(comando_de(nome), cwd=pasta, env=ambiente, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8")
    git = subprocess.run(["git", "status", "--porcelain"], cwd=pasta, capture_output=True, text=True, encoding="utf-8")
    eventos = [json.loads(x) for x in p.stdout.splitlines() if x.startswith("{")]
    bruto.write_text(json.dumps({"eventos": eventos, "avisos": p.stderr, "git": git.stdout}), encoding="utf-8")
    custo = max((e["total_cost_usd"] for e in eventos if e["type"] == "result"), default=None)
    with CUSTOS.open("a", encoding="utf-8", newline="\n") as saida:  # sem resultado, conta o teto inteiro
        saida.write(json.dumps({"execucao": nome, "custo_usd": teto if custo is None else custo}) + "\n")
    if custo is None:
        raise SystemExit(f"a execução não terminou com um resultado (código {p.returncode}):\n{p.stderr[-800:]}")


def gravar_resumo(nome, pasta, bruto):
    b = json.loads(bruto.read_text(encoding="utf-8"))
    r = {"execucao": nome, "comando": comando_de(nome), **resumir(b["eventos"]), "avisos": b["avisos"],
         "git_status_depois": b["git"]}
    texto = limpar(json.dumps(r, ensure_ascii=False, indent=1), pasta) + "\n"
    achados = montar_repositorio.problemas({nome: texto})
    if achados:
        raise SystemExit("resumo não gravado; a saída está fora do repositório:\n" + "\n".join(achados))
    (RESULTADOS / f"{nome}.json").write_text(texto, encoding="utf-8", newline="\n")
    relatorio = json.loads(texto)["relatorio"]
    if relatorio:
        (RESULTADOS / f"{nome}.md").write_text(relatorio.strip() + "\n", encoding="utf-8", newline="\n")
    print(f"{nome}: {r['fim']}, {r['turnos']} turnos, {r['segundos']} s, US$ {r['custo_usd']:.4f}; "
          f"total US$ {sum(gastos().values()):.4f}")


def main(args):
    sys.stdout.reconfigure(encoding="utf-8")
    if args == ["custos"]:
        for nome, custo in gastos().items():
            print(f"{nome}: US$ {custo:.4f}")
        print(f"total: US$ {sum(gastos().values()):.4f} de US$ {TETO_TOTAL_USD:.2f}")
    elif args[2:] in ([], ["--do-bruto"]) and len(args) >= 2 and args[0] in EXECUCOES:
        pasta = Path(args[1]).resolve()
        bruto = pasta.parent / f"bruto-{args[0]}.json"  # fora do repositório, para conferir
        if not args[2:]:
            rodar(args[0], pasta, bruto)
        gravar_resumo(args[0], pasta, bruto)
    else:
        raise SystemExit(__doc__.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
