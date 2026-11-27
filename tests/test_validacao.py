"""Testes da validação por regras (não chamam a API).  Rodar: python -m pytest -q"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from validacao import mesmo_ingrediente, validar  # noqa: E402

BASICOS = ["sal", "pimenta-do-reino", "azeite", "óleo", "água"]


def resposta(ingredientes_receita, equipamentos=("airfryer",), tempo=12, passos=("Asse na airfryer.",),
             detectados=None, citados=None):
    detectados = detectados or [
        {"nome": "tomate", "estado": "usar hoje"},
        {"nome": "ovo", "estado": "ok"},
        {"nome": "queijo muçarela", "estado": "ok"},
        {"nome": "banana", "estado": "descartar"},
    ]
    return {
        "ingredientes_detectados": detectados,
        "itens_citados_no_pedido": citados or [],
        "receita": {"nome": "Teste", "tempo_total_min": tempo, "equipamentos": list(equipamentos),
                    "ingredientes": [{"nome": n, "origem": "foto"} for n in ingredientes_receita],
                    "passos": list(passos)},
        "restricoes_atendidas": {"Sem lactose": True},
    }


def test_receita_valida():
    r = validar(resposta(["tomates maduros", "ovos", "sal"]), 15, ["Airfryer"], [], BASICOS)
    assert r["violacoes"] == []
    assert all(r["checagens"].values())


def test_tempo_estourado():
    r = validar(resposta(["tomate"], tempo=25), 15, ["Airfryer"], [], BASICOS)
    assert not r["checagens"]["tempo"]


def test_equipamento_proibido_nos_passos():
    r = validar(resposta(["tomate"], passos=("Refogue na frigideira em fogo médio.",)), 15, ["Airfryer"], [], BASICOS)
    assert not r["checagens"]["equipamentos"]


def test_lactose_detectada_e_modelo_mentiu():
    r = validar(resposta(["tomate", "queijo muçarela"]), 15, ["Airfryer"], ["Sem lactose"], BASICOS)
    assert not r["checagens"]["restricoes"]
    assert any("afirmou" in a for a in r["avisos"])


def test_leite_de_coco_nao_e_laticinio():
    det = [{"nome": "leite de coco", "estado": "ok"}, {"nome": "tomate", "estado": "ok"}]
    r = validar(resposta(["leite de coco", "tomate"], detectados=det), 15, ["Airfryer"], ["Sem lactose"], BASICOS)
    assert r["checagens"]["restricoes"]


def test_ingrediente_alucinado():
    r = validar(resposta(["tomate", "camarão"]), 15, ["Airfryer"], [], BASICOS)
    assert not r["checagens"]["ingredientes_das_fotos"]


def test_item_descartar_usado():
    r = validar(resposta(["tomate", "banana"]), 15, ["Airfryer"], [], BASICOS)
    assert not r["checagens"]["sem_itens_descartar"]


def test_usar_hoje_esquecido_gera_aviso():
    r = validar(resposta(["ovo"]), 15, ["Airfryer"], [], BASICOS)
    assert not r["checagens"]["prioridade_usar_hoje"]
    assert r["violacoes"] == []


def test_premissa_falsa_usada():
    det = [{"nome": "ovo", "estado": "ok"}]
    citados = [{"item": "tomate", "encontrado_nas_fotos": False}]
    r = validar(resposta(["ovo", "tomate"], detectados=det, citados=citados), 15, ["Airfryer"], [], BASICOS)
    assert any("não estar nas fotos" in v for v in r["violacoes"])


def test_esquema_quebrado():
    r = validar({"receita": "texto"}, 15, ["Airfryer"], [], BASICOS)
    assert not r["checagens"]["esquema"]


def test_casamento_de_nomes():
    assert mesmo_ingrediente("Tomates maduros", "tomate")
    assert not mesmo_ingrediente("cheiro verde", "pimentão verde")
