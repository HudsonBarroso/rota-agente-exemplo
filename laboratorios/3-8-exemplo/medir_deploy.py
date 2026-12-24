"""medir_deploy.py: a latência fria e quente e o teto do dia, no serviço publicado.

Uso: python medir_deploy.py fria|saude|consultas|teto URL [quantas]
     python medir_deploy.py relatorio
    fria       espera 16 minutos sem tocar no serviço e mede a primeira resposta (padrão: 3 vezes)
    saude      GET /saude em sequência, com o serviço acordado (padrão: 20)
    consultas  perguntas do conjunto da aula 3.6, com INTERVALO_S antes de cada uma (padrão: 10); paga
    teto       consulta até o serviço recusar por teto_diario (padrão: no máximo 4); paga
Cada medida vira uma linha em resultados/medicoes.jsonl, com data e sem o texto da resposta. Lê CHAVE_CONSULTA e
CHAVE_ATENDENTE do ambiente. Só biblioteca padrão.
"""

import json
import math
import os
import sys
import time

import caminhos
from verificar_deploy import pedir

SONO_S = 16 * 60  # o plano gratuito do Render hiberna depois de 15 minutos sem tráfego
MINIMO_P95 = 20  # com menos medidas, o p95 é o máximo com outro nome
INTERVALO_S = 130  # conta da Voyage sem forma de pagamento: 3 requisições e 10 mil tokens por minuto (aula 3.7)
MEDICOES = caminhos.AQUI / "resultados" / "medicoes.jsonl"
PADRAO = {"fria": 3, "saude": 20, "consultas": 10, "teto": 4}


def anotar(tipo, **dados):
    linha = {"tipo": tipo, "quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **dados}
    MEDICOES.parent.mkdir(exist_ok=True)
    with MEDICOES.open("a", encoding="utf-8", newline="\n") as saida:
        saida.write(json.dumps(linha, ensure_ascii=False) + "\n")
    print(json.dumps(linha, ensure_ascii=False), flush=True)


def gasto(base):
    """O contador do dia e há quanto tempo o processo está no ar: juntos, mostram se ele reiniciou e o que sumiu."""
    status, r, _ = pedir(f"{base}/gasto", chave=os.environ["CHAVE_ATENDENTE"])
    return {"status": status, "comprometido_usd": r.get("comprometido_usd"), "no_ar_ha_s": r.get("no_ar_ha_s")}


def fria(base, quantas):
    for _ in range(quantas):
        antes = gasto(base)
        time.sleep(SONO_S)
        inicio = time.perf_counter()
        status, r, segundos = pedir(f"{base}/saude")
        depois = gasto(base)
        # Só é partida a frio se quem respondeu foi o serviço, e se o processo nasceu depois deste pedido.
        nasceu_agora = depois["no_ar_ha_s"] is not None and depois["no_ar_ha_s"] <= time.perf_counter() - inicio + 1
        anotar("fria", status=status, segundos=round(segundos, 3), dormiu=r.get("situacao") == "ok" and nasceu_agora,
               antes=antes, depois=depois)


def saude(base, quantas):
    pedir(f"{base}/saude")  # acorda, sem medir
    for _ in range(quantas):
        status, _, segundos = pedir(f"{base}/saude")
        anotar("saude", status=status, segundos=round(segundos, 3))


def consultar(base, tipo, caso):
    corpo = {"pergunta": caso["pergunta"]} | ({"data_hoje": caso["data_hoje"]} if caso.get("data_hoje") else {})
    status, r, segundos = pedir(f"{base}/consultas", "POST", os.environ["CHAVE_CONSULTA"], corpo)
    anotar(tipo, caso=caso["id"], status=status, segundos=round(segundos, 3),
           **{campo: r.get(campo) for campo in ("motivo", "custo_usd", "trace_id")})
    return r.get("motivo")


def ler_casos():
    return [json.loads(x) for x in caminhos.CASOS.read_text(encoding="utf-8").splitlines() if x.strip()]


def consultas(base, quantas):
    pedir(f"{base}/saude")
    for caso in ler_casos()[:quantas]:
        time.sleep(INTERVALO_S)  # antes da primeira também: a verificação do deploy acabou de fazer uma busca
        consultar(base, "consulta", caso)


def teto(base, quantas):
    for _ in range(quantas):
        time.sleep(INTERVALO_S)
        if consultar(base, "teto", ler_casos()[0]) == "teto_diario":
            break
    anotar("gasto", **gasto(base))


def relatorio():
    linhas = [json.loads(x) for x in MEDICOES.read_text(encoding="utf-8").splitlines()]
    print("| Medida | n | p50, s | p95, s | Máximo, s |\n|---|---|---|---|---|")
    grupos = (("fria, com hibernação confirmada", lambda m: m["tipo"] == "fria" and m["dormiu"]),
              ("/saude, quente", lambda m: m["tipo"] == "saude"),
              ("consulta, quente", lambda m: m["tipo"] == "consulta"))
    for nome, dele in grupos:
        tempos = sorted(m["segundos"] for m in linhas if dele(m) and m["status"] == 200)
        if tempos:
            p50, p95 = (tempos[math.ceil(p * len(tempos) / 100) - 1] for p in (50, 95))
            p95 = f"{p95:.2f}" if len(tempos) >= MINIMO_P95 else "não se aplica"
            print(f"| {nome} | {len(tempos)} | {p50:.2f} | {p95} | {tempos[-1]:.2f} |".replace(".", ","))
    print(f"\nrespostas que não são 200: {sum(m['status'] != 200 for m in linhas)}; "
          f"custo: US$ {sum(m.get('custo_usd') or 0 for m in linhas):.4f}")


def main(argumentos):
    sys.stdout.reconfigure(encoding="utf-8")
    if argumentos == ["relatorio"]:
        return relatorio()
    if len(argumentos) < 2 or argumentos[0] not in PADRAO:
        raise SystemExit(__doc__.strip())
    for nome in ("CHAVE_CONSULTA", "CHAVE_ATENDENTE"):
        if not os.environ.get(nome):
            raise SystemExit(f"falta {nome} no ambiente")
    quantas = int(argumentos[2]) if len(argumentos) > 2 else PADRAO[argumentos[0]]
    {"fria": fria, "saude": saude, "consultas": consultas, "teto": teto}[argumentos[0]](argumentos[1].rstrip("/"), quantas)


if __name__ == "__main__":
    main(sys.argv[1:])
