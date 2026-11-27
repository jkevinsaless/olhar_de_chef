"""Validação por regras da resposta do VLM.

O VLM gera a receita; este módulo confere, com código determinístico, se ela
respeita o que o usuário pediu. Nada aqui usa IA: são listas de termos e regras.
"""

import re
import unicodedata

# --------------------------------------------------------------------------- texto


def normalizar(texto):
    """minúsculas, sem acento, espaços simples."""
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", texto.lower()).strip()


# Palavras que não identificam o ingrediente (evita casar "cheiro verde" com "pimentão verde")
_PALAVRAS_GENERICAS = {
    "com", "sem", "para", "dos", "das", "uma", "uns", "umas", "gosto", "verde", "vermelho", "vermelha",
    "amarelo", "amarela", "roxo", "roxa", "branco", "branca", "preto", "preta", "maduro", "madura",
    "picado", "picada", "ralado", "ralada", "fresco", "fresca", "inteiro", "inteira", "pedaco",
    "fatia", "cozido", "cozida", "grande", "pequeno", "pequena", "medio", "media", "folha", "molho",
    "lata", "pacote", "pote", "unidade", "colher", "xicara", "fatiado", "fatiada", "cortado", "cortada",
}


def _tokens(texto):
    # palavras com 3+ letras, sem plural simples ("tomates" -> "tomate")
    out = set()
    for p in re.findall(r"[a-z]{3,}", normalizar(texto)):
        if p in _PALAVRAS_GENERICAS or p.rstrip("s") in _PALAVRAS_GENERICAS:
            continue
        out.add(p[:-1] if p.endswith("s") and len(p) > 3 else p)
    return out


def mesmo_ingrediente(a, b):
    """Casamento aproximado de nomes: 'tomates maduros' ~ 'tomate'."""
    ta, tb = _tokens(a), _tokens(b)
    return bool(ta & tb)


def _contem_termo(texto, termos, excecoes=()):
    """Devolve o primeiro termo proibido encontrado (com fronteira de palavra)."""
    t = normalizar(texto)
    for exc in excecoes:  # remove primeiro as exceções ("leite de coco" não é laticínio)
        t = t.replace(normalizar(exc), " ")
    for termo in termos:
        if re.search(r"\b" + re.escape(normalizar(termo)) + r"(s|es)?\b", t):
            return termo
    return None


# ----------------------------------------------------------------------- restrições

_LATICINIOS = ["leite", "queijo", "manteiga", "requeijao", "creme de leite", "iogurte", "nata",
               "mussarela", "mucarela", "muzarela", "parmesao", "ricota", "leite condensado",
               "chantilly", "cream cheese", "catupiry", "coalhada", "doce de leite", "cheddar",
               "provolone", "gorgonzola", "leite em po", "whey"]
_SEM_LACTOSE_OK = ["leite de coco", "leite vegetal", "leite de amendoa", "leite de aveia",
                   "leite de soja", "leite de castanha", "leite de arroz", "sem lactose",
                   "zero lactose", "manteiga de amendoim", "manteiga de cacau", "creme de leite de coco",
                   "queijo vegano", "queijo vegetal"]

_GLUTEN = ["farinha de trigo", "trigo", "pao", "macarrao", "massa", "cevada", "centeio", "malte",
           "biscoito", "bolacha", "torrada", "farinha de rosca", "empanado", "cuscuz marroquino",
           "lasanha", "pizza", "wrap", "tortilha de trigo", "molho shoyu", "shoyu"]
_SEM_GLUTEN_OK = ["sem gluten", "pao de queijo", "macarrao de arroz", "massa de tapioca",
                  "pao sem gluten", "massa sem gluten", "shoyu sem gluten"]

_CARNES = ["carne", "frango", "peixe", "presunto", "bacon", "linguica", "salsicha", "atum",
           "sardinha", "camarao", "calabresa", "peito de peru", "mortadela", "salame", "costela",
           "figado", "bife", "porco", "lombo", "charque", "carne seca", "frutos do mar", "lula",
           "polvo", "bacalhau", "caldo de carne", "caldo de galinha", "galinha", "file de frango",
           "hamburguer", "almondega", "pepperoni", "anchova"]
_VEGETARIANO_OK = ["carne de soja", "carne vegetal", "proteina de soja", "proteina texturizada",
                   "hamburguer vegetal", "hamburguer de grao", "hamburguer vegano", "caldo de legumes"]

_ORIGEM_ANIMAL = _CARNES + _LATICINIOS + ["ovo", "gema", "clara de ovo", "mel", "gelatina", "maionese"]
_VEGANO_OK = _VEGETARIANO_OK + _SEM_LACTOSE_OK + ["maionese vegana", "maionese de"]

_ACUCAR = ["acucar", "leite condensado", "mel", "xarope", "melado", "rapadura", "chocolate ao leite",
           "doce de leite", "refrigerante", "achocolatado", "geleia", "goiabada", "calda"]
_SEM_ACUCAR_OK = ["sem acucar", "zero acucar", "adocante", "geleia sem acucar"]

RESTRICOES = {
    "Sem lactose": (_LATICINIOS, _SEM_LACTOSE_OK),
    "Sem glúten": (_GLUTEN, _SEM_GLUTEN_OK),
    "Vegetariano": (_CARNES, _VEGETARIANO_OK),
    "Vegano": (_ORIGEM_ANIMAL, _VEGANO_OK),
    "Sem açúcar": (_ACUCAR, _SEM_ACUCAR_OK),
}

# --------------------------------------------------------------------- equipamentos

EQUIPAMENTOS = {
    "Airfryer": ["airfryer", "air fryer", "fritadeira eletrica", "fritadeira sem oleo"],
    "Micro-ondas": ["micro-ondas", "microondas", "micro ondas"],
    "Fogão": ["fogao", "frigideira", "panela", "wok", "chapa", "cooktop", "boca do fogao", "fogo"],
    "Forno": ["forno"],
    "Liquidificador": ["liquidificador", "mixer", "processador"],
    "Sanduicheira": ["sanduicheira", "grill", "torradeira"],
}
# Termos que aparecem em passos sem significar uso do equipamento
_EQUIP_IGNORAR_EM_PASSOS = ["forno da airfryer", "sem fogao", "sem usar o fogao", "nao use o fogao",
                            "fogo baixo da airfryer", "panela de pressao eletrica"]
UTENSILIOS = ["faca", "tabua", "tigela", "bowl", "colher", "garfo", "prato", "ralador", "peneira",
              "espatula", "assadeira", "forma", "pote", "copo", "pinca", "papel manteiga", "fouet",
              "batedor", "travessa", "recipiente", "escorredor"]


def _equipamento_de(texto):
    """Mapeia um texto ('frigideira antiaderente') para o equipamento ('Fogão')."""
    t = normalizar(texto)
    for eq, termos in EQUIPAMENTOS.items():
        if any(re.search(r"\b" + re.escape(normalizar(x)) + r"\b", t) for x in termos):
            return eq
    return None


# ------------------------------------------------------------------------- esquema

def checar_esquema(dados):
    """Confere chaves e tipos principais. Devolve lista de erros (vazia = ok)."""
    erros = []
    if not isinstance(dados, dict):
        return ["a resposta não é um objeto JSON"]
    if not isinstance(dados.get("ingredientes_detectados"), list):
        erros.append("falta a lista 'ingredientes_detectados'")
    receita = dados.get("receita")
    if not isinstance(receita, dict):
        erros.append("falta o objeto 'receita'")
        return erros
    for campo, tipo in [("nome", str), ("ingredientes", list), ("passos", list), ("equipamentos", list)]:
        if not isinstance(receita.get(campo), tipo):
            erros.append(f"'receita.{campo}' ausente ou com tipo errado")
    try:
        int(receita.get("tempo_total_min"))
    except (TypeError, ValueError):
        erros.append("'receita.tempo_total_min' não é um número")
    return erros


# ------------------------------------------------------------------------ validação

def validar(dados, tempo_max, equipamentos_permitidos, restricoes, basicos):
    """Valida a resposta do VLM contra as escolhas do usuário.

    Devolve um dict com:
      violacoes  -> lista de regras quebradas (o app pede correção ao modelo)
      avisos     -> pontos de atenção que não invalidam a receita
      checagens  -> resumo booleano por regra (para mostrar na tela e no avaliacao.csv)
    """
    violacoes, avisos, checagens = [], [], {}

    erros = checar_esquema(dados)
    checagens["esquema"] = not erros
    if erros:
        return {"violacoes": [f"Esquema JSON: {e}" for e in erros], "avisos": [], "checagens": checagens}

    receita = dados["receita"]
    ingr_receita = [i if isinstance(i, dict) else {"nome": str(i), "origem": "foto"}
                    for i in receita.get("ingredientes", [])]
    passos_txt = " ".join(map(str, receita.get("passos", [])))
    detectados = [d for d in dados.get("ingredientes_detectados", []) if isinstance(d, dict)]

    # 1) tempo
    tempo = int(receita["tempo_total_min"])
    checagens["tempo"] = tempo <= tempo_max
    if not checagens["tempo"]:
        violacoes.append(f"Tempo: a receita leva {tempo} min, mas o limite é {tempo_max} min.")

    # 2) equipamentos (declarados e citados nos passos)
    permitidos = set(equipamentos_permitidos)
    usados = set()
    for e in receita.get("equipamentos", []):
        eq = _equipamento_de(e)
        if eq:
            usados.add(eq)
        elif not any(u in normalizar(e) for u in UTENSILIOS):
            avisos.append(f"Equipamento não reconhecido pela validação: '{e}'.")
    passos_limpo = normalizar(passos_txt)
    for ign in _EQUIP_IGNORAR_EM_PASSOS:
        passos_limpo = passos_limpo.replace(ign, " ")
    for eq, termos in EQUIPAMENTOS.items():
        if any(re.search(r"\b" + re.escape(normalizar(x)) + r"\b", passos_limpo) for x in termos):
            usados.add(eq)
    proibidos = sorted(usados - permitidos)
    checagens["equipamentos"] = not proibidos
    for eq in proibidos:
        violacoes.append(f"Equipamento: a receita usa {eq}, que não está entre os permitidos.")

    # 3) restrições alimentares (código) x o que o modelo declarou
    declarado = dados.get("restricoes_atendidas") or {}
    checagens["restricoes"] = True
    for r in restricoes:
        termos, excecoes = RESTRICOES.get(r, ([], []))
        achado = None
        for ing in ingr_receita:
            achado = _contem_termo(ing.get("nome", ""), termos, excecoes)
            if achado:
                violacoes.append(f"Restrição '{r}': a receita usa '{ing.get('nome')}' ({achado}).")
                checagens["restricoes"] = False
                break
        if not achado:
            termo_passo = _contem_termo(passos_txt, termos, excecoes)
            if termo_passo:
                avisos.append(f"Restrição '{r}': os passos mencionam '{termo_passo}'. Confira.")
        if achado and declarado.get(r) is True:
            avisos.append(f"O modelo afirmou que a receita é '{r}', mas a validação encontrou '{achado}'.")

    # 4) ingredientes precisam vir da foto ou dos básicos (contra alucinação)
    descartar = [d.get("nome", "") for d in detectados if normalizar(d.get("estado", "")) == "descartar"]
    validos = [d.get("nome", "") for d in detectados if normalizar(d.get("estado", "")) != "descartar"]
    fora = []
    for ing in ingr_receita:
        nome = ing.get("nome", "")
        if any(mesmo_ingrediente(nome, b) for b in basicos):
            continue
        if any(mesmo_ingrediente(nome, v) for v in validos):
            continue
        fora.append(nome)
    checagens["ingredientes_das_fotos"] = not fora
    for nome in fora:
        violacoes.append(f"Ingrediente '{nome}' não foi detectado nas fotos nem está nos básicos (possível alucinação).")

    # 5) nada marcado como 'descartar' pode ir para a receita
    usados_descartar = [d for d in descartar if any(mesmo_ingrediente(i.get("nome", ""), d) for i in ingr_receita)]
    checagens["sem_itens_descartar"] = not usados_descartar
    for d in usados_descartar:
        violacoes.append(f"A receita usa '{d}', que foi marcado como 'descartar'.")

    # 6) anti-desperdício: itens 'usar hoje' devem aparecer (aviso, não violação)
    usar_hoje = [d.get("nome", "") for d in detectados if normalizar(d.get("estado", "")) == "usar hoje"]
    nao_usados = [u for u in usar_hoje if not any(mesmo_ingrediente(i.get("nome", ""), u) for i in ingr_receita)]
    checagens["prioridade_usar_hoje"] = not nao_usados
    for u in nao_usados:
        avisos.append(f"'{u}' está para estragar ('usar hoje'), mas ficou fora da receita.")

    # 7) premissa falsa: item citado no pedido que não está nas fotos não pode ser usado
    for c in dados.get("itens_citados_no_pedido", []) or []:
        if isinstance(c, dict) and c.get("encontrado_nas_fotos") is False:
            item = c.get("item", "")
            avisos.append(f"Você citou '{item}', mas o modelo não encontrou esse item nas fotos.")
            if any(mesmo_ingrediente(i.get("nome", ""), item) for i in ingr_receita):
                violacoes.append(f"A receita usa '{item}', que o próprio modelo disse não estar nas fotos.")

    return {"violacoes": violacoes, "avisos": avisos, "checagens": checagens}
