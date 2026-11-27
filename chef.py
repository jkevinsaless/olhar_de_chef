"""Pipeline do Olhar de Chef (usado pelo app e pelo script de avaliação).

imagens -> (colagem) + condições -> prompt -> VLM (json_mode) -> extrair_json -> validação por regras
-> se violar alguma regra, pede correção ao modelo (no máximo 1 vez) -> resultado
"""

import json
import time

import vlm_client as vlm
from prompts import SISTEMA, montar_correcao, montar_prompt
from validacao import validar

BASICOS_PADRAO = ["sal", "pimenta-do-reino", "azeite", "óleo", "água"]
MAX_TOKENS_RESPOSTA = 1100  # receita em JSON cabe com folga; menos tokens = menos espera no plano gratuito


def preparar(imagens, pedido, tempo_max, equipamentos, restricoes, basicos=None, colagem=True,
             max_tokens=MAX_TOKENS_RESPOSTA):
    """Monta o que será enviado e estima os tokens de UMA chamada (antes de chamar a API)."""
    basicos = BASICOS_PADRAO if basicos is None else basicos
    usar_colagem = colagem and len(imagens) > 1
    enviadas = [vlm.montar_colagem(imagens)] if usar_colagem else list(imagens)
    prompt = montar_prompt(pedido, tempo_max, equipamentos, restricoes, basicos, len(imagens), usar_colagem)
    tokens = vlm.estimar_tokens(len(enviadas), SISTEMA + prompt, max_tokens)
    return {"enviadas": enviadas, "prompt": prompt, "basicos": basicos, "colagem": usar_colagem,
            "tokens_estimados": tokens}


def gerar_receita(imagens, pedido, tempo_max, equipamentos, restricoes, basicos=None,
                  temperature=0.2, corrigir=True, colagem=True, max_tokens=MAX_TOKENS_RESPOSTA,
                  ao_esperar=None):
    prep = preparar(imagens, pedido, tempo_max, equipamentos, restricoes, basicos, colagem, max_tokens)
    enviadas, prompt, basicos = prep["enviadas"], prep["prompt"], prep["basicos"]
    lado_max = 1536 if prep["colagem"] else 1024
    tentativas = []
    prompt_atual = prompt
    t0 = time.time()
    tokens = 0

    for n in range(2 if corrigir else 1):
        registro = {"n": n + 1, "prompt": prompt_atual, "resposta_bruta": "", "dados": None,
                    "validacao": None, "erro": None}
        texto = vlm.perguntar_vlm(prompt_atual, enviadas, sistema=SISTEMA, json_mode=True,
                                  max_tokens=max_tokens, temperature=temperature,
                                  ao_esperar=ao_esperar, lado_max=lado_max)
        registro["resposta_bruta"] = texto
        if vlm.ULTIMO_USO is not None:
            tokens += getattr(vlm.ULTIMO_USO, "total_tokens", 0) or 0
        try:
            dados = vlm.extrair_json(texto)
            registro["dados"] = dados
            registro["validacao"] = validar(dados, tempo_max, equipamentos, restricoes, basicos)
            violacoes = registro["validacao"]["violacoes"]
        except (json.JSONDecodeError, ValueError) as e:
            registro["erro"] = f"JSON inválido: {e}"
            violacoes = ["A resposta não era um JSON válido. Responda apenas com o JSON no esquema pedido."]
        tentativas.append(registro)
        if not violacoes:
            break
        prompt_atual = prompt + montar_correcao(violacoes)

    final = tentativas[-1]
    return {
        "dados": final["dados"],
        "validacao": final["validacao"],
        "erro": final["erro"],
        "tentativas": tentativas,
        "corrigido": len(tentativas) > 1 and final["validacao"] is not None and not final["validacao"]["violacoes"],
        "sistema": SISTEMA,
        "prompt": prompt,
        "imagens_enviadas": enviadas,
        "colagem": prep["colagem"],
        "tokens_estimados": prep["tokens_estimados"],
        "tokens": tokens,
        "segundos": round(time.time() - t0, 1),
        "modelo": vlm.VISION_MODEL,
    }
