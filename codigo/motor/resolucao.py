"""Resolução e modo (janela ou tela cheia) do jogo, no userdata\\SystemSettings.ini.

O arquivo é ASCII, CRLF, "chave = valor" (decisão de projeto). Só mudam os valores de
RenderWid, RenderHei e FullScreen dentro de [Video], e ScaleUI (a caixa "Tamanho" do jogo: escala a interface inteira
pela resolução, min(largura/1024, altura/768) entre 0,78 e 1,5) quando pedido; o resto fica byte a byte. Antes de
gravar, o arquivo atual vai para SystemSettings.ini.yakuza (o .backup do jogo não é tocado); "voltar" devolve essas
chaves aos valores dele. Os valores de antes da primeira troca ficam no estado do programa (REGISTRO), para o Desfazer tudo.
Em janela o jogo guarda o tamanho da área útil da janela, não um modo de vídeo.
"""
import ctypes
import os
import re

from _base import ErroMotor
import estado as E
import precondicoes as P
import radar as R

CHAVES = ("RenderWid", "RenderHei", "FullScreen")
ESCALA = "ScaleUI"
REGISTRO = "resolucao.json"  # na pasta originais do estado: {"antes": valores, "gravado": valores}
MUDOU_DEPOIS = "A resolução foi mudada no jogo depois da última troca pelo Configurador; ela não foi alterada."
LIMITES = {"largura": (640, 7680), "altura": (480, 4320)}
COMUNS = ((1280, 720), (1366, 768), (1600, 900), (1920, 1080), (2560, 1080), (2560, 1440), (3440, 1440), (3840, 2160))
BARRA_TITULO = 32  # barra de título: no monitor de 1032 px úteis o jogo gravou 1000


def caminho(jogo):
    return os.path.join(jogo, "userdata", "SystemSettings.ini")


def backup(jogo):
    return caminho(jogo) + ".yakuza"


def _ler_bytes(jogo):
    p = caminho(jogo)
    if not os.path.isfile(p):
        raise ErroMotor("sem_configuracao", "O jogo ainda não criou o arquivo de configuração. Abra o jogo uma vez, "
                                            "feche-o e tente de novo.")
    with open(p, "rb") as f:
        return f.read()


def _linhas_video(txt):
    """{chave: (início, fim) do valor} das chaves de CHAVES e de ESCALA dentro de [Video]."""
    r, secao, pos = {}, None, 0
    for linha in txt.splitlines(keepends=True):
        s = linha.strip()
        m = re.fullmatch(r"\[([^\]]+)\]", s)
        if m:
            secao = m.group(1)
        elif secao == "Video":
            m = re.match(r"(\s*)(" + "|".join(CHAVES + (ESCALA,)) + r")(\s*=\s*)(-?\d*)", linha)
            if m and m.group(2) not in r:
                r[m.group(2)] = (pos + m.start(4), pos + m.end(4))
        pos += len(linha)
    return r


def ler_valores(dados):
    txt = dados.decode("latin-1")
    pos = _linhas_video(txt)
    if not set(CHAVES) <= set(pos):
        return None
    v = {k: int(txt[a:b] or 0) for k, (a, b) in pos.items()}
    return {"largura": v["RenderWid"], "altura": v["RenderHei"], "tela_cheia": bool(v["FullScreen"]),
            "escala_ligada": bool(v[ESCALA]) if ESCALA in v else None}


def valores(jogo):
    """ler_valores() do arquivo do jogo; None se ele não existir."""
    return ler_valores(_ler_bytes(jogo)) if os.path.isfile(caminho(jogo)) else None


def fator(largura, altura):
    """Quanto a interface cresce com a escala ligada nesta resolução (1,0 = igual a desligada)."""
    return round(R.escala(largura, altura), 2)


def ler(jogo):
    """{largura, altura, tela_cheia, escala_ligada, fator, pode_voltar}; ErroMotor se não houver arquivo.

    escala_ligada é None quando o arquivo não tem ScaleUI (aí a caixa não aparece)."""
    dados = _ler_bytes(jogo)
    v = ler_valores(dados)
    if v is None:
        raise ErroMotor("configuracao_estranha", "Não encontrei a resolução no arquivo de configuração do jogo. Abra "
                                                 "o jogo uma vez, feche-o e tente de novo.")
    # brilho (Gamma, 0 a 100): o jogo só o aplica em tela cheia; aqui é só lido, para o aviso da tela
    m = re.search(r"(?im)^\s*Gamma\s*=\s*(\d+)", dados.decode("latin-1"))
    return dict(v, fator=fator(v["largura"], v["altura"]), pode_voltar=os.path.isfile(backup(jogo)),
                brilho=int(m.group(1)) if m else None)


def trocar(dados, largura, altura, tela_cheia, escala=None):
    """Bytes com as chaves trocadas (ScaleUI só se escala não for None); o resto igual."""
    txt = dados.decode("latin-1")
    pos = _linhas_video(txt)
    if not set(CHAVES) <= set(pos):
        raise ErroMotor("configuracao_estranha", "Não encontrei a resolução no arquivo de configuração do jogo.")
    novos = {"RenderWid": str(largura), "RenderHei": str(altura), "FullScreen": "1" if tela_cheia else "0"}
    if escala is not None:
        if ESCALA not in pos:
            raise ErroMotor("configuracao_estranha", "Não encontrei a opção de escala da interface no arquivo de "
                                                     "configuração do jogo. Abra o jogo uma vez, feche-o e tente de novo.")
        novos[ESCALA] = "1" if escala else "0"
    for k, (a, b) in sorted(((k, ab) for k, ab in pos.items() if k in novos), key=lambda x: -x[1][0]):
        txt = txt[:a] + novos[k] + txt[b:]
    return txt.encode("latin-1")


def conferir_tamanho(largura, altura):
    for nome, v in (("largura", largura), ("altura", altura)):
        lo, hi = LIMITES[nome]
        if type(v) is not int or not lo <= v <= hi:
            raise ErroMotor("resolucao_invalida", f"A {nome} precisa estar entre {lo} e {hi} pixels.")


def gravar(jogo, largura, altura, tela_cheia, lista=None, guardar=True, escala=None):
    """Grava a resolução (e a escala, se não for None) com o jogo fechado, guardando o arquivo anterior.

    Devolve ler() do resultado."""
    conferir_tamanho(largura, altura)
    if P.jogo_aberto(jogo, lista):
        raise ErroMotor("jogo_aberto", "Feche o jogo antes de mudar a resolução (ele regrava a configuração ao fechar).")
    antes = _ler_bytes(jogo)
    novo = trocar(antes, largura, altura, tela_cheia, escala)
    if novo == antes:
        return dict(ler(jogo), mudou=False)
    P.conferir_escrita(jogo, [os.path.join("userdata", "SystemSettings.ini")])
    if guardar:
        E.gravar_arquivo(backup(jogo), antes)
    E.gravar_arquivo(caminho(jogo), novo)
    if _ler_bytes(jogo) != novo:
        raise ErroMotor("gravacao_falhou", "A configuração não foi gravada direito. Tente de novo.")
    return dict(ler(jogo), mudou=True)


def voltar(jogo, lista=None):
    """Devolve resolução, modo e escala aos valores guardados antes da última troca (o resto do arquivo atual fica)."""
    if not os.path.isfile(backup(jogo)):
        raise ErroMotor("sem_anterior", "Não há uma resolução anterior guardada.")
    with open(backup(jogo), "rb") as f:
        v = ler_valores(f.read())
    if v is None:
        raise ErroMotor("sem_anterior", "A resolução anterior guardada está danificada.")
    r = gravar(jogo, v["largura"], v["altura"], v["tela_cheia"], lista, guardar=False, escala=v["escala_ligada"])
    os.remove(backup(jogo))
    return dict(r, pode_voltar=False)


def _arq_registro(est):
    return os.path.join(est.originais, REGISTRO)


def tem_registro(est):
    return os.path.isfile(_arq_registro(est))


def anotar(est, antes, gravado):
    """Depois de uma troca pelo Configurador: guarda os valores de antes da primeira e os últimos gravados.

    Se o jogador mudou a resolução no jogo entre as duas trocas, "antes" passa a ser a escolha dele."""
    p = _arq_registro(est)
    if tem_registro(est):
        r = E.ler_json(p)
        if r["gravado"] == antes:
            antes = r["antes"]
    if antes == gravado:  # voltou ao que era: nada a desfazer
        if tem_registro(est):
            os.remove(p)
        return
    os.makedirs(est.originais, exist_ok=True)
    E.gravar_json(p, {"antes": antes, "gravado": gravado})


def ao_desfazer(est, jogo):
    """Bytes do SystemSettings.ini com os valores de antes, ou None se a resolução já não é a que o Configurador gravou."""
    r, dados = E.ler_json(_arq_registro(est)), _ler_bytes(jogo)
    if ler_valores(dados) != r["gravado"]:
        return None
    v = r["antes"]
    return trocar(dados, v["largura"], v["altura"], v["tela_cheia"], v["escala_ligada"])


def _monitor(modos, tela, area, principal, numero):
    """Descrição de um monitor para a tela: modos de tela cheia, maior janela que cabe e tamanhos comuns."""
    maior = tela or max(modos, default=(1920, 1080))
    area = area or (maior[0], maior[1] - BARRA_TITULO)
    return {"numero": numero, "principal": principal, "largura": maior[0], "altura": maior[1],
            "tela_cheia": [list(m) for m in sorted(modos)], "janela_max": list(area),
            "comuns": [list(m) for m in COMUNS if m[0] <= maior[0] and m[1] <= maior[1]]}


def _monitores_windows():
    """[(dispositivo, (l, a) da tela, (l, a) da área livre, principal, esquerda)] de cada monitor ligado."""
    from ctypes import wintypes

    class MONITORINFOEX(ctypes.Structure):
        _fields_ = [("tam", wintypes.DWORD), ("tela", wintypes.RECT), ("livre", wintypes.RECT),
                    ("flags", wintypes.DWORD), ("dispositivo", ctypes.c_wchar * 32)]

    u = ctypes.WinDLL("user32")
    try:
        u.SetProcessDPIAware()  # medidas reais em pixels, mesmo com a escala do Windows acima de 100%
    except (AttributeError, OSError):
        pass
    achados = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                              wintypes.LPARAM)

    def cada(h, _hdc, _rect, _dado):
        mi = MONITORINFOEX()
        mi.tam = ctypes.sizeof(MONITORINFOEX)
        if u.GetMonitorInfoW(h, ctypes.byref(mi)):
            t, l = mi.tela, mi.livre
            achados.append((mi.dispositivo, (t.right - t.left, t.bottom - t.top),
                            (l.right - l.left, l.bottom - l.top - BARRA_TITULO), bool(mi.flags & 1), t.left))
        return True

    u.EnumDisplayMonitors(None, None, PROC(cada), 0)
    return achados


def _modos_windows(dispositivo):
    from ctypes import wintypes

    class DEVMODE(ctypes.Structure):
        _fields_ = [("nome", ctypes.c_wchar * 32), ("v1", wintypes.WORD), ("v2", wintypes.WORD),
                    ("tam", wintypes.WORD), ("extra", wintypes.WORD), ("campos", wintypes.DWORD),
                    ("u", ctypes.c_byte * 16), ("cor", ctypes.c_short * 5), ("form", ctypes.c_wchar * 32),
                    ("logpix", wintypes.WORD), ("bits", wintypes.DWORD), ("largura", wintypes.DWORD),
                    ("altura", wintypes.DWORD), ("flags", wintypes.DWORD), ("freq", wintypes.DWORD),
                    ("resto", wintypes.DWORD * 8)]

    u = ctypes.WinDLL("user32")
    dm = DEVMODE()
    dm.tam = ctypes.sizeof(DEVMODE)
    modos, i = set(), 0
    while u.EnumDisplaySettingsW(dispositivo, i, ctypes.byref(dm)):
        if dm.bits >= 32 and dm.largura >= LIMITES["largura"][0] and dm.altura >= LIMITES["altura"][0]:
            modos.add((dm.largura, dm.altura))
        i += 1
    return modos


def modos_do_monitor():
    """Monitores para a aba Resolução.

    {monitores: [{numero, principal, largura, altura, tela_cheia, janela_max, comuns}...] (o principal primeiro,
    depois da esquerda para a direita), e as chaves tela_cheia, janela_max e comuns do principal}."""
    lista = []
    if os.name == "nt":
        achados = sorted(_monitores_windows(), key=lambda m: (not m[3], m[4]))
        lista = [_monitor(_modos_windows(d), tela, area, principal, n)
                 for n, (d, tela, area, principal, _x) in enumerate(achados, 1)]
    if not lista:
        lista = [_monitor(set(), None, None, True, 1)]
    p = lista[0]
    return {"monitores": lista, "tela_cheia": p["tela_cheia"], "janela_max": p["janela_max"], "comuns": p["comuns"]}
