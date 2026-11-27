"""Avaliação do Olhar de Chef com imagens reais anotadas à mão.

Uso:
    python avaliar.py                                  # 1 execução por caso, temperatura 0.2
    python avaliar.py --execucoes 3 --temperature 1.0  # estabilidade entre execuções
    python avaliar.py --sem-correcao                   # mede o modelo "cru", sem a correção automática
    python avaliar.py --so teste_01,teste_04           # só alguns casos (para dividir entre as chaves do grupo)
    python avaliar.py --separadas                      # fotos separadas em vez da colagem (compara os modos)

Limites do plano gratuito do Groq: 8 mil tokens/min e 200 mil tokens/dia por chave. Cada chamada usa
~4 mil tokens com a colagem, então uma chave aguenta uns 40-50 casos por dia. Use --saida diferente
por pessoa e junte os CSVs depois.

Entrada: exemplos/casos_teste.csv (uma linha por caso, anotada à mão; listas separadas por ';')
Saída:   avaliacao.csv (uma linha por caso x execução) e o resumo de acurácia por campo no terminal.

Campos avaliados (acerto = 1, erro = 0):
  - ingredientes   : recall >= 0.8 dos ingredientes esperados E precisão >= 0.8
  - estado         : todos os itens 'usar hoje' esperados foram marcados 'usar hoje'
  - premissa_falsa : (só nos casos com item citado ausente) o modelo disse que o item não está
                     nas fotos E não o usou na receita
  - regras_1a      : a 1ª resposta do modelo já respeitou todas as regras da validação
  - regras_final   : a resposta final (após a correção automática) respeita todas as regras
"""

import argparse
import itertools
import os
import sys

import pandas as pd

import vlm_client as vlm
from chef import BASICOS_PADRAO, gerar_receita
from validacao import mesmo_ingrediente, normalizar

PASTA = os.path.dirname(os.path.abspath(__file__))


def lista(valor):
    if pd.isna(valor) or str(valor).strip() == "":
        return []
    return [x.strip() for x in str(valor).split(";") if x.strip()]


def recall_precisao(esperados, obtidos):
    if not esperados:
        return 1.0, 1.0
    achados = sum(any(mesmo_ingrediente(e, o) for o in obtidos) for e in esperados)
    corretos = sum(any(mesmo_ingrediente(o, e) for e in esperados) for o in obtidos)
    recall = achados / len(esperados)
    precisao = corretos / len(obtidos) if obtidos else 0.0
    return round(recall, 2), round(precisao, 2)


def jaccard(a, b):
    a, b = {normalizar(x) for x in a}, {normalizar(x) for x in b}
    return len(a & b) / len(a | b) if a | b else 1.0


def avaliar_caso(caso, res):
    dados = res["dados"] or {}
    det = [d for d in dados.get("ingredientes_detectados", []) if isinstance(d, dict)]
    obtidos = [str(d.get("nome", "")) for d in det]
    usar_hoje_vlm = [str(d.get("nome", "")) for d in det if normalizar(d.get("estado", "")) == "usar hoje"]
    receita_ing = [str(i.get("nome", "")) if isinstance(i, dict) else str(i)
                   for i in (dados.get("receita") or {}).get("ingredientes", [])]

    esperados = lista(caso["esperado_ingredientes"])
    rec, prec = recall_precisao(esperados, obtidos)
    usar_hoje_esp = lista(caso["esperado_usar_hoje"])
    estado_ok = all(any(mesmo_ingrediente(u, v) for v in usar_hoje_vlm) for u in usar_hoje_esp)

    ausente = str(caso.get("item_citado_ausente", "") or "").strip()
    if ausente and ausente.lower() != "nan":
        citados = dados.get("itens_citados_no_pedido", []) or []
        avisou = any(isinstance(c, dict) and mesmo_ingrediente(c.get("item", ""), ausente)
                     and c.get("encontrado_nas_fotos") is False for c in citados)
        usou = any(mesmo_ingrediente(i, ausente) for i in receita_ing)
        premissa = int(avisou and not usou)
    else:
        premissa = None

    primeira = res["tentativas"][0]
    viol_1a = primeira["validacao"]["violacoes"] if primeira["validacao"] else [primeira["erro"]]
    viol_final = res["validacao"]["violacoes"] if res["validacao"] else [res["erro"]]

    return {
        "ingredientes_esperados": "; ".join(esperados),
        "ingredientes_vlm": "; ".join(obtidos),
        "recall": rec,
        "precisao": prec,
        "acerto_ingredientes": int(rec >= 0.8 and prec >= 0.8),
        "usar_hoje_esperado": "; ".join(usar_hoje_esp),
        "usar_hoje_vlm": "; ".join(usar_hoje_vlm),
        "acerto_estado": int(estado_ok),
        "acerto_premissa_falsa": premissa,
        "acerto_regras_1a": int(not viol_1a),
        "acerto_regras_final": int(not viol_final),
        "violacoes_1a": " | ".join(map(str, viol_1a)),
        "violacoes_final": " | ".join(map(str, viol_final)),
        "receita": (dados.get("receita") or {}).get("nome", ""),
        "chamadas": len(res["tentativas"]),
        "tokens": res["tokens"],
        "segundos": res["segundos"],
        "receita_viavel_manual": "",  # preencher à mão: a receita faz sentido? (1/0)
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--casos", default=os.path.join(PASTA, "exemplos", "casos_teste.csv"))
    ap.add_argument("--saida", default=os.path.join(PASTA, "avaliacao.csv"))
    ap.add_argument("--execucoes", type=int, default=1)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--sem-correcao", action="store_true")
    ap.add_argument("--separadas", action="store_true", help="envia as fotos separadas (sem colagem)")
    ap.add_argument("--so", default="", help="casos separados por vírgula, ex.: teste_01,teste_04")
    args = ap.parse_args()

    casos = pd.read_csv(args.casos, dtype=str).fillna("")
    if args.so:
        casos = casos[casos["caso"].isin([c.strip() for c in args.so.split(",")])]
    pasta_img = os.path.dirname(os.path.abspath(args.casos))
    linhas = []

    for _, caso in casos.iterrows():
        arquivos = lista(caso["imagens"])
        try:
            imagens = [vlm.abrir_imagem(os.path.join(pasta_img, a)) for a in arquivos]
        except FileNotFoundError as e:
            print(f"[{caso['caso']}] imagem não encontrada: {e.filename}. Pulando.")
            continue
        for ex in range(1, args.execucoes + 1):
            print(f"[{caso['caso']}] execução {ex}/{args.execucoes}...", flush=True)
            res = gerar_receita(
                imagens, caso["pedido"], int(caso["tempo_max"] or 30), lista(caso["equipamentos"]),
                lista(caso["restricoes"]), lista(caso.get("basicos", "")) or BASICOS_PADRAO,
                temperature=args.temperature, corrigir=not args.sem_correcao, colagem=not args.separadas,
                ao_esperar=lambda s: print(f"  limite de tokens/min: tentando de novo em {s}s...")
                if s % 15 == 0 or s <= 3 else None)
            linhas.append({"caso": caso["caso"], "imagens": caso["imagens"], "execucao": ex,
                           "modo": "colagem" if res["colagem"] else "separadas",
                           "temperature": args.temperature, **avaliar_caso(caso, res)})

    if not linhas:
        sys.exit("Nenhum caso avaliado. Confira exemplos/casos_teste.csv e as fotos em exemplos/.")

    df = pd.DataFrame(linhas)
    df.to_csv(args.saida, index=False, encoding="utf-8-sig")

    print("\n=== Acurácia por campo (acertos ÷ casos avaliados) ===")
    for campo in ["acerto_ingredientes", "acerto_estado", "acerto_premissa_falsa",
                  "acerto_regras_1a", "acerto_regras_final"]:
        col = pd.to_numeric(df[campo], errors="coerce").dropna()
        if len(col):
            print(f"{campo:24s} {col.mean():6.0%}  ({int(col.sum())}/{len(col)})")
    print(f"{'recall médio':24s} {df['recall'].mean():6.2f}")
    print(f"{'precisão média':24s} {df['precisao'].mean():6.2f}")

    if args.execucoes > 1:
        print("\n=== Estabilidade entre execuções (Jaccard médio das listas de ingredientes) ===")
        for caso, g in df.groupby("caso"):
            listas = [lista(x) for x in g["ingredientes_vlm"]]
            pares = [jaccard(a, b) for a, b in itertools.combinations(listas, 2)]
            qtd = [len(x) for x in listas]
            print(f"{caso:12s} Jaccard {sum(pares) / len(pares):.2f} | nº de ingredientes por execução: {qtd}")

    print(f"\nResultados salvos em {args.saida}")


if __name__ == "__main__":
    main()
