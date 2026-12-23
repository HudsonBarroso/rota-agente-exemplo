# A tag diz a versão; o digest fixa os bytes. Conferidos no Docker Hub em 2026-12-22.
FROM python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

# As dependências antes do código: mudar o código não reinstala nada.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# O .dockerignore deixa fora testes, avaliação, scripts de operação e arquivos de ambiente.
COPY . .
RUN useradd --no-create-home servico && mkdir dados && chown servico dados
USER servico

# Nenhum ARG: o Render passa as variáveis do serviço como argumentos de build, e um ARG com o nome de uma chave
# poderia deixá-la gravada na imagem. As chaves só existem quando o contêiner roda.
CMD ["python", "api.py"]
