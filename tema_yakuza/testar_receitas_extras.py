"""Testes das receitas extras do elements.data (elementos.registrar_extra), com uma receita de teste.

    python testar_receitas_extras.py

Só lê os pacotes; o que grava vai para pasta temporária. Não depende de nenhuma receita extra real.
"""
import copy
import json
import os
import sys
import tempfile
import traceback

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import elementos as EL  # noqa: E402
import torres as TR  # noqa: E402

TEMA = json.load(open(os.path.join(AQUI, "tema.json"), encoding="utf-8"))
PCKS = TEMA["caminhos"]["elements_oficial"]
falhas = []


def caso(nome):
    def deco(f):
        EL.limpar_extras()
        try:
            f()
            print("ok  ", nome)
        except AssertionError as ex:
            falhas.append(nome)
            linha = traceback.extract_tb(ex.__traceback__)[-1]
            print(f"FALHA {nome} (linha {linha.lineno}: {ex})")
        finally:
            EL.limpar_extras()
        return f
    return deco


def torres(tmp, ativo=True):
    r = copy.deepcopy(TR.ler_receita())
    r["ativo"] = ativo
    p = os.path.join(tmp, f"torres_{ativo}.json")
    json.dump(r, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return p


class PlanoTeste:
    """Troca os 4 primeiros bytes de um trecho que nenhuma outra receita usa (o fim do arquivo)."""

    def __init__(self, n):
        self.off = n - 4

    def aplicar(self, d):
        d[self.off:self.off + 4] = b"TEST"

    def conferir(self, dados):
        if dados[self.off:self.off + 4] != b"TEST":
            raise ValueError("teste não aplicado")

    def faixas(self):
        return [(self.off, self.off + 4)]

    entradas_apoio = {"shaders\\teste_extra\\a.txt": b"entrada de teste"}

    def texto(self):
        return "receita de teste"


class ReceitaTeste:
    chave = "teste_extra"

    def __init__(self, ativa=True, usa_apoio=True):
        self.ativa = ativa
        self.usa_apoio = usa_apoio

    def planejar(self, dados, pasta_pcks):
        return (PlanoTeste(len(dados)), {"off": len(dados) - 4}) if self.ativa else (None, None)

    def descrever(self, resumo):
        return "teste"


@caso("sem receitas extras: assinatura e elements.data iguais aos da montagem com extras=[]")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        t = torres(tmp)
        a = EL.montar(os.path.join(tmp, "a"), PCKS, mostrar=None, receita_torres=t)
        b = EL.montar(os.path.join(tmp, "b"), PCKS, mostrar=None, receita_torres=t, extras=[])
        assert a["sha256"] == b["sha256"] and a["assinatura"] == b["assinatura"]
        assert a["assinatura"] == EL.assinatura_atual(pasta_pcks=PCKS, receita_torres=t)
        assert "teste_extra" not in a


@caso("receita extra inativa não muda nada")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        t = torres(tmp)
        a = EL.montar(os.path.join(tmp, "a"), PCKS, mostrar=None, receita_torres=t)
        EL.registrar_extra(ReceitaTeste(ativa=False), EL.INTERFACE_EXTENSAO)
        b = EL.montar(os.path.join(tmp, "b"), PCKS, mostrar=None, receita_torres=t)
        assert a["sha256"] == b["sha256"] and a["assinatura"] == b["assinatura"]


@caso("receita extra ativa: muda só a faixa dela, entra na assinatura, no elements.json e no pacote de apoio")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        t = torres(tmp)
        a = EL.montar(os.path.join(tmp, "a"), PCKS, mostrar=None, receita_torres=t)
        EL.registrar_extra(ReceitaTeste(), EL.INTERFACE_EXTENSAO)
        b = EL.montar(os.path.join(tmp, "b"), PCKS, mostrar=None, receita_torres=t)
        da = open(os.path.join(tmp, "a", EL.NOME), "rb").read()
        db = open(os.path.join(tmp, "b", EL.NOME), "rb").read()
        assert da[:-4] == db[:-4] and db[-4:] == b"TEST"
        assert b["assinatura"] != a["assinatura"] and b["teste_extra"] == {"off": len(da) - 4}
        assert b["assinatura"] == EL.assinatura_atual(pasta_pcks=PCKS, receita_torres=t)
        from pck import abrir_leitura
        g = abrir_leitura(os.path.join(tmp, "b", b["torres"]["pacote_apoio"]["nome"]))
        try:
            assert g.read_name("shaders\\teste_extra\\a.txt") == b"entrada de teste"
        finally:
            g.close()


@caso("receita extra com pacote de apoio e torres inativas: montagem recusada; o público não leva a extra")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        EL.registrar_extra(ReceitaTeste(), EL.INTERFACE_EXTENSAO)
        try:
            EL.montar(os.path.join(tmp, "a"), PCKS, mostrar=None, receita_torres=torres(tmp, False))
            assert False, "devia recusar"
        except EL.ErroElementos as ex:
            assert "teste_extra" in str(ex)
        pub = EL.montar(os.path.join(tmp, "p"), PCKS, receita=EL.SA.RECEITA_PUBLICA, mostrar=None, com_torres=False)
        assert "teste_extra" not in pub and "torres" not in pub


@caso("registro: interface diferente e chave repetida são recusadas")
def _():
    try:
        EL.registrar_extra(ReceitaTeste(), EL.INTERFACE_EXTENSAO + 1)
        assert False
    except EL.ErroElementos as ex:
        assert "interface" in str(ex)
    EL.registrar_extra(ReceitaTeste(), EL.INTERFACE_EXTENSAO)
    try:
        EL.registrar_extra(ReceitaTeste(), EL.INTERFACE_EXTENSAO)
        assert False
    except EL.ErroElementos:
        pass
    try:
        EL.carregar_extras([os.path.join(AQUI, "nao_existe.py")])
        assert False
    except EL.ErroElementos as ex:
        assert "nao_existe.py" in str(ex)


print("\n" + ("todos os testes passaram" if not falhas else f"{len(falhas)} falha(s): {falhas}"))
sys.exit(1 if falhas else 0)
