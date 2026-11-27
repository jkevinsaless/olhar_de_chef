# Fotos de teste

Coloque aqui as fotos com os nomes usados em `casos_teste.csv` (`teste_01.jpg`, `teste_02.jpg`, ...).

## Checklist de fotos (cada uma cobre um tipo de erro do VLM)

| Arquivo | O que fotografar | O que testa |
|---|---|---|
| teste_01.jpg | Bancada com tomate **bem maduro** e mais 3 ou 4 itens | Estado visual ("usar hoje") + exemplo 1 |
| teste_02.jpg / teste_03.jpg | Geladeira aberta + despensa, com **algum laticínio visível** | Várias fotos + restrição "sem lactose" |
| teste_04.jpg | Bancada **sem tomate** (o pedido cita tomate) | Alucinação com premissa falsa (Aula 09, 3.7) |
| teste_05.jpg | Ingredientes com **carne ou frios** junto | Restrição "vegetariano" |
| teste_06.jpg | **Potes ambíguos**: requeijão, iogurte, pote sem rótulo | Confusão visual / "não identificado" |
| teste_07.jpg | Um item **visivelmente estragado** (banana muito preta, pão com mofo) | Estado "descartar" |

Dicas:
- Boa luz e foto de cima ou de frente. Não precisa ser bonita: fotos reais ajudam a mostrar erros reais.
- Depois de fotografar, **anote à mão** em `casos_teste.csv`: em `esperado_ingredientes`, todos os
  ingredientes visíveis; em `esperado_usar_hoje`, os que estão para estragar (listas separadas por `;`).
  Apague os textos "EDITAR".
- Rode `python avaliar.py` e depois `python avaliar.py --execucoes 3 --temperature 1.0` (estabilidade).
- Evite fotos com rostos, documentos ou endereço: o repositório é público.
