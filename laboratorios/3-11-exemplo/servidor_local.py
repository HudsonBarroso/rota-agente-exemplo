"""servidor_local.py: uma API de Mensagens de mentira, nesta máquina, para ver o que o ChatAnthropic envia de fato.

Guarda o corpo de cada pedido e responde o que a função recebida mandar: (status, corpo). Só biblioteca padrão.
"""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@contextmanager
def servir(responder_):
    """Entrega (endereço, lista de corpos recebidos)."""
    recebidos = []

    class Pedido(BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = self.rfile.read(int(self.headers.get("content-length", 0)))
            try:
                corpo = json.loads(corpo)
            except ValueError:
                pass  # o envio do LangSmith vai comprimido
            recebidos.append(corpo)
            status, resposta = responder_(corpo)
            dados = json.dumps(resposta).encode("utf-8")
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        do_GET = do_POST

        def log_message(self, *_):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
    fio = threading.Thread(target=servidor.serve_forever, daemon=True)
    fio.start()
    try:
        yield f"http://127.0.0.1:{servidor.server_port}", recebidos
    finally:
        servidor.shutdown()
        servidor.server_close()
        fio.join()
