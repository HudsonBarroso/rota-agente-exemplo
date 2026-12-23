"""limitador.py: quantas requisições cada cliente faz por minuto, em janela deslizante.

Guarda a hora das últimas requisições aceitas de cada cliente. A memória é do processo: reiniciou, zerou. Serve a um
processo só. Só biblioteca padrão.
"""

import math
import time
from collections import defaultdict, deque

JANELA_S = 60.0


class JanelaPorCliente:
    def __init__(self, maximo, relogio=time.monotonic):
        self.maximo, self.relogio, self.aceitas = maximo, relogio, defaultdict(deque)

    def espera(self, cliente):
        """0 e a requisição conta; ou os segundos até a próxima vaga, e ela não conta."""
        agora, dele = self.relogio(), self.aceitas[cliente]
        while dele and agora - dele[0] >= JANELA_S:
            dele.popleft()
        if len(dele) >= self.maximo:
            return math.ceil(JANELA_S - (agora - dele[0]))
        dele.append(agora)
        return 0
