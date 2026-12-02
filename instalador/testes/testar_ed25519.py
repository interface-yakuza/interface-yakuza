"""Testes da verificação Ed25519 do motor com os vetores da RFC 8032 (seção 7.1) e casos de recusa.

    python testar_ed25519.py
"""
import os
import sys

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(AQUI), "motor"))
import ed25519 as ED  # noqa: E402

# (chave privada, chave pública, mensagem, assinatura) — RFC 8032, 7.1: TEST 1, 2, 3 e SHA(abc)
VETORES = [
    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
     "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
     "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
     "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
    ("833fe62409237b9d62ec77587520911e9a759cec1d19755b7da901b96dca3d42",
     "ec172b93ad5e563bf4932c70e1245034c35467ef2efd4d64ebf819683467e2bf",
     "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f",
     "dc2a4459e7369633a52b1bf277839a00201009a3efbf3ecb69bea2186c26b58909351fc9ac90b3ecfdfbc7c66431e0303dca179c138ac17ad9bef1177331a704"),
]
falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def main():
    for i, (sk, pk, msg, sig) in enumerate(VETORES, 1):
        sk, pk, msg, sig = (bytes.fromhex(x) for x in (sk, pk, msg, sig))
        ok(ED.chave_publica(sk) == pk, f"vetor {i}: chave pública")
        ok(ED.assinar(sk, msg) == sig, f"vetor {i}: assinatura igual à da RFC")
        ok(ED.verificar(pk, msg, sig), f"vetor {i}: verificação aceita")
        ok(not ED.verificar(pk, msg + b"x", sig), f"vetor {i}: mensagem mudada é recusada")
        ruim = bytearray(sig)
        ruim[5] ^= 1
        ok(not ED.verificar(pk, msg, bytes(ruim)), f"vetor {i}: assinatura com bit trocado é recusada")
    sk1, pk1, msg1, sig1 = (bytes.fromhex(x) for x in VETORES[0])
    _, pk2, _, _ = (bytes.fromhex(x) for x in VETORES[1])
    ok(not ED.verificar(pk2, msg1, sig1), "chave pública de outro par é recusada")
    s = int.from_bytes(sig1[32:], "little") + ED.L  # S fora do intervalo (maleabilidade)
    ok(not ED.verificar(pk1, msg1, sig1[:32] + s.to_bytes(32, "little")), "S >= L é recusado")
    ok(not ED.verificar(pk1[:31], msg1, sig1) and not ED.verificar(pk1, msg1, sig1[:63]), "tamanhos errados são recusados")
    ok(not ED.verificar(b"\xff" * 32, msg1, sig1), "chave pública inválida é recusada")
    # revisão de segurança v1.2.0: R com y >= P (codificação não canônica) e a "assinatura" identidade com S = 0
    y_grande = (ED.P + 1).to_bytes(32, "little")
    ok(not ED.verificar(pk1, msg1, y_grande + sig1[32:]), "R não canônico (y >= P) é recusado")
    identidade = (1).to_bytes(32, "little")
    ok(not ED.verificar(pk1, msg1, identidade + bytes(32)), "R = identidade com S = 0 é recusado")
    ok(not ED.verificar(pk1, msg1, bytes(64)), "assinatura toda zerada é recusada")
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
