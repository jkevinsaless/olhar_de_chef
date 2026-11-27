"""Olhar de Chef: app Streamlit.

Rodar:  streamlit run app.py
"""

import json
from datetime import datetime

import pandas as pd
import streamlit as st

import vlm_client as vlm
from chef import BASICOS_PADRAO, gerar_receita, preparar
from validacao import EQUIPAMENTOS, RESTRICOES

st.set_page_config(page_title="Olhar de Chef", page_icon="👨‍🍳", layout="wide")

ESTADO_ICONE = {"descartar": "🔴 descartar", "usar hoje": "🟠 usar hoje", "ok": "🟢 ok"}
NOMES_CHECAGEM = {
    "esquema": "JSON no esquema pedido",
    "tempo": "Dentro do tempo máximo",
    "equipamentos": "Só equipamentos permitidos",
    "restricoes": "Restrições alimentares respeitadas",
    "ingredientes_das_fotos": "Ingredientes vêm das fotos ou dos básicos",
    "sem_itens_descartar": "Nenhum item 'descartar' na receita",
    "prioridade_usar_hoje": "Aproveita os itens 'usar hoje'",
}
EXEMPLOS = {
    "Exemplo 1 · 15 min na airfryer": dict(
        pedido="Tenho 15 minutos, só tenho uma airfryer e preciso usar logo esse tomate que está muito maduro.",
        tempo=15, equip=["Airfryer"], restr=[]),
    "Exemplo 2 · leve, sem lactose, sem fogão": dict(
        pedido="Quero um jantar leve sem lactose e sem fogão, pois acabou o gás.",
        tempo=30, equip=["Airfryer", "Micro-ondas", "Liquidificador"], restr=["Sem lactose"]),
}

st.session_state.setdefault("historico", [])
st.session_state.setdefault("resultado", None)
st.session_state.setdefault("pedido", "")
st.session_state.setdefault("tempo", 20)
st.session_state.setdefault("equip", ["Airfryer", "Micro-ondas", "Fogão"])
st.session_state.setdefault("restr", [])


def aplicar_exemplo(nome):
    ex = EXEMPLOS[nome]
    st.session_state.pedido = ex["pedido"]
    st.session_state.tempo = ex["tempo"]
    st.session_state.equip = ex["equip"]
    st.session_state.restr = ex["restr"]


# ------------------------------------------------------------------------- barra lateral
with st.sidebar:
    st.header("⚙️ Configurações")
    st.caption(f"Modelo: `{vlm.VISION_MODEL}` (Groq)")
    temperature = st.slider("Temperatura", 0.0, 1.0, 0.2, 0.1,
                            help="0.2 = respostas estáveis. 1.0 = mais variação (útil para medir estabilidade).")
    colagem = st.toggle("Juntar fotos numa imagem", value=True,
                        help="Junta 2 ou 3 fotos numa imagem só (FOTO 1, FOTO 2...). Cada imagem custa ~2 mil "
                             "tokens e o plano gratuito do Groq permite 8 mil tokens por minuto. "
                             "Desligue para enviar as fotos separadas (mais detalhe, mais tokens).")
    corrigir = st.toggle("Correção automática", value=True,
                         help="Se a validação encontrar uma regra violada, pede ao modelo para corrigir (1 vez). "
                              "Desligue para ver o erro original do modelo.")
    basicos_txt = st.text_input("Itens básicos que você tem", ", ".join(BASICOS_PADRAO),
                                help="Podem entrar na receita mesmo sem aparecer na foto.")
    basicos = [b.strip() for b in basicos_txt.split(",") if b.strip()]
    detalhes = st.toggle("Mostrar prompt e JSON bruto", value=True)
    st.divider()
    st.caption("O app usa só o que aparece nas fotos. **Não use para alergias graves**: "
               "o modelo não lê rótulos inteiros e pode errar.")

# ------------------------------------------------------------------------------ entrada
st.title("👨‍🍳 Olhar de Chef")
st.caption("Cozinhe com o que você tem, antes que estrague.")
st.markdown("Envie até **3 fotos** (geladeira, bancada, despensa), diga o que precisa e receba uma receita "
            "que **usa primeiro o que está para estragar**.")

col_in, col_out = st.columns([1, 1.4], gap="large")

with col_in:
    arquivos = st.file_uploader("📷 Fotos dos ingredientes (até 3)",
                                type=["jpg", "jpeg", "png", "webp", "heic", "heif"],
                                accept_multiple_files=True)
    foto_camera = st.camera_input("Ou tire uma foto agora") if st.toggle("Usar câmera") else None

    imagens, nomes, erros_img = [], [], []
    for arq in list(arquivos or []) + ([foto_camera] if foto_camera else []):
        try:
            imagens.append(vlm.abrir_imagem(arq))
            nomes.append(getattr(arq, "name", "camera.jpg"))
        except Exception:
            erros_img.append(getattr(arq, "name", "foto"))
    for nome in erros_img:
        st.error(f"Não consegui abrir '{nome}'. Envie JPG, PNG, WEBP ou HEIC.")
    if len(imagens) > vlm.MAX_IMAGENS:
        st.warning(f"O modelo aceita até {vlm.MAX_IMAGENS} fotos. Vou usar só as {vlm.MAX_IMAGENS} primeiras.")
        imagens, nomes = imagens[:vlm.MAX_IMAGENS], nomes[:vlm.MAX_IMAGENS]
    if imagens:
        cols = st.columns(len(imagens))
        for i, (c, im) in enumerate(zip(cols, imagens), start=1):
            c.image(im, caption=f"Foto {i}", width="stretch")

    st.caption("Preencher com um exemplo:")
    bcols = st.columns(len(EXEMPLOS))
    for c, nome in zip(bcols, EXEMPLOS):
        c.button(nome, on_click=aplicar_exemplo, args=(nome,), width="stretch")

    pedido = st.text_area("💬 O que você precisa?", key="pedido", height=90,
                          placeholder="Ex.: Tenho 15 minutos e preciso usar esse tomate maduro.")
    tempo = st.slider("⏱️ Tempo máximo (min)", 5, 90, step=5, key="tempo")
    equipamentos = st.multiselect("🔌 Equipamentos disponíveis", list(EQUIPAMENTOS), key="equip",
                                  help="Deixe vazio se não tiver nenhum (só faca e tábua).")
    restricoes = st.multiselect("🚫 Restrições alimentares", list(RESTRICOES), key="restr")

    if imagens:
        est = preparar(imagens, pedido, tempo, equipamentos, restricoes, basicos, colagem)["tokens_estimados"]
        limite = vlm.LIMITE_TPM
        texto_est = (f"Estimativa: ~{est / 1000:.1f} mil tokens por chamada "
                     f"(limite gratuito: {limite / 1000:.0f} mil/min)")
        if est > limite:
            st.error(texto_est + ". Este pedido sozinho passa do limite: ative 'Juntar fotos numa imagem' "
                     "ou envie menos fotos.")
        elif corrigir and 2 * est > limite:
            st.caption(texto_est + ". Se precisar de correção, a 2ª chamada pode esperar o minuto virar.")
        else:
            st.caption(texto_est)

    gerar = st.button("🍳 Gerar receita", type="primary", width="stretch", disabled=not imagens)
    if not imagens:
        st.caption("Envie pelo menos uma foto para começar.")

# ------------------------------------------------------------------------- processamento
if gerar:
    with col_out:
        with st.status("Analisando as fotos...", expanded=False) as status:
            aviso = st.empty()

            def ao_esperar(seg):
                aviso.warning(f"⏳ Limite de tokens por minuto do plano gratuito do Groq. "
                              f"Tentando de novo em {seg}s...")

            try:
                res = gerar_receita(imagens, pedido, tempo, equipamentos, restricoes, basicos,
                                    temperature=temperature, corrigir=corrigir, colagem=colagem,
                                    ao_esperar=ao_esperar)
                res["fotos"] = nomes
                res["condicoes"] = dict(pedido=pedido, tempo=tempo, equipamentos=equipamentos,
                                        restricoes=restricoes, temperature=temperature)
                st.session_state.resultado = res
                st.session_state.historico.append(res | {"quando": datetime.now().strftime("%H:%M:%S")})
                aviso.empty()
                status.update(label=f"Pronto em {res['segundos']}s", state="complete")
            except vlm.ChaveAusenteError as e:
                status.update(label="Chave de API ausente", state="error")
                st.error(str(e))
            except Exception as e:  # erro de rede, modelo inexistente, limite de taxa...
                status.update(label="Erro ao chamar o modelo", state="error")
                st.error(f"Erro ao chamar o VLM: {type(e).__name__}: {e}")
                st.info("Confira a chave no .env, sua conexão e se o modelo "
                        f"`{vlm.VISION_MODEL}` está disponível em console.groq.com/docs/vision.")

# ------------------------------------------------------------------------------- saída
res = st.session_state.resultado
with col_out:
    if res is None:
        st.info("A receita aparece aqui.")
    elif res["dados"] is None:
        st.error("O modelo não devolveu um JSON válido, mesmo após a correção.")
        st.code(res["tentativas"][-1]["resposta_bruta"] or "(vazio)")
    else:
        dados, val = res["dados"], res["validacao"]
        detectados = [d for d in dados.get("ingredientes_detectados", []) if isinstance(d, dict)]
        estados = [str(d.get("estado", "")).lower() for d in detectados]

        m = st.columns(4)
        m[0].metric("Ingredientes", len(detectados))
        m[1].metric("🟠 Usar hoje", estados.count("usar hoje"))
        m[2].metric("🔴 Descartar", estados.count("descartar"))
        m[3].metric("Chamadas ao VLM", len(res["tentativas"]))

        tab_rec, tab_ing, tab_val = st.tabs(["🍽️ Receita", "🥕 Ingredientes", "✅ Validação"])

        with tab_rec:
            r = dados.get("receita", {})
            st.subheader(r.get("nome", "Receita"))
            st.caption(f"⏱️ {r.get('tempo_total_min', '?')} min · 🍽️ {r.get('porcoes', '?')} porção(ões) · "
                       f"🔌 {', '.join(r.get('equipamentos', [])) or 'nenhum'}")
            prioridade = dados.get("prioridade_anti_desperdicio") or []
            if prioridade:
                st.success("♻️ Aproveita o que ia estragar: " + ", ".join(map(str, prioridade)))
            st.markdown("**Ingredientes**")
            for ing in r.get("ingredientes", []):
                if isinstance(ing, dict):
                    tag = "📷" if ing.get("origem") == "foto" else "🧂"
                    st.markdown(f"- {tag} {ing.get('quantidade', '')} {ing.get('nome', '')}".replace("  ", " "))
                else:
                    st.markdown(f"- {ing}")
            st.caption("📷 = visto na foto · 🧂 = item básico")
            st.markdown("**Modo de preparo**")
            for i, p in enumerate(r.get("passos", []), start=1):
                st.markdown(f"{i}. {p}")
            for a in dados.get("avisos", []) or []:
                st.info(f"💡 {a}")

        with tab_ing:
            if detectados:
                df = pd.DataFrame([{
                    "Ingrediente": d.get("nome"),
                    "Foto": d.get("imagem"),
                    "Estado": ESTADO_ICONE.get(str(d.get("estado", "")).lower(), d.get("estado")),
                    "Por quê (evidência visual)": d.get("evidencia_visual"),
                    "Confiança": d.get("confianca"),
                } for d in detectados])
                st.dataframe(df, hide_index=True, width="stretch")
            nao_id = dados.get("itens_nao_identificados") or []
            if nao_id:
                st.markdown("**Não identificados com segurança:** " + "; ".join(map(str, nao_id)))
            for c in dados.get("itens_citados_no_pedido", []) or []:
                if isinstance(c, dict) and c.get("encontrado_nas_fotos") is False:
                    st.warning(f"Você citou **{c.get('item')}**, mas não encontrei esse item nas fotos.")

        with tab_val:
            for chave, ok in val["checagens"].items():
                st.markdown(f"{'✅' if ok else '❌'} {NOMES_CHECAGEM.get(chave, chave)}")
            if val["violacoes"]:
                st.error("A receita final ainda viola regras:\n\n" + "\n".join(f"- {v}" for v in val["violacoes"]))
            for a in val["avisos"]:
                st.warning(a)
            if res["corrigido"]:
                primeira = res["tentativas"][0]
                motivos = primeira["validacao"]["violacoes"] if primeira["validacao"] else [primeira["erro"]]
                st.info("🔁 A 1ª resposta do modelo violou regras e foi corrigida automaticamente:\n\n"
                        + "\n".join(f"- {v}" for v in motivos))
            modo = "fotos juntas numa imagem" if res["colagem"] else "fotos separadas"
            st.caption(f"Modelo `{res['modelo']}` · {modo} · {res['tokens']} tokens usados "
                       f"(estimativa por chamada: {res['tokens_estimados']}) · {res['segundos']}s")

    if res is not None and detalhes:
        with st.expander("🔍 Prompt e JSON bruto (para a apresentação)"):
            if res["colagem"]:
                st.markdown("**Imagem enviada ao modelo (colagem)**")
                st.image(res["imagens_enviadas"][0], width=420)
            st.markdown("**Prompt de sistema**")
            st.code(res["sistema"], language="markdown")
            for t in res["tentativas"]:
                st.markdown(f"**Tentativa {t['n']}: prompt enviado**")
                st.code(t["prompt"], language="markdown")
                st.markdown(f"**Tentativa {t['n']}: resposta do modelo**")
                if t["dados"] is not None:
                    st.json(t["dados"])
                else:
                    st.code(t["resposta_bruta"] or "(vazio)")

# ----------------------------------------------------------------------------- histórico
if st.session_state.historico:
    st.divider()
    st.subheader("🗂️ Histórico desta sessão")
    linhas = []
    for h in st.session_state.historico:
        d = h["dados"] or {}
        det = [x for x in d.get("ingredientes_detectados", []) if isinstance(x, dict)]
        linhas.append({
            "hora": h["quando"],
            "fotos": "; ".join(h["fotos"]),
            "pedido": h["condicoes"]["pedido"],
            "ingredientes_vlm": "; ".join(str(x.get("nome")) for x in det),
            "usar_hoje_vlm": "; ".join(str(x.get("nome")) for x in det if str(x.get("estado", "")).lower() == "usar hoje"),
            "receita": (d.get("receita") or {}).get("nome", ""),
            "modo": "colagem" if h["colagem"] else "separadas",
            "chamadas": len(h["tentativas"]),
            "violacoes_finais": len(h["validacao"]["violacoes"]) if h["validacao"] else None,
            "tokens": h["tokens"],
            "segundos": h["segundos"],
        })
    hist = pd.DataFrame(linhas)
    st.dataframe(hist, hide_index=True, width="stretch")
    st.download_button("⬇️ Baixar histórico (CSV)", hist.to_csv(index=False).encode("utf-8-sig"),
                       "historico_olhar_de_chef.csv", "text/csv")
    st.download_button("⬇️ Baixar última resposta (JSON)",
                       json.dumps(st.session_state.resultado["dados"], ensure_ascii=False, indent=2).encode("utf-8"),
                       "resposta.json", "application/json",
                       disabled=not (st.session_state.resultado and st.session_state.resultado["dados"]))
