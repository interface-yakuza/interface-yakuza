"""Backup frio das entradas (fora do git e do GitHub; guarde a cópia num lugar seguro).

    python ferramentas/backup_entradas.py criar [--com-partida] [--partida PASTA] [--destino PASTA]
    python ferramentas/backup_entradas.py conferir ARQUIVO.zip
    python ferramentas/backup_entradas.py restaurar ARQUIVO.zip [--sobrescrever]

entradas\\ está no repositório público (inclusive o pacote de dados da base) e a
montagem não usa mais a versão de partida. O backup serve de seguro fora do GitHub:
- entradas\\ inteira (menos a cópia extraída do Python embutido, recriada a partir do zip): se o repositório for
  removido, tudo que a montagem lê continua guardado;
- com --com-partida, também a versão de partida (distribuicao\\publica\\v0.1.0, ou --partida): só ela remonta a v1.2.0
  exata quando o servidor já mudou.

Fica de fora, de propósito: a chave privada das extensões (guarde à parte, num gerenciador de senhas ou pendrive) e
as versões publicadas (recriáveis). O zip leva um manifesto com o SHA-256 de cada arquivo; restaurar confere tudo e
não sobrescreve nada sem --sobrescrever.

Padrão do destino: ..\\backup_entradas\\ (fora do repositório). Copie o zip para um HD externo ou nuvem particular.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)
import codigo  # noqa: E402,F401
import projeto as PJ  # noqa: E402

MANIFESTO = "manifesto_backup.json"
DESTINO = os.path.join(os.path.dirname(RAIZ), "backup_entradas")
PARTIDA = os.path.join(PJ.DIST_PUBLICA, "v0.1.0")


def pastas(partida=None):
    """[(pasta no disco, nome dentro do zip)]."""
    r = [(PJ.ENTRADAS, "entradas")]
    if partida:
        r.append((partida, "distribuicao/publica/" + os.path.basename(os.path.normpath(partida))))
    return r


def fora(rel_zip):
    return rel_zip.startswith("entradas/ferramentas/python_embutido/conteudo/")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def arquivos(partida=None):
    """[(caminho no disco, nome no zip)] do que vai para o backup."""
    r = []
    for pasta, prefixo in pastas(partida):
        if not os.path.isdir(pasta):
            sys.exit(f"Falta {pasta}; nada foi gravado.")
        for raiz, dirs, fs in os.walk(pasta):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for n in sorted(fs):
                p = os.path.join(raiz, n)
                rel = prefixo + "/" + os.path.relpath(p, pasta).replace(os.sep, "/")
                if not fora(rel):
                    r.append((p, rel))
    return r


def criar(destino, partida=None):
    lista = arquivos(partida)
    os.makedirs(destino, exist_ok=True)
    sufixo = "-com-partida" if partida else ""
    nome = os.path.join(destino, f"yakuza-entradas-{datetime.date.today():%Y%m%d}{sufixo}.zip")
    tmp = nome + ".tmp"
    manifesto = {"criado_em": datetime.datetime.now().isoformat(timespec="seconds"),
                 "partida": os.path.basename(os.path.normpath(partida)) if partida else None, "arquivos": {}}
    total = sum(os.path.getsize(p) for p, _ in lista)
    print(f"{len(lista)} arquivos, {total / 1e9:.2f} GB -> {nome}")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for i, (p, rel) in enumerate(lista, 1):
            manifesto["arquivos"][rel] = {"tamanho": os.path.getsize(p), "sha256": sha(p)}
            z.write(p, rel)
            if i % 50 == 0 or os.path.getsize(p) > 100e6:
                print(f"  {i}/{len(lista)} {rel}", flush=True)
        z.writestr(MANIFESTO, json.dumps(manifesto, ensure_ascii=False, indent=1))
    os.replace(tmp, nome)
    conferir(nome)
    print("Copie este arquivo para um HD externo ou nuvem particular. A chave das extensões fica à parte "
          f"({os.path.join(os.path.expanduser('~'), '.yakuza')}).")
    return nome


def conferir(arquivo):
    with zipfile.ZipFile(arquivo) as z:
        m = json.loads(z.read(MANIFESTO))
        ruins = []
        for rel, e in m["arquivos"].items():
            h = hashlib.sha256()
            with z.open(rel) as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            if h.hexdigest() != e["sha256"]:
                ruins.append(rel)
    if ruins:
        sys.exit(f"Backup corrompido: {len(ruins)} arquivo(s) não conferem, ex.: {ruins[:3]}")
    print(f"Backup conferido: {len(m['arquivos'])} arquivos íntegros"
          + (f" (com a versão de partida {m['partida']})." if m.get("partida") else "."))
    return m


def restaurar(arquivo, sobrescrever=False):
    m = conferir(arquivo)
    destinos = {"distribuicao/publica/": PJ.DIST_PUBLICA + os.sep, "entradas/": PJ.ENTRADAS + os.sep}
    plano = []
    for rel in m["arquivos"]:
        prefixo = next(k for k in destinos if rel.startswith(k))
        alvo = os.path.join(destinos[prefixo], *rel[len(prefixo):].split("/"))
        plano.append((rel, alvo))
    existentes = [a for _r, a in plano if os.path.exists(a)]
    if existentes and not sobrescrever:
        sys.exit(f"{len(existentes)} arquivo(s) já existem (ex.: {existentes[0]}). Use --sobrescrever. Nada foi alterado.")
    with zipfile.ZipFile(arquivo) as z:
        for rel, alvo in plano:
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            with z.open(rel) as src, open(alvo + ".tmp", "wb") as dst:
                for b in iter(lambda: src.read(1 << 20), b""):
                    dst.write(b)
            if sha(alvo + ".tmp") != m["arquivos"][rel]["sha256"]:
                os.remove(alvo + ".tmp")
                sys.exit(f"{rel} não confere depois de extraído; parei.")
            os.replace(alvo + ".tmp", alvo)
    print(f"Restaurados {len(plano)} arquivos em {PJ.DIST_PUBLICA} e {PJ.ENTRADAS}.")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("criar")
    c.add_argument("--destino", default=DESTINO)
    c.add_argument("--com-partida", action="store_true", help="inclui a versão de partida (backup frio)")
    c.add_argument("--partida", default=PARTIDA, help="pasta da versão de partida (padrão: distribuicao\\publica\\v0.1.0)")
    sub.add_parser("conferir").add_argument("arquivo")
    r = sub.add_parser("restaurar")
    r.add_argument("arquivo")
    r.add_argument("--sobrescrever", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "criar":
        criar(a.destino, a.partida if a.com_partida else None)
    elif a.cmd == "conferir":
        conferir(a.arquivo)
    else:
        restaurar(a.arquivo, a.sobrescrever)


if __name__ == "__main__":
    main()
