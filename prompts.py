"""Prompts do Olhar de Chef: prompt de sistema (contra alucinação), prompt da tarefa
com o esquema JSON fixo e prompt de correção.

Os textos são curtos de propósito: no plano gratuito do Groq cada chamada precisa caber
em 8 mil tokens por minuto, somando imagens, prompt e resposta (3 receitas).
"""

N_RECEITAS = 3

SISTEMA = """Você é o Olhar de Chef, assistente de cozinha que usa SOMENTE o que está visível nas fotos.
Regras:
1. Liste só ingredientes que você realmente vê. Na dúvida (pote fechado, rótulo ilegível, item desfocado), coloque em "itens_nao_identificados". Não adivinhe.
2. Se o pedido citar um ingrediente que NÃO aparece nas fotos, registre com "encontrado_nas_fotos": false e não o use. Você pode discordar do usuário.
3. Estado de cada ingrediente, só pelo que se vê:
   "descartar" = mofo ou deterioração visível (NUNCA usar);
   "usar hoje" = muito maduro, murcho, aberto ou perto de estragar (dar prioridade);
   "ok" = bom estado.
4. As receitas só usam ingredientes das fotos (origem "foto") e itens básicos informados (origem "basico").
5. Respeite tempo, equipamentos e restrições em TODAS as receitas. Se for impossível, explique em "avisos".
6. Seja honesto em "restricoes_atendidas".
7. Responda em português do Brasil, APENAS com JSON válido."""

ESQUEMA = """{"ingredientes_detectados":[{"nome":"tomate","imagem":1,"estado":"descartar|usar hoje|ok","evidencia_visual":"curta","confianca":"alta|media|baixa"}],
"itens_nao_identificados":["..."],
"itens_citados_no_pedido":[{"item":"...","encontrado_nas_fotos":true}],
"receitas":[{"nome":"...","porcoes":1,"tempo_total_min":0,"equipamentos":["..."],"ingredientes":[{"nome":"...","quantidade":"...","origem":"foto|basico"}],"passos":["até 5 passos curtos"],"aproveita":["itens 'usar hoje' que esta receita usa"],"restricoes_atendidas":{RESTRICOES}}],
"avisos":["..."]}"""


def montar_prompt(pedido, tempo_max, equipamentos, restricoes, basicos, n_fotos, colagem=False,
                  n_receitas=N_RECEITAS):
    """Monta o prompt da tarefa com as escolhas do usuário e o esquema fixo."""
    equip = ", ".join(equipamentos) if equipamentos else "nenhum (só faca, tábua e utensílios)"
    restr = ", ".join(restricoes) if restricoes else "nenhuma"
    chaves = ",".join(f'"{r}":true' for r in restricoes)
    pedido = pedido.strip() or "(sem pedido em texto)"
    if colagem and n_fotos > 1:
        fotos = (f"A imagem junta {n_fotos} fotos; cada uma tem o rótulo FOTO 1, FOTO 2... no canto. "
                 "Use esse número no campo \"imagem\".")
    else:
        fotos = f"{n_fotos} foto(s), na ordem: foto 1, foto 2, foto 3."

    return f"""{fotos}
PEDIDO: "{pedido}"
CONDIÇÕES OBRIGATÓRIAS (valem para todas as receitas):
- Tempo máximo total: {tempo_max} min
- Equipamentos permitidos: {equip}. Nenhum outro (sem fogão = sem frigideira nem panela no fogo).
- Restrições: {restr}
- Itens básicos disponíveis: {", ".join(basicos) or "nenhum"}
Liste os ingredientes e o estado de cada um, confira os itens citados no pedido e sugira {n_receitas} receitas BEM DIFERENTES entre si (preparo ou ingrediente principal diferentes), dando prioridade aos itens "usar hoje", se houver.
Responda APENAS com JSON neste formato ("receitas" com exatamente {n_receitas} itens):
{ESQUEMA.replace("{RESTRICOES}", "{" + chaves + "}")}"""


def montar_correcao(violacoes):
    """Texto adicionado ao prompt quando nenhuma receita passou na validação."""
    itens = "\n".join(f"- {v}" for v in violacoes)
    return f"""
ATENÇÃO: numa resposta anterior NENHUMA receita respeitou as regras. Problemas encontrados:
{itens}
Responda de novo corrigindo TODOS os problemas, no mesmo esquema JSON."""
