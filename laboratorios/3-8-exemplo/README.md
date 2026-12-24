# Exemplo da aula 3.8: o agente publicado

O agente defendido da 3.7 atrás de uma API, com chave de acesso, limite por cliente e teto do dia. O README do serviço (rotas, variáveis, publicar, reverter, retirar do ar) é o do repositório público: `repositorio/README.md`. Aqui fica o que só interessa a quem mantém a aula.

## Nesta pasta

- **Serviço:** `api.py`, `porta.py`, `limitador.py`, `banco.py`, `config.py`, `rede.py`, `agente_servico.py`, `gerar_chave.py`.
- **Antes do deploy:** `test_servico.py`, `test_api.py`, `avaliar_sem_rede.py`, `Dockerfile`, `.github/workflows/ci.yml`.
- **Depois do deploy:** `verificar_deploy.py`, `medir_deploy.py`.
- **Medidas:** `resultados/medicoes.jsonl`, de 2026-12-23. `python medir_deploy.py relatorio` refaz a tabela sem rede.
- **Só laboratório:** `preparar_gravacoes.py` (recorta o cache da 3.7), `montar_repositorio.py`, `repositorio/` (os arquivos que só existem no repositório público) e `registro.md`.

Os módulos das aulas anteriores são usados por caminho (`caminhos.py`), sem cópia. Por isso o `Dockerfile` **não constrói a partir desta pasta**: ele é do repositório montado, em que tudo está junto.

## Rodar sem rede

```bash
python -m unittest test_servico test_api
python avaliar_sem_rede.py
```

## Montar o repositório público

```bash
python montar_repositorio.py CAMINHO/DE/UMA/PASTA/NOVA
```

A lista de arquivos é explícita. O script para, sem gravar nada, se achar chave, caminho de máquina, dado pessoal ou linha de solução de exercício. Rode os dois comandos acima dentro da pasta gerada antes de publicar.
