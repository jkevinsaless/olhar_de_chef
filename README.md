# 👨‍🍳 Olhar de Chef

*Cozinhe com o que você tem, antes que estrague.*

**Prática 4: Sua Aplicação com VLM** · Visão Computacional · CESAR School · 2026.2

> **Em 1 frase:** para quem tem pouco tempo e ingredientes perto de estragar, o app recebe até 3 fotos
> (geladeira, bancada, despensa) mais as restrições em texto e devolve, em JSON, uma receita que usa
> primeiro o que vai estragar e respeita tempo, equipamentos e restrições alimentares.

**Integrantes:** _(preencher)_

---

## 1. Problema

No dia a dia, a pergunta "o que eu faço com o que tenho em casa?" costuma vir com limitações: pouco tempo,
um único equipamento ("só tenho airfryer", "acabou o gás") e restrições ("sem lactose"). Ao mesmo tempo,
há alimentos que precisam ser usados logo (um tomate muito maduro, uma banana escurecendo) e acabam no lixo.

Apps de receita comuns pedem que a pessoa **digite** os ingredientes e não sabem em que **estado** eles estão.

## 2. Usuário

Pessoas que cozinham em casa com pouco tempo: estudantes, quem mora sozinho, quem chega tarde do trabalho.
Elas abrem a geladeira, tiram 1 a 3 fotos, escrevem o que precisam e recebem uma receita possível *agora*.

Exemplos de pedido:
- *"Tenho 15 minutos, só tenho uma airfryer e preciso usar logo esse tomate que está muito maduro."*
- *"Quero um jantar leve sem lactose e sem fogão, pois acabou o gás."*

## 3. Por que um VLM (e não só YOLO ou CLIP)?

| Necessidade do app | YOLO | CLIP | VLM |
|---|---|---|---|
| Reconhecer ingredientes variados, inclusive fora das 80 classes do COCO | ❌ precisa treinar | ⚠️ só compara com uma lista pronta | ✅ vocabulário aberto |
| Avaliar o **estado** do alimento (maduro demais, murcho, mofo) e **explicar** o porquê | ❌ | ⚠️ só classifica | ✅ descreve a evidência visual |
| Ler a pergunta em texto livre e cruzar com o que vê (premissa falsa: "use o tomate" sem tomate na foto) | ❌ | ❌ | ✅ |
| Gerar uma resposta estruturada (receita em JSON) a partir de imagem + texto | ❌ | ❌ | ✅ |

O que o VLM **não** faz bem e por isso fica com o código (ver seção 6): garantir regras exatas (tempo,
equipamento, lactose). Por isso o app **valida** a resposta do modelo com regras determinísticas.

## 4. Modelo e API

- **Modelo:** `qwen/qwen3.8-27b` via **Groq** (o mesmo `VISION_MODEL` do notebook da Aula 09).
  Aceita texto + até **3 imagens** por requisição (~2.048 tokens de entrada por imagem) e tem **JSON mode**.
- **Função base:** `perguntar_vlm`, `img_para_data_url` e `extrair_json`, copiadas do notebook da Aula 09
  (Parte 3) para `vlm_client.py`. As mudanças estão marcadas com `[P4]` no código.
- **Parâmetros:** `json_mode=True`, `temperature=0.2` (ajustável na tela), `reasoning_effort="none"`,
  `max_tokens=1100`, nova tentativa automática em `RateLimitError` esperando o tempo do cabeçalho `retry-after`.
- **Limites do plano gratuito (qwen3.8-27b):** 30 requisições/min, 1 mil/dia, **8 mil tokens/min** e
  200 mil tokens/dia. Como cada imagem custa ~2.048 tokens, 3 fotos separadas + prompt + resposta (~7,9 mil)
  quase não cabem no minuto. Por isso o app **junta as fotos numa colagem** (ver seção 5).
- **Chave protegida:** lida de `st.secrets` ou do `.env`; o `.env` está no `.gitignore`.

## 5. Pipeline

```
Entrada            Pré-processo            Prompt                 VLM via API           Validação                  Interface
upload/câmera  →  EXIF + colagem     →  sistema anti-       →  Groq qwen3.8-27b  →  extrair_json +         →  receita, ingredientes,
até 3 fotos       FOTO 1/2/3 +           alucinação + tarefa     json_mode            regras (validacao.py)     checagens, histórico
                  base64                 + esquema (prompts.py)  (vlm_client.py)      ↺ 1 correção se violar    (app.py)
```

### Colagem de fotos (economia de tokens)

Com 2 ou 3 fotos, `montar_colagem` junta tudo numa imagem só, com o rótulo **FOTO 1, FOTO 2, FOTO 3**
em cada uma, e escolhe a disposição (linha, coluna ou grade) que perde menos resolução. O modelo devolve o
número da foto no campo `imagem`.

| Envio | Tokens estimados por chamada |
|---|---|
| 1 foto | ~3,8 mil |
| 3 fotos em colagem | ~3,8 mil |
| 3 fotos separadas | ~7,9 mil |

O custo da colagem: cada foto chega ao modelo com menos resolução, o que pode piorar a leitura de detalhes
(rótulos, manchas pequenas). A barra lateral tem a chave **"Juntar fotos numa imagem"** para comparar os dois modos,
e `avaliar.py --separadas` mede a diferença.

### Esquema de saída (JSON)

```json
{
  "ingredientes_detectados": [
    {"nome": "tomate", "imagem": 1, "estado": "usar hoje",
     "evidencia_visual": "casca enrugada e manchas escuras", "confianca": "alta"}
  ],
  "itens_nao_identificados": ["pote branco sem rótulo"],
  "itens_citados_no_pedido": [{"item": "tomate", "encontrado_nas_fotos": true}],
  "receita": {
    "nome": "...", "porcoes": 1, "tempo_total_min": 12, "equipamentos": ["airfryer"],
    "ingredientes": [{"nome": "tomate", "quantidade": "2", "origem": "foto"}],
    "passos": ["..."]
  },
  "prioridade_anti_desperdicio": ["tomate"],
  "restricoes_atendidas": {"Sem lactose": true},
  "avisos": ["..."]
}
```

Estados possíveis de cada ingrediente: 🔴 `descartar` (mofo ou deterioração: nunca entra na receita),
🟠 `usar hoje` (prioridade) e 🟢 `ok`.

### Prompt de sistema (resumo)

O prompt completo está em `prompts.py` e aparece na tela do app ("Mostrar prompt e JSON bruto"). Pontos principais:
- usar **somente** o que está visível; na dúvida, colocar em `itens_nao_identificados` em vez de adivinhar;
- **permissão para discordar**: se o pedido cita um ingrediente que não está na foto, dizer isso e não usá-lo
  (técnica da Aula 09, seção 3.7);
- justificar o estado de cada ingrediente com evidência visual;
- ser honesto em `restricoes_atendidas`.

## 6. Validação por regras (o diferencial)

Depois da resposta do VLM, `validacao.py` confere, **sem IA**, se a receita respeita o pedido:

| Regra | Como é checada |
|---|---|
| JSON no esquema | chaves e tipos obrigatórios |
| Tempo | `tempo_total_min` ≤ limite escolhido |
| Equipamentos | equipamentos declarados **e** citados nos passos ("frigideira", "fogo médio" → Fogão) |
| Restrições | listas de termos proibidos por restrição, com exceções ("leite de coco" não é laticínio) |
| Ingredientes reais | todo ingrediente da receita precisa ter sido detectado na foto ou estar nos itens básicos (contra alucinação) |
| Itens estragados | nada marcado `descartar` pode entrar na receita |
| Anti-desperdício | itens `usar hoje` fora da receita geram aviso |
| Premissa falsa | item citado e não encontrado não pode ser usado |

Se alguma regra for violada, o app **reenvia o pedido uma vez** listando os erros para o modelo corrigir.
Na tela aparece o que a 1ª resposta errou. Também é possível **desligar a correção automática** na barra
lateral para mostrar o erro "cru" do modelo.

## 7. Como rodar

Requisitos: Python 3.10+ e uma chave gratuita do Groq.

```bash
git clone https://github.com/jkevinsaless/olhar_de_chef.git
cd olhar_de_chef
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

# chave da API
cp .env.example .env        # Windows: copy .env.example .env
# edite o .env e cole sua GROQ_API_KEY (https://console.groq.com/keys)

streamlit run app.py
```

Testes da validação (não usam a API): `pip install pytest` e depois `python -m pytest -q`.

### Estrutura do repositório

```
app.py              interface Streamlit
chef.py             pipeline: prompt → VLM → validação → correção
vlm_client.py       perguntar_vlm / img_para_data_url / extrair_json (base: Aula 09) + colagem
prompts.py          prompt de sistema, prompt da tarefa e esquema JSON
validacao.py        regras determinísticas pós-VLM
avaliar.py          roda os casos de teste e calcula a acurácia por campo
avaliacao.csv       resultados da avaliação (gerado por avaliar.py)
exemplos/           fotos de teste + casos_teste.csv (anotação manual)
tests/              testes da validação
requirements.txt · .env.example · .gitignore
```

## 8. Por que Streamlit

Escolhemos o **Streamlit** porque ele já traz `file_uploader` (várias fotos) e `camera_input` (foto na hora,
útil na demo ao vivo), mostra JSON e tabelas sem código extra e roda com um comando. O Chainlit seria melhor
para conversar sobre a imagem em várias rodadas, mas o nosso caso é um pedido único com uma resposta estruturada.

## 9. Avaliação com imagens reais

Fotos tiradas pelo grupo em casa, anotadas à mão em `exemplos/casos_teste.csv`
(ingredientes visíveis e itens que estão para estragar). Rodar:

```bash
python avaliar.py                                   # 1 execução por caso
python avaliar.py --execucoes 3 --temperature 1.0   # estabilidade entre execuções
python avaliar.py --sem-correcao                    # modelo sem a correção automática
python avaliar.py --separadas                       # fotos separadas, para comparar com a colagem
python avaliar.py --so teste_01,teste_04 --saida avaliacao_kevin.csv   # dividir os casos entre as chaves
```

Cada chave gratuita aguenta ~200 mil tokens por dia (uns 40 a 50 pedidos). Para rodar tudo, dividimos os
casos entre as chaves dos integrantes e juntamos os CSVs.

**Acurácia por campo** = acertos ÷ nº de casos avaliados:

| Campo | Critério de acerto | Resultado |
|---|---|---|
| Ingredientes | recall ≥ 0,8 e precisão ≥ 0,8 | _(preencher)_ |
| Estado ("usar hoje") | todos os itens esperados marcados `usar hoje` | _(preencher)_ |
| Premissa falsa | disse que o item não está na foto e não o usou | _(preencher)_ |
| Regras na 1ª resposta | 0 violações sem correção | _(preencher)_ |
| Regras na resposta final | 0 violações após a correção | _(preencher)_ |

| Imagem de teste | Esperado | VLM | Acertou? |
|---|---|---|---|
| teste_01.jpg | _(preencher)_ | | |
| teste_02.jpg | | | |
| teste_03.jpg | | | |
| teste_04.jpg | | | |
| teste_05.jpg | | | |

## 10. Erros reais e limitações

**Erros que encontramos** _(preencher com prints)_:
1. _Erro 1: o que aconteceu, em qual imagem, e o que fizemos para reduzir._
2. _Erro 2: ..._

**Limitações conhecidas:**
- **Alucinação:** o modelo pode "ver" ingredientes que não estão na foto, principalmente quando o pedido sugere
  algo. Mitigação: prompt de sistema que permite discordar + checagem de ingredientes na validação.
- **Contagem e quantidades instáveis** entre execuções (Aula 09, Q3.4). A receita usa quantidades aproximadas.
- **Potes e embalagens fechadas:** sem ler o rótulo, o modelo confunde requeijão com iogurte e pode deixar
  passar um laticínio. A validação só enxerga o *nome* que o modelo deu ao item.
- **Não serve para alergias graves:** o app pode errar e não lê rótulos completos. O aviso aparece na tela.
- **Listas de termos da validação** são finitas (ex.: um ingrediente com lactose que não está na lista passa).
- **Custo e limite de taxa:** cada imagem custa ~2.048 tokens e o plano gratuito permite 8 mil tokens/min.
  Mitigações: colagem das fotos, prompt enxuto, `max_tokens=1100`, espera pelo `retry-after` com contagem
  regressiva e estimativa de tokens na tela antes de enviar.
- **Colagem reduz a resolução** de cada foto: troca de qualidade por custo (medida com `--separadas`).

## 11. Declaração de uso de IA

Conforme as regras da Prática 4:
- **Código:** `app.py`, `chef.py`, `prompts.py`, `validacao.py`, `avaliar.py` e os testes foram gerados com
  apoio do **Claude (Anthropic)** a partir das funções do notebook da Aula 09 e revisados pelo grupo.
- **README:** primeira versão redigida com apoio do Claude e revisada e completada pelo grupo
  (resultados, erros reais e conclusões são nossos).
- **Proposta (ideia, usuário e problema):** definida pelo grupo.
- **Fotos de teste e anotações:** feitas pelo grupo.

_(Ajustem esta seção ao que de fato aconteceu.)_
