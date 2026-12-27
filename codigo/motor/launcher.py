"""Proteções do launcher no config.ini (pasta acima da do jogo). Só mexe nas duas chaves; o resto fica como está."""
import os
import re

CHAVES = ("NO_UPDATE_INTERFACES_PCK_PW126", "NO_UPDATE_SURFACES_PCK_PW126")


def caminho(jogo):
    return os.path.join(os.path.dirname(os.path.realpath(jogo)), "config.ini")


def _decodificar(dados):
    for bom, enc in ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"), (b"\xef\xbb\xbf", "utf-8")):
        if dados.startswith(bom):
            return bom, enc, dados[len(bom):].decode(enc)
    return b"", "latin-1", dados.decode("latin-1")  # latin-1 devolve qualquer byte igual


def _linha(chave):
    return re.compile(r"(?im)^[ \t]*" + re.escape(chave) + r"[ \t]*=[ \t]*([^\r\n]*)")


def ler(dados):
    """{chave: valor ou None}."""
    _b, _e, txt = _decodificar(dados)
    r = {}
    for c in CHAVES:
        m = _linha(c).search(txt)
        r[c] = m.group(1).strip() if m else None
    return r


def definir(dados, valores):
    """Novos bytes com as chaves nos valores dados (None remove a linha)."""
    bom, enc, txt = _decodificar(dados)
    nl = "\r\n" if "\r\n" in txt or "\n" not in txt else "\n"
    for c, v in valores.items():
        m = _linha(c).search(txt)
        if m and v is not None:
            txt = txt[:m.start(1)] + v + txt[m.start(1) + len(m.group(1).rstrip()):]
        elif m:
            fim = m.end()
            q = re.match(r"\r\n|\n|\r", txt[fim:])
            txt = txt[:m.start()] + txt[fim + (q.end() if q else 0):]
        elif v is not None:
            if txt and not txt.endswith(("\n", "\r")):
                txt += nl
            txt += f"{c}={v}{nl}"
    return bom + txt.encode(enc)


def ligadas(dados):
    return all((v or "").lower() == "true" for v in ler(dados).values())


def ligar(dados):
    """Só muda o que ainda não está em true."""
    return definir(dados, {c: "true" for c, v in ler(dados).items() if (v or "").lower() != "true"})


CONTINUAM = ("As proteções do launcher já estavam ligadas antes da instalação e continuam ligadas. Para voltar ao original do "
             "servidor, abra o config.ini na pasta do launcher, mude para false as linhas " + " e ".join(CHAVES)
             + " e atualize o jogo pelo launcher.")
INSTRUCAO = ("O config.ini do launcher não foi encontrado. Abra o config.ini na pasta do launcher e deixe estas linhas: "
             + " e ".join(f"{c}=true" for c in CHAVES) + ".")
