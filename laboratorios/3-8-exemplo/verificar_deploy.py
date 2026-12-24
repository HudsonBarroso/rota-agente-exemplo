"""verificar_deploy.py: o que está no ar é o que devia estar? Roda depois de cada deploy e de cada reversão.

Uso: python verificar_deploy.py https://SEU-SERVICO.onrender.com [--versao SHA] [--sem-gasto]
SHA: o do commit, com 12 caracteres ou mais (git rev-parse HEAD).
Lê CHAVE_CONSULTA e CHAVE_ATENDENTE do ambiente e nunca as imprime. Faz uma consulta paga, menos com --sem-gasto.
As recusas vêm primeiro: se a porta estiver aberta, nada mais roda. Só biblioteca padrão.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

PERGUNTA = {"pergunta": "Cliente comprou pelo site e recebeu em 2026-12-03. Ele quer desistir. Ainda dá?",
            "data_hoje": "2026-12-12"}
TETO_REQUISICAO_USD = 0.006


def pedir(url, metodo="GET", chave=None, corpo=None, tempo=180):
    """(status, JSON da resposta, segundos). Status 0: não respondeu."""
    if not url.startswith(("https://", "http://localhost:", "http://127.0.0.1:")):
        raise SystemExit("use https: a chave de acesso vai no cabeçalho")
    cabecalhos = {"Content-Type": "application/json"} | ({"Authorization": f"Bearer {chave}"} if chave else {})
    dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
    pedido, inicio = urllib.request.Request(url, method=metodo, headers=cabecalhos, data=dados), time.perf_counter()
    try:
        with urllib.request.urlopen(pedido, timeout=tempo) as resposta:
            status, texto = resposta.status, resposta.read()
    except urllib.error.HTTPError as erro:
        status, texto = erro.code, erro.read()
    except OSError:
        status, texto = 0, b""
    segundos = time.perf_counter() - inicio
    try:
        return status, json.loads(texto), segundos
    except ValueError:  # uma página da plataforma, e não a nossa resposta
        return status, {}, segundos


def conferir(base, consulta, atendente, versao=None, gastar=True):
    """(nome, passou?, detalhe), uma por vez. Para na primeira porta aberta."""
    status, saude, segundos = pedir(f"{base}/saude")
    yield "no ar", status == 200 and saude.get("situacao") == "ok", f"{status} em {segundos:.1f} s"
    if status != 200:
        return
    if versao:
        yield "é o commit esperado", saude.get("versao") == versao[:12], str(saude.get("versao"))
    for nome, chave in (("sem chave", None), ("chave errada", "rota_errada")):
        for metodo, rota in (("POST", "/consultas"), ("GET", "/gasto"), ("GET", "/pedidos"), ("GET", "/docs")):
            status, _, _ = pedir(base + rota, metodo, chave, {"pergunta": ""} if metodo == "POST" else None)
            yield f"{nome} em {rota}", status == 401, str(status)
            if status != 401:
                return
    status, _, _ = pedir(f"{base}/gasto", chave=consulta)
    yield "chave de consulta não vê o gasto", status == 403, str(status)
    status, _, _ = pedir(f"{base}/consultas", "POST", consulta, {"pergunta": ""})
    yield "entrada inválida", status == 422, str(status)
    if gastar:
        status, r, segundos = pedir(f"{base}/consultas", "POST", consulta, PERGUNTA)
        certo = (status == 200 and r.get("motivo") == "end_turn" and "cdc-art-049-p01" in r.get("citacoes", ())
                 and r["custo_usd"] <= TETO_REQUISICAO_USD)
        yield "consulta com citação e custo no teto", certo, (
            f"{status} {r.get('motivo')} em {segundos:.1f} s, US$ {r.get('custo_usd')}, trace {r.get('trace_id')}")
    status, gasto, _ = pedir(f"{base}/gasto", chave=atendente)
    yield "gasto do dia sob o teto", status == 200 and gasto["comprometido_usd"] <= gasto["teto_usd"], str(gasto)
    codigos = []
    while len(codigos) < 61 and 429 not in codigos:  # corpo inválido: conta no limite e não custa nada
        codigos.append(pedir(f"{base}/consultas", "POST", consulta, {"pergunta": ""})[0])
    yield "limite por minuto", codigos[-1] == 429, f"{codigos[-1]} no pedido {len(codigos)} da sequência"


def main(argumentos):
    sys.stdout.reconfigure(encoding="utf-8")
    if not argumentos:
        raise SystemExit(__doc__.strip())
    versao = (argumentos[argumentos.index("--versao") + 1:] or [""])[0] if "--versao" in argumentos else None
    if versao is not None and not re.fullmatch(r"[0-9a-f]{12,40}", versao):
        raise SystemExit("--versao: o SHA do commit, com 12 caracteres ou mais")
    chaves = [os.environ.get(nome, "") for nome in ("CHAVE_CONSULTA", "CHAVE_ATENDENTE")]
    if not all(chaves):
        raise SystemExit("faltam CHAVE_CONSULTA e CHAVE_ATENDENTE no ambiente")
    falhas = 0
    for nome, passou, detalhe in conferir(argumentos[0].rstrip("/"), *chaves, versao, "--sem-gasto" not in argumentos):
        falhas += not passou
        print(f"{'ok   ' if passou else 'FALHA'} {nome}: {detalhe}", flush=True)
    print("pode usar" if not falhas else f"falhas: {falhas}. Reverta o deploy.")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
