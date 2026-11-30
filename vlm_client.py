"""Cliente do VLM (Groq).

Ponto de partida: funções `img_para_data_url`, `perguntar_vlm` e `extrair_json`
do notebook da Aula 09 (Parte 3). Mudanças em relação ao notebook, marcadas com [P4]:
  - a chave vem de st.secrets ou do .env (nunca escrita no código);
  - o cliente é criado sob demanda (o app mostra um erro claro se a chave faltar);
  - limite de taxa: espera o tempo que o Groq informa (`retry-after` ou, na falta dele,
    `x-ratelimit-reset-tokens`), com contagem regressiva via callback, em vez de 20/40/60s fixos;
  - fotos de celular: corrige a rotação (EXIF) e aceita HEIC (iPhone);
  - `montar_colagem`: junta 2 ou 3 fotos numa imagem só (cada imagem custa ~2.048 tokens e o
    plano gratuito permite 8 mil tokens por minuto).
"""

import base64
import io
import json
import os
import re
import time

import groq
from groq import Groq
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:  # [P4] fotos HEIC de iPhone (opcional)
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass

try:  # [P4] carrega o .env, se existir
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

VISION_MODEL = os.environ.get("VISION_MODEL", "qwen/qwen3.8-27b")
MAX_IMAGENS = 3  # limite do modelo no Groq
TOKENS_POR_IMAGEM = 2048  # custo de entrada por imagem no Groq
LIMITE_TPM = int(os.environ.get("LIMITE_TPM", "8000"))  # tokens por minuto do plano gratuito

ULTIMO_USO = None
USAR_PARAMS_RACIOCINIO = True  # vira False sozinho se o modelo não aceitar esses parâmetros
_client = None


class ChaveAusenteError(RuntimeError):
    """A GROQ_API_KEY não foi encontrada."""


def obter_chave():
    # [P4] 1º st.secrets (Streamlit Cloud / .streamlit/secrets.toml), 2º variável de ambiente / .env
    try:
        import streamlit as st

        chave = st.secrets.get("GROQ_API_KEY")
        if chave:
            return chave
    except Exception:
        pass
    return os.environ.get("GROQ_API_KEY")


def obter_cliente():
    global _client
    if _client is None:
        chave = obter_chave()
        if not chave:
            raise ChaveAusenteError(
                "GROQ_API_KEY não encontrada. Copie .env.example para .env e cole sua chave "
                "(crie em https://console.groq.com/keys)."
            )
        _client = Groq(api_key=chave)
    return _client


def abrir_imagem(arquivo):
    # [P4] abre upload/arquivo, corrige rotação de foto de celular e converte para RGB
    img = Image.open(arquivo)
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def img_para_data_url(img, lado_max=1024, qualidade=90):
    im = img.copy()
    im.thumbnail((lado_max, lado_max))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=qualidade)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("utf-8")


def montar_colagem(imagens, lado_max=1536, margem=12):
    """[P4] Junta 1 a 3 fotos numa imagem só, com o rótulo FOTO 1/2/3 em cada uma.

    Testa as disposições em linha, em coluna e (para 3 fotos) em grade 2x2 e escolhe a
    mais próxima de um quadrado, que é a que perde menos resolução por foto.
    """
    imagens = list(imagens)
    if len(imagens) == 1:
        return imagens[0]
    n = len(imagens)
    opcoes = [(1, n), (n, 1)] + ([(2, 2)] if n == 3 else [])
    aspecto = sorted(im.width / im.height for im in imagens)[n // 2]  # aspecto mediano

    def proporcao(linhas, colunas):
        return (colunas * aspecto) / linhas

    linhas, colunas = min(opcoes, key=lambda lc: max(proporcao(*lc), 1 / proporcao(*lc)))
    if proporcao(linhas, colunas) >= 1:
        tile_w = (lado_max - margem * (colunas + 1)) // colunas
        tile_h = int(tile_w / aspecto)
    else:
        tile_h = (lado_max - margem * (linhas + 1)) // linhas
        tile_w = int(tile_h * aspecto)
    largura = colunas * tile_w + margem * (colunas + 1)
    altura = linhas * tile_h + margem * (linhas + 1)
    tela = Image.new("RGB", (largura, altura), "white")
    desenho = ImageDraw.Draw(tela)
    try:
        fonte = ImageFont.load_default(size=max(18, tile_h // 14))
    except TypeError:  # Pillow antigo
        fonte = ImageFont.load_default()

    for i, im in enumerate(imagens):
        lin, col = divmod(i, colunas)
        x0 = margem + col * (tile_w + margem)
        y0 = margem + lin * (tile_h + margem)
        foto = ImageOps.contain(im, (tile_w, tile_h))
        tela.paste(foto, (x0 + (tile_w - foto.width) // 2, y0 + (tile_h - foto.height) // 2))
        rotulo = f"FOTO {i + 1}"
        caixa = desenho.textbbox((0, 0), rotulo, font=fonte)
        pad = 8
        desenho.rectangle([x0, y0, x0 + caixa[2] + 2 * pad, y0 + caixa[3] + 2 * pad], fill="black")
        desenho.text((x0 + pad, y0 + pad), rotulo, fill="white", font=fonte)
    return tela


def estimar_tokens(n_imagens, texto_prompt, max_tokens):
    """[P4] Estimativa grosseira por chamada: imagens + texto (~3,2 caracteres por token) + resposta."""
    return n_imagens * TOKENS_POR_IMAGEM + int(len(texto_prompt) / 3.2) + max_tokens


def _duracao_em_segundos(texto):
    """[P4] Converte durações do Groq ("7.66s", "2m59.5s", "120ms", "1h2m") em segundos."""
    texto = str(texto).strip().lower()
    if not texto:
        return None
    try:
        return float(texto)  # número puro (formato do retry-after)
    except ValueError:
        pass
    partes = re.findall(r"(\d+(?:\.\d+)?)(ms|h|m|s)", texto)
    if not partes:
        return None
    fator = {"h": 3600, "m": 60, "s": 1, "ms": 0.001}
    return sum(float(n) * fator[u] for n, u in partes)


def _segundos_de_espera(erro, tentativa):
    """[P4] Quanto esperar depois de um erro de limite (429).

    Ordem: retry-after; senão o maior entre x-ratelimit-reset-tokens e x-ratelimit-reset-requests
    (o Groq manda esses dois em todas as respostas); senão 20s, 40s, 60s... como último recurso.
    """
    try:
        cab = erro.response.headers
        espera = _duracao_em_segundos(cab.get("retry-after") or "")
        if espera is None:
            resets = [_duracao_em_segundos(cab.get(k) or "")
                      for k in ("x-ratelimit-reset-tokens", "x-ratelimit-reset-requests")]
            resets = [r for r in resets if r is not None]
            espera = max(resets) if resets else None
        if espera is not None:
            return max(2, min(90, int(espera) + 2))  # +2s de margem
    except Exception:
        pass
    return 20 * (tentativa + 1)


def perguntar_vlm(prompt, imagens=(), sistema=None, json_mode=False,
                  max_tokens=600, temperature=0.2, tentativas=5, ao_esperar=None, lado_max=1024):
    # Envia texto + imagens (0 a 3) ao VLM do Groq e devolve a resposta em texto
    global ULTIMO_USO, USAR_PARAMS_RACIOCINIO
    if isinstance(imagens, Image.Image):
        imagens = [imagens]
    imagens = list(imagens)
    if len(imagens) > MAX_IMAGENS:
        raise ValueError(f"O modelo aceita no máximo {MAX_IMAGENS} imagens por pergunta.")
    client = obter_cliente()

    conteudo = [{"type": "text", "text": prompt}]
    conteudo += [{"type": "image_url", "image_url": {"url": img_para_data_url(im, lado_max=lado_max)}} for im in imagens]
    mensagens = ([{"role": "system", "content": sistema}] if sistema else []) + \
                [{"role": "user", "content": conteudo}]

    kwargs = dict(model=VISION_MODEL, messages=mensagens, max_tokens=max_tokens, temperature=temperature)
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    for t in range(tentativas):
        extras = dict(reasoning_effort="none", reasoning_format="hidden") if USAR_PARAMS_RACIOCINIO else {}
        try:
            resp = client.chat.completions.create(**kwargs, **extras)
            break
        except groq.BadRequestError as e:
            if extras and "reasoning" in str(e).lower():  # modelo sem esses parâmetros
                USAR_PARAMS_RACIOCINIO = False
                continue
            raise
        except groq.RateLimitError as e:
            espera = _segundos_de_espera(e, t)
            for restante in range(espera, 0, -1):  # [P4] contagem regressiva na tela
                if ao_esperar:
                    ao_esperar(restante)
                time.sleep(1)
        except groq.APIStatusError as e:
            if e.status_code == 413:  # [P4] pedido maior que o limite de tokens por minuto
                raise RuntimeError(
                    "Pedido grande demais para o limite do plano gratuito (tokens por minuto). "
                    "Ative 'Juntar fotos numa imagem' ou envie menos fotos.") from e
            raise
    else:
        raise RuntimeError("Não foi possível obter resposta após várias tentativas (limite de taxa).")

    ULTIMO_USO = resp.usage
    texto = resp.choices[0].message.content or ""
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.S).strip()


def extrair_json(texto):
    # Lê JSON mesmo se vier dentro de ```json ... ```
    texto = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.M).strip()
    inicio, fim = texto.find("{"), texto.rfind("}")
    return json.loads(texto[inicio:fim + 1])
