"""Conferência do instalador público antes de publicar: o .exe exato da montagem, edição pública e sem dados pessoais.

    python -m codigo.publicacao.publicar conferir --versao v1.2.0
    python -m codigo.publicacao.publicar registrar-revisao --versao v1.2.2 --data 2026-12-04 [--em-aberto 0,0,1,0,0]
    python -m codigo.publicacao.publicar registrar-avulsos --versao v1.2.3 --data 2026-12-19 --arquivos surfaces.pck,interfaces.pck
    python -m codigo.publicacao.publicar tag --versao v1.2.2
    python -m codigo.publicacao.publicar vigiar

A partir da v1.2.0 a conferência exige revisoes/<versão>.json: a revisão de segurança aprovada para o SHA-256 do .exe,
sem item crítico ou alto pendente. Remontou, o SHA-256 muda e a aprovação tem de ser gravada de novo.
A partir da v1.2.2 a montagem tem de sair de um commit limpo (relatório: fonte), a revisão grava esse commit e a tag da
versão é criada nele (tag), antes da release: o código publicado é exatamente o revisado.
Versão só de arquivos avulsos (sem instalador): registrar-avulsos grava o SHA-256 de cada arquivo e o commit limpo;
a tag sai desse registro.
Não envia nada. A página (codigo\\site) usa a mesma conferência e aborta se ela reprovar.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
import projeto as PJ  # noqa: E402
import atualizacao as AT  # noqa: E402
SAIDA = PJ.SAIDA_INSTALADOR
ATUALIZA_DESDE = "v1.2.0"  # a partir desta, o .exe só sai com os pacotes de atualização conferidos
REVISAO_DESDE = "v1.2.0"   # a partir desta, o .exe só sai com a revisão de segurança aprovada para o SHA-256 dele
FONTE_DESDE = "v1.2.2"     # a partir desta, só de commit limpo, com a revisão e a tag no mesmo commit
AVULSOS_DESDE = "v1.3.0-beta2"  # a partir desta, a release leva junto os arquivos avulsos da versão
AVULSOS_DA_VERSAO = ("interfaces.pck", "surfaces.pck", "gfx.pck", "trees.pck")  # os dois últimos são opcionais
REVISOES = PJ.REVISOES
SEVERIDADES = ("critica", "alta", "media", "baixa", "informativa")


class ErroPublicacao(Exception):
    pass


def somente_instalador(versao):
    return not AT.maior("v1.3.0-beta", versao)


def leva_avulsos(versao):
    return AT.versao_partes(versao) is not None and not AT.maior(AVULSOS_DESDE, versao)


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def conferir_revisao(versao, sha, revisoes=REVISOES, commit=None):
    """A revisão de segurança desta versão foi aprovada para este .exe (e, com commit, para o commit de onde ele saiu),
    sem item crítico ou alto pendente."""
    arq = os.path.join(revisoes, f"{versao}.json")
    if not os.path.isfile(arq):
        raise ErroPublicacao(f"Falta a revisão de segurança da {versao} ({arq}).")
    try:
        with open(arq, encoding="utf-8") as f:
            r = json.load(f)
        if "em_aberto" in r:  # registros até a v1.2.1: com a contagem por severidade
            abertos = {s: int(r["em_aberto"][s]) for s in SEVERIDADES}
        else:  # a partir da v1.2.2: só versão, SHA-256, commit, data e aprovação (a contagem fica fora do público)
            if not isinstance(r["commit"], str) or not isinstance(r["data"], str):
                raise TypeError("commit e data")
            abertos = dict.fromkeys(SEVERIDADES, 0)
    except (ValueError, KeyError, TypeError) as ex:
        raise ErroPublicacao(f"Registro da revisão de segurança inválido: {ex}")
    if r.get("versao") != versao or r.get("sha256") != sha:
        raise ErroPublicacao("A revisão de segurança foi aprovada para outro .exe. Atualize a aprovação para o SHA-256 novo.")
    if commit is not None and r.get("commit") != commit:
        raise ErroPublicacao("A revisão de segurança foi aprovada para outro commit. Grave a aprovação de novo.")
    if abertos["critica"] or abertos["alta"]:
        raise ErroPublicacao("A revisão de segurança tem item crítico ou alto pendente.")
    if r.get("aprovado") is not True:
        raise ErroPublicacao("A revisão de segurança ainda não foi aprovada.")


def registrar_revisao(versao, data, saida=SAIDA, revisoes=REVISOES, em_aberto=None):
    """Grava a aprovação da revisão para o .exe montado (que precisa passar no resto da conferência).
    em_aberto: contagem por severidade, só para recusar crítico ou alto; não é gravada (fica no relatório)."""
    em_aberto = em_aberto or dict.fromkeys(SEVERIDADES, 0)
    if em_aberto.get("critica") or em_aberto.get("alta"):
        raise ErroPublicacao("Não dá para aprovar com item crítico ou alto pendente.")
    d = conferir(versao, saida, revisoes=None)
    if not d.get("commit"):
        raise ErroPublicacao("A montagem não diz o commit de onde saiu: monte de novo a partir de um commit limpo.")
    os.makedirs(revisoes, exist_ok=True)
    arq = os.path.join(revisoes, f"{versao}.json")
    with open(arq, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"versao": versao, "sha256": d["sha256"], "commit": d["commit"], "data": data, "aprovado": True},
                  f, ensure_ascii=False, indent=2)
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
    fonte = r.get("fonte") if isinstance(r.get("fonte"), dict) else {}
    commit = fonte.get("commit") if isinstance(fonte.get("commit"), str) and re.fullmatch(r"[0-9a-f]{40}", fonte["commit"]) \
        else None
    exige_fonte = not AT.maior(FONTE_DESDE, versao)
    if exige_fonte and not (commit and fonte.get("limpa") is True):
        raise ErroPublicacao("A montagem não saiu de um commit limpo (havia mudanças fora de commit ou arquivos novos). "
                             "Faça o commit e monte de novo.")
    if not AT.maior(ATUALIZA_DESDE, versao):
        conferir_atualizacao(versao, r, sha, os.path.join(saida, versao, "release"))
    if revisoes is not None and not AT.maior(REVISAO_DESDE, versao):
        conferir_revisao(versao, sha, revisoes, commit if exige_fonte else None)
    dados = {"versao": versao, "nome": os.path.basename(exe), "tamanho": os.path.getsize(exe),
             "sha256": sha, "data": r["montado_em"][:10]}
    if commit:
        dados["commit"] = commit
    if r.get("sincronizado_em"):
        dados["sincronizado_em"] = r["sincronizado_em"]
    if leva_avulsos(versao):
        dados["avulsos"] = {n: a["sha256"] for n, a in (r.get("avulsos") or {}).items()}
    return dados


AVULSOS = ("surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck")


def _git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip() if r.returncode == 0 else None


def conferir_arquivos_avulsos(versao, arquivos, dist=PJ.DIST_PUBLICA):
    """{nome: sha256} dos arquivos pedidos, que têm de ser os do registro da versão publicada neste PC."""
    reg = os.path.join(dist, versao, "versao.json")
    if not os.path.isfile(reg):
        raise ErroPublicacao(f"Falta o registro da versão publicada neste PC ({reg}).")
    with open(reg, encoding="utf-8") as f:
        pacotes = json.load(f).get("pacotes") or {}
    r = {}
    for nome in arquivos:
        caminho = os.path.join(dist, versao, nome)
        esperado = (pacotes.get(nome) or {}).get("sha256")
        if nome not in AVULSOS or not esperado or not os.path.isfile(caminho):
            raise ErroPublicacao(f"{nome} não é um arquivo da {versao} publicada neste PC.")
        if _sha(caminho) != esperado:
            raise ErroPublicacao(f"{nome} não confere com o registro da {versao}.")
        r[nome] = esperado
    if not r:
        raise ErroPublicacao("Informe os arquivos que vão para a release.")
    return r


def registrar_avulsos(versao, data, arquivos, dist=PJ.DIST_PUBLICA, revisoes=REVISOES, cwd=PJ.RAIZ):
    """Grava a aprovação de uma release só de arquivos avulsos (sem instalador), a partir de um commit limpo."""
    if not re.fullmatch(r"v\d+\.\d+\.\d+(-beta\d*)?", versao):
        raise ErroPublicacao(f"Versão inválida: {versao}")
    commit = _git(cwd, "rev-parse", "HEAD")
    if not commit or _git(cwd, "status", "--porcelain") != "":
        raise ErroPublicacao("Há mudanças fora de commit ou arquivos novos. Faça o commit antes de aprovar.")
    if somente_instalador(versao):
        raise ErroPublicacao("Esta versão exige o instalador.")
    shas = conferir_arquivos_avulsos(versao, arquivos, dist)
    os.makedirs(revisoes, exist_ok=True)
    arq = os.path.join(revisoes, f"{versao}.json")
    with open(arq, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"versao": versao, "tipo": "avulsos", "arquivos": shas, "commit": commit, "data": data,
                   "aprovado": True}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return arq


def ler_avulsos(versao, revisoes=REVISOES):
    """O registro de aprovação da versão, se ela é só de avulsos; None se não é."""
    try:
        with open(os.path.join(revisoes, f"{versao}.json"), encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError):
        return None
    return r if isinstance(r, dict) and r.get("tipo") == "avulsos" else None


def criar_tag(versao, saida=SAIDA, revisoes=REVISOES, cwd=PJ.RAIZ, dist=PJ.DIST_PUBLICA):
    """Tag anotada local da versão no commit da montagem revisada. Devolve (commit, criada). Não envia nada e nunca move
    uma tag existente."""
    avulsos = ler_avulsos(versao, revisoes)
    if avulsos and somente_instalador(versao):
        raise ErroPublicacao("Esta versão exige o instalador.")
    if avulsos:
        if avulsos.get("versao") != versao or avulsos.get("aprovado") is not True:
            raise ErroPublicacao(f"A release de avulsos da {versao} não está aprovada.")
        if conferir_arquivos_avulsos(versao, avulsos.get("arquivos") or {}, dist) != avulsos["arquivos"]:
            raise ErroPublicacao("Os arquivos mudaram depois da aprovação. Grave a aprovação de novo.")
        d = avulsos
    else:
        d = conferir(versao, saida, revisoes)
    commit = d.get("commit")
    if not commit:
        raise ErroPublicacao("A montagem não registrou o commit de origem. Monte de novo (de um commit limpo).")

    def git(*args):
        return _git(cwd, *args)
    if git("cat-file", "-t", commit) != "commit":
        raise ErroPublicacao("O commit da montagem não existe neste clone. Nada foi feito.")
    existente = git("rev-parse", "-q", "--verify", f"refs/tags/{versao}^{{commit}}")
    if existente:
        if existente == commit:
            return commit, False
        raise ErroPublicacao(f"A tag {versao} já existe em outro commit ({existente[:12]}). Ela não é movida.")
    if git("tag", "-a", versao, commit, "-m", f"Interface Yakuza {versao}") is None:
        raise ErroPublicacao(f"Não deu para criar a tag {versao}.")
    return commit, True


def conferir_avulsos_da_versao(relatorio, release):
    """Os arquivos avulsos da pasta da release são os que a montagem conferiu contra o instalador."""
    avulsos = relatorio.get("avulsos") or {}
    if sorted(avulsos) != sorted(AVULSOS_DA_VERSAO):
        raise ErroPublicacao("A montagem não registrou todos os arquivos avulsos. Monte de novo.")
    for nome, a in avulsos.items():
        arq = os.path.join(release, nome)
        if not os.path.isfile(arq) or os.path.getsize(arq) != a.get("tamanho") or _sha(arq) != a.get("sha256"):
            raise ErroPublicacao(f"O {nome} da pasta da release falta ou não é o da montagem. Monte de novo.")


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
    if somente_instalador(versao):
        permitidos = {AT.MANIFESTO, AT.ASSINATURA, f"Instalador-Yakuza-{versao}.exe", *m["partes"]}
        if leva_avulsos(versao):
            conferir_avulsos_da_versao(r, release)
            permitidos |= set(AVULSOS_DA_VERSAO)
        extras = set(os.listdir(release)) - permitidos
        if extras:
            raise ErroPublicacao("Arquivos não permitidos na release: " + ", ".join(sorted(extras)))
    for nome, p in m["partes"].items():
        arq = os.path.join(release, nome)
        if not os.path.isfile(arq) or os.path.getsize(arq) != p["tamanho"] or _sha(arq) != p["sha256"]:
            raise ErroPublicacao(f"A parte {nome} da atualização falta ou não confere. Monte de novo.")
    copia = os.path.join(release, f"Instalador-Yakuza-{versao}.exe")
    if not os.path.isfile(copia) or _sha(copia) != sha_exe:
        raise ErroPublicacao("O .exe da pasta da release não é o da montagem. Monte de novo.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=["conferir", "registrar-revisao", "registrar-avulsos", "tag", "vigiar"])
    ap.add_argument("--versao")
    ap.add_argument("--em-aberto", default="0,0,0,0,0",
                    help="registrar-revisao: em aberto por severidade (crítica,alta,média,baixa,informativa); "
                         "recusa crítico ou alto e não é gravado")
    ap.add_argument("--data", help="registrar-revisao e registrar-avulsos: AAAA-MM-DD")
    ap.add_argument("--arquivos", help="registrar-avulsos: arquivos da release, separados por vírgula")
    a = ap.parse_args()
    if a.comando == "vigiar":  # o que está no ar contra o que foi revisado e montado aqui (só lê)
        import vigia
        return vigia.main()
    if not a.versao:
        ap.error("informe --versao")
    try:
        if a.comando == "registrar-revisao":
            def contagem(texto):
                n = [int(x) for x in (texto or "").split(",")]
                if len(n) != len(SEVERIDADES) or min(n) < 0:
                    raise ErroPublicacao("Contagem inválida: use cinco números, ex.: 0,0,2,9,4")
                return dict(zip(SEVERIDADES, n))
            if not a.data or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.data):
                raise ErroPublicacao("Informe --data AAAA-MM-DD")
            arq = registrar_revisao(a.versao, a.data, em_aberto=contagem(a.em_aberto))
            print(f"Revisão aprovada gravada em {arq}")
            return 0
        if a.comando == "registrar-avulsos":
            if not a.data or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.data):
                raise ErroPublicacao("Informe --data AAAA-MM-DD")
            arq = registrar_avulsos(a.versao, a.data, [x for x in (a.arquivos or "").split(",") if x])
            print(f"Release só de avulsos aprovada em {arq}")
            return 0
        if a.comando == "tag":
            commit, criada = criar_tag(a.versao)
            print(f"Tag {a.versao} {'criada' if criada else 'já estava'} no commit {commit[:12]} (local)."
                  f"\nEnvie antes da release: git push origin {a.versao}")
            return 0
        d = conferir(a.versao)
    except ErroPublicacao as ex:
        print(f"REPROVADO: {ex}", file=sys.stderr)
        return 1
    print(f"APROVADO para publicar: {d['nome']} ({d['tamanho']} bytes)\n  sha256 {d['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
