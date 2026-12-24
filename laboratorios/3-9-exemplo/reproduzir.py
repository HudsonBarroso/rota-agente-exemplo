"""reproduzir.py: os achados da revisão do código original, postos à prova sem rede e sem chave.

Uso: python reproduzir.py PASTA_DA_COPIA     (uma cópia montada por preparar_copia.py)
Um achado de revisão é uma hipótese. Aqui cada cenário vira algumas linhas de código, e a saída diz se ele acontece.
"""

import os
import sys
import tempfile
from pathlib import Path

FORMATOS = ("123.456.789-00", "123 456 789 00", "123.456.789/00", "(11) 91234-5678", "(11) 91234 5678", "11 9 1234 5678",
            "RG 12.345.678-9", "Joana Alves")


def main(pasta):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(Path(pasta).resolve()))
    os.chdir(pasta)
    import caminhos  # noqa: F401
    import agente_servico
    import banco
    import politica
    import test_servico as base

    print("1. a máscara")
    for texto in FORMATOS:
        print(f"   {texto}: {'passa inteiro' if agente_servico.limpar(texto) == texto else 'mascarado'}")
    pedido = {"resumo": "Cliente de CPF 123 456 789 00 relata vazamento.", "motivo": "Incidente."}
    print(f"   pedido de escrita com o CPF escrito com espaços: {politica.decidir('registrar_escalonamento', pedido, {}, {}).acao}")

    with tempfile.TemporaryDirectory() as temporaria:
        fila = banco.Banco(Path(temporaria) / "fila.db", "0.10")
        for _ in range(200):
            fila.propor("t", base.BOA)
        print(f"2. a fila: 200 pedidos propostos, {len(fila.pendentes())} devolvidos de uma vez, nenhum recusado")

        dia = banco.Banco(Path(temporaria) / "dia.db", "0.0061")
        servico = agente_servico.Servico(base.DADOS, dia, *(getattr(base.Rede(base.responde()), n) for n in
                                                          ("modelo", "embedar", "reranquear")))
        motivos = [servico.consultar("Qual o prazo?", base.HOJE, cliente)["motivo"] for cliente in ("a", "a", "a", "b")]
        print(f"3. o teto do dia, com o cliente a gastando antes: a, a, a, b = {', '.join(motivos)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__.strip())
    main(sys.argv[1])
