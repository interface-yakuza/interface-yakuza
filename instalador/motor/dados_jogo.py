"""Alteração de campos do elements.data do jogador (skins das bestas e anéis das torres).

As receitas vêm prontas da montagem (só ids, nomes, campos e valores). Aqui os registros são achados no arquivo do
jogador e conferidos por conteúdo; nada depende da posição deles. Cada função devolve [(posição, bytes novos)] ou levanta
Incompativel, sem alterar nada.
"""
import struct

import _base  # noqa: F401
import skins_armas as SA


class Incompativel(Exception):
    pass


ARQUIVO = "data\\elements.data"
CAMPO = SA.CAMPO
# registro de monstro (o mesmo do torres.py; um teste compara)
M_ID, M_MODELO, M_ATAQUE, M_AGRESSAO = 0, 144, 668, 708


def _campo(valor):
    b = valor.encode("gbk")
    if len(b) >= CAMPO:
        raise Incompativel(f"caminho longo demais: {valor}")
    return b + b"\0" * (CAMPO - len(b))


def faixas_das_skins(dados, receita):
    """receita: [{alvo, nome, origem: {id, nome, dir, esq, chao}, campos: [[posição no registro, tipo, antes, depois]]}]."""
    try:
        el = SA.Elementos(dados=dados)
    except (ValueError, UnicodeError, struct.error) as ex:
        raise Incompativel(f"o elements.data do jogo não é de um formato conhecido ({ex})")
    r = []
    for s in receita:
        arma = el.arma_por_id.get(s["alvo"])
        if arma is None or arma.nome != s["nome"]:
            raise Incompativel(f"a arma {s['nome']} não está como esperado no jogo")
        o = s["origem"]
        org = el.item(o["id"])
        if org is None or (org.nome, org.dir, org.esq, org.chao) != (o["nome"], o["dir"], o["esq"], o["chao"]):
            raise Incompativel(f"o visual {o['nome']} não está como esperado no jogo")
        for pos, tipo, antes, depois in s["campos"]:
            off = arma.off + pos
            if tipo == "str":
                atual, novo = el.str(off), _campo(depois)
            else:
                atual, novo = el.u32(off), struct.pack("<I", depois)
            if atual not in (antes, depois):
                raise Incompativel(f"a arma {s['nome']} já tem outro visual no jogo")
            if bytes(dados[off:off + len(novo)]) != novo:
                r.append((off, novo))
    return r


def faixas_das_torres(dados, receita):
    """receita: [{id, modelo (original), novo, ataque, agressao}]."""
    baixo = bytes(dados).lower()
    achadas, erros = {}, []
    for caminho in sorted({t["modelo"] for t in receita} | {t["novo"] for t in receita}):
        ids = {t["id"]: t for t in receita if caminho in (t["modelo"], t["novo"])}
        agulha = caminho.encode("gbk").lower() + b"\0"
        p = baixo.find(agulha)
        while p >= 0:
            reg = p - M_MODELO
            if reg >= 0 and reg + M_AGRESSAO + 4 <= len(dados):
                rid = struct.unpack_from("<I", dados, reg + M_ID)[0]
                if rid in ids:
                    achadas.setdefault(rid, []).append(reg)
            p = baixo.find(agulha, p + 1)
    r = []
    for t in receita:
        regs = achadas.get(t["id"], [])
        if len(regs) != 1:
            erros.append(f"a torre {t['id']} não está como esperado no jogo")
            continue
        reg = regs[0]
        ataque, agressao = struct.unpack_from("<f", dados, reg + M_ATAQUE)[0], struct.unpack_from("<f", dados, reg + M_AGRESSAO)[0]
        if abs(ataque - t["ataque"]) > 1e-3 or abs(agressao - t["agressao"]) > 1e-3:
            erros.append(f"o servidor mudou a distância da torre {t['id']}")
            continue
        novo = _campo(t["novo"])
        off = reg + M_MODELO
        if bytes(dados[off:off + CAMPO]) != novo:
            r.append((off, novo))
    if erros:
        raise Incompativel(erros[0] + (f" (e mais {len(erros) - 1})" if len(erros) > 1 else ""))
    return r
