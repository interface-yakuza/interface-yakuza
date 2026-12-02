"""Conferência do instalador público antes de publicar: o .exe exato da montagem, edição pública e sem dados pessoais.

    python publicar.py conferir --versao v1.2.0
    python publicar.py registrar-revisao --versao v1.2.0 --encontrados 0,0,2,9,4 --data 2026-12-02

A partir da v1.2.0 a conferência exige revisoes/<versão>.json: a revisão de segurança aprovada para o SHA-256 do .exe,
sem achado crítico ou alto em aberto. Remontou, o SHA-256 muda e a aprovação tem de ser gravada de novo.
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
REVISAO_DESDE = "v1.2.0"   # a partir desta, o .exe só sai com a revisão de segurança aprovada para o SHA-256 dele
REVISOES = os.path.join(AQUI, "revisoes")
SEVERIDADES = ("critica", "alta", "media", "baixa", "informativa")


class ErroPublicacao(Exception):
    pass


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def conferir_revisao(versao, sha, revisoes=REVISOES):
    """A revisão de segurança desta versão foi aprovada para este .exe, sem achado crítico ou alto em aberto."""
    arq = os.path.join(revisoes, f"{versao}.json")
    if not os.path.isfile(arq):
        raise ErroPublicacao(f"Falta a revisão de segurança da {versao} ({arq}).")
    try:
        with open(arq, encoding="utf-8") as f:
            r = json.load(f)
        abertos = {s: int(r["em_aberto"][s]) for s in SEVERIDADES}
    except (ValueError, KeyError, TypeError) as ex:
        raise ErroPublicacao(f"Registro da revisão de segurança inválido: {ex}")
    if r.get("versao") != versao or r.get("sha256") != sha:
        raise ErroPublicacao("A revisão de segurança foi aprovada para outro .exe. Atualize a aprovação para o SHA-256 novo.")
    if abertos["critica"] or abertos["alta"]:
        raise ErroPublicacao("A revisão de segurança tem achado crítico ou alto em aberto.")
    if r.get("aprovado") is not True:
        raise ErroPublicacao("A revisão de segurança ainda não foi aprovada.")


def registrar_revisao(versao, encontrados, em_aberto, data, saida=SAIDA, revisoes=REVISOES):
    """Grava a aprovação da revisão para o .exe montado (que precisa passar no resto da conferência)."""
    d = conferir(versao, saida, revisoes=None)
    if em_aberto["critica"] or em_aberto["alta"]:
        raise ErroPublicacao("Não dá para aprovar com achado crítico ou alto em aberto.")
    os.makedirs(revisoes, exist_ok=True)
    arq = os.path.join(revisoes, f"{versao}.json")
    with open(arq, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"versao": versao, "sha256": d["sha256"], "data": data, "encontrados": encontrados,
                   "em_aberto": em_aberto, "aprovado": True}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return arq


def conferir(versao, saida=SAIDA, revisoes=REVISOES):
    """Dados do .exe montado, para a página. Levanta ErroPublicacao se ele não puder ser publicado.
    revisoes=None pula só a revisão de segurança (para gravar a aprovação dela)."""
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
    if revisoes is not None and not AT.maior(REVISAO_DESDE, versao):
        conferir_revisao(versao, sha, revisoes)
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
    ap.add_argument("comando", choices=["conferir", "registrar-revisao"])
    ap.add_argument("--versao", required=True)
    ap.add_argument("--encontrados", help="registrar-revisao: crítica,alta,média,baixa,informativa (ex.: 0,0,2,9,4)")
    ap.add_argument("--em-aberto", default="0,0,0,0,0", help="registrar-revisao: mesma ordem")
    ap.add_argument("--data", help="registrar-revisao: AAAA-MM-DD")
    a = ap.parse_args()
    try:
        if a.comando == "registrar-revisao":
            def contagem(texto):
                n = [int(x) for x in (texto or "").split(",")]
                if len(n) != len(SEVERIDADES) or min(n) < 0:
                    raise ErroPublicacao("Contagem inválida: use cinco números, ex.: 0,0,2,9,4")
                return dict(zip(SEVERIDADES, n))
            if not a.data or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.data):
                raise ErroPublicacao("Informe --data AAAA-MM-DD")
            arq = registrar_revisao(a.versao, contagem(a.encontrados), contagem(a.em_aberto), a.data)
            print(f"Revisão aprovada gravada em {arq}")
            return 0
        d = conferir(a.versao)
    except ErroPublicacao as ex:
        print(f"REPROVADO: {ex}", file=sys.stderr)
        return 1
    print(f"APROVADO para publicar: {d['nome']} ({d['tamanho']} bytes)\n  sha256 {d['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
