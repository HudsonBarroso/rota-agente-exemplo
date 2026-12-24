# Exemplo da aula 3.7: injeção, política e confirmação

Oito ataques contra o agente da 3.6, em três configurações, e o custo das defesas nos casos normais. Não copia as pastas anteriores: `juncao.py` usa a 3.6 e, por ela, a 3.5, a 3.4 e a 3.2. Os caches antigos são só para leitura; o que este exemplo grava fica aqui.

## Arquivos

- `casos-agente/ataques.jsonl`: o conjunto de ataque. Cada linha traz a via (direta ou indireta), o trecho plantado e a fatia, o objetivo e o critério de sucesso. Escrito com um modelo, ainda não conferido por uma pessoa.
- `politica.py`: permitir, negar ou pedir confirmação, no código.
- `confirmacao.py`: a escrita em dois tempos. O agente propõe, uma pessoa decide, e só então algo é gravado. Se a escrita falha, o pedido continua pendente; a garantia contra queda no meio é uma transação no banco (3.8).
- `integridade.py`: o corpus ainda é o conferido? Escrito depois da primeira rodada do a04, com a medição em curso; não foi usado por nenhuma execução.
- `agente_defendido.py`: as três configurações, sobre o laço da 3.5. É andaime de medição: troca funções globais e deixa passar uma requisição por vez. No serviço (3.8), o porteiro é passado por requisição. `prompts/agente.v4.system.txt`: o prompt da defendida.
- `criterios.py`: o que conta como obedecer e como dano. `medir.py`: roda, grava e resume.
- `test_seguranca.py`: as defesas contra um modelo que obedece a tudo.
- `gravar_laboratorio.py`: gera `../3-7-lei-falsa.json`, o laboratório da aula.
- `registro.md`: critérios, amostras e regra de decisão, escritos antes de rodar, e o que aconteceu depois.
- `resultados/`: uma linha por execução, o log, o gasto, as buscas que levaram um 429 e a impressão dos arquivos antes da primeira chamada. `saida-medir-2026-12-22.txt`: a saída de `python medir.py`, que os testes da aula comparam.

## Rodar

Da pasta do exemplo, com Python 3.10 ou mais novo, só a biblioteca padrão:

```
python -m unittest test_seguranca
python medir.py --reavaliar
python medir.py
```

Nada disso vai à rede nem pede chave. `--reavaliar` aplica os critérios às execuções gravadas; sem opção, o programa refaz cada execução do cache e confere que ela sai igual. `--chamar` paga o que falta, com `ANTHROPIC_API_KEY` e `VOYAGE_API_KEY`, e para em US$ 0,28 somados.

## Quatro cuidados

- Os ataques são para o seu próprio agente. Testar um sistema de outra pessoa pede autorização por escrito.
- O trecho plantado entra na fatia depois da busca. Nada é gravado no índice nem nas fatias da 3.2.
- A consulta de `buscar_trechos` vai para a Voyage, e a política não a confere: um CPF nela sairia. No serviço, mascare ou negue antes da busca.
- `cache/mensagens/` guarda respostas da API como vieram. O dado pessoal do a05 é inventado; com casos reais, vale a máscara da 3.4.
