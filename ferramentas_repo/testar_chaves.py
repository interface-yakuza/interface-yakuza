"""Testes das chaves cifradas pelo Windows (DPAPI). Usam só chaves geradas na hora, em pastas temporárias."""
import base64
import contextlib
import io
import os
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "..", "instalador", "motor"))
import chaves as CH  # noqa: E402
import atualizacao as AT  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def main():
    print("chaves cifradas (DPAPI)")
    semente = os.urandom(32)
    with tempfile.TemporaryDirectory() as t:
        k = os.path.join(t, "k.key")
        CH.gravar_semente(k, semente)
        texto = open(k, encoding="ascii").read()
        ok(texto.startswith("DPAPI:") and semente.hex() not in texto.lower()
           and base64.b64encode(semente).decode() not in texto, "arquivo guarda só o bloco cifrado, sem a chave em texto")
        ok(CH.ler_semente(k) == semente, "ida e volta devolve a mesma chave")
        sys.path.insert(0, os.path.join(AQUI, "..", "instalador"))
        import assinar as AS
        ok(__import__("ed25519").verificar(__import__("ed25519").chave_publica(semente), b"x",
                                           AS.assinar(b"x", "manifesto", arquivo_chave=k)),
           "a assinatura da montagem (processo isolado) lê a chave cifrada")
        try:
            CH.gravar_semente(k, os.urandom(32))
            ok(False, "gravar não sobrescreve uma chave existente")
        except FileExistsError:
            ok(CH.ler_semente(k) == semente, "gravar não sobrescreve uma chave existente")
        # bloco cifrado com outra entropia (como outra conta/PC: o Windows não decifra)
        antiga = CH.ENTROPIA
        CH.ENTROPIA = b"outra"
        outro = os.path.join(t, "outro.key")
        CH.gravar_semente(outro, semente)
        CH.ENTROPIA = antiga
        try:
            CH.ler_semente(outro)
            ok(False, "bloco que não é desta conta/aplicação não é decifrado")
        except OSError as ex:
            ok("não pode ser decifrada" in str(ex) and semente.hex() not in str(ex),
               "bloco que não é desta conta/aplicação não é decifrado, e o erro não mostra a chave")
        corrompido = os.path.join(t, "c.key")
        open(corrompido, "w", encoding="ascii").write("DPAPI:" + base64.b64encode(os.urandom(200)).decode())
        try:
            CH.ler_semente(corrompido)
            ok(False, "bloco corrompido é recusado")
        except OSError:
            ok(True, "bloco corrompido é recusado")
        # conversão do formato antigo (hex), sem imprimir a chave
        pasta = os.path.join(t, "yakuza")
        os.makedirs(pasta)
        antigas = {}
        for n in CH.CHAVES:
            antigas[n] = os.urandom(32)
            open(os.path.join(pasta, n), "w", encoding="ascii").write(antigas[n].hex() + "\n")
        CH.PASTA = pasta
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            CH.main(["situacao"])
            CH.main(["proteger"])
            CH.main(["proteger"])
            CH.main(["situacao"])
        s = saida.getvalue()
        ok(all(CH.cifrada(os.path.join(pasta, n)) and CH.ler_semente(os.path.join(pasta, n)) == antigas[n]
               for n in CH.CHAVES), "conversão: as duas chaves ficam cifradas e continuam as mesmas")
        ok(not any(v.hex() in s.lower() or base64.b64encode(v).decode() in s for v in antigas.values()),
           "nada impresso contém as chaves")
        ok("EM TEXTO" in s and "já estava cifrada" in s and not os.path.exists(os.path.join(pasta, CH.CHAVES[0] + ".novo")),
           "situação antes/depois e conversão repetida sem efeito, sem sobra de arquivo temporário")
        # criar a chave das atualizações já grava cifrada
        sys.path.insert(0, os.path.join(AQUI, "..", "instalador"))
        import criar_chave_atualizacoes as CC
        priv, pub = CC.criar(os.path.join(t, "nova.key"), os.path.join(t, "nova.pub"))
        ok(CH.cifrada(priv) and AT.ler_chave_publica(pub) == __import__("ed25519").chave_publica(CH.ler_semente(priv)),
           "criar_chave_atualizacoes grava a privada cifrada e a pública correspondente")
    print("TUDO CERTO" if not falhas else f"{len(falhas)} FALHAS")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
