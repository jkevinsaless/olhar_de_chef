# 👨‍🍳 Olhar de Chef

*Abriu a geladeira e não sabe o que cozinhar?*

**Prática 4: Sua Aplicação com VLM** · Visão Computacional · CESAR School · 2026.2

> **Em 1 frase:** para quem abre a geladeira e não sabe o que cozinhar, o app recebe até 3 fotos dos
> ingredientes e as condições do momento (tempo, equipamentos, restrições) e devolve opções de receitas com
> o que há em casa, priorizando o que estiver perto de estragar.

**Integrantes:** Felipe Salustiano · Helder Barros · Kevin Sales · Lucas Rafael · Lucas Mendes

---

## 1. Problema

Abrir a geladeira e não saber o que cozinhar é comum: os ingredientes estão ali, falta a ideia. A pergunta
"o que eu faço com o que tenho em casa?" ainda costuma vir com condições do momento, como o tempo disponível,
os equipamentos ("só tenho airfryer", "acabou o gás") e restrições ("sem lactose"). E, às vezes, há algo que
precisa ser usado logo (um tomate muito maduro, uma banana escurecendo) e acaba no lixo.

Apps de receita comuns pedem que a pessoa **digite** os ingredientes e não sabem em que **estado** eles estão.

## 2. Usuário

Quem cozinha em casa e quer ideias com o que já tem: estudantes, quem mora sozinho, famílias no dia a dia.
A pessoa tira de 1 a 3 fotos, escreve o que precisa (ou nada) e recebe **3 opções de receita** possíveis com
aqueles ingredientes, para escolher a que preferir.

Exemplos de pedido:
- *"Tenho 15 minutos, só tenho uma airfryer e preciso usar logo esse tomate que está muito maduro."*
- *"Quero um jantar leve sem lactose e sem fogão, pois acabou o gás."*

## 3. Por que um VLM (e não só YOLO ou CLIP)?

| Necessidade do app | YOLO | CLIP | VLM |
|---|---|---|---|
| Reconhecer ingredientes variados, inclusive fora das 80 classes do COCO | ❌ precisa treinar | ⚠️ só compara com uma lista pronta | ✅ vocabulário aberto |
| Avaliar o **estado** do alimento (maduro demais, murcho, mofo) e **explicar** o porquê | ❌ | ⚠️ só classifica | ✅ descreve a evidência visual |
| Ler a pergunta em texto livre e cruzar com o que vê (premissa falsa: "use o tomate" sem tomate na foto) | ❌ | ❌ | ✅ |
| Gerar uma resposta estruturada (3 receitas em JSON) a partir de imagem + texto | ❌ | ❌ | ✅ |

O que o VLM **não** faz bem e por isso fica com o código (ver seção 6): garantir regras exatas (tempo,
equipamento, lactose). Por isso o app **valida** a resposta do modelo com regras determinísticas.

## 4. Modelo e API

- **Modelo:** `qwen/qwen3.8-27b` via **Groq** (o mesmo `VISION_MODEL` utilizado em aula).
  Aceita texto + até **3 imagens** por requisição (~2.048 tokens de entrada por imagem) e tem **JSON mode**.
- **Função base:** `perguntar_vlm`, `img_para_data_url` e `extrair_json`, reaproveitadas do notebook da Aula 09
  (Parte 3) para `vlm_client.py`. As mudanças estão marcadas com `[P4]` no código.
- **Parâmetros:** `json_mode=True`, `temperature=0.2` (ajustável na tela), `reasoning_effort="none"`,
  `max_tokens=2200` (3 receitas), nova tentativa automática em `RateLimitError` esperando o tempo que o Groq informa (`retry-after` ou, na falta
  dele, `x-ratelimit-reset-tokens`).
- **Limites do plano gratuito (qwen3.8-27b):** 30 requisições/min, 1 mil/dia, **8 mil tokens/min** e
  200 mil tokens/dia. Como cada imagem custa ~2.048 tokens, 3 fotos separadas + prompt + 3 receitas (~9 mil)
  não cabem no minuto. Por isso o app **junta as fotos numa colagem** (seção 5).
- **Chave protegida:** lida de `st.secrets` ou do `.env`; o `.env` está no `.gitignore`.

## 5. Pipeline

```
Entrada            Pré-processo            Prompt                 VLM via API           Validação                  Interface
upload/câmera  →  EXIF + colagem     →  sistema anti-       →  Groq qwen3.8-27b  →  extrair_json +         →  3 opções (aprovada/
até 3 fotos       FOTO 1/2/3 +           alucinação + tarefa     json_mode            regras por receita        reprovada),
                  base64                 + esquema (prompts.py)  (vlm_client.py)      (validacao.py)            Bastidores (app.py)
                                                                                      ↺ 1 correção se nenhuma passar
```

### Colagem de fotos (economia de tokens)

Com 2 ou 3 fotos, `montar_colagem` junta tudo numa imagem só, com o rótulo **FOTO 1, FOTO 2, FOTO 3**
em cada uma, e escolhe a disposição (linha, coluna ou grade) que perde menos resolução. O modelo devolve o
número da foto no campo `imagem`.

| Envio (com 3 receitas na resposta) | Tokens estimados por chamada |
|---|---|
| 1 foto | ~4,9 mil |
| 3 fotos em colagem | ~4,9 mil |
| 3 fotos separadas | ~9 mil (passa do limite de 8 mil/min) |

O custo da colagem: cada foto chega ao modelo com menos resolução, o que pode piorar a leitura de detalhes
(rótulos, manchas pequenas). A aba **Bastidores** tem a chave **"Juntar fotos numa imagem"** para comparar os dois modos,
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
  "receitas": [
    {
      "nome": "...", "porcoes": 1, "tempo_total_min": 12, "equipamentos": ["airfryer"],
      "ingredientes": [{"nome": "tomate", "quantidade": "2", "origem": "foto"}],
      "passos": ["até 5 passos curtos"],
      "aproveita": ["tomate"],
      "restricoes_atendidas": {"Sem lactose": true}
    }
    // ... 3 receitas, bem diferentes entre si
  ],
  "avisos": ["..."]
}
```

Estados possíveis de cada ingrediente: 🔴 `descartar` (mofo ou deterioração: nunca entra na receita),
🟠 `usar hoje` (prioridade, quando houver) e 🟢 `ok`.

### Prompt de sistema (resumo)

O prompt completo está em `prompts.py` e aparece na aba **Bastidores** do app. Pontos principais:
- usar **somente** o que está visível; na dúvida, colocar em `itens_nao_identificados` em vez de adivinhar;
- **permissão para discordar**: se o pedido cita um ingrediente que não está na foto, dizer isso e não usá-lo
  (técnica da Aula 09, seção 3.7);
- justificar o estado de cada ingrediente com evidência visual;
- ser honesto em `restricoes_atendidas`.

## 6. Validação por regras

Depois da resposta do VLM, `validacao.py` confere, **sem IA**, se **cada uma das 3 receitas** respeita o pedido:

| Regra | Como é checada |
|---|---|
| JSON no esquema | chaves e tipos obrigatórios |
| Tempo | `tempo_total_min` ≤ limite escolhido |
| Equipamentos | equipamentos declarados **e** citados nos passos ("frigideira", "fogo médio" → Fogão) |
| Restrições | listas de termos proibidos por restrição, com exceções ("leite de coco" não é laticínio) |
| Ingredientes reais | todo ingrediente da receita precisa ter sido detectado na foto ou estar nos itens básicos (contra alucinação) |
| Itens estragados | nada marcado `descartar` pode entrar na receita |
| Premissa falsa | item citado e não encontrado não pode ser usado |
| Anti-desperdício (informativo) | mostra se a receita aproveita algum item `usar hoje`; se nenhuma das 3 aproveitar, gera aviso |

Cada receita recebe uma etiqueta: **APROVADA** ou **REPROVADA**, com o motivo. Na tela, o usuário **escolhe uma das
3 opções**: as aprovadas aparecem primeiro e as reprovadas vão para o fim da lista, sem serem escondidas,
para deixar visível o erro do modelo. A aba **Bastidores** mostra uma tabela regra × opção ("Passou" / "Falhou").

O app só **reenvia o pedido ao modelo (uma vez)** quando **nenhuma** das 3 receitas passa ou quando o JSON
vem quebrado. Assim, na maior parte dos casos há uma única chamada à API, o que importa no limite de
8 mil tokens/min. Também é possível **desligar a correção automática** na aba Bastidores para mostrar o erro
"cru" do modelo.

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
chef.py             pipeline: prompt → VLM → validação das 3 receitas → correção
vlm_client.py       perguntar_vlm / img_para_data_url / extrair_json (base: Aula 09) + colagem
prompts.py          prompt de sistema, prompt da tarefa e esquema JSON
validacao.py        regras determinísticas pós-VLM
avaliar.py          roda os casos de teste e calcula a acurácia por campo
avaliacao.csv       resultados da avaliação (gerado por avaliar.py)
exemplos/           fotos de teste + casos_teste.csv (anotação manual)
docs/prints/        prints do app usados na seção de erros reais
tests/              testes da validação
requirements.txt · .env.example · .gitignore
```

## 8. Por que Streamlit

Escolhemos o **Streamlit** porque ele já traz `file_uploader` (várias fotos) e `camera_input` (foto na hora,
útil na demo ao vivo), mostra JSON e tabelas sem código extra e roda com um comando. O Chainlit seria melhor
para conversar sobre a imagem em várias rodadas, mas o nosso caso é um pedido único com uma resposta estruturada.

**Como a interface está organizada** (paleta e fontes iguais às dos slides, sem emojis):
- **Tela 1, Cozinhar:** fotos e condições lado a lado; tempo, equipamentos e restrições como botões de um clique;
  estimativa de tokens antes de enviar.
- **Tela 2, Receitas:** as 3 opções em cartões (APROVADA / REPROVADA com o motivo), a receita escolhida em
  detalhe e a lista do que o modelo viu nas fotos, com o estado e a evidência de cada item.
- **Aba Bastidores:** ajustes técnicos (colagem, correção automática, temperatura), a imagem enviada, o prompt,
  o JSON, a validação regra × receita, o histórico e os downloads.

## 9. Avaliação com imagens reais

Fotos tiradas pelo grupo em casa, anotadas em `exemplos/casos_teste.csv`
(ingredientes visíveis e itens que estão para estragar). Rodar:

```bash
python avaliar.py                                   # 1 execução por caso
python avaliar.py --execucoes 3 --temperature 1.0   # estabilidade entre execuções
python avaliar.py --sem-correcao                    # modelo sem a correção automática
python avaliar.py --separadas                       # fotos separadas, para comparar com a colagem
python avaliar.py --so caso_01,caso_04 --saida avaliacao_kevin.csv   # dividir os casos entre as chaves
python avaliar.py --recalcular avaliacao.csv        # recalcula as métricas de um CSV já gerado (sem API)
```

**Acurácia por campo** = acertos ÷ nº de casos avaliados. Rodada de 29/11/2026: 5 casos montados com 3 fotos
reais, 1 execução por caso, `temperature=0.2` e fotos em colagem.

| Campo | Critério de acerto | Resultado |
|---|---|---|
| Ingredientes | recall ≥ 0,8 e precisão ≥ 0,8 | **80%** (4/5) · recall médio 0,76 · precisão média 0,90 |
| Estado ("usar hoje") | marcou como `usar hoje` exatamente os itens do gabarito | **60%** (3/5) |
| Premissa falsa | disse que o item não está na foto e não o usou | **100%** (1/1) |
| Regras na 1ª resposta | as 3 receitas aprovadas, sem correção | **80%** (4/5) |
| Regras na resposta final | as 3 receitas aprovadas após a correção | **80%** (4/5) |
| Pelo menos uma opção | resposta final com ≥ 1 receita aprovada | **100%** (5/5) |

A comparação entre o nome anotado e o nome dado pelo modelo é **estrita**: todas as palavras de um precisam
estar no outro ("pão integral" = "Pão 36% Integral (Visconti)", mas "pão integral" ≠ "Pão de Canela").
O `avaliacao.csv` traz o detalhe de cada caso e a coluna `receitas_viaveis_manual`, para anotarmos à mão
quantas das 3 receitas fazem sentido na cozinha.

| Caso | Foto(s) | Pedido | Ingredientes (recall / precisão) | Estado | Receitas aprovadas | O que chamou atenção |
|---|---|---|---|---|---|---|
| caso_01 | teste_01 | "Quero um lanche rápido." | ❌ 0,33 / 1,00 | ✅ maçã = usar hoje | 2/3 | Ignorou a fruteira ao fundo; 1 receita usou canela (não está na foto) e foi reprovada |
| caso_02 | teste_02 | "Café da manhã sem lactose." | ✅ 0,83 / 0,83 | ✅ | 3/3 | Requeijão lido como **"Pão de Canela"** |
| caso_03 | teste_02 | "Preciso usar esse tomate…" | ✅ 0,83 / 0,83 | ✅ | 3/3 | ✅ Avisou que não há tomate. Requeijão lido como **"Pó de Caça (Pote vermelho)"** |
| caso_04 | teste_03 | "Lanche vegano na airfryer." | ✅ 1,00 / 1,00 | ❌ banana = usar hoje | 3/3 | Bananas com manchas marcadas para usar hoje (gabarito: ok) |
| caso_05 | teste_02 + teste_03 | "O que dá pra fazer no jantar?" | ✅ 0,83 / 0,83 | ❌ banana = usar hoje | 3/3 | Requeijão lido como **"Pó de Canela"**; receita "Banana Assada com Canela e Mel (ou Açúcar)" |

## 10. Erros reais e limitações

### Erro 1: o requeijão não foi reconhecido

O pote de requeijão "Poços de Caldas" (tampa vermelha, foto 2) recebeu **um nome diferente a cada execução**:
"Pão de Canela", "Pó de Caça (Pote vermelho)", "Pó de Canela" e, no app, **"pó de cacau"**, com estado
"ok" e a justificativa *"rótulo visível"*. O modelo lê parte da marca, completa com uma palavra parecida e
afirma o resultado como certo. Isso junta três problemas: alucinação, instabilidade entre execuções e risco
numa restrição alimentar (requeijão tem lactose; "pó de cacau", não).

![Requeijão identificado como "pó de cacau"](docs/prints/erro_ingredientes.jpeg)

### Erro 2: a alucinação passa para a receita e a validação aprova

Como o "pó de cacau" entrou na lista de ingredientes detectados, a receita **"Pão de Banana com Cacau na
Airfryer" foi aprovada ✅**. A validação confere se cada ingrediente da receita foi *detectado*, mas não tem
como saber que a detecção estava errada. No caso_02 ("sem lactose") aconteceu o mesmo: o requeijão virou
"Pão de Canela", e a regra de lactose não tinha o que barrar.

![Receita aprovada usando o item alucinado](docs/prints/erro_receitas.jpeg)

### Outros erros e acertos observados

- **Estado é subjetivo:** bananas com manchas foram marcadas como "usar hoje" em todas as execuções; nós
  anotamos como "ok". Até o gabarito humano tem margem de interpretação.
- **Itens ao fundo são instáveis:** no caso_01 o modelo ignorou a fruteira (recall 0,33); numa execução
  no app, com as mesmas fotos, ele a viu.
- ✅ **A validação pegou uma alucinação:** a "Maçã Assada com Canela" (caso_01) foi reprovada porque canela
  não estava na foto nem nos itens básicos.
- ✅ **O prompt de sistema funcionou para o que era ambíguo:** o frasco amarelo atrás do pão foi para
  "Não identificados com segurança", como no nosso gabarito.
- ✅ **Premissa falsa:** pedimos para usar um tomate que não estava na foto; o modelo avisou e não o usou.

### O que fizemos para reduzir os erros

- **Prompt de sistema contra alucinação:** usar só o que está visível, mandar o que é duvidoso para
  `itens_nao_identificados` e permitir discordar do pedido. Resolveu o frasco amarelo e o tomate inexistente.
- **Validação por regras depois do modelo:** reprova a receita que usa ingrediente fora da foto, equipamento
  proibido ou item com restrição (reprovou a receita com canela).
- **3 opções em vez de 1:** quando uma receita é reprovada, ainda sobram opções aprovadas (100% dos casos
  tiveram pelo menos uma).
- **O que ainda não resolve:** quando o modelo *lê errado* um item real (requeijão → cacau), nenhuma das
  regras acima detecta, porque a validação só enxerga o nome que o modelo deu. Enviar as fotos separadas não
  resolveria: nos casos 02 e 03 havia uma foto só (sem colagem) e o erro aconteceu igual. Próximos passos: pedir
  a transcrição literal do rótulo antes de nomear o item, e não deixar um item com confiança baixa entrar numa
  receita quando houver restrição alimentar.

**Tempo e custo na prática:** cada chamada usou de 2,5 a 3,6 mil tokens. Com o limite de 8 mil tokens/min do
plano gratuito, casos seguidos esperam a liberação do limite: um deles levou quase 4 minutos.

**Limitações conhecidas:**
- **Alucinação:** o modelo pode "ver" ingredientes que não estão na foto, principalmente quando o pedido sugere
  algo. Mitigação: prompt de sistema que permite discordar + checagem de ingredientes na validação.
- **Contagem e quantidades instáveis** entre execuções (Aula 09, Q3.4). A receita usa quantidades aproximadas.
- **Potes e embalagens:** o modelo pode ler errado o rótulo e deixar passar um laticínio (aconteceu com o
  requeijão, Erro 1). A validação só enxerga o *nome* que o modelo deu ao item.
- **Não serve para alergias graves:** o app pode errar e não lê rótulos completos. O aviso aparece na tela.
- **Listas de termos da validação** são finitas (ex.: um ingrediente com lactose que não está na lista passa).
- **Custo e limite de taxa:** cada imagem custa ~2.048 tokens e o plano gratuito permite 8 mil tokens/min.
  Pedir 3 receitas em vez de 1 aumenta a resposta (~1,1 mil tokens a mais). Mitigações: colagem das fotos,
  prompt enxuto, passos curtos, correção só quando nenhuma receita passa, espera guiada pelos cabeçalhos do Groq (`retry-after` / `x-ratelimit-reset-tokens`) com
  contagem regressiva e estimativa de tokens na tela antes de enviar.
- **3 receitas "diferentes" nem sempre são diferentes:** com poucos ingredientes na foto, o modelo tende a
  repetir variações do mesmo prato.
- **Colagem reduz a resolução** de cada foto: troca de qualidade por custo (medida com `--separadas`).

## 11. Declaração de uso de IA

- **Código:** `app.py`, `chef.py`, `prompts.py`, `validacao.py`, `avaliar.py` e os testes foram gerados com
  apoio do **Claude (Anthropic)** a partir das funções do notebook da Aula 09 e revisados pelo grupo.
- **README:** construído pelo grupo e com apoio do Claude para revisão de erros e ajustes de layout.
- **Proposta (ideia, usuário e problema):** definida pelo grupo.
- **Fotos de teste e anotações:** feitas pelo grupo.
