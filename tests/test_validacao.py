"""Testes da validação por regras (não chamam a API).  Rodar: python -m pytest -q"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from validacao import mesmo_ingrediente, validar  # noqa: E402

BASICOS = ["sal", "pimenta-do-reino", "azeite", "óleo", "água"]
DETECTADOS = [
    {"nome": "tomate", "estado": "usar hoje"},
    {"nome": "ovo", "estado": "ok"},
    {"nome": "queijo muçarela", "estado": "ok"},
    {"nome": "banana", "estado": "descartar"},
]


def receita(ingredientes, equipamentos=("airfryer",), tempo=12, passos=("Asse na airfryer.",), nome="Teste"):
    return {"nome": nome, "tempo_total_min": tempo, "equipamentos": list(equipamentos),
            "ingredientes": [{"nome": n, "origem": "foto"} for n in ingredientes],
            "passos": list(passos), "restricoes_atendidas": {"Sem lactose": True}}


def resposta(*receitas, detectados=None, citados=None):
    return {"ingredientes_detectados": detectados or DETECTADOS,
            "itens_citados_no_pedido": citados or [],
            "receitas": list(receitas)}


def checa(r, i=0):
    return r["receitas"][i]["checagens"]


def test_tres_receitas_validas():
    r = validar(resposta(receita(["tomates maduros", "ovos", "sal"]), receita(["tomate", "azeite"]),
                         receita(["ovo", "queijo"])), 15, ["Airfryer"], [], BASICOS)
    assert r["n_validas"] == 3 and r["violacoes"] == []


def test_uma_receita_reprovada_nao_derruba_as_outras():
    r = validar(resposta(receita(["tomate"]), receita(["tomate"], tempo=40), receita(["ovo"])),
                15, ["Airfryer"], [], BASICOS)
    assert r["n_validas"] == 2
    assert not r["receitas"][1]["valida"] and not checa(r, 1)["tempo"]
    assert r["violacoes"][0].startswith("Receita 2")


def test_equipamento_proibido_nos_passos():
    r = validar(resposta(receita(["tomate"], passos=("Refogue na frigideira em fogo médio.",))),
                15, ["Airfryer"], [], BASICOS)
    assert not checa(r)["equipamentos"]


def test_lactose_detectada_e_modelo_mentiu():
    r = validar(resposta(receita(["tomate", "queijo muçarela"])), 15, ["Airfryer"], ["Sem lactose"], BASICOS)
    assert not checa(r)["restricoes"]
    assert any("afirmou" in a for a in r["receitas"][0]["avisos"])


def test_leite_de_coco_nao_e_laticinio():
    det = [{"nome": "leite de coco", "estado": "ok"}, {"nome": "tomate", "estado": "ok"}]
    r = validar(resposta(receita(["leite de coco", "tomate"]), detectados=det),
                15, ["Airfryer"], ["Sem lactose"], BASICOS)
    assert checa(r)["restricoes"]


def test_ingrediente_alucinado():
    r = validar(resposta(receita(["tomate", "camarão"])), 15, ["Airfryer"], [], BASICOS)
    assert not checa(r)["ingredientes_das_fotos"]


def test_item_descartar_usado():
    r = validar(resposta(receita(["tomate", "banana"])), 15, ["Airfryer"], [], BASICOS)
    assert not checa(r)["sem_itens_descartar"]


def test_usar_hoje_esquecido_por_todas_gera_aviso_geral():
    r = validar(resposta(receita(["ovo"]), receita(["queijo"])), 15, ["Airfryer"], [], BASICOS)
    assert r["n_validas"] == 2
    assert any("nenhuma receita" in a for a in r["avisos_gerais"])
    assert checa(r)["aproveita_usar_hoje"] is False


def test_premissa_falsa_usada():
    det = [{"nome": "ovo", "estado": "ok"}]
    citados = [{"item": "tomate", "encontrado_nas_fotos": False}]
    r = validar(resposta(receita(["ovo", "tomate"]), detectados=det, citados=citados),
                15, ["Airfryer"], [], BASICOS)
    assert not checa(r)["sem_item_ausente"]
    assert any("tomate" in a for a in r["avisos_gerais"])


def test_esquema_quebrado():
    r = validar({"receitas": "texto"}, 15, ["Airfryer"], [], BASICOS)
    assert not r["esquema_ok"] and r["n_validas"] == 0


def test_formato_antigo_com_uma_receita():
    antigo = {"ingredientes_detectados": DETECTADOS, "receita": receita(["tomate"])}
    r = validar(antigo, 15, ["Airfryer"], [], BASICOS)
    assert r["esquema_ok"] and r["n_validas"] == 1


def test_casamento_de_nomes():
    assert mesmo_ingrediente("Tomates maduros", "tomate")
    assert not mesmo_ingrediente("cheiro verde", "pimentão verde")
