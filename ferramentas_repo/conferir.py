"""Conferidor do repositório público: recusa arquivos grandes demais, da pasta extras, a chave privada e marcas proibidas.

    python ferramentas_repo/conferir.py               arquivos preparados para o commit (o hook pre-commit usa este)
    python ferramentas_repo/conferir.py --tudo        todos os arquivos versionados e preparados
    python ferramentas_repo/conferir.py ARQ [ARQ...]  só estes arquivos (do disco)

Recusa:
- arquivo acima de 95 MB (o GitHub recusa acima de 100 MB); entre 50 e 95 MB só avisa;
- caminho dentro de extras/;
- as chaves privadas (extensões e atualizações), pelo nome do arquivo ou pelo conteúdo (com qualquer nome);
- marcas genéricas (chaves privadas, chaves de API, dados pessoais da máquina) e as marcas da pasta extras
  (extras/marcas.json, se existir), inclusive os nomes reais das interfaces usadas como base, também em binários.

Arquivos do jogo (pacotes, elements.data, texturas do servidor) podem entrar: o LICENSE diz que não são cobertos pela
licença (decisão de 30/11/2026).

Código de saída: 0 limpo, 1 algum problema (cada um listado com o arquivo e o motivo), 2 erro de uso.
"""
import argparse
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import re
import subprocess
import sys
import unicodedata

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMITE = 95 * 10**6
AVISO = 50 * 10**6
TEXTO = (".py", ".md", ".json", ".txt", ".bat", ".ps1", ".cs", ".xaml", ".iss", ".html", ".css", ".js", ".csv",
         ".yaml", ".yml", ".gitignore", ".gitattributes", ".csproj", ".props", ".manifest", ".config", ".sh", "")
# marcas genéricas: (texto em minúsculas, motivo)
# montadas por partes para o próprio conferidor não conter o que procura
_PK = "begin " + "private key"
GENERICAS = [("-----" + _PK, "chave privada"), ("-----begin openssh " + "private key", "chave privada")]
RE_SEGREDOS = [(re.compile(rb"sk-" + rb"[A-Za-z0-9_-]{20,}"), "chave de API"),
               (re.compile(rb"AIza" + rb"[0-9A-Za-z_-]{35}"), "chave de API")]
ARQUIVOS_PROIBIDOS = ("chave_extensoes" + ".key", "chave_atualizacoes" + ".key")  # os arquivos das chaves (citar o nome pode)
MARCAS_PROIBIDAS = os.path.join(RAIZ, "extras", "marcas.json")
CHAVE_PRIVADA = os.path.join(os.path.expanduser("~"), ".yakuza", "chave_extensoes" + ".key")
CHAVE_ATUALIZACOES = os.path.join(os.path.expanduser("~"), ".yakuza", "chave_atualizacoes" + ".key")
# mensagens de commit: descrevem o que passa a funcionar, não uma falha corrigida (comparação sem acento e sem caixa)
TERMOS_MENSAGEM = ("vulnerab", "brecha", "exploit", "correção de segurança", "correções de segurança",
                   "falha de segurança", "cve-", "security fix", "vulnerability")


def git(*args, binario=False):
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True)
    if r.returncode:
        raise SystemExit(f"git {' '.join(args)} falhou: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout if binario else r.stdout.decode("utf-8")


def termos_pessoais():
    """Usuário do Windows, pasta pessoal e identidade do git global (nome real e e-mail), em minúsculas."""
    t = {os.environ.get("USERNAME", ""), os.path.basename(os.path.expanduser("~"))}
    for k in ("user.name", "user.email"):
        r = subprocess.run(["git", "config", "--global", "--get", k], capture_output=True, text=True)
        t.add(r.stdout.strip())
    t |= {x.split("@")[0] for x in list(t) if "@" in x}
    return sorted({x.lower() for x in t if len(x) >= 4 and x.lower() not in ("arki", "users", "user")})


def marcas_proibidas(caminho=MARCAS_PROIBIDAS):
    """[(marca, recurso, só_em_texto)] da pasta extras, ou [] sem ele."""
    return [m[:3] for m in _marcas(caminho)]


def ignorar_em(caminho=MARCAS_PROIBIDAS):
    """{recurso: [prefixos]}: pastas onde as marcas do recurso não valem (ex.: os arquivos originais do servidor, que
    têm os nomes dos itens do jogo). Campo opcional 'ignorar_em' de cada recurso da pasta extras/marcas.json."""
    if not os.path.isfile(caminho):
        return {}
    with open(caminho, encoding="utf-8") as f:
        m = json.load(f)
    return {rec: [p.lower().replace("\\", "/") for p in d.get("ignorar_em", [])] for rec, d in m["recursos"].items()}


def _marcas(caminho):
    if not os.path.isfile(caminho):
        return []
    with open(caminho, encoding="utf-8") as f:
        m = json.load(f)
    r = []
    for rec, d in m["recursos"].items():
        r += [(x.lower(), rec, False) for x in d.get("marcas", []) + d.get("arquivos", [])]
        r += [(x.lower(), rec, True) for x in d.get("so_texto", [])]
    return r


def chave_privada(caminho=CHAVE_PRIVADA):
    """Formas da chave privada que não podem aparecer em nenhum arquivo: [semente em hexadecimal, semente crua]."""
    try:
        import chaves
        semente = chaves.ler_semente(caminho)
    except (OSError, ValueError):
        return []
    if len(semente) < 16:
        return []
    import base64
    return [semente.hex().encode(), semente.hex().upper().encode(), semente, base64.b64encode(semente),
            base64.urlsafe_b64encode(semente), base64.b64encode(semente).rstrip(b"="), base64.b32encode(semente)]


def chaves_privadas(caminhos=(CHAVE_PRIVADA, CHAVE_ATUALIZACOES)):
    """Formas de todas as chaves privadas do projeto que existirem nesta máquina."""
    return [forma for c in caminhos for forma in chave_privada(c)]


def conferir(arquivos, ler, marcas, pessoais, chave=(), ignorar=None):
    """([(arquivo, motivo)] dos problemas, [(arquivo, aviso)]). arquivos: caminhos relativos com '/'; ler(rel) -> bytes.
    ignorar: {recurso: [prefixos]} onde as marcas do recurso não valem."""
    problemas, avisos = [], []
    ignorar = ignorar or {}
    for rel in arquivos:
        baixo = rel.lower()
        if baixo == "extras" or baixo.startswith("extras/"):
            problemas.append((rel, "arquivo da pasta extras"))
            continue
        if os.path.basename(baixo) in ARQUIVOS_PROIBIDOS:
            problemas.append((rel, "arquivo de uma chave privada"))
            continue
        d = ler(rel)
        if len(d) > LIMITE:
            problemas.append((rel, f"acima de 95 MB ({len(d) / 1e6:.0f} MB; o GitHub recusa acima de 100 MB)"))
            continue
        if len(d) > AVISO:
            avisos.append((rel, f"{len(d) / 1e6:.0f} MB (acima de 50 MB; cada versão nova soma isso ao histórico)"))
        dl = d.lower()
        if any(k in d or k in dl for k in chave):
            problemas.append((rel, "contém uma chave privada"))
            continue
        texto = os.path.splitext(baixo)[1] in TEXTO
        nome = os.path.basename(baixo)
        for m, motivo in GENERICAS:
            if m.encode() in dl:
                problemas.append((rel, motivo))
        for rx, motivo in RE_SEGREDOS:
            if rx.search(d):
                problemas.append((rel, motivo))
        for t in pessoais:
            if t.encode("utf-8") in dl or t.encode("utf-16-le") in dl or t in baixo:
                problemas.append((rel, "dado pessoal da máquina (usuário do Windows ou identidade do git)"))
                break
        for m, rec, so_texto in marcas:
            if so_texto and not texto:
                continue
            if any(baixo.startswith(p) for p in ignorar.get(rec, ())):
                continue
            if m == nome or m in baixo or m.encode("utf-8") in dl or (not texto and m.encode("utf-16-le") in dl):
                problemas.append((rel, f"marca proibida '{m}' ({rec})"))
                break
    return problemas, avisos


def simples(texto):
    """Minúsculas e sem acento, para comparar termos."""
    return "".join(c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c))


def conferir_mensagem(texto, marcas, pessoais):
    """[(termo, motivo)] da mensagem de um commit (as linhas de comentário do git, com '#', ficam de fora)."""
    t = simples("\n".join(l for l in texto.splitlines() if not l.startswith("#")))
    problemas = [(termo, "descreve a mudança como correção de falha de segurança") for termo in TERMOS_MENSAGEM
                 if simples(termo) in t]
    problemas += [(m, f"marca proibida ({rec})") for m, rec, _so_texto in marcas if simples(m) in t]
    problemas += [(x, "dado pessoal da máquina") for x in pessoais if simples(x) in t]
    return problemas


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tudo", action="store_true")
    ap.add_argument("--mensagem", metavar="ARQ", help="confere a mensagem de um commit (hook commit-msg)")
    ap.add_argument("arquivos", nargs="*")
    a = ap.parse_args(argv)
    if a.mensagem:
        with open(a.mensagem, encoding="utf-8", errors="replace") as f:
            problemas = conferir_mensagem(f.read(), marcas_proibidas(), termos_pessoais())
        if problemas:
            print("Mensagem do commit recusada:")
            for termo, motivo in problemas:
                print(f"  '{termo}': {motivo}")
            print("Reescreva dizendo o que passa a funcionar (ex.: \"Aviso de versão conferido por assinatura\").")
            return 1
        return 0
    if a.arquivos:
        arquivos = [os.path.relpath(os.path.abspath(x), RAIZ).replace(os.sep, "/") for x in a.arquivos]

        def ler(rel):
            with open(os.path.join(RAIZ, rel), "rb") as f:
                return f.read()
    elif a.tudo:
        arquivos = sorted(set(git("ls-files", "-z").split("\0")) - {""})

        def ler(rel):
            p = os.path.join(RAIZ, rel)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    return f.read()
            return git("show", f":{rel}", binario=True)
    else:
        arquivos = [x for x in git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0") if x]

        def ler(rel):
            return git("show", f":{rel}", binario=True)
    marcas = marcas_proibidas()
    problemas, avisos = conferir(arquivos, ler, marcas, termos_pessoais(), chaves_privadas(), ignorar_em())
    if not marcas:
        print("aviso: sem extras/marcas.json: só as marcas genéricas foram procuradas")
    for rel, txt in avisos:
        print(f"aviso: {rel}: {txt}")
    if problemas:
        print(f"{len(problemas)} problema(s); nada deve ser enviado:")
        for rel, motivo in problemas:
            print(f"  {rel}: {motivo}")
        return 1
    print(f"Limpo: {len(arquivos)} arquivo(s) conferido(s).")
    return 0


if __name__ == "__main__":
    import isolado  # lê chaves privadas: só num processo isolado (python -I -S), sem pacotes de terceiros
    if not isolado.isolado():
        sys.exit(isolado.rodar_isolado(__file__, sys.argv[1:]).returncode)
    sys.exit(main())
