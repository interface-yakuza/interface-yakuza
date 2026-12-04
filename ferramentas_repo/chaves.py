"""Chaves de assinatura cifradas pelo Windows (DPAPI), só no PC de quem assina.

    python ferramentas_repo/chaves.py proteger     converte as chaves em texto (hex) para cifradas, conferindo antes
    python ferramentas_repo/chaves.py situacao     diz se cada chave está cifrada e se corresponde à pública do programa
                                                   (nunca imprime a chave)

O arquivo cifrado guarda "DPAPI:" + base64 do bloco do CryptProtectData (escopo da conta do Windows): uma cópia dele não
serve em outra conta nem em outro PC. A cópia de segurança em texto fica fora do PC (gerenciador de senhas).
Ler a chave não pede senha: o Windows decifra com a conta logada.
"""
import base64
import ctypes
import os
import sys
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PASTA = os.path.join(os.path.expanduser("~"), ".yakuza")
CHAVES = ("chave_extensoes.key", "chave_atualizacoes.key")
PREFIXO = "DPAPI:"
ENTROPIA = b"interface-yakuza/chaves/v1"
_SEM_INTERFACE = 0x1  # CRYPTPROTECT_UI_FORBIDDEN


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(dados):
    buf = ctypes.create_string_buffer(dados, len(dados))
    return _Blob(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _sair(blob):
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def proteger(dados):
    entrada, _b1 = _blob(dados)
    entropia, _b2 = _blob(ENTROPIA)
    saida = _Blob()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(entrada), "Interface Yakuza", ctypes.byref(entropia),
                                                  None, None, _SEM_INTERFACE, ctypes.byref(saida)):
        raise OSError("o Windows não conseguiu cifrar a chave (DPAPI)")
    return _sair(saida)


def desproteger(dados):
    entrada, _b1 = _blob(dados)
    entropia, _b2 = _blob(ENTROPIA)
    saida = _Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(entrada), None, ctypes.byref(entropia),
                                                    None, None, _SEM_INTERFACE, ctypes.byref(saida)):
        raise OSError("a chave não pode ser decifrada nesta conta do Windows (cifrada em outra conta ou outro PC?). "
                      "Restaure a cópia de segurança e rode 'python ferramentas_repo/chaves.py proteger'.")
    return _sair(saida)


def cifrada(caminho):
    with open(caminho, encoding="ascii") as f:
        return f.read().startswith(PREFIXO)


def ler_semente(caminho):
    """Os 32 bytes da chave (cifrada ou, enquanto não convertida, em texto). Nunca imprime a chave."""
    with open(caminho, encoding="ascii") as f:
        texto = f.read().strip()
    if texto.startswith(PREFIXO):
        semente = desproteger(base64.b64decode(texto[len(PREFIXO):]))
    else:
        semente = bytes.fromhex(texto)
    if len(semente) != 32:
        raise ValueError(f"chave com tamanho inesperado em {caminho}")
    return semente


def gravar_semente(caminho, semente, substituir=False):
    """Grava a chave cifrada. Sem substituir, recusa um arquivo que já existe."""
    texto = PREFIXO + base64.b64encode(proteger(semente)).decode("ascii") + "\n"
    if ler_de_texto(texto) != semente:
        raise OSError("a conferência da chave cifrada falhou; nada foi gravado")
    tmp = caminho + ".novo"
    with open(tmp, "w", encoding="ascii") as f:
        f.write(texto)
    if substituir:
        os.replace(tmp, caminho)
    else:
        if os.path.exists(caminho):
            os.remove(tmp)
            raise FileExistsError(caminho)
        os.replace(tmp, caminho)


def ler_de_texto(texto):
    return desproteger(base64.b64decode(texto.strip()[len(PREFIXO):]))


def converter(caminho):
    """Texto (hex) → cifrada, conferindo a ida e volta antes de substituir. Devolve False se já estava cifrada."""
    if cifrada(caminho):
        return False
    semente = ler_semente(caminho)
    gravar_semente(caminho, semente, substituir=True)
    if ler_semente(caminho) != semente:
        raise OSError(f"a conferência de {caminho} falhou depois de gravar; restaure a cópia de segurança")
    return True


def main(argv=None):
    a = (argv or sys.argv[1:]) or ["situacao"]
    for n in CHAVES:
        p = os.path.join(PASTA, n)
        if not os.path.isfile(p):
            print(f"{n}: não existe")
            continue
        if a[0] == "proteger":
            print(f"{n}: {'convertida para cifrada (DPAPI)' if converter(p) else 'já estava cifrada'}")
        else:
            print(f"{n}: {'cifrada (DPAPI)' if cifrada(p) else 'EM TEXTO (rode: python ferramentas_repo/chaves.py proteger)'}"
                  f"; {confere_publica(p, n)}")
    return 0


def confere_publica(caminho, nome):
    """Diz se a chave corresponde à pública que vai no programa (instalador/motor/<nome>.pub). Nunca imprime a chave."""
    motor = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instalador", "motor")
    pub = os.path.join(motor, nome[:-4] + ".pub")
    if not os.path.isfile(pub):
        return "sem chave pública para comparar"
    sys.path.insert(0, motor)
    import ed25519 as ED
    try:
        semente = ler_semente(caminho)
    except (OSError, ValueError) as ex:
        return f"NÃO LIDA ({ex})"
    with open(pub, encoding="ascii") as f:
        esperada = bytes.fromhex(f.read().split()[0])
    return "confere com a chave pública do programa" if ED.chave_publica(semente) == esperada \
        else "NÃO CONFERE com a chave pública do programa"


if __name__ == "__main__":
    import isolado  # lê chaves privadas: só num processo isolado (python -I -S), sem pacotes de terceiros
    if not isolado.isolado():
        sys.exit(isolado.rodar_isolado(__file__, sys.argv[1:]).returncode)
    sys.exit(main())
