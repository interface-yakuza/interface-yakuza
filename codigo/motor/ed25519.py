"""Ed25519 (RFC 8032, seção 5.1) em Python puro, sem dependências.

Usado para conferir a assinatura das extensões (.yakext). A verificação segue o código de referência da RFC 8032
(seção 6), com as checagens de 5.1.7: ponto R e chave pública decodificáveis e S < L. A assinatura (assinar) existe
para o gerador de extensões e para os testes; não é usada pelo instalador.

Não é tempo constante: serve para conferir, não para guardar segredos em máquina de terceiros.
"""
import hashlib

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P
I = pow(2, (P - 1) // 4, P)  # raiz quadrada de -1


def _h(m):
    return hashlib.sha512(m).digest()


def _soma(a, b):
    x1, y1, z1, t1 = a
    x2, y2, z2, t2 = b
    A = (y1 - x1) * (y2 - x2) % P
    B = (y1 + x1) * (y2 + x2) % P
    C = t1 * 2 * D * t2 % P
    Dd = z1 * 2 * z2 % P
    E, F, G, H = B - A, Dd - C, Dd + C, B + A
    return (E * F % P, G * H % P, F * G % P, E * H % P)


def _mult(s, p):
    q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            q = _soma(q, p)
        p = _soma(p, p)
        s >>= 1
    return q


def _igual(a, b):
    x1, y1, z1, _ = a
    x2, y2, z2, _ = b
    return (x1 * z2 - x2 * z1) % P == 0 and (y1 * z2 - y2 * z1) % P == 0


def _recuperar_x(y, sinal):
    if y >= P:
        return None
    x2 = (y * y - 1) * pow(D * y * y + 1, P - 2, P) % P
    if x2 == 0:
        return None if sinal else 0
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P:
        x = x * I % P
    if (x * x - x2) % P:
        return None
    if (x & 1) != sinal:
        x = P - x
    return x


_GY = 4 * pow(5, P - 2, P) % P
_GX = _recuperar_x(_GY, 0)
G = (_GX, _GY, 1, _GX * _GY % P)


def _comprimir(p):
    x, y, z, _ = p
    zi = pow(z, P - 2, P)
    x, y = x * zi % P, y * zi % P
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _descomprimir(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sinal = y >> 255
    y &= (1 << 255) - 1
    x = _recuperar_x(y, sinal)
    if x is None:
        return None
    return (x, y, 1, x * y % P)


def _segredo(semente):
    if len(semente) != 32:
        raise ValueError("a chave privada Ed25519 tem 32 bytes")
    h = _h(semente)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def chave_publica(semente):
    """32 bytes da chave pública a partir dos 32 bytes da chave privada (semente)."""
    a, _ = _segredo(semente)
    return _comprimir(_mult(a, G))


def assinar(semente, mensagem):
    a, prefixo = _segredo(semente)
    A = _comprimir(_mult(a, G))
    r = int.from_bytes(_h(prefixo + mensagem), "little") % L
    R = _comprimir(_mult(r, G))
    k = int.from_bytes(_h(R + A + mensagem), "little") % L
    s = (r + k * a) % L
    return R + int.to_bytes(s, 32, "little")


def verificar(publica, mensagem, assinatura):
    """True só se a assinatura (64 bytes) da mensagem confere com a chave pública (32 bytes)."""
    if len(publica) != 32 or len(assinatura) != 64:
        return False
    A = _descomprimir(publica)
    if A is None:
        return False
    R_bytes = assinatura[:32]
    R = _descomprimir(R_bytes)
    if R is None:
        return False
    s = int.from_bytes(assinatura[32:], "little")
    if s >= L:
        return False
    k = int.from_bytes(_h(R_bytes + publica + mensagem), "little") % L
    return _igual(_mult(s, G), _soma(R, _mult(k, A)))
