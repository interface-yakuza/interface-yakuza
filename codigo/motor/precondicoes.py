"""Conferências antes de mexer em qualquer arquivo do jogo."""
import ctypes
import os
import shutil

from _base import ErroMotor
import camadas as C
import conteudo as CT
from pck import PckError

PACOTES = ("surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck")
FOLGA = 100 * 2**20


def processos():
    """[(pid, nome, caminho ou '')] dos processos do Windows."""
    if os.name != "nt":
        return []
    from ctypes import wintypes

    class PE32(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_void_p), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("ppid", wintypes.DWORD), ("pri", ctypes.c_long), ("flags", wintypes.DWORD),
                    ("exe", ctypes.c_wchar * 260)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
    k.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.c_wchar_p,
                                             ctypes.POINTER(wintypes.DWORD))
    snap = k.CreateToolhelp32Snapshot(2, 0)
    if snap in (None, ctypes.c_void_p(-1).value):
        raise OSError("não consegui listar os processos")
    r = []
    try:
        pe = PE32()
        pe.dwSize = ctypes.sizeof(PE32)
        ok = k.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            cam = ""
            h = k.OpenProcess(0x1000, False, pe.pid)
            if h:
                buf = ctypes.create_unicode_buffer(2048)
                n = wintypes.DWORD(2048)
                if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                    cam = buf.value
                k.CloseHandle(h)
            r.append((pe.pid, pe.exe, cam))
            ok = k.Process32NextW(snap, ctypes.byref(pe))
    finally:
        k.CloseHandle(snap)
    return r


def _dentro(cam, pasta):
    c, p = os.path.normcase(os.path.realpath(cam)), os.path.normcase(os.path.realpath(pasta))
    return c.startswith(p + os.sep)


def jogo_aberto(jogo, lista=None):
    """True se o jogo desta pasta estiver aberto (ou se houver um cliente cuja pasta não dá para saber)."""
    for _pid, nome, cam in (processos() if lista is None else lista):
        if nome.lower() == "elementclient.exe" and (not cam or _dentro(cam, jogo)):
            return True
    return False


def launcher_aberto(jogo, lista=None):
    acima = os.path.dirname(os.path.realpath(jogo))
    for _pid, nome, cam in (processos() if lista is None else lista):
        if "launcher" in nome.lower() and cam and _dentro(cam, acima):
            return True
    return False


def conferir_pasta(jogo, conteudo):
    if not jogo or not os.path.isdir(jogo):
        raise ErroMotor("pasta_errada", "A pasta escolhida não existe.")
    faltam = [n for n in ("ElementClient.exe", os.path.join("data", "elements.data")) + PACOTES
              if not os.path.isfile(os.path.join(jogo, n))]
    if faltam:
        raise ErroMotor("pasta_errada", "Esta não é a pasta do The Classic PW 1.2.6 (não encontrei "
                        + ", ".join(faltam) + "). Escolha a pasta que tem o ElementClient.exe.")
    with open(os.path.join(jogo, "data", "elements.data"), "rb") as f:
        versao = f.read(4).hex()
    if versao != conteudo.info["elements_versao"]:
        raise ErroMotor("outra_versao", "Este jogo é de outra versão. A interface é só para o The Classic PW 1.2.6.")


def _abrir_para_gravar(p):
    """0 se o arquivo abre para gravação; senão, o código de erro do Windows (o open do Python não o informa)."""
    if os.name != "nt":
        return 0 if os.access(p, os.W_OK) else 5
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = (ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
                              ctypes.c_uint32, ctypes.c_void_p)
    k.CloseHandle.argtypes = (ctypes.c_void_p,)
    h = k.CreateFileW(p, 0xC0000000, 0, None, 3, 0, None)  # leitura e gravação, sem compartilhar
    if h in (None, ctypes.c_void_p(-1).value):
        return ctypes.get_last_error() or 5
    k.CloseHandle(h)
    return 0


def conferir_escrita(jogo, nomes):
    for n in nomes:
        p = os.path.join(jogo, n)
        if not os.path.isfile(p):
            continue
        if os.stat(p).st_nlink > 1:
            raise ErroMotor("arquivo_vinculado", f"O {n} compartilha o conteúdo com outro arquivo (hardlink). "
                                                 "Copie-o para um arquivo próprio antes de instalar.")
        if not os.access(p, os.W_OK):
            raise ErroMotor("somente_leitura", f"O {n} está marcado como somente leitura. Desmarque isso nas "
                                               "propriedades do arquivo e tente de novo.")
        cod = _abrir_para_gravar(p)
        if cod in (32, 33):
            raise ErroMotor("arquivo_em_uso", f"O {n} está em uso por outro programa. Feche o jogo e o launcher.")
        if cod:
            raise ErroMotor("sem_permissao", f"Sem permissão para alterar o {n}. É preciso autorizar como "
                                             "administrador.")


def conferir_espaco(pasta, bytes_necessarios):
    livre = shutil.disk_usage(pasta).free
    if livre < bytes_necessarios + FOLGA:
        raise ErroMotor("sem_espaco", f"Faltam cerca de {(bytes_necessarios + FOLGA - livre) / 2**20:.0f} MB livres "
                                      f"no disco {os.path.splitdrive(os.path.realpath(pasta))[0]}.")


def abrir_pacote(jogo, nome):
    try:
        return C.abrir_tabela(os.path.join(jogo, nome))
    except (PckError, OSError) as ex:
        raise ErroMotor("pacote_invalido", f"O {nome} está danificado ({ex}). Repare os arquivos pelo launcher e "
                                           "tente de novo.")


def comparar_base(tabela, manifesto, do_tema):
    """Compara nome e tamanho com a base do servidor. do_tema: {nome: tamanho no tema} do que o tema troca.

    proporcao: diferença nas entradas fora do tema. diferentes: soma também as do tema que não são nem as do servidor
    nem as nossas. Entradas a mais não contam: o servidor acrescenta arquivos a cada atualização."""
    r = {"total": 0, "iguais": 0, "mudadas": 0, "ausentes": 0, "a_mais": 0, "do_tema_outras": 0}
    fora = dict(manifesto)
    for nome, nosso in do_tema.items():
        servidor = fora.pop(CT.resumo_nome(nome), None)
        if servidor is None:
            continue
        i = tabela.indice.get(nome)
        if i is None or tabela.campos(tabela.entradas[i])[1] not in (servidor, nosso):
            r["do_tema_outras"] += 1
    r["total"] = len(fora)
    for nome, tam in tabela.nomes_e_tamanhos():
        if nome in do_tema:
            continue
        esp = fora.pop(CT.resumo_nome(nome), None)
        if esp is None:
            r["a_mais"] += 1
        elif esp == tam:
            r["iguais"] += 1
        else:
            r["mudadas"] += 1
    r["ausentes"] = len(fora)
    r["diferentes"] = r["mudadas"] + r["ausentes"] + r["do_tema_outras"]
    r["proporcao"] = (r["mudadas"] + r["ausentes"]) / max(1, r["total"])
    return r


def conferir_base(nome, tabela, conteudo):
    do_tema = {}
    if conteudo.tem(f"tema/{nome}.idx"):
        do_tema = {C.nome_chave(e["nome_bruto"]): e["tamanho"] for e in conteudo.indice(nome)}
    r = comparar_base(tabela, conteudo.manifesto(nome), do_tema)
    if r["proporcao"] > conteudo.info["limite_base"]:
        raise ErroMotor("base_estranha", f"O {nome} não é o do servidor ({r['mudadas'] + r['ausentes']} de {r['total']} "
                                         "arquivos diferem). Provavelmente há outra interface instalada. Repare os "
                                         "arquivos pelo launcher (com as proteções NO_UPDATE do config.ini "
                                         "desligadas) e tente de novo.")
    return r
