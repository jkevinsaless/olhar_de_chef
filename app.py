"""Olhar de Chef: app Streamlit.

Rodar:  streamlit run app.py

Fluxo: Tela 1 (fotos + condições) -> Tela 2 (3 receitas para escolher).
A aba Bastidores reúne os ajustes técnicos e tudo o que o modelo recebeu e devolveu.
"""

import html
import io
import json
from datetime import datetime

import pandas as pd
import streamlit as st
from PIL import ImageOps

import vlm_client as vlm
from chef import BASICOS_PADRAO, gerar_receita, preparar
from validacao import EQUIPAMENTOS, RESTRICOES

st.set_page_config(page_title="Olhar de Chef", page_icon=":material/restaurant:", layout="wide",
                   initial_sidebar_state="collapsed")

# ----------------------------------------------------------------------------- visual
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:wght@500..700&display=swap');
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none;}
.block-container {padding-top: 3.6rem; max-width: 1280px;}
[data-testid="stMain"] h1, [data-testid="stMain"] h2, [data-testid="stMain"] h3 {font-family:'Fraunces', Georgia, serif;}
.oc-header {background:#1F2A24; color:#FAF7F0; border-radius:18px; padding:16px 24px; display:flex;
  flex-wrap:wrap; align-items:center; justify-content:space-between; gap:16px; margin-bottom:8px;}
.oc-marca {display:flex; align-items:center; gap:12px; font-family:'Fraunces', Georgia, serif;
  font-size:26px; font-weight:700;}
.oc-logo {width:42px; height:42px; border-radius:21px; background:#C8432B url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cpath%20d%3D%22M7%203v8M5%203v5a2%202%200%200%200%204%200V3M7%2011v10M17%2021V3c-2%201-3%204-3%208h3%22%20stroke%3D%22%23FAF7F0%22%20stroke-width%3D%222%22%20fill%3D%22none%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22/%3E%3C/svg%3E") center/22px no-repeat;}
.oc-etapas {display:flex; align-items:center; gap:10px; font-size:15px;}
.oc-etapa {display:flex; align-items:center; gap:8px; color:#C9D6CE;}
.oc-etapa b {width:28px; height:28px; border-radius:14px; border:2px solid #3D4E44; display:flex;
  align-items:center; justify-content:center; box-sizing:border-box; font-size:14px;}
.oc-etapa.on {color:#FAF7F0; font-weight:700;}
.oc-etapa.on b {background:#F08A6E; border-color:#F08A6E; color:#1F2A24;}
.oc-traco {width:28px; height:2px; background:#3D4E44;}
.oc-h1 {font-family:'Fraunces', Georgia, serif; font-size:40px; line-height:1.1; margin:8px 0 6px; color:#1F2A24;}
.oc-sub {font-size:17px; color:#4E5A53; margin:0 0 8px;}
.oc-rotulo {font-size:13px; font-weight:700; letter-spacing:1.5px; color:#B0381F; margin:4px 0 8px;}
.oc-chip {height:26px; padding:0 12px; border-radius:13px; font-size:12px; font-weight:700;
  letter-spacing:.5px; display:inline-flex; align-items:center; box-sizing:border-box;}
.oc-chip.ok {background:#3E7A4E; color:#FAF7F0;}
.oc-chip.no {border:1.5px solid #C8432B; color:#B0381F;}
.oc-card-topo {display:flex; justify-content:space-between; align-items:center; font-size:15px; color:#4E5A53;}
.oc-card-nome {font-family:'Fraunces', Georgia, serif; font-size:21px; font-weight:700; line-height:1.2;
  margin:10px 0 6px; color:#1F2A24;}
.oc-card-meta {font-size:14px; color:#4E5A53;}
.oc-card-extra {font-size:14px; margin-top:6px; color:#1F2A24;}
.oc-card-extra.no {color:#B0381F;}
[class*="st-key-card-sel"] {border:2px solid #C8432B !important;}
.oc-tag {font-size:11px; font-weight:700; letter-spacing:.5px; padding:3px 8px; border-radius:6px;}
.oc-tag.hoje {background:#F08A6E; color:#1F2A24;}
.oc-tag.ok {background:#E6EDE8; color:#2E5C3A;}
.oc-tag.desc {background:#C8432B; color:#FAF7F0;}
.oc-ing {list-style:none; margin:0; padding:0;}
.oc-ing li {padding:10px 0; border-bottom:1px solid #EAE3D3;}
.oc-ing .linha {display:flex; justify-content:space-between; align-items:center; gap:8px; font-weight:700;}
.oc-ing .ev {font-size:13px; color:#4E5A53; margin-top:2px;}
.oc-passos {list-style:none; margin:0; padding:0;}
.oc-passos li {display:flex; gap:14px; align-items:flex-start; margin-bottom:12px;}
.oc-passos .n {flex:none; width:30px; height:30px; border-radius:15px; background:#1F2A24; color:#FAF7F0;
  font-size:14px; font-weight:700; display:flex; align-items:center; justify-content:center;}
.oc-passos .t {padding-top:3px; line-height:1.5;}
.oc-caixa {background:#F1ECE0; border-radius:14px; padding:14px 18px; margin-top:8px;}
.oc-regras {list-style:none; margin:8px 0 0; padding:0; display:grid; grid-template-columns:1fr 1fr; gap:6px 16px; font-size:14px;}
.oc-regras li {display:flex; align-items:center; gap:8px;}
.oc-regras i {flex:none; width:16px; height:16px; background:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cpath%20d%3D%22M5%2012l5%205%209-10%22%20stroke%3D%22%233E7A4E%22%20stroke-width%3D%223%22%20fill%3D%22none%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22/%3E%3C/svg%3E") center/16px no-repeat;}
.oc-regras i.x {background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cpath%20d%3D%22M6%206l12%2012M18%206L6%2018%22%20stroke%3D%22%23C8432B%22%20stroke-width%3D%223%22%20fill%3D%22none%22%20stroke-linecap%3D%22round%22/%3E%3C/svg%3E");}
.oc-reprovada {border:1.5px solid #C8432B; border-radius:14px; padding:12px 16px; color:#B0381F; margin:6px 0 10px;}
.oc-aproveita {background:#FDE7E0; border-radius:12px; padding:10px 14px; margin:6px 0 10px; color:#1F2A24;}
.st-key-barra {background:#1F2A24; border-radius:20px; padding:18px 24px;}
.st-key-barra p, .st-key-barra span {color:#C9D6CE;}
.st-key-barra button p, .st-key-barra button span {color:#FAF7F0;}
.st-key-bastidores {background:#1F2A24; border-radius:24px; padding:28px;}
.st-key-bastidores p, .st-key-bastidores label, .st-key-bastidores h1, .st-key-bastidores h2,
.st-key-bastidores h3, .st-key-bastidores li, .st-key-bastidores span {color:#FAF7F0;}
.st-key-bastidores [data-testid="stCaptionContainer"] p {color:#C9D6CE;}
.st-key-bastidores pre, .st-key-bastidores code {background:#141B17 !important;}
.st-key-bastidores pre code, .st-key-bastidores pre code * {color:#F3EEE3 !important; opacity:1 !important;}
.st-key-bastidores button p, .st-key-bastidores button span {color:#1F2A24;}
.st-key-bastidores [role="tab"] p {color:#C9D6CE;}
.st-key-bastidores button[aria-checked="true"] {background:#F08A6E !important; border-color:#F08A6E !important;}
.st-key-bastidores button[aria-checked="true"] p, .st-key-bastidores button[aria-checked="true"] span {color:#1F2A24 !important; font-weight:700;}
.st-key-bastidores [role="tab"][aria-selected="true"] p {color:#F08A6E;}
.st-key-bastidores [data-testid="stTooltipIcon"] button {opacity:1 !important; visibility:visible !important;}
.st-key-bastidores [data-testid="stTooltipIcon"] svg {color:#F08A6E !important; stroke:#F08A6E !important;
  opacity:1 !important; visibility:visible !important;}
.oc-bast-vazio {background:#2C3A32; border:1px dashed #3D4E44; border-radius:14px; padding:18px 22px;
  color:#C9D6CE; font-size:16px;}
.oc-bast-rotulo {font-size:13px; font-weight:700; letter-spacing:1.5px; color:#F08A6E; margin:6px 0 10px;}
.oc-meta {display:grid; grid-template-columns:1fr 1fr; gap:14px;}
.oc-meta div {display:flex; flex-direction:column; gap:2px;}
.oc-meta small {font-size:13px; color:#C9D6CE;}
.oc-meta b {font-family:'JetBrains Mono', monospace; font-size:16px; color:#FAF7F0;}
.oc-val {width:100%; border-collapse:collapse; font-size:14px;}
.oc-val th {text-align:left; padding:8px 10px; color:#C9D6CE; font-weight:400;}
.oc-val td {padding:8px 10px; border-top:1px solid #3D4E44; color:#FAF7F0;}
.oc-val td.passou {color:#9FD3AE;} .oc-val td.falhou {color:#F08A6E; font-weight:700;} .oc-val td.na {color:#C9D6CE;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

NOMES_CHECAGEM = {
    "esquema": "JSON no esquema",
    "tempo": "Tempo dentro do limite",
    "equipamentos": "Só equipamentos marcados",
    "restricoes": "Restrições respeitadas",
    "ingredientes_das_fotos": "Ingredientes vistos nas fotos",
    "sem_itens_descartar": "Nada para descartar",
    "sem_item_ausente": "Não usa item que não está na foto",
    "aproveita_usar_hoje": "Aproveita itens de usar hoje",
}
TEMPOS = [10, 15, 20, 30, 45, 60]
TEMPERATURAS = {0.2: "0,2 estável", 0.5: "0,5", 1.0: "1,0 variado"}
EXEMPLOS = {
    "15 min na airfryer": dict(
        pedido="Tenho 15 minutos, só tenho uma airfryer e preciso usar logo esse tomate que está muito maduro.",
        tempo=15, equip=["Airfryer"], restr=[]),
    "jantar sem fogão": dict(
        pedido="Quero um jantar leve sem lactose e sem fogão, pois acabou o gás.",
        tempo=30, equip=["Airfryer", "Micro-ondas", "Liquidificador"], restr=["Sem lactose"]),
}

# ----------------------------------------------------------------------------- estado
ss = st.session_state
# Widgets da Tela 1 somem quando a Tela 2 está aberta; isto evita que o Streamlit apague os valores.
for _k in ("pedido", "tempo", "equip", "restr", "basicos_txt"):
    if _k in ss:
        ss[_k] = ss[_k]
ss.setdefault("fotos", [])            # [{"nome", "bytes"}]
ss.setdefault("up_n", 0)
ss.setdefault("cam_n", 0)
ss.setdefault("etapa", "entrada")     # entrada | resultado
ss.setdefault("resultado", None)
ss.setdefault("historico", [])
ss.setdefault("escolha", 0)
ss.setdefault("pedido", "")
ss.setdefault("tempo", 30)
ss.setdefault("equip", ["Airfryer", "Micro-ondas", "Fogão"])
ss.setdefault("restr", [])
ss.setdefault("basicos_txt", ", ".join(BASICOS_PADRAO))
ss.setdefault("temperatura", 0.2)
ss.setdefault("colagem", True)
ss.setdefault("corrigir", True)
ss.setdefault("mostrar_json", True)


def add_upload():
    for arq in ss.get(f"up_{ss.up_n}") or []:
        if len(ss.fotos) < vlm.MAX_IMAGENS:
            ss.fotos.append({"nome": arq.name, "bytes": arq.getvalue()})
        else:
            ss.aviso_fotos = True
    ss.up_n += 1


def add_camera():
    arq = ss.get(f"cam_{ss.cam_n}")
    if arq is not None and len(ss.fotos) < vlm.MAX_IMAGENS:
        ss.fotos.append({"nome": "camera.jpg", "bytes": arq.getvalue()})
    ss.cam_n += 1
    ss.usar_camera = False


def remover_foto(i):
    ss.fotos.pop(i)


def aplicar_exemplo(nome):
    ex = EXEMPLOS[nome]
    ss.pedido, ss.tempo, ss.equip, ss.restr = ex["pedido"], ex["tempo"], ex["equip"], ex["restr"]


def voltar():
    ss.etapa = "entrada"


def escolher(indice):
    ss.escolha = indice


def abrir_fotos():
    imagens, erros = [], []
    for f in ss.fotos:
        try:
            imagens.append(vlm.abrir_imagem(io.BytesIO(f["bytes"])))
        except Exception:
            erros.append(f["nome"])
    return imagens, erros


def esc(texto):
    return html.escape(str(texto if texto is not None else ""))


# ----------------------------------------------------------------------------- cabeçalho
def cabecalho():
    tem_fotos = bool(ss.fotos)
    no_resultado = ss.etapa == "resultado" and ss.resultado is not None
    etapas = [("1", "Fotos", True), ("2", "Condições", tem_fotos or no_resultado), ("3", "Receitas", no_resultado)]
    partes = []
    for i, (n, nome, on) in enumerate(etapas):
        if i:
            partes.append('<span class="oc-traco" aria-hidden="true"></span>')
        partes.append(f'<span class="oc-etapa{" on" if on else ""}"><b>{n}</b>{nome}</span>')
    st.html(f'<div class="oc-header"><div class="oc-marca"><div class="oc-logo"></div>Olhar de Chef</div>'
            f'<nav class="oc-etapas" aria-label="Etapas">{"".join(partes)}</nav></div>')


cabecalho()
aba_cozinhar, aba_bastidores = st.tabs([":material/restaurant: Cozinhar", ":material/code: Bastidores"])


# ----------------------------------------------------------------------------- tela 1
def tela_entrada():
    st.html('<h1 class="oc-h1">O que dá para cozinhar com o que você tem?</h1>'
            '<p class="oc-sub">Envie até 3 fotos dos ingredientes, diga as condições do momento e receba '
            '3 opções de receita. O que estiver perto de estragar entra primeiro.</p>')

    col_fotos, col_cond = st.columns(2, gap="large")

    with col_fotos, st.container(border=True):
        st.markdown("### 1. Suas fotos")
        st.caption("Geladeira, bancada ou despensa. Boa luz ajuda.")
        if ss.fotos:
            cols = st.columns(vlm.MAX_IMAGENS)
            for i, f in enumerate(ss.fotos):
                with cols[i]:
                    try:
                        miniatura = ImageOps.fit(vlm.abrir_imagem(io.BytesIO(f["bytes"])), (300, 400))
                        st.image(miniatura, caption=f"FOTO {i + 1}", width="stretch")
                    except Exception:
                        st.error(f"Não consegui abrir '{f['nome']}'.")
                    st.button("Remover", key=f"rm_{i}_{f['nome']}", on_click=remover_foto, args=(i,),
                              icon=":material/close:", type="tertiary")
        if len(ss.fotos) < vlm.MAX_IMAGENS:
            st.file_uploader("Adicionar fotos", type=["jpg", "jpeg", "png", "webp", "heic", "heif"],
                             accept_multiple_files=True, key=f"up_{ss.up_n}", on_change=add_upload,
                             label_visibility="collapsed")
            if st.toggle("Usar câmera", key="usar_camera"):
                st.camera_input("Tirar foto", key=f"cam_{ss.cam_n}", on_change=add_camera)
        if ss.pop("aviso_fotos", False):
            st.warning(f"O modelo aceita até {vlm.MAX_IMAGENS} fotos. As excedentes foram ignoradas.")
        n = len(ss.fotos)
        extra = " · juntas numa imagem para economizar tokens" if ss.colagem and n > 1 else ""
        st.caption(f"{n} de {vlm.MAX_IMAGENS} fotos{extra}")

    with col_cond, st.container(border=True):
        st.markdown("### 2. Condições do momento")
        st.caption("Tudo opcional, menos as fotos.")
        st.text_area("O que você precisa?", key="pedido", height=80,
                     placeholder="Ex.: café da manhã rápido, sem lactose.")
        ex_cols = st.columns([0.16, 0.3, 0.3, 0.24], vertical_alignment="center")
        ex_cols[0].caption("Exemplos:")
        for c, nome in zip(ex_cols[1:3], EXEMPLOS):
            c.button(nome, on_click=aplicar_exemplo, args=(nome,), type="tertiary", key=f"ex_{nome}")
        st.segmented_control("Tempo disponível", TEMPOS, key="tempo", selection_mode="single",
                             format_func=lambda m: f"{m} min" if m < 60 else "1 h")
        st.pills("Equipamentos que você tem", list(EQUIPAMENTOS), selection_mode="multi", key="equip")
        st.pills("Restrições", list(RESTRICOES), selection_mode="multi", key="restr")
        with st.popover(f"Itens básicos considerados: {ss.basicos_txt}", icon=":material/kitchen:"):
            st.text_input("Itens que você sempre tem (separados por vírgula)", key="basicos_txt")

    imagens, erros = abrir_fotos()
    for nome in erros:
        st.error(f"Não consegui abrir '{nome}'. Envie JPG, PNG, WEBP ou HEIC.")
    tempo = ss.tempo or 30
    basicos = [b.strip() for b in ss.basicos_txt.split(",") if b.strip()]

    with st.container(key="barra"):
        c_info, c_botao = st.columns([3, 1.2], vertical_alignment="center")
        with c_info:
            if imagens:
                est = preparar(imagens, ss.pedido, tempo, ss.equip, ss.restr, basicos, ss.colagem)["tokens_estimados"]
                est_txt = f"{est / 1000:.1f}".replace(".", ",")
                st.markdown(f"Este pedido usa cerca de **{est_txt} mil** dos "
                            f"{vlm.LIMITE_TPM / 1000:.0f} mil tokens por minuto do plano gratuito")
                st.progress(min(est / vlm.LIMITE_TPM, 1.0))
            else:
                est = 0
                st.markdown("Envie pelo menos uma foto para começar.")
        with c_botao:
            gerar = st.button("Sugerir 3 receitas", type="primary", icon=":material/arrow_forward:",
                              width="stretch", disabled=not imagens or est > vlm.LIMITE_TPM)
    if est > vlm.LIMITE_TPM:
        st.error("Este pedido sozinho passa do limite por minuto. Ative 'Juntar fotos numa imagem' "
                 "nos Bastidores ou envie menos fotos.")
    st.caption("O app usa só o que aparece nas fotos e pode errar. Não use para alergias graves.")

    if gerar:
        executar(imagens, tempo, basicos)


def executar(imagens, tempo, basicos):
    with st.status("Analisando as fotos...", expanded=False) as status:
        aviso = st.empty()

        def ao_esperar(seg):
            aviso.warning(f"Limite de tokens por minuto do plano gratuito do Groq. Tentando de novo em {seg}s...")

        try:
            res = gerar_receita(imagens, ss.pedido, tempo, ss.equip, ss.restr, basicos,
                                temperature=ss.temperatura, corrigir=ss.corrigir, colagem=ss.colagem,
                                ao_esperar=ao_esperar)
        except vlm.ChaveAusenteError as e:
            status.update(label="Chave de API ausente", state="error")
            st.error(str(e))
            return
        except Exception as e:  # rede, modelo inexistente, limite de taxa...
            status.update(label="Erro ao chamar o modelo", state="error")
            st.error(f"Erro ao chamar o VLM: {type(e).__name__}: {e}")
            st.info(f"Confira a chave no .env, sua conexão e se o modelo `{vlm.VISION_MODEL}` está disponível.")
            return
        aviso.empty()
        status.update(label=f"Pronto em {res['segundos']}s", state="complete")

    res["id"] = datetime.now().strftime("%H%M%S%f")
    res["fotos"] = [f["nome"] for f in ss.fotos]
    res["condicoes"] = dict(pedido=ss.pedido, tempo=tempo, equipamentos=list(ss.equip),
                            restricoes=list(ss.restr), temperature=ss.temperatura)
    ss.resultado = res
    ss.historico.append(res | {"quando": datetime.now().strftime("%H:%M:%S")})
    val = res["validacao"]
    if val and val.get("receitas"):
        ordem = sorted(val["receitas"], key=lambda r: not r["valida"])
        ss.escolha = ordem[0]["indice"]
    ss.etapa = "resultado"
    st.rerun()


# ----------------------------------------------------------------------------- tela 2
def cartao(v, receita, selecionada):
    ok = v["valida"]
    chave = f"card-{'sel' if selecionada else 'n'}-{v['indice']}"
    with st.container(border=True, key=chave):
        chip = '<span class="oc-chip ok">APROVADA</span>' if ok else '<span class="oc-chip no">REPROVADA</span>'
        equip = ", ".join(map(str, receita.get("equipamentos", []))) or "sem equipamento"
        if ok:
            aproveita = receita.get("aproveita") or []
            extra = (f'Aproveita: {esc(", ".join(map(str, aproveita)))}' if aproveita else
                     "Usa: " + esc(", ".join(str(i.get("nome", "")) for i in receita.get("ingredientes", [])
                                             if isinstance(i, dict) and i.get("origem") == "foto")))
            extra_html = f'<div class="oc-card-extra">{extra}</div>'
        else:
            motivo = v["violacoes"][0] if v["violacoes"] else "não passou na validação"
            extra_html = f'<div class="oc-card-extra no">Motivo: {esc(motivo)}</div>'
        st.html(f'<div class="oc-card-topo">{chip}<span>{esc(receita.get("tempo_total_min", "?"))} min</span></div>'
                f'<div class="oc-card-nome">{esc(v["nome"])}</div>'
                f'<div class="oc-card-meta">{esc(equip)} · {esc(receita.get("porcoes", 1))} porção(ões)</div>'
                f'{extra_html}')
        st.button("Selecionada" if selecionada else "Ver receita", key=f"ver_{v['indice']}_{ss.resultado['id']}",
                  on_click=escolher, args=(v["indice"],), disabled=selecionada, width="stretch",
                  icon=":material/check:" if selecionada else None)


def detalhe_receita(v, r, dados):
    st.markdown(f"## {r.get('nome', 'Receita')}")
    equip = ", ".join(map(str, r.get("equipamentos", []))) or "sem equipamento"
    st.markdown(f":material/schedule: {r.get('tempo_total_min', '?')} min &nbsp;&nbsp; "
                f":material/power: {equip} &nbsp;&nbsp; :material/group: {r.get('porcoes', 1)} porção(ões)")
    if not v["valida"]:
        st.html('<div class="oc-reprovada"><b>Esta opção foi reprovada pela validação:</b><br>'
                + "<br>".join(esc(x) for x in v["violacoes"]) + "</div>")
    aproveita = r.get("aproveita") or []
    if aproveita:
        st.html(f'<div class="oc-aproveita">Aproveita o que está para estragar: '
                f'<b>{esc(", ".join(map(str, aproveita)))}</b></div>')

    ingredientes = [i for i in r.get("ingredientes", []) if isinstance(i, dict)]
    c1, c2 = st.columns(2)

    def lista(itens):
        if not itens:
            return '<p class="oc-card-meta">Nenhum</p>'
        return "<ul>" + "".join(f"<li>{esc(i.get('quantidade', ''))} {esc(i.get('nome', ''))}</li>"
                                for i in itens) + "</ul>"

    c1.html('<p class="oc-rotulo">DAS SUAS FOTOS</p>' + lista([i for i in ingredientes if i.get("origem") != "basico"]))
    c2.html('<p class="oc-rotulo" style="color:#4E5A53">ITENS BÁSICOS</p>'
            + lista([i for i in ingredientes if i.get("origem") == "basico"]))

    passos = "".join(f'<li><span class="n">{n}</span><span class="t">{esc(p)}</span></li>'
                     for n, p in enumerate(r.get("passos", []), start=1))
    st.html(f'<p class="oc-rotulo" style="color:#4E5A53">MODO DE PREPARO</p><ol class="oc-passos">{passos}</ol>')

    checks = v["checagens"]
    feitos = [(k, checks[k]) for k in NOMES_CHECAGEM if k in checks]
    itens = "".join(f'<li><i class="{"" if ok else "x"}"></i>{esc(NOMES_CHECAGEM[k])}'
                    f'{"" if ok else " (falhou)"}</li>' for k, ok in feitos)
    st.html(f'<div class="oc-caixa"><b>Regras conferidas pelo app: {sum(ok for _, ok in feitos)} de {len(feitos)}</b>'
            f'<ul class="oc-regras">{itens}</ul></div>')
    for a in v["avisos"]:
        st.warning(a)
    for a in dados.get("avisos", []) or []:
        st.info(a)


def painel_vimos(dados, val):
    st.markdown("#### O que vimos nas fotos")
    st.caption("Confira: o modelo pode errar nomes de potes e embalagens.")
    tags = {"usar hoje": ('hoje', "USAR HOJE"), "descartar": ('desc', "DESCARTAR"), "ok": ('ok', "OK")}
    itens = []
    for d in dados.get("ingredientes_detectados", []):
        if not isinstance(d, dict):
            continue
        cls, txt = tags.get(str(d.get("estado", "")).lower(), ("ok", esc(d.get("estado", ""))))
        foto = f" · foto {esc(d.get('imagem'))}" if d.get("imagem") else ""
        itens.append(f'<li><div class="linha">{esc(d.get("nome"))}<span class="oc-tag {cls}">{txt}</span></div>'
                     f'<div class="ev">{esc(d.get("evidencia_visual", ""))}{foto}</div></li>')
    st.html(f'<ul class="oc-ing">{"".join(itens)}</ul>')
    nao_id = dados.get("itens_nao_identificados") or []
    if nao_id:
        st.markdown("**Não identificado:** " + "; ".join(map(str, nao_id)))
    for a in val["avisos_gerais"]:
        st.warning(a)


def tela_resultado():
    res = ss.resultado
    dados, val = res["dados"], res["validacao"]
    topo, botao = st.columns([4, 1], vertical_alignment="bottom")
    if dados is None or not val["esquema_ok"]:
        topo.html('<h1 class="oc-h1">Não foi possível montar as receitas</h1>')
        botao.button("Ajustar busca", on_click=voltar, icon=":material/arrow_back:", width="stretch")
        st.error("O modelo não devolveu um JSON válido no esquema pedido, mesmo após a correção. "
                 "Veja a resposta bruta em Bastidores.")
        return

    detectados = [d for d in dados.get("ingredientes_detectados", []) if isinstance(d, dict)]
    n_hoje = sum(str(d.get("estado", "")).lower() == "usar hoje" for d in detectados)
    topo.html(f'<h1 class="oc-h1">3 opções com o que você tem</h1>'
              f'<p class="oc-sub">{len(detectados)} ingredientes encontrados · {n_hoje} para usar hoje · '
              f'{val["n_validas"]} de {len(val["receitas"])} receitas aprovadas na validação</p>')
    botao.button("Ajustar busca", on_click=voltar, icon=":material/arrow_back:", width="stretch")

    if val["n_validas"] == 0:
        st.error("Nenhuma receita passou na validação, mesmo após a correção. Os motivos estão em cada cartão.")

    receitas = dados.get("receitas", [])
    ordem = sorted(val["receitas"], key=lambda r: not r["valida"])
    if ss.escolha not in [v["indice"] for v in ordem]:
        ss.escolha = ordem[0]["indice"]
    for col, v in zip(st.columns(len(ordem)), ordem):
        with col:
            cartao(v, receitas[v["indice"] - 1], v["indice"] == ss.escolha)

    escolhida = next(v for v in ordem if v["indice"] == ss.escolha)
    c_det, c_vimos = st.columns([2, 1], gap="large")
    with c_det, st.container(border=True):
        detalhe_receita(escolhida, receitas[escolhida["indice"] - 1], dados)
    with c_vimos, st.container(border=True):
        painel_vimos(dados, val)


with aba_cozinhar:
    if ss.etapa == "resultado" and ss.resultado is not None:
        tela_resultado()
    else:
        tela_entrada()


# ----------------------------------------------------------------------------- bastidores
def bastidores():
    res = ss.resultado
    st.markdown("## Bastidores")
    st.caption("O que o modelo recebeu, o que devolveu e o que o código conferiu. Para a apresentação e "
               "para depurar; quem só quer cozinhar não precisa abrir.")
    col_a, col_b = st.columns([1, 2], gap="large")

    with col_a:
        st.html('<p class="oc-bast-rotulo">AJUSTES TÉCNICOS</p>')
        st.toggle("Juntar fotos numa imagem", key="colagem", help="Economiza tokens; perde resolução por foto.")
        st.toggle("Correção automática", key="corrigir",
                  help="Se nenhuma das 3 receitas passar na validação, chama o modelo de novo (1 vez).")
        st.segmented_control("Temperatura", list(TEMPERATURAS), key="temperatura",
                             format_func=lambda t: TEMPERATURAS[t],
                             help="Quanto a resposta varia. 0,2 = respostas parecidas a cada execução "
                                  "(recomendado). 1,0 = mais variação, útil para medir estabilidade.")
        st.caption(f"Modelo: {vlm.VISION_MODEL} (Groq)")

        if res is not None:
            st.html('<p class="oc-bast-rotulo">IMAGEM ENVIADA AO MODELO</p>')
            for im in res["imagens_enviadas"]:
                st.image(im, width="stretch")
            val = res["validacao"]
            aprovadas = f"{val['n_validas']} de {len(val['receitas'])}" if val and val.get("esquema_ok") else "—"
            temp = TEMPERATURAS.get(res["condicoes"]["temperature"], res["condicoes"]["temperature"])
            st.html('<p class="oc-bast-rotulo">ESTA EXECUÇÃO</p><div class="oc-meta">'
                    f'<div><small>Tokens usados</small><b>{res["tokens"]}</b></div>'
                    f'<div><small>Estimativa por chamada</small><b>{res["tokens_estimados"]}</b></div>'
                    f'<div><small>Tempo</small><b>{str(res["segundos"]).replace(".", ",")} s</b></div>'
                    f'<div><small>Chamadas</small><b>{len(res["tentativas"])}</b></div>'
                    f'<div><small>Temperatura</small><b>{esc(temp)}</b></div>'
                    f'<div><small>Aprovadas</small><b>{aprovadas}</b></div></div>')

    with col_b:
        if res is None:
            st.html('<div class="oc-bast-vazio">Faça uma busca para ver aqui o prompt, o JSON e a validação.</div>')
            return
        t_sis, t_tarefa, t_json = st.tabs(["Prompt de sistema", "Prompt da tarefa", "Resposta JSON"])
        t_sis.code(res["sistema"], language=None, wrap_lines=True)
        for t in res["tentativas"]:
            t_tarefa.markdown(f"**Tentativa {t['n']}**")
            t_tarefa.code(t["prompt"], language=None, wrap_lines=True)
            t_json.markdown(f"**Tentativa {t['n']}**")
            if t["dados"] is not None:
                t_json.code(json.dumps(t["dados"], ensure_ascii=False, indent=2), language=None)
            else:
                t_json.code(t["resposta_bruta"] or "(vazio)")

        val = res["validacao"]
        if val and val.get("receitas"):
            st.html('<p class="oc-bast-rotulo">VALIDAÇÃO POR RECEITA</p>')
            cab = "".join(f"<th>Opção {v['indice']}</th>" for v in val["receitas"])
            linhas = []
            for k, nome in NOMES_CHECAGEM.items():
                celulas = []
                for v in val["receitas"]:
                    if k not in v["checagens"]:
                        celulas.append('<td class="na">—</td>')
                    elif v["checagens"][k]:
                        celulas.append('<td class="passou">Passou</td>')
                    else:
                        celulas.append('<td class="falhou">Falhou</td>')
                linhas.append(f"<tr><td>{esc(nome)}</td>{''.join(celulas)}</tr>")
            st.html(f'<table class="oc-val"><tr><th>Regra</th>{cab}</tr>{"".join(linhas)}</table>')
            for v in val["receitas"]:
                if not v["valida"]:
                    st.caption(f"Opção {v['indice']} ({v['nome']}) reprovada. " + " ".join(v["violacoes"]))
        if res["corrigido"]:
            primeira = res["tentativas"][0]
            motivos = primeira["validacao"]["violacoes"] if primeira["validacao"] else [primeira["erro"]]
            st.caption("Na 1ª resposta nenhuma receita passou; o modelo foi chamado de novo com os erros: "
                       + " ".join(map(str, motivos)))

    if ss.historico:
        st.html('<p class="oc-bast-rotulo">HISTÓRICO DESTA SESSÃO</p>')
        linhas = []
        for h in ss.historico:
            d = h["dados"] or {}
            det = [x for x in d.get("ingredientes_detectados", []) if isinstance(x, dict)]
            linhas.append({
                "hora": h["quando"],
                "fotos": "; ".join(h["fotos"]),
                "pedido": h["condicoes"]["pedido"],
                "ingredientes_vlm": "; ".join(str(x.get("nome")) for x in det),
                "usar_hoje_vlm": "; ".join(str(x.get("nome")) for x in det
                                           if str(x.get("estado", "")).lower() == "usar hoje"),
                "receitas": "; ".join(str(r.get("nome", "")) for r in d.get("receitas", []) if isinstance(r, dict)),
                "aprovadas": h["validacao"]["n_validas"] if h["validacao"] else 0,
                "modo": "colagem" if h["colagem"] else "separadas",
                "chamadas": len(h["tentativas"]),
                "tokens": h["tokens"],
                "segundos": h["segundos"],
            })
        hist = pd.DataFrame(linhas)
        st.dataframe(hist, hide_index=True, width="stretch")
        c1, c2, _ = st.columns([1, 1, 2])
        c1.download_button("Baixar histórico (CSV)", hist.to_csv(index=False).encode("utf-8-sig"),
                           "historico_olhar_de_chef.csv", "text/csv", icon=":material/download:")
        c2.download_button("Baixar resposta (JSON)",
                           json.dumps(res["dados"], ensure_ascii=False, indent=2).encode("utf-8"),
                           "resposta.json", "application/json", icon=":material/download:",
                           disabled=not res["dados"])


with aba_bastidores, st.container(key="bastidores"):
    bastidores()
