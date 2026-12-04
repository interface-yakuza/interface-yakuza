"""Trava dos pacotes do NuGet do Configurador (packages.lock.json e nuget.config).

    python testar_nuget.py

Restaura uma cópia do projeto numa pasta temporária (o projeto e a pasta de compilação de verdade não mudam) e confere:
- o projeto exige a trava, o nuget.config só aceita o nuget.org e exige pacote assinado pela conta Microsoft;
- com a trava como está, restaura (com os pacotes do PC e baixando de novo numa pasta vazia, o que confere a assinatura);
- trava com outro SHA-512 ou outra versão: a restauração falha;
- assinante confiável de outra conta: a restauração falha;
- sem a trava, o NuGet cria outra: a montagem recusa compilar sem ela e recusa a trava mudada pela compilação.
Os casos que baixam do nuget.org precisam de rede.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
sys.path.insert(0, INST)
sys.path.insert(0, os.path.dirname(INST))  # yakuza-pw (projeto.py)
PROJ = os.path.join(INST, "configurador")
DOTNET = r"C:\Program Files\dotnet\dotnet.exe"
ARQUIVOS = ("Configurador.csproj", "nuget.config", "packages.lock.json")

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def copia(raiz, nome, trocar=None):
    """Cópia do projeto em raiz/nome com a pasta de compilação dentro dela. trocar: {arquivo: função(texto) | None}."""
    pasta = os.path.join(raiz, nome)
    os.makedirs(pasta)
    for n in ARQUIVOS:
        with open(os.path.join(PROJ, n), encoding="utf-8-sig") as f:
            texto = f.read()
        if trocar and n in trocar:
            if trocar[n] is None:
                continue
            texto = trocar[n](texto)
        with open(os.path.join(pasta, n), "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
    with open(os.path.join(pasta, "Directory.Build.props"), "w", encoding="utf-8") as f:
        f.write("<Project><PropertyGroup><BaseIntermediateOutputPath>$(MSBuildThisFileDirectory)obj\\"
                "</BaseIntermediateOutputPath></PropertyGroup></Project>\n")
    return pasta


def restaurar(pasta, pacotes=None):
    """(código, saída) de dotnet restore na cópia; pacotes: pasta de pacotes própria (vazia = baixa e confere de novo)."""
    # sem --force-evaluate: ele reavalia e regrava a trava, que é justamente o que a compilação não pode fazer
    cmd = [DOTNET, "restore", os.path.join(pasta, "Configurador.csproj"), "-v", "q"]
    if pacotes:
        cmd.append(f"-p:RestorePackagesPath={pacotes}")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=pasta, timeout=600,
                       env=dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1"))
    return r.returncode, r.stdout + r.stderr


def codigos(saida):
    return sorted(set(re.findall(r"\b(NU\d{4})\b", saida)))


def main():
    print("1) Configuração do projeto")
    with open(os.path.join(PROJ, "Configurador.csproj"), encoding="utf-8-sig") as f:
        proj = f.read()
    with open(os.path.join(PROJ, "nuget.config"), encoding="utf-8-sig") as f:
        conf = f.read()
    ok("<RestorePackagesWithLockFile>true</RestorePackagesWithLockFile>" in proj
       and "<RestoreLockedMode>true</RestoreLockedMode>" in proj, "o projeto exige a trava (packages.lock.json)")
    fontes = re.findall(r'<add key="[^"]+" value="([^"]+)"', conf.split("<packageSources>")[1].split("</packageSources>")[0])
    ok("<clear />" in conf and fontes == ["https://api.nuget.org/v3/index.json"], "só o nuget.org como origem dos pacotes")
    ok('<add key="signatureValidationMode" value="require" />' in conf, "assinatura exigida em todo pacote")
    ok(re.search(r"<owners>Microsoft</owners>", conf) is not None and conf.count("<certificate ") >= 1,
       "assinante confiável: repositório do nuget.org, só pacotes da conta Microsoft")

    raiz = tempfile.mkdtemp(prefix="yakuza_nuget_")
    try:
        print("2) Trava como está")
        c, s = restaurar(copia(raiz, "igual"))
        ok(c == 0, f"restaura com os pacotes do PC {codigos(s) or ''}")
        c, s = restaurar(copia(raiz, "igual_baixando"), pacotes=os.path.join(raiz, "pacotes_vazia"))
        ok(c == 0 and os.path.isdir(os.path.join(raiz, "pacotes_vazia", "microsoft.netframework.referenceassemblies.net48")),
           f"restaura baixando do nuget.org numa pasta vazia, com a assinatura conferida {codigos(s) or ''}")

        print("3) Trava alterada")
        sha = lambda t: re.sub(r'("contentHash": ")[^"]{8}', r"\1AAAAAAAA", t, count=1)
        c, s = restaurar(copia(raiz, "sha", {"packages.lock.json": sha}), pacotes=os.path.join(raiz, "pacotes_sha"))
        ok(c != 0 and "NU1403" in codigos(s), f"SHA-512 diferente do pacote baixado: falha {codigos(s)}")
        c, s = restaurar(copia(raiz, "sha_pc", {"packages.lock.json": sha}))
        ok(c != 0 and "NU1403" in codigos(s), f"SHA-512 diferente do pacote já no PC: falha {codigos(s)}")
        versao = lambda t: t.replace('"resolved": "1.0.3"', '"resolved": "1.0.2"', 1)
        c, s = restaurar(copia(raiz, "versao", {"packages.lock.json": versao}))
        ok(c != 0 and {"NU1004", "NU1403"} & set(codigos(s)), f"outra versão na trava: falha {codigos(s)}")

        print("4) Sem a trava")
        pasta = copia(raiz, "sem_trava", {"packages.lock.json": None})
        c, s = restaurar(pasta)
        ok(c == 0 and os.path.exists(os.path.join(pasta, "packages.lock.json")),
           "o NuGet cria uma trava nova quando ela falta, mesmo no modo travado (por isso a montagem confere)")
        import montar as MT
        ok(MT.TRAVA_NUGET == os.path.join(PROJ, "packages.lock.json") and MT.ler_trava_nuget() == open(MT.TRAVA_NUGET, "rb").read(),
           "a montagem lê a trava do projeto")
        try:
            MT.ler_trava_nuget(os.path.join(raiz, "nao_existe.json"))
            ok(False, "a montagem recusa compilar sem a trava")
        except SystemExit as e:
            ok("packages.lock.json" in str(e), "a montagem recusa compilar sem a trava")
        trava = os.path.join(pasta, "packages.lock.json")
        antes = open(trava, "rb").read()
        MT.conferir_trava_nuget(antes, trava)
        with open(trava, "ab") as f:
            f.write(b" ")
        try:
            MT.conferir_trava_nuget(antes, trava)
            ok(False, "a montagem recusa a trava mudada pela compilação")
        except SystemExit as e:
            ok("não são os travados" in str(e), "a montagem recusa a trava mudada pela compilação")

        print("5) Assinante confiável de outra conta")
        dono = lambda t: t.replace("<owners>Microsoft</owners>", "<owners>OutraConta</owners>")
        c, s = restaurar(copia(raiz, "dono", {"nuget.config": dono}), pacotes=os.path.join(raiz, "pacotes_dono"))
        ok(c != 0 and "NU3034" in codigos(s), f"pacote de dono fora da lista: falha {codigos(s)}")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)

    print()
    if falhas:
        print(f"{len(falhas)} FALHA(S)")
        return 1
    print("Tudo certo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
