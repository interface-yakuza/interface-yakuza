"""Monta o instalador: conteúdo, motor, Python embutido, Configurador e o .exe do Inno Setup.

    python -m codigo.instalador.montar --edicao publica --versao v1.1.0 [--so-pacote] [--usar-conteudo]

Aborta se a versão não estiver sincronizada com o servidor, se um módulo extra estiver na edição pública ou se algo
de um recurso extra aparecer no que vai para o jogador.
"""
import argparse
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zlib

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
import _base  # noqa: E402,F401
import projeto as PJ  # noqa: E402
import camadas as C  # noqa: E402
import estado as E  # noqa: E402
import atualizacao as AT  # noqa: E402
import assinar as AS  # noqa: E402
import avulsos as AV  # noqa: E402
import gerar_conteudo as G  # noqa: E402
import modulos as M  # noqa: E402
import previa_aneis as PA  # noqa: E402

SAIDA = PJ.SAIDA_INSTALADOR
PACOTE = os.path.join(SAIDA, "pacote")
EMBUTIDO = PJ.PYTHON_EMBUTIDO
PYTHON_VERSAO = "3.13.14"
PYTHON_SHA256 = "90b4e5b9898b72d744650524bff92377c367f44bd5fbd09e3148656c080ad907"  # python.org, 24/11/2026
PYTHON_ARQUIVOS = ("python.exe", "python3.dll", "python313.dll", "python313.zip", "python313._pth", "vcruntime140.dll",
                   "vcruntime140_1.dll", "_ctypes.pyd", "unicodedata.pyd", "libffi-8.dll", "LICENSE.txt")
MOTOR = ("_base.py", "aparencias.py", "camadas.py", "conteudo.py", "dados_jogo.py", "ed25519.py", "estado.py", "extensoes.py",
         "launcher.py", "modulos.py", "motor.py", "nucleo.py", "precondicoes.py", "radar.py", "resolucao.py", "skins_avancadas.py",
         "tesouro.py", "chave_extensoes.pub", "atualizacao.py", "chave_atualizacoes.pub")
DOTNET = r"C:\Program Files\dotnet\dotnet.exe"
TRAVA_NUGET = os.path.join(PJ.CONFIGURADOR, "packages.lock.json")  # versões e SHA-512 dos pacotes do NuGet
ISCC = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe")
ATUALIZA_DESDE = "v1.2.0"  # a primeira versão com o atualizador
LIMITE_MB = 250

# Marcas dos recursos extras: vêm da pasta extras (extras\marcas.json), quando ela está no disco. Sem ela,
# valem só as dos módulos marcados como extras. Nenhuma marca proibida fica no código público.
MARCAS_PROIBIDAS = os.path.join(PJ.EXTRAS, "marcas.json")


def proibidos_na_publica(marcas=MARCAS_PROIBIDAS):
    r = {m.id: tuple(m.proibido_na_publica) for m in M.TODOS if m.edicao == "completa"}
    if marcas and os.path.isfile(marcas):
        for k, v in E.ler_json(marcas)["recursos"].items():
            r.setdefault(k, tuple(v.get("arquivos", [])) + tuple(v.get("marcas", [])))
    return r


def conteudo_proibido(pasta, proibidos):
    """Procura as marcas nos nomes, nos bytes (ASCII e UTF-16) e nas entradas dos pacotes. Devolve a lista do que achou."""
    marcas = [(mod, m.lower()) for mod, ms in proibidos.items() for m in ms]
    achados = []
    for raiz, _d, fs in os.walk(pasta):
        for n in fs:
            p = os.path.join(raiz, n)
            rel = os.path.relpath(p, pasta)
            achou = {f"{rel}: arquivo do recurso extra '{mod}'" for mod, m in marcas if n.lower() == m}
            with open(p, "rb") as f:
                dados = f.read()
            nomes = []
            if n.lower().endswith(".pck"):
                nomes = list(C.Tabela(io.BytesIO(dados)).indice)
            elif n.lower().endswith(".idx"):
                nomes = [C.nome_chave(bytes.fromhex(x[0])) for x in json.loads(zlib.decompress(dados))]
            for nome in nomes:
                achou |= {f"{rel}: entrada {nome} do recurso extra '{mod}'" for mod, m in marcas if m in nome}
            if not achou:
                baixo = dados.lower()
                achou = {f"{rel}: contém '{m}' do recurso extra '{mod}'" for mod, m in marcas
                         if m.encode() in baixo or m.encode("utf-16-le") in baixo}
            achados += sorted(achou)
    return achados


TERMOS_LOCAIS = os.path.join(PJ.RAIZ, "local", "dados_pessoais.local.txt")  # um por linha; nunca é distribuído


def termos_pessoais():
    """Termos que não podem ir para o jogador: usuário do Windows, pastas, identidade do git e a lista local.

    A identidade vem do git global (a pessoal); a do repositório é o apelido público e fica de fora,
    assim como o nome da pasta do repositório (público). Conta a pasta que contém o repositório."""
    pai = os.path.basename(os.path.dirname(PJ.RAIZ))
    t = {os.environ.get("USERNAME", ""), os.path.basename(os.path.expanduser("~"))}
    # "interface" ocorre nos nomes públicos de pacotes e nos XMLs. Quando é
    # a pasta pai, procurar o caminho local, sem classificar o termo comum como identidade.
    if pai.lower() == "interface":
        t.update((os.path.dirname(PJ.RAIZ), os.path.dirname(PJ.RAIZ).replace("\\", "/")))
    else:
        t.add(pai)

    def git(*args):
        try:
            r = subprocess.run(["git", "config", *args], capture_output=True, text=True, encoding="utf-8", cwd=PJ.RAIZ)
            return r.stdout.strip()
        except OSError:
            return ""
    publicos = {git("--local", "--get", k).lower() for k in ("user.name", "user.email")} - {""}
    for k in ("user.name", "user.email"):
        v = git("--global", "--get", k)
        if v.lower() not in publicos:
            t.add(v)
    t |= {x.split("@")[0] for x in list(t) if "@" in x}
    if os.path.isfile(TERMOS_LOCAIS):
        with open(TERMOS_LOCAIS, encoding="utf-8-sig") as f:
            t |= {x.strip() for x in f if not x.startswith("#")}
    return sorted({x.lower() for x in t if len(x) >= 4})


def dados_pessoais(pasta, termos):
    """Arquivos com algum termo, em ASCII/UTF-8 ou UTF-16, no conteúdo ou no nome. Não repete o dado na mensagem."""
    achados = []
    padroes = [(i, p) for i, t in enumerate(termos, 1) for p in (t.encode("utf-8"), t.encode("utf-16-le"))]
    for raiz, _d, fs in os.walk(pasta):
        for n in fs:
            p = os.path.join(raiz, n)
            rel = os.path.relpath(p, pasta).replace(os.sep, "/")
            if rel.startswith("python/"):  # arquivos oficiais, tirados do zip conferido por SHA-256
                continue
            with open(p, "rb") as f:
                dados = f.read().lower()
            quais = {i for i, pad in padroes if pad in dados} | {i for i, t in enumerate(termos, 1) if t in rel.lower()}
            if quais:
                achados.append(f"{rel}: termo(s) nº {', '.join(map(str, sorted(quais)))} da lista")
    return achados


FORA_DAS_BESTAS = (14920, 14922)  # ★Roda do Rei Entrópico e ★Cajado da Proteção Divina (decisão do usuário)


def conferir_receitas(conteudo):
    """As receitas que vão ao jogador só têm dados necessários: sem notas, sem outras armas e sem variantes."""
    problemas = []
    permitidos = {"gfx/efeitos.json": {"efeitos", "id", "nome", "texto", "arquivos"},
                  "bestas/receita.json": {"skins", "alvo", "nome", "visual", "origem", "id", "dir", "esq", "chao", "campos"},
                  "aneis/receita.json": {"torres", "id", "modelo", "novo", "ataque", "agressao", "soltos"}}

    def chaves(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from chaves(v)
        elif isinstance(o, list):
            for v in o:
                yield from chaves(v)

    for rel, boas in permitidos.items():
        p = os.path.join(conteudo, *rel.split("/"))
        if not os.path.isfile(p):
            continue
        d = E.ler_json(p)
        soltos = d.pop("soltos", None) or {}
        estranhas = sorted(set(chaves(d)) - boas)
        if estranhas:
            problemas.append(f"{rel}: campos que não deviam ir ao jogador: {', '.join(estranhas)}")
        for s in d.get("skins", []):
            if s.get("alvo") in FORA_DAS_BESTAS:
                problemas.append(f"{rel}: a arma {s['alvo']} não pode estar na receita pública")
        for lista in soltos.values():
            problemas += [f"{rel}: solto fora da pasta dos anéis: {k}" for k in lista if "yakuza_alcance" not in k.lower()]
    return problemas


def entradas_locais(com_exe=True):
    """[(o que é, caminho esperado, como obter)] das ferramentas e arquivos que a montagem usa e não estão no repositório."""
    r = [("Python embutido (oficial)", os.path.join(EMBUTIDO, f"python-{PYTHON_VERSAO}-embed-amd64.zip"),
          f"baixe python-{PYTHON_VERSAO}-embed-amd64.zip de python.org (sha256 {PYTHON_SHA256[:16]}…) para essa pasta"),
         (".NET SDK", DOTNET, "instale o .NET SDK (compila o Configurador)")]
    if com_exe:
        r.append(("Inno Setup 6", ISCC, "instale o Inno Setup 6 para o usuário atual"))
    return r


def fonte_do_codigo(cwd=PJ.RAIZ):
    """Commit de onde a montagem sai e se a árvore está limpa: nenhuma mudança fora de commit nos arquivos versionados e
    nenhum arquivo novo fora do .gitignore."""
    def git(*args):
        r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
        return r.stdout.strip() if r.returncode == 0 else None
    commit = git("rev-parse", "HEAD")
    status = git("status", "--porcelain", "--untracked-files=normal")
    return {"commit": commit, "limpa": bool(commit) and status == ""}


def fonte_conferida(inicio, cwd=PJ.RAIZ):
    """A fonte do começo da montagem continua a mesma no fim (nada mudou no meio)."""
    fim = fonte_do_codigo(cwd)
    return {"commit": inicio["commit"], "limpa": inicio["limpa"] and fim == inicio}


def conferir_entradas_locais(com_exe=True):
    faltam = [(o, c, como) for o, c, como in entradas_locais(com_exe) if not os.path.exists(c)]
    if faltam:
        sys.exit("Faltam entradas locais (fora do repositório); nada foi montado:\n"
                 + "\n".join(f"  - {o}: esperado em {c}\n    {como}" for o, c, como in faltam))


def conferir_modulos(info, edicao):
    if edicao != "publica":
        return
    ruins = [m.id for m in M.por_ids(info["modulos"]) if m.edicao != "publica"]
    if ruins:
        sys.exit(f"Módulo extra na edição pública: {', '.join(ruins)}. Nada foi montado.")


def copiar_python(destino):
    z = os.path.join(EMBUTIDO, f"python-{PYTHON_VERSAO}-embed-amd64.zip")
    if not os.path.isfile(z) or E.sha_arquivo(z) != PYTHON_SHA256:
        sys.exit(f"O Python embutido oficial ({PYTHON_VERSAO}) não está em {z} ou não confere com o hash.")
    os.makedirs(destino)
    import zipfile
    with zipfile.ZipFile(z) as zf:
        for n in PYTHON_ARQUIVOS:
            with open(os.path.join(destino, n), "wb") as f:
                f.write(zf.read(n))


def copiar_motor(destino):
    os.makedirs(destino)
    for n in MOTOR:
        shutil.copyfile(os.path.join(PJ.MOTOR, n), os.path.join(destino, n))
    for pasta, n in ((PJ.COMUM, "pck.py"), (PJ.ITENS, "skins_armas.py")):
        shutil.copyfile(os.path.join(pasta, n), os.path.join(destino, n))


def gerar_previas(versao_dir, minimapas, destino):
    """PNG transparente do canto da tela com cada tamanho, para a prévia do Configurador."""
    os.makedirs(destino, exist_ok=True)
    import tema_yakuza as TY
    from PIL import Image, ImageFilter, ImageOps
    from pck import Pck
    fundo = Image.effect_noise((232, 232), 70).convert("L").filter(ImageFilter.GaussianBlur(5))
    fundo = ImageOps.colorize(ImageOps.autocontrast(fundo), (38, 52, 34), (150, 138, 100))
    with Pck(os.path.join(versao_dir, "interfaces.pck")) as i, Pck(os.path.join(versao_dir, "surfaces.pck")) as s:
        base = G.minimapa_base(versao_dir)  # o tamanho que vem nos pacotes da versão
        todos = dict(minimapas, **{base: {"map.xml": i.read_name(TY.TEMA["minimapa_tamanhos"]["arquivo"]),
                                          "minimapdir.tga": s.read_name(TY.TEMA["direcoes_minimapa"]["arquivo"])}})
        for nome, a in todos.items():
            im = TY._compor_minimapa(a["map.xml"], a["minimapdir.tga"], s, fundo, "cover1", cor=(0, 0, 0, 0))
            im.crop((0, 0, 440, 330)).save(os.path.join(destino, f"{nome}.png"))


def gerar_previas_visual(versao_dir, visual, destino):
    """PNG de cada estilo de cada painel e de cada imagem do grupo (previa\\visual\\<painel>\\<estilo>.png).

    visual: a pasta conteudo\\visual do pacote (os mesmos arquivos que o instalador grava); o estilo padrão sai do
    surfaces.pck da versão. Falta de prévia aborta a montagem."""
    import tema_yakuza as TY
    from pck import Pck
    man = E.ler_json(os.path.join(visual, "visual.json"))
    feitas, faltam = 0, []
    with Pck(os.path.join(versao_dir, "surfaces.pck")) as s:
        for opcao, painel in M.Visual.PAINEIS.items():
            op = M.Visual.opcoes[opcao]
            item = man["paineis"][painel]
            for estilo in op["valores"]:
                try:
                    ims = []
                    for caminho in item["caminhos"]:
                        if not caminho.lower().startswith("surfaces\\"):  # o XML do grupo sem imagem não tem prévia
                            continue
                        if estilo == op["padrao"]:
                            dados = s.read_name(caminho)
                        else:
                            arqs = item["estilos"][estilo]["arquivos"]
                            if caminho not in arqs:  # 'nenhuma' do grupo: só o primeiro arquivo
                                continue
                            with open(os.path.join(visual, arqs[caminho]["arquivo"]), "rb") as f:
                                dados = f.read()
                        ims.append(TY.abrir_imagem(dados).convert("RGBA"))
                    im = _juntar_previa(painel, ims)
                    brilho = item["estilos"].get(estilo, {}).get("previa_brilho")
                    if brilho:  # só a miniatura: no jogo a janela escurece a arte (Sombra do clã)
                        from PIL import ImageEnhance
                        alfa = im.getchannel("A")
                        im = ImageEnhance.Brightness(im.convert("RGB")).enhance(brilho).convert("RGBA")
                        im.putalpha(alfa)
                except (KeyError, OSError, ValueError) as ex:
                    faltam.append(f"{painel}/{estilo} ({ex})")
                    continue
                os.makedirs(os.path.join(destino, "visual", painel), exist_ok=True)
                im.save(os.path.join(destino, "visual", painel, f"{estilo}.png"))
                feitas += 1
    if faltam:
        sys.exit("Faltam prévias do visual; nada foi montado: " + ", ".join(faltam))
    return feitas


def _juntar_previa(painel, ims):
    """Uma imagem por escolha. Chi: o primeiro quadro do aceso (a animação é uma tira de 6) ao lado do apagado."""
    from PIL import Image
    if painel == "grupo_mascote":
        # A janela sem arte é baixa. Usar a mesma escala no seletor e na ampliação.
        arte = ims[0]
        quadro = Image.new("RGBA", (arte.width, max(118, arte.height)))
        quadro.paste(arte, (0, (quadro.height - arte.height) // 2))
        return quadro
    if painel != "icone_chi":
        return ims[0]
    aceso, apagado = ims[0], ims[1]
    q = aceso.crop((0, 0, aceso.width, aceso.width))
    im = Image.new("RGBA", (q.width * 2 + 8, q.height), (0, 0, 0, 0))
    im.alpha_composite(q, (0, 0))
    im.alpha_composite(apagado, (q.width + 8 + (q.width - apagado.width) // 2, (q.height - apagado.height) // 2))
    return im


def artes_do_configurador():
    """Faixa lateral e ícone, a partir das artes aprovadas do tema."""
    from PIL import Image
    ap = os.path.join(PJ.ARTE, "aprovada")
    rec = os.path.join(PJ.CONFIGURADOR, "recursos")
    os.makedirs(rec, exist_ok=True)
    im = Image.open(os.path.join(ap, "pagina_hero.png")).convert("RGB")
    im.crop((450, 0, 1090, 800)).resize((640, 800), Image.LANCZOS).save(os.path.join(rec, "lateral.jpg"), quality=88)
    # laterais das abas, centradas na personagem (aprovadas nos protótipos de 26/11/2026). cx: centro na arte de
    # 1536x1024; afastar > 1 diminui a arte na faixa e completa embaixo com preto (a base das telas já é escura)
    for arte, cx, nome, afastar in (("carregamento_09", 830, "lateral_yokebones", 1), ("carregamento_03", 800, "lateral_resolucao", 1),
                                    ("carregamento_10", 680, "lateral_efeitos", 1.3), ("carregamento_16", 770, "lateral_skins", 1),
                                    ("carregamento_13", 800, "lateral_interface", 1),
                                    ("carregamento_02", 768, "lateral_tesouro", 1)):
        im = Image.open(os.path.join(ap, arte + ".png")).convert("RGB")
        if afastar == 1:
            im.crop((cx - 410, 0, cx + 409, 1024)).resize((640, 800), Image.LANCZOS).save(os.path.join(rec, nome + ".jpg"),
                                                                                            quality=88)
            continue
        s = 640 / 819 / afastar
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
        lat = Image.new("RGB", (640, 800), (5, 4, 4))
        lat.paste(im, (int(320 - cx * s), 0))
        lat.save(os.path.join(rec, nome + ".jpg"), quality=88)
    import tema_yakuza as TY
    selo = TY.remover_chroma(Image.open(os.path.join(ap, "selo.png")).convert("RGB"))
    selo = selo.crop(selo.getbbox())
    lado = max(selo.size)
    q = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    q.paste(selo, ((lado - selo.width) // 2, (lado - selo.height) // 2))
    q.resize((256, 256), Image.LANCZOS).save(os.path.join(rec, "selo.png"))
    q.resize((256, 256), Image.LANCZOS).save(os.path.join(rec, "icone.ico"),
                                             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
    # imagens do assistente do Inno
    lat = Image.open(os.path.join(rec, "lateral.jpg")).crop((80, 0, 560, 800))
    fundo = Image.new("RGB", (328, 628), (5, 4, 4))
    lat = lat.resize((328, int(328 * lat.height / lat.width)), Image.LANCZOS)
    fundo.paste(lat, (0, 40))
    fundo.save(os.path.join(rec, "assistente.bmp"))
    peq = Image.new("RGB", (110, 110), (255, 255, 255))
    s = q.resize((104, 104), Image.LANCZOS)
    peq.paste(s, (3, 3), s)
    peq.save(os.path.join(rec, "assistente_pequena.bmp"))


def ler_trava_nuget(caminho=None):
    """Bytes da trava dos pacotes do NuGet. Sem ela, o NuGet criaria outra na compilação (mesmo no modo travado)."""
    try:
        with open(caminho or TRAVA_NUGET, "rb") as f:
            return f.read()
    except FileNotFoundError:
        sys.exit("Falta instalador\\configurador\\packages.lock.json (trava dos pacotes do NuGet). Nada foi montado.")


def conferir_trava_nuget(antes, caminho=None):
    """A compilação não pode ter mudado a trava: mudar quer dizer pacote diferente do travado."""
    if ler_trava_nuget(caminho) != antes:
        sys.exit("A compilação mudou instalador\\configurador\\packages.lock.json: os pacotes do NuGet não são os travados. "
                 "Confira a mudança antes de aceitar. Nada foi montado.")


def compilar_configurador(versao, teste=False):
    """teste=True: compilação com endereço de consulta trocável, só para os testes (nunca vai ao jogador).
    Os pacotes do NuGet vêm travados (packages.lock.json, modo travado) e assinados (nuget.config)."""
    proj = os.path.join(PJ.CONFIGURADOR, "Configurador.csproj")
    trava = ler_trava_nuget()
    saida = os.path.join(SAIDA, "configurador_teste" if teste else "configurador")
    if os.path.isdir(saida):
        shutil.rmtree(saida)
    num = re.sub(r"[^0-9.]", "", versao.split("-")[0]) or "0.0.0"
    r = subprocess.run([DOTNET, "build", proj, "-c", "Release", "-o", saida, "--nologo", "-v", "q", "--no-incremental",
                        f"-p:Version={num}"] + (["-p:DefineConstants=TESTE"] if teste else []), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1"))
    if r.returncode:
        sys.exit(f"O Configurador não compilou:\n{r.stdout[-3000:]}\n{r.stderr[-1000:]}")
    conferir_trava_nuget(trava)
    with open(os.path.join(saida, "ConfiguradorYakuza.exe"), "rb") as f:
        exe_c = f.read()
    de_teste = "YAKUZA_SITE_TESTE".encode("utf-16-le") in exe_c
    if de_teste != teste or ("YAKUZA_RELEASE_TESTE".encode("utf-16-le") in exe_c) != teste:
        sys.exit("O Configurador compilado não é o esperado (teste x jogador). Nada foi montado.")
    return saida


def testar_pacote(pacote):
    """O motor roda com o Python embutido, isolado do Python deste PC."""
    r = subprocess.run([os.path.join(pacote, "python", "python.exe"), os.path.join(pacote, "motor", "motor.py"), "info"],
                       capture_output=True, env={"SYSTEMROOT": os.environ["SYSTEMROOT"]}, cwd=pacote)
    d = json.loads(r.stdout.decode("utf-8").splitlines()[-1]) if r.stdout else {}
    if r.returncode or not d.get("ok"):
        sys.exit(f"O motor não rodou com o Python embutido: {r.stdout!r} {r.stderr.decode('utf-8', 'replace')}")
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edicao", choices=["publica", "completa"], required=True)
    ap.add_argument("--versao", required=True)
    ap.add_argument("--servidor", default=G.SERVIDOR)
    ap.add_argument("--usar-conteudo", action="store_true", help="reaproveita saida\\conteudo (só para testes)")
    ap.add_argument("--so-pacote", action="store_true", help="não gera o .exe")
    ap.add_argument("--minima", default=ATUALIZA_DESDE,
                    help="versão mais antiga que atualiza para esta pelo Configurador (a primeira com o atualizador)")
    a = ap.parse_args()
    if a.edicao == "completa":
        sys.exit("Não existe edição completa do instalador: recursos extras são entregues como extensão (.yakext), "
                 "importada no Configurador. Nada foi montado.")
    PJ.exigir_ambiente_da_montagem(para_publicar=not (a.so_pacote or a.usar_conteudo))
    conferir_entradas_locais(com_exe=not a.so_pacote)
    fonte = fonte_do_codigo()
    if not a.so_pacote:
        try:  # no processo isolado de assinar.py: a chave nunca entra neste processo
            AS.conferir_chave("atualizacoes")
        except AS.ErroAssinatura as ex:
            sys.exit(f"{ex} Nada foi montado.")
    if not fonte["limpa"]:
        print("aviso: a árvore tem mudanças fora de commit (ou arquivos novos fora do .gitignore); este instalador fica "
              "marcado e não passa na conferência de publicação.", file=sys.stderr)
    dist = os.path.join(PJ.DIST_PUBLICA, a.versao)
    if not os.path.isfile(os.path.join(dist, "versao.json")):
        sys.exit(f"Falta a versão {a.versao} publicada em {dist} (rode o empacotar e o publicar do tema). Nada foi montado.")
    conteudo = os.path.join(SAIDA, "conteudo")
    print("1) Conteúdo")
    if not a.usar_conteudo:
        G.conferir_sincronizada(dist, a.servidor)
        efeitos = G.efeitos_do_tema()
        G.gerar(dist, a.servidor, conteudo, a.edicao, minimapas=G.minimapas_do_tema(dist),
                opcoes_jogo=G.opcoes_do_jogo(a.servidor), efeitos=efeitos,
                visual=G.visual_do_tema(dist, os.path.join(SAIDA, "visual")))
    info = E.ler_json(os.path.join(conteudo, "conteudo.json"))
    if info["versao"] != a.versao or info["edicao"] != a.edicao:
        sys.exit("O conteúdo de saida\\conteudo é de outra versão ou edição.")
    conferir_modulos(info, a.edicao)
    problemas = conferir_receitas(conteudo)
    if problemas:
        sys.exit("Receita com conteúdo que não deve ir ao jogador; nada foi montado:\n  " + "\n  ".join(problemas))
    print("2) Pacote: motor, Python embutido, prévias e Configurador")
    if os.path.isdir(PACOTE):
        shutil.rmtree(PACOTE)
    os.makedirs(PACOTE)
    shutil.copytree(conteudo, os.path.join(PACOTE, "conteudo"))
    copiar_python(os.path.join(PACOTE, "python"))
    copiar_motor(os.path.join(PACOTE, "motor"))
    gerar_previas(dist, G.minimapas_do_tema(dist), os.path.join(PACOTE, "previa"))
    PA.gerar(os.path.join(PACOTE, "previa"))
    if "visual" in info["modulos"]:
        print("   prévias do visual:", gerar_previas_visual(dist, os.path.join(PACOTE, "conteudo", "visual"),
                                                     os.path.join(PACOTE, "previa")))
    artes_do_configurador()
    saida_c = compilar_configurador(a.versao)
    shutil.copyfile(os.path.join(saida_c, "ConfiguradorYakuza.exe"), os.path.join(PACOTE, "ConfiguradorYakuza.exe"))
    shutil.copyfile(os.path.join(saida_c, "ConfiguradorYakuza.exe.config"),
                    os.path.join(PACOTE, "ConfiguradorYakuza.exe.config"))
    print("   motor com o Python embutido:", testar_pacote(PACOTE)["versao"])
    print("3) Conteúda pasta extras")
    if a.edicao == "publica":
        achados = conteudo_proibido(PACOTE, proibidos_na_publica())
        if achados:
            sys.exit("Conteúda pasta extras na edição pública; nada foi gerado:\n  " + "\n  ".join(achados))
        print("   nada de recurso extra")
    print("4) Dados pessoais")
    termos = termos_pessoais()
    achados = dados_pessoais(PACOTE, termos)
    if achados:
        sys.exit("Dado pessoal no que vai para o jogador; nada foi gerado:\n  " + "\n  ".join(achados))
    print(f"   nada encontrado ({len(termos)} termos)")
    if a.so_pacote:
        print(f"Pacote: {PACOTE}")
        return
    print("5) Arquivos avulsos")
    try:
        problemas = AV.conferir_instalado(PACOTE, dist, a.servidor)
    except RuntimeError as ex:
        sys.exit(f"Não deu para aplicar o pacote numa cópia do jogo: {ex}")
    if problemas:
        sys.exit("O instalador com o visual padrão não deixa o jogo igual aos arquivos avulsos; nada foi gerado:\n  "
                 + "\n  ".join(problemas[:40]))
    print("   instalador com o visual padrão = arquivos avulsos, entrada por entrada")
    achados = AV.achados_no_conteudo(dist, termos, proibidos_na_publica(), a.servidor)
    if achados:
        sys.exit("Os arquivos avulsos têm o que não pode ir ao jogador; nada foi gerado:\n  " + "\n  ".join(achados[:40]))
    print("   sem dados pessoais nem recurso extra")
    print("6) Instalador")
    nome = f"Instalador-Yakuza-{a.versao}"
    r = subprocess.run([ISCC, "/Qp", f"/DVersao={a.versao}", f"/DPacote={PACOTE}", f"/DSaida={SAIDA}", f"/DNome={nome}",
                        os.path.join(AQUI, "instalador.iss")], capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode:
        sys.exit(f"O Inno Setup falhou:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    exe = os.path.join(SAIDA, nome + ".exe")
    tam = os.path.getsize(exe)
    if tam > LIMITE_MB * 10**6:
        sys.exit(f"{exe} tem {tam / 1e6:.0f} MB; o limite é {LIMITE_MB} MB.")
    with open(exe, "rb") as f:
        dados = f.read().lower()
    if any(p in dados for t in termos for p in (t.encode("utf-8"), t.encode("utf-16-le"))):
        os.remove(exe)
        sys.exit("Dado pessoal no .exe gerado; ele foi apagado.")
    sha = E.sha_arquivo(exe)
    with open(exe + ".sha256", "w", encoding="ascii") as f:
        f.write(f"{sha}  {os.path.basename(exe)}\n")
    print("7) Pacotes de atualização")
    release = pasta_release(a.versao)
    if os.path.isdir(release):
        shutil.rmtree(release)
    man = AT.gerar(PACOTE, a.versao, a.minima, lambda b: AS.assinar(b, "manifesto"), release)
    shutil.copyfile(exe, os.path.join(release, os.path.basename(exe)))
    avulsos = AV.entregar(dist, release)
    sha_man = E.sha_arquivo(os.path.join(release, AT.MANIFESTO))
    print(f"   {len(man['partes'])} partes, {sum(p['tamanho'] for p in man['partes'].values()) / 1e6:.1f} MB; "
          f"atualiza a partir da {a.minima}; em {release}")
    meta = E.ler_json(os.path.join(dist, "versao.json"))
    rel = {"sincronizado_em": (meta.get("servidor") or {}).get("sincronizado_em"),
           "versao": a.versao, "edicao": a.edicao, "montado_em": datetime.datetime.now().isoformat(timespec="seconds"),
           "arquivo": os.path.basename(exe), "tamanho": tam, "sha256": sha, "modulos": info["modulos"],
           "avulsos": avulsos,
           "python_embutido": PYTHON_VERSAO, "fonte": fonte_conferida(fonte),
           "dados_pessoais": {"conferido": True, "termos": len(termos)}, "diferencas": info["diferencas"],
           "atualizacao": {"manifesto_sha256": sha_man, "minima": a.minima, "partes": sorted(man["partes"])},
           "arquivos": {os.path.relpath(os.path.join(r_, f), PACOTE).replace(os.sep, "/"):
                        E.sha_arquivo(os.path.join(r_, f)) for r_, _d, fs in os.walk(PACOTE) for f in fs}}
    E.gravar_json(os.path.join(SAIDA, nome + ".relatorio.json"), rel)
    print(f"\nPronto: {exe}\n  {tam / 1e6:.1f} MB\n  sha256 {sha}")


def pasta_release(versao):
    """Arquivos para a release do GitHub: o .exe, o manifesto assinado e as partes."""
    return os.path.join(SAIDA, versao, "release")


if __name__ == "__main__":
    main()
