"""Assinatura com as chaves do projeto, num processo à parte e isolado.

    python -I -S codigo/publicacao/assinar.py --uso manifesto|aviso|extensao  < dados  > assinatura (64 bytes)
    python -I -S codigo/publicacao/assinar.py --conferir atualizacoes|extensoes

Só este processo decifra a chave (DPAPI). Ele roda sem o site-packages e recusa seguir se houver algum módulo de fora
da biblioteca padrão e do repositório carregado. Quem monta (instalador, site, extensões) usa assinar() e conferir_chave(),
que abrem este processo e recebem só a assinatura: a chave nunca entra no processo da montagem.

Usos: "manifesto" (atualizacao.json das releases) e "aviso" (instalador.json do site) com a chave das atualizações;
"extensao" (manifesto de .yakext) com a chave das extensões. O aviso é assinado com o prefixo PREFIXO_AVISO, então uma
assinatura de manifesto não vale como aviso, nem o contrário.
"""
import argparse
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
MOTOR = os.path.join(RAIZ, "codigo", "motor")
FERRAMENTAS = os.path.join(RAIZ, "ferramentas")
NOMES = {"atualizacoes": "chave_atualizacoes", "extensoes": "chave_extensoes"}
USOS = {"manifesto": "atualizacoes", "aviso": "atualizacoes", "extensao": "extensoes"}
PREFIXO_AVISO = b"yakuza-aviso-v1\n"  # o mesmo de motor/atualizacao.py
LIMITE = 4 * 2**20


class ErroAssinatura(Exception):
    pass


def mensagem(uso, dados):
    """Bytes que a assinatura cobre."""
    return (PREFIXO_AVISO if uso == "aviso" else b"") + dados


def _rodar(args, entrada=b""):
    r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", os.path.abspath(__file__), *args], input=entrada,
                       capture_output=True)
    erro = r.stderr.decode("utf-8", "replace").strip()
    return r.returncode, r.stdout, erro


def assinar(dados, uso, arquivo_chave=None):
    """Assinatura (64 bytes) de dados para o uso, feita no processo isolado."""
    if uso not in USOS:
        raise ErroAssinatura(f"uso desconhecido: {uso}")
    args = ["--uso", uso] + (["--arquivo-chave", arquivo_chave] if arquivo_chave else [])
    rc, saida, erro = _rodar(args, bytes(dados))
    if rc or len(saida) != 64:
        raise ErroAssinatura(erro or "a assinatura não foi gerada")
    return saida


def conferir_chave(chave, arquivo_chave=None, publica=None):
    """Confere, no processo isolado, que a chave privada existe, é legível e corresponde à pública do programa."""
    args = ["--conferir", chave] + (["--arquivo-chave", arquivo_chave] if arquivo_chave else []) \
        + (["--publica", publica] if publica else [])
    rc, _saida, erro = _rodar(args)
    if rc:
        raise ErroAssinatura(erro or f"a chave {chave} não confere")


def main(argv=None):
    sys.path[:0] = [FERRAMENTAS, MOTOR]
    import isolado
    if not isolado.isolado():  # rodado à mão sem -I -S: roda de novo isolado
        return isolado.rodar_isolado(__file__, sys.argv[1:] if argv is None else argv).returncode
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--uso", choices=sorted(USOS))
    g.add_argument("--conferir", choices=sorted(NOMES))
    ap.add_argument("--arquivo-chave", help="outro arquivo de chave (testes)")
    ap.add_argument("--publica", help="outra chave pública para --conferir (testes)")
    a = ap.parse_args(argv)
    import chaves
    import ed25519 as ED
    isolado.exigir()
    chave = a.conferir or USOS[a.uso]
    caminho = a.arquivo_chave or os.path.join(chaves.PASTA, NOMES[chave] + ".key")
    if not os.path.isfile(caminho):
        print(f"A chave privada ({chave}) não está em {caminho}. Restaure a cópia de segurança. Nada foi assinado.",
              file=sys.stderr)
        return 1
    try:
        semente = chaves.ler_semente(caminho)
    except (OSError, ValueError) as ex:
        print(f"A chave privada ({chave}) não pôde ser lida: {ex} Nada foi assinado.", file=sys.stderr)
        return 1
    if a.conferir:
        pub = a.publica or os.path.join(MOTOR, NOMES[chave] + ".pub")
        with open(pub, encoding="ascii") as f:
            esperada = bytes.fromhex(f.read().split()[0])
        if ED.chave_publica(semente) != esperada:
            print(f"A chave privada ({chave}) não corresponde à pública do programa ({pub}).", file=sys.stderr)
            return 1
        print("confere")
        return 0
    dados = sys.stdin.buffer.read(LIMITE + 1)
    if len(dados) > LIMITE:
        print("Dados grandes demais para assinar.", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(ED.assinar(semente, mensagem(a.uso, dados)))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
