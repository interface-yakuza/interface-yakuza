"""Conferência do instalador público antes de publicar: o .exe exato da montagem, edição pública e sem dados pessoais.

    python publicar.py conferir --versao v1.2.0

Não envia nada. A página (pagina_download) usa a mesma conferência e aborta se ela reprovar.
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402
sys.path.insert(0, os.path.join(AQUI, "motor"))
import atualizacao as AT  # noqa: E402
SAIDA = PJ.SAIDA_INSTALADOR
ATUALIZA_DESDE = "v1.2.0"  # a partir desta, o .exe só sai com os pacotes de atualização conferidos


class ErroPublicacao(Exception):
    pass


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def conferir(versao, saida=SAIDA):
    """Dados do .exe montado, para a página. Levanta ErroPublicacao se ele não puder ser publicado."""
    if not re.fullmatch(r"v\d+\.\d+\.\d+(-beta\d*)?", versao):
        raise ErroPublicacao(f"Versão inválida: {versao}")
    exe = os.path.join(saida, f"Instalador-Yakuza-{versao}.exe")
    rel = os.path.join(saida, f"Instalador-Yakuza-{versao}.relatorio.json")
    if not os.path.isfile(exe) or not os.path.isfile(rel):
        raise ErroPublicacao(f"O instalador da {versao} não está montado em {saida}.")
    with open(rel, encoding="utf-8") as f:
        r = json.load(f)
    if r.get("edicao") != "publica":
        raise ErroPublicacao("Este instalador não é da edição pública e não pode ser publicado.")
    sha = _sha(exe)
    if r.get("versao") != versao or sha != r.get("sha256"):
        raise ErroPublicacao("O .exe não confere com o relatório da montagem. Monte de novo.")
    if not (r.get("dados_pessoais") or {}).get("conferido"):
        raise ErroPublicacao("A montagem não registrou a conferência de dados pessoais. Monte de novo.")
    if not AT.maior(ATUALIZA_DESDE, versao):
        conferir_atualizacao(versao, r, sha, os.path.join(saida, versao, "release"))
    return {"versao": versao, "nome": os.path.basename(exe), "tamanho": os.path.getsize(exe), "sha256": sha,
            "data": r["montado_em"][:10]}


def conferir_atualizacao(versao, r, sha_exe, release, chave=None):
    """Os pacotes de atualização da release são os desta montagem: manifesto assinado, mesma versão, os mesmos
    arquivos do programa (sha256 do relatório), todas as partes e o .exe."""
    man = os.path.join(release, AT.MANIFESTO)
    if not os.path.isfile(man) or not os.path.isfile(os.path.join(release, AT.ASSINATURA)):
        raise ErroPublicacao(f"Faltam os pacotes de atualização em {release}. Monte de novo.")
    with open(man, "rb") as f:
        bruto = f.read()
    with open(os.path.join(release, AT.ASSINATURA), "rb") as f:
        sig = f.read()
    chave = chave if chave is not None else AT.ler_chave_publica()
    if not AT.ED.verificar(chave, bruto, sig):
        raise ErroPublicacao("A assinatura do manifesto de atualização não confere com a chave do instalador.")
    try:
        m = AT.validar(bruto)
    except AT.ErroMotor as ex:
        raise ErroPublicacao(f"Manifesto de atualização inválido: {ex.mensagem}")
    if m["versao"] != versao or _sha(man) != (r.get("atualizacao") or {}).get("manifesto_sha256"):
        raise ErroPublicacao("O manifesto de atualização é de outra montagem. Monte de novo.")
    programa = {k: v for k, v in (r.get("arquivos") or {}).items() if AT.caminho_seguro(k)}
    if programa != {k: a["sha256"] for k, a in m["arquivos"].items()}:
        raise ErroPublicacao("O manifesto de atualização não traz exatamente os arquivos do .exe montado.")
    for nome, p in m["partes"].items():
        arq = os.path.join(release, nome)
        if not os.path.isfile(arq) or os.path.getsize(arq) != p["tamanho"] or _sha(arq) != p["sha256"]:
            raise ErroPublicacao(f"A parte {nome} da atualização falta ou não confere. Monte de novo.")
    copia = os.path.join(release, f"Instalador-Yakuza-{versao}.exe")
    if not os.path.isfile(copia) or _sha(copia) != sha_exe:
        raise ErroPublicacao("O .exe da pasta da release não é o da montagem. Monte de novo.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=["conferir"])
    ap.add_argument("--versao", required=True)
    a = ap.parse_args()
    try:
        d = conferir(a.versao)
    except ErroPublicacao as ex:
        print(f"REPROVADO: {ex}", file=sys.stderr)
        return 1
    print(f"APROVADO para publicar: {d['nome']} ({d['tamanho']} bytes)\n  sha256 {d['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
