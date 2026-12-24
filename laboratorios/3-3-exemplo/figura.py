"""figura.py: o SVG da aula 3.3 (entrada de cada chamada de uma conversa), a partir de resultados/conversas.json.

Uso, da pasta do exemplo: python figura.py   (grava 3-3-entrada-por-chamada.svg)
Nenhum número é digitado aqui: todos saem do usage gravado. Só biblioteca padrão.
"""

import json
import sys
from pathlib import Path

CONVERSA = "s02"  # c02 + "E se a compra tivesse sido feita na loja física?", o caso de abertura
SAIDA = Path(__file__).resolve().parent / "3-3-entrada-por-chamada.svg"
CORES = {"leitura": "#3d6bff", "escrita": "#b45c14", "cheia": "#0a1022", "tinta": "#0a1022",
         "suave": "#4a5878", "linha": "#e3e8f2", "texto_destaque": "#b45c14"}
POLITICAS = ("completo", "podado", "texto", "nenhum")
MINIMO_PX = 3  # altura mínima da parte cobrada cheia, para ela aparecer


def br(n):
    return f"{n:,}".replace(",", ".")


def partes(usage):
    return {"cheia": usage["input_tokens"], "escrita": usage.get("cache_creation_input_tokens", 0),
            "leitura": usage.get("cache_read_input_tokens", 0)}


def desenhar(gravado):
    um = gravado["turno1"]["chamadas"]
    dois = gravado["turno2"]["completo"]["chamadas"]
    barras = [(f"{i}", partes(c["usage"])) for i, c in enumerate(um + dois, start=1)]
    maximo = max(sum(p.values()) for _, p in barras)
    teto = ((maximo // 5000) + 1) * 5000
    x0, y0, altura, largura_area = 88, 96, 300, 452
    passo = largura_area / len(barras)
    largura = min(56, passo * 0.6)
    escala = altura / teto

    def y(valor):
        return y0 + altura - valor * escala

    primeiras = {p: gravado["turno2"][p]["chamadas"][0] for p in POLITICAS}
    desc = ("Entrada total de cada chamada ao modelo na conversa do caso c02 seguido da pergunta de seguimento "
            "s02, com o histórico completo e cache de prompt, claude-haiku-5-5, 2026-12-13. "
            + "; ".join(f"chamada {r}: {br(sum(p.values()))} tokens, {br(p['leitura'])} lidos do cache, "
                        f"{br(p['escrita'])} escritos no cache e {br(p['cheia'])} cobrados cheios" for r, p in barras)
            + f". As chamadas 1 a {len(um)} são do 1º turno; as seguintes, do 2º. Primeira chamada do 2º turno por "
            "política de histórico: " + "; ".join(f"{p}, {br(c['entrada_total'])} tokens" for p, c in primeiras.items())
            + ". A parte cobrada cheia, de poucos tokens, foi desenhada com altura mínima para aparecer.")
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 520" role="img" '
           f'aria-labelledby="titulo-3-3 desc-3-3" font-family="system-ui, -apple-system, \'Segoe UI\', sans-serif">',
           '  <title id="titulo-3-3">A entrada cresce a cada chamada, e o cache lê o que se repete</title>',
           f'  <desc id="desc-3-3">{desc}</desc>',
           '  <rect x="0" y="0" width="640" height="520" fill="#ffffff"/>',
           f'  <text x="24" y="32" font-size="16" font-weight="700" fill="{CORES["tinta"]}">c02 e o seguimento s02: '
           'entrada total por chamada</text>',
           f'  <text x="24" y="56" font-size="15" fill="{CORES["suave"]}">histórico completo, cache de prompt, '
           'claude-haiku-5-5, 2026-12-13</text>']
    for marca in range(0, teto + 1, 5000):
        svg.append(f'  <line x1="{x0}" y1="{y(marca):.1f}" x2="{x0 + largura_area}" y2="{y(marca):.1f}" '
                   f'stroke="{CORES["linha"]}" stroke-width="1"/>')
        svg.append(f'  <text x="{x0 - 8}" y="{y(marca) + 5:.1f}" font-size="14" fill="{CORES["suave"]}" '
                   f'text-anchor="end">{br(marca)}</text>')
    for indice, (rotulo, p) in enumerate(barras):
        centro = x0 + passo * (indice + 0.5)
        base, topo = 0, y(0)
        for parte in ("leitura", "escrita", "cheia"):
            # Sem altura mínima, a parte cobrada cheia (poucos tokens) some; a legenda avisa que ela foi engrossada.
            alto = max(p[parte] * escala, MINIMO_PX if parte == "cheia" else 0)
            if alto >= 0.5:
                topo = min(topo, y(base)) - alto
                svg.append(f'  <rect x="{centro - largura / 2:.1f}" y="{topo:.1f}" width="{largura:.1f}" '
                           f'height="{alto:.1f}" fill="{CORES[parte]}"/>')
            base += p[parte]
        svg.append(f'  <text x="{centro:.1f}" y="{topo - 8:.1f}" font-size="14" font-weight="700" '
                   f'fill="{CORES["tinta"]}" text-anchor="middle">{br(base)}</text>')
        svg.append(f'  <text x="{centro:.1f}" y="{y0 + altura + 22}" font-size="14" fill="{CORES["tinta"]}" '
                   f'text-anchor="middle">{rotulo}</text>')
    divisa = x0 + passo * len(um)
    svg.append(f'  <line x1="{divisa:.1f}" y1="{y0 - 10}" x2="{divisa:.1f}" y2="{y0 + altura}" '
               f'stroke="{CORES["tinta"]}" stroke-width="1.5" stroke-dasharray="5 4"/>')
    svg.append(f'  <text x="{divisa - 6:.1f}" y="{y0 - 16}" font-size="14" fill="{CORES["tinta"]}" '
               'text-anchor="end">1º turno</text>')
    svg.append(f'  <text x="{divisa + 6:.1f}" y="{y0 - 16}" font-size="14" fill="{CORES["tinta"]}">2º turno</text>')
    svg.append(f'  <text x="{x0 + largura_area / 2}" y="{y0 + altura + 44}" font-size="14" fill="{CORES["suave"]}" '
               'text-anchor="middle">chamada ao modelo na conversa</text>')
    legenda = (("leitura", "lida do cache"), ("escrita", "escrita no cache"), ("cheia", "cobrada cheia (engrossada)"))
    for i, (parte, nome) in enumerate(legenda):
        lx = 24 + i * 190
        svg.append(f'  <rect x="{lx}" y="{y0 + altura + 62}" width="14" height="14" fill="{CORES[parte]}"/>')
        svg.append(f'  <text x="{lx + 20}" y="{y0 + altura + 74}" font-size="14" fill="{CORES["tinta"]}">{nome}</text>')
    linha = "; ".join(f"{p} {br(c['entrada_total'])}" for p, c in primeiras.items())
    svg.append(f'  <text x="24" y="{y0 + altura + 104}" font-size="14" fill="{CORES["texto_destaque"]}">'
               f'1ª chamada do 2º turno, por política: {linha}</text>')
    svg.append("</svg>")
    return "\n".join(svg) + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    gravados = json.loads((Path("resultados") / "conversas.json").read_text(encoding="utf-8"))
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(desenhar(gravados[CONVERSA]), encoding="utf-8", newline="\n")
    print(f"gravado {SAIDA.name}")


if __name__ == "__main__":
    main()
