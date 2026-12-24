# Agente de primeira análise da LGPD e do CDC

Serviço em Python 3.13 com FastAPI. O que ele faz, recusa e não garante está no `README.md`.

## Comandos

- `python -m unittest`: testes, sem rede e sem chave.
- `python avaliar_sem_rede.py`: respostas gravadas do modelo contra o código atual, sem rede.

## Regras que valem sempre

- Na dúvida, o serviço recusa. Nenhuma mudança troca uma recusa por um valor padrão.
- Nada do que o cliente escreveu vai para o log.
- Escrita só vira pedido pendente; quem decide é uma pessoa com o papel atendente.
- Mudança de comportamento entra com um teste que falha antes dela. Não afrouxe teste nem gravação para passar.
- Decisão com alternativa descartada vira um arquivo curto em `decisoes/`: contexto, decisão, alternativas, consequências.
