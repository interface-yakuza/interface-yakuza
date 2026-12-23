"""Vigia do que está publicado: compara o que está no ar com o que foi revisado e montado neste PC.

    python -m codigo.publicacao.publicar vigiar

Só lê, sem login: a API pública do GitHub (poucas consultas por rodada, abaixo do limite de 60 por hora), o site no
GitHub Pages, os arquivos das releases e `git ls-remote` pelo endereço https público. Nada é enviado.

Uma linha por item, com a situação:
- ok;
- DIVERGE: o que está no ar não é o que foi revisado ou montado aqui;
- não conferido: rede, limite da API ou registro local que falta;
- lembrete: não muda o resultado (envio pendente, configuração pública a endurecer).
Código de saída: 0 tudo certo, 1 alguma divergência, 2 algo não conferido. O último resultado fica em
saida\\vigia\\ultimo.json.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

import projeto as PJ  # noqa: E402
import atualizacao as AT  # noqa: E402
import ed25519 as ED  # noqa: E402

ORG, REPO, REPO_SITE = "interface-yakuza", "interface-yakuza", "interface-yakuza.github.io"
API = "https://api.github.com/"
SITE = f"https://{REPO_SITE}/"
RELEASES = f"https://github.com/{ORG}/{REPO}/releases/download/"
REPOSITORIO = f"https://github.com/{ORG}/{REPO}"
URL_CODIGO = f"https://github.com/{ORG}/{REPO}.git"
URL_SITE = f"https://github.com/{ORG}/{REPO_SITE}.git"
DOMINIOS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
RAIZ = PJ.RAIZ
SITE_GITHUB = os.path.join(os.path.dirname(PJ.SAIDA_PAGINA), "site-github")
REVISOES = PJ.REVISOES
DISTRIBUICAO = PJ.DIST_PUBLICA
CONTEUDO = os.path.join(PJ.CONTEUDO_SITE, "conteudo.json")
SAIDA_VIGIA = os.path.join(PJ.SAIDA, "vigia")
CHAVE_PUBLICA = AT.CHAVE_PUBLICA
FONTE_DESDE = "v1.2.2"  # tag no commit da revisão e release imutável a partir desta
AVULSOS_DESDE = "v1.3.0-beta2"  # a release leva junto os arquivos avulsos
AVULSOS_DA_VERSAO = ("interfaces.pck", "surfaces.pck", "gfx.pck", "trees.pck")
PACOTES = ("surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck", "elements.data")
UA = "yakuza-vigia"
TEMPO = 20
LIMITE_API = 4 * 2**20
LIMITE_SITE = 16 * 2**20


class NaoConferido(Exception):
    pass


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def permitido(url):
    """Redirecionamento de download só para os domínios do GitHub, em https (a mesma lista do Configurador)."""
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and (u.hostname or "").lower() in DOMINIOS


def baixar(url, limite, seguir=False, aceita="*/*", ausente_ok=False):
    """Bytes de url (até limite). seguir: segue redirecionamentos só para domínios permitidos. ausente_ok: 404 dá None."""
    abridor = urllib.request.build_opener(_SemRedirecionar)
    for _salto in range(6):
        pedido = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": aceita,
                                                      "X-GitHub-Api-Version": "2022-11-28"})
        try:
            with abridor.open(pedido, timeout=TEMPO) as r:
                dados = r.read(limite + 1)
            if len(dados) > limite:
                raise NaoConferido(f"{url}: resposta grande demais")
            return dados
        except urllib.error.HTTPError as ex:
            if ex.code in (301, 302, 303, 307, 308) and seguir:
                destino = urllib.parse.urljoin(url, ex.headers.get("Location") or "")
                if not permitido(destino):
                    raise NaoConferido(f"redirecionado para fora do GitHub ({urllib.parse.urlsplit(destino).hostname})")
                url = destino
                continue
            if ex.code == 404 and ausente_ok:
                return None
            if ex.code in (403, 429) and ex.headers.get("X-RateLimit-Remaining") == "0":
                raise NaoConferido("limite de consultas da API do GitHub; tente daqui a uma hora")
            raise NaoConferido(f"{url}: HTTP {ex.code}")
        except (urllib.error.URLError, OSError) as ex:
            raise NaoConferido(f"sem resposta de {urllib.parse.urlsplit(url).hostname} ({getattr(ex, 'reason', ex)})")
    raise NaoConferido(f"{url}: redirecionamentos demais")


def api(caminho):
    try:
        return json.loads(baixar(API + caminho, LIMITE_API, aceita="application/vnd.github+json"))
    except ValueError:
        raise NaoConferido(f"resposta ilegível da API ({caminho})")


def git(*args, cwd=None, binario=False):
    """Saída do git, ou None se ele falhar. Nunca pede senha."""
    try:
        r = subprocess.run(["git", *args], cwd=cwd or RAIZ, capture_output=True, timeout=60,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None
    return r.stdout if binario else r.stdout.decode("utf-8", "replace").strip()


def ls_remote(url, *refs, opcoes=()):
    saida = git("ls-remote", *opcoes, url, *refs)
    if saida is None:
        raise NaoConferido(f"git ls-remote sem resposta ({url})")
    refs_ = {}
    for linha in saida.splitlines():
        sha, _, ref = linha.partition("\t")
        refs_[ref] = sha
    return refs_


def ler_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def revisao(tag):
    p = os.path.join(REVISOES, f"{tag}.json")
    if not os.path.isfile(p):
        return None
    try:
        return ler_json(p)
    except ValueError:
        return None


def desde(tag, versao):
    """tag é desta versão em diante (formato inválido: não)."""
    return AT.versao_partes(tag) is not None and not AT.maior(versao, tag)


def digest(asset):
    d = asset.get("digest") or ""
    return d[7:] if d.startswith("sha256:") and re.fullmatch(r"[0-9a-f]{64}", d[7:]) else None


class Vigia:
    def __init__(self):
        self.itens = []
        self.releases = None  # {tag: release} quando a API respondeu

    def item(self, situacao, area, nome, detalhe=""):
        self.itens.append({"situacao": situacao, "area": area, "item": nome, "detalhe": detalhe})

    def ok(self, area, nome, detalhe=""):
        self.item("ok", area, nome, detalhe)

    def diverge(self, area, nome, detalhe):
        self.item("DIVERGE", area, nome, detalhe)

    def nao(self, area, nome, detalhe):
        self.item("não conferido", area, nome, detalhe)

    def lembrete(self, area, nome, detalhe):
        self.item("lembrete", area, nome, detalhe)

    def codigo(self):
        s = {i["situacao"] for i in self.itens}
        return 1 if "DIVERGE" in s else 2 if "não conferido" in s else 0

    # ---------------------------------------------------------------- releases

    def conferir_releases(self):
        try:
            lista = api(f"repos/{ORG}/{REPO}/releases?per_page=100")
        except NaoConferido as ex:
            self.nao("releases", "lista de releases", str(ex))
            return
        if not isinstance(lista, list):
            self.nao("releases", "lista de releases", "resposta inesperada da API")
            return
        self.releases = {r.get("tag_name"): r for r in lista if isinstance(r, dict)}
        if not lista:
            self.ok("releases", "lista de releases", "nenhuma release")
        for tag, rel in sorted(self.releases.items(), key=lambda kv: AT.versao_partes(kv[0] or "") or (0,)):
            try:
                self.conferir_release(tag, rel)
            except NaoConferido as ex:
                self.nao("releases", f"release {tag}", str(ex))

    def conferir_release(self, tag, rel):
        nome = f"release {tag}"
        assets = {a.get("name"): a for a in rel.get("assets") or [] if isinstance(a, dict)}
        r = revisao(tag)
        if not r or r.get("aprovado") is not True or r.get("versao") != tag:
            self.diverge("releases", nome, "release sem revisão de segurança aprovada neste PC")
            return
        if r.get("tipo") == "avulsos":
            if desde(tag, "v1.3.0-beta"):
                self.diverge("releases", nome, "esta versão exige o instalador")
                return
            esperados = self.conferir_avulsos(tag, nome, assets, r.get("arquivos") or {})
            self.conferir_extras(tag, nome, rel, assets, esperados)
            return
        esperados = set()
        exe = f"Instalador-Yakuza-{tag}.exe"
        esperados.add(exe)
        if exe not in assets:
            self.diverge("releases", f"{nome}: {exe}", "o instalador não está na release")
        elif digest(assets[exe]) is None:
            self.nao("releases", f"{nome}: {exe}", "a API não informou o SHA-256")
        elif digest(assets[exe]) != r.get("sha256"):
            self.diverge("releases", f"{nome}: {exe}", "SHA-256 diferente do aprovado na revisão")
        else:
            self.ok("releases", f"{nome}: {exe}", "SHA-256 igual ao da revisão")
        esperados |= self.conferir_manifesto(tag, nome, assets)
        if not desde(tag, "v1.3.0-beta"):
            esperados |= self.conferir_pacotes(tag, nome, assets)
        elif desde(tag, AVULSOS_DESDE):  # só os avulsos; outro pacote na release é arquivo a mais
            esperados |= self.conferir_pacotes(tag, nome, {n: a for n, a in assets.items() if n in AVULSOS_DA_VERSAO})
            faltam = [n for n in AVULSOS_DA_VERSAO if n not in assets]
            if faltam:
                self.diverge("releases", f"{nome}: avulsos", "faltam na release: " + ", ".join(faltam))
        self.conferir_extras(tag, nome, rel, assets, esperados)

    def conferir_avulsos(self, tag, nome, assets, aprovados):
        """Release só de arquivos avulsos: exatamente os aprovados, cada um com o SHA-256 do registro."""
        problemas = []
        for n, sha in sorted(aprovados.items()):
            if n not in assets:
                problemas.append(f"{n} não está na release")
            elif digest(assets[n]) is None:
                raise NaoConferido(f"a API não informou o SHA-256 de {n}")
            elif digest(assets[n]) != sha:
                problemas.append(f"{n} com SHA-256 diferente do aprovado")
        if problemas or not aprovados:
            self.diverge("releases", f"{nome}: aprovados", "; ".join(problemas) or "registro sem arquivos")
        else:
            self.ok("releases", f"{nome}: aprovados", ", ".join(sorted(aprovados)) + " iguais à aprovação")
        return set(aprovados)

    def conferir_extras(self, tag, nome, rel, assets, esperados):
        extras = sorted(set(assets) - esperados)
        if extras:
            self.diverge("releases", f"{nome}: arquivos", "arquivo a mais: " + ", ".join(extras))
        else:
            self.ok("releases", f"{nome}: arquivos", "nenhum arquivo a mais")
        if desde(tag, FONTE_DESDE):
            if rel.get("immutable") is True:
                self.ok("releases", f"{nome}: imutável", "release imutável")
            else:
                self.diverge("releases", f"{nome}: imutável", "a release não está imutável")

    def conferir_manifesto(self, tag, nome, assets):
        if AT.maior("v1.2.0", tag):  # antes da v1.2.0 não havia atualização automática
            return set()
        esperados = {AT.MANIFESTO, AT.ASSINATURA}
        if AT.MANIFESTO not in assets or AT.ASSINATURA not in assets:
            self.diverge("releases", f"{nome}: manifesto", "falta o manifesto de atualização ou a assinatura")
            return esperados
        bruto = baixar(assets[AT.MANIFESTO]["browser_download_url"], AT.LIMITE_MANIFESTO, seguir=True)
        sig = baixar(assets[AT.ASSINATURA]["browser_download_url"], 64, seguir=True)
        with open(CHAVE_PUBLICA, encoding="ascii") as f:
            pub = bytes.fromhex(f.read().split()[0])
        if len(sig) != 64 or not ED.verificar(pub, bruto, sig):
            self.diverge("releases", f"{nome}: manifesto", "assinatura do manifesto não confere com a chave do programa")
            return esperados
        try:
            m = AT.validar(bruto)
        except AT.ErroMotor as ex:
            self.diverge("releases", f"{nome}: manifesto", f"manifesto inválido ({ex.mensagem})")
            return esperados
        if m["versao"] != tag:
            self.diverge("releases", f"{nome}: manifesto", f"manifesto de outra versão ({m['versao']})")
            return esperados
        r = revisao(tag) or {}
        problemas = []
        for parte, p in sorted(m["partes"].items()):
            esperados.add(parte)
            a = assets.get(parte)
            if a is None:
                problemas.append(f"{parte} falta")
            elif digest(a) is None:
                raise NaoConferido(f"a API não informou o SHA-256 de {parte}")
            elif digest(a) != p["sha256"] or a.get("size") != p["tamanho"]:
                problemas.append(f"{parte} difere do manifesto")
        if problemas:
            self.diverge("releases", f"{nome}: partes", "; ".join(problemas))
        else:
            self.ok("releases", f"{nome}: manifesto e partes",
                    "assinatura conferida e cada parte com o SHA-256 do manifesto" + ("" if r else ""))
        return esperados

    def conferir_pacotes(self, tag, nome, assets):
        """Arquivos avulsos (.pck) da release, contra o registro da versão publicada neste PC."""
        avulsos = sorted(n for n in assets if n in PACOTES)
        if not avulsos:
            return set()
        reg = os.path.join(DISTRIBUICAO, tag, "versao.json")
        if not os.path.isfile(reg):
            self.nao("releases", f"{nome}: avulsos", f"falta o registro local da versão ({reg})")
            return set(avulsos)
        pacotes = ler_json(reg).get("pacotes") or {}
        problemas = []
        for n in avulsos:
            esperado = (pacotes.get(n) or {}).get("sha256")
            if esperado is None:
                problemas.append(f"{n} não está no registro da versão")
            elif digest(assets[n]) is None:
                raise NaoConferido(f"a API não informou o SHA-256 de {n}")
            elif digest(assets[n]) != esperado:
                problemas.append(f"{n} com SHA-256 diferente do registro")
        if problemas:
            self.diverge("releases", f"{nome}: avulsos", "; ".join(problemas))
        else:
            self.ok("releases", f"{nome}: avulsos", ", ".join(avulsos) + " iguais ao registro")
        return set(avulsos)

    # ---------------------------------------------------------------- tags

    def conferir_tags(self):
        try:
            refs = ls_remote(URL_CODIGO, opcoes=("--tags",))
        except NaoConferido as ex:
            self.nao("tags", "tags do repositório", str(ex))
            return
        tags = {}
        for ref, sha in refs.items():
            if not ref.startswith("refs/tags/"):
                continue
            t = ref[len("refs/tags/"):]
            if t.endswith("^{}"):
                tags[t[:-3]] = sha  # anotada: o commit para onde aponta
            else:
                tags.setdefault(t, sha)
        if not tags:
            self.ok("tags", "tags do repositório", "nenhuma tag")
        for t, sha in sorted(tags.items()):
            r = revisao(t)
            if not r or r.get("aprovado") is not True:
                self.diverge("tags", f"tag {t}", "tag sem revisão de segurança aprovada neste PC")
            elif desde(t, FONTE_DESDE):
                if r.get("commit") == sha:
                    self.ok("tags", f"tag {t}", "no commit da montagem revisada")
                else:
                    self.diverge("tags", f"tag {t}", f"aponta para {sha[:12]}, e a revisão é do commit "
                                                     f"{str(r.get('commit'))[:12]}")
            elif git("cat-file", "-e", f"{sha}^{{commit}}") is not None:
                self.ok("tags", f"tag {t}", "commit conhecido no histórico deste clone")
            else:
                self.diverge("tags", f"tag {t}", f"aponta para um commit que não está neste clone ({sha[:12]})")

    # ---------------------------------------------------------------- site

    def conferir_site(self):
        if not os.path.isdir(os.path.join(SITE_GITHUB, ".git")):
            self.nao("site", "site", f"falta o clone do site ({SITE_GITHUB})")
            return
        nomes = (git("ls-tree", "-r", "--name-only", "HEAD", cwd=SITE_GITHUB) or "").splitlines()
        if not nomes:
            self.nao("site", "site", "clone do site sem commit")
            return
        diferentes, faltando = [], []
        for n in nomes:
            if n == ".nojekyll":
                continue
            local = git("show", f"HEAD:{n}", cwd=SITE_GITHUB, binario=True)
            try:
                no_ar = baixar(SITE + urllib.parse.quote(n), LIMITE_SITE, ausente_ok=True)
            except NaoConferido as ex:
                self.nao("site", "arquivos do site", str(ex))
                return
            if no_ar is None:
                faltando.append(n)
            elif no_ar != local:
                diferentes.append(n)
        if diferentes or faltando:
            self.diverge("site", "arquivos do site", "; ".join(
                ([("diferentes do clone: " + ", ".join(diferentes))] if diferentes else [])
                + ([("fora do ar: " + ", ".join(faltando))] if faltando else [])))
        else:
            self.ok("site", "arquivos do site", f"{len(nomes) - ('.nojekyll' in nomes)} arquivos iguais ao clone")
        self.conferir_aviso(nomes)
        if "index.html" in nomes:
            self.conferir_links(git("show", "HEAD:index.html", cwd=SITE_GITHUB, binario=True) or b"", "no clone")
            try:
                no_ar = baixar(SITE + "index.html", LIMITE_SITE)
                if no_ar != git("show", "HEAD:index.html", cwd=SITE_GITHUB, binario=True):
                    self.conferir_links(no_ar, "no ar")
            except NaoConferido:
                pass

    def conferir_aviso(self, nomes):
        if "instalador.json" not in nomes:
            return
        try:
            dados = baixar(SITE + "instalador.json", AT.LIMITE_AVISO, ausente_ok=True)
            sig = baixar(SITE + "instalador.sig", 64, ausente_ok=True)
        except NaoConferido as ex:
            self.nao("site", "aviso de versão", str(ex))
            return
        if "instalador.sig" not in nomes:
            if sig is not None:
                self.diverge("site", "aviso de versão", "há uma assinatura no ar que não está no clone")
            else:
                self.ok("site", "aviso de versão", "sem assinatura (esperado até o primeiro site assinado)")
            return
        with open(CHAVE_PUBLICA, encoding="ascii") as f:
            pub = bytes.fromhex(f.read().split()[0])
        if dados is None or sig is None or len(sig) != 64 or not ED.verificar(pub, AT.PREFIXO_AVISO + dados, sig):
            self.diverge("site", "aviso de versão", "assinatura do instalador.json ausente ou inválida no ar")
        else:
            self.ok("site", "aviso de versão", "instalador.json assinado com a chave do programa")

    def conferir_links(self, html, onde):
        """Links de download só para as releases oficiais, cada um com o arquivo registrado no conteudo.json e o mesmo
        SHA-256 da release; nenhum endereço externo desconhecido."""
        texto = html.decode("utf-8", "replace")
        enderecos = sorted(set(re.findall(r"""(?:href|src|action|data-[\w-]+)\s*=\s*["']([^"']+)["']""", texto, re.I)))
        try:
            conteudo = ler_json(CONTEUDO)
        except (OSError, ValueError) as ex:
            self.nao("site", f"links do site ({onde})", f"conteudo.json ilegível ({ex})")
            return
        registrados = {}
        for nome_arq, opcoes in (conteudo.get("downloads") or {}).items():
            for o in opcoes:
                if o.get("servico") == "GitHub" and o.get("url"):
                    registrados[o["url"]] = o.get("sha256")
        for o in ((conteudo.get("instalador") or {}).get("links") or []):
            if o.get("servico") == "GitHub" and o.get("url"):
                registrados[o["url"]] = o.get("sha256")
        problemas, nao, conferidos = [], [], 0
        versao = conteudo.get("versao")
        if versao and desde(versao, "v1.3.0-beta"):
            esperado = f"{RELEASES}{versao}/Instalador-Yakuza-{versao}.exe"
            if esperado not in enderecos:
                problemas.append("falta o instalador da versão anunciada")
            permitidos = {esperado}
            if desde(versao, AVULSOS_DESDE):  # os avulsos: desta release ou de uma anterior que os tenha
                for n in AVULSOS_DA_VERSAO:
                    links = {u for u in registrados if u.startswith(RELEASES) and u.endswith("/" + n)
                             and desde(u[len(RELEASES):].split("/")[0], AVULSOS_DESDE)}
                    if not links & set(enderecos):
                        problemas.append(f"falta o {n} da versão anunciada")
                    permitidos |= links
            registrados = {url: sha for url, sha in registrados.items() if url in permitidos}
        for url in enderecos:
            if not re.match(r"(?i)^[a-z][a-z0-9+.-]*:|^//", url):
                continue  # relativo ou âncora: arquivo do próprio site
            if url == REPOSITORIO or url == REPOSITORIO + "/":
                continue
            if not url.startswith(RELEASES):
                problemas.append(f"endereço externo desconhecido: {url}")
                continue
            partes = url[len(RELEASES):].split("/")
            if len(partes) != 2 or url not in registrados:
                problemas.append(f"download que não está no conteudo.json: {url}")
                continue
            tag, nome_arq = partes
            if self.releases is None:
                nao.append(url)
                continue
            a = {x.get("name"): x for x in (self.releases.get(tag) or {}).get("assets") or []}.get(nome_arq)
            if a is None:
                problemas.append(f"download para arquivo que não está na release: {url}")
            elif digest(a) is None:
                nao.append(url)
            elif digest(a) != registrados[url]:
                problemas.append(f"download com SHA-256 diferente do registrado: {url}")
            else:
                conferidos += 1
        if problemas:
            self.diverge("site", f"links do site ({onde})", "; ".join(problemas))
        elif nao:
            self.nao("site", f"links do site ({onde})", "releases não consultadas: " + ", ".join(nao))
        else:
            self.ok("site", f"links do site ({onde})", f"{conferidos} downloads das releases oficiais, com o SHA-256 "
                                                       "registrado")

    # ---------------------------------------------------------------- branches e configurações

    def conferir_branches(self):
        for nome, url, clone in (("código", URL_CODIGO, RAIZ), ("site", URL_SITE, SITE_GITHUB)):
            try:
                remoto = ls_remote(url, "refs/heads/main").get("refs/heads/main")
            except NaoConferido as ex:
                self.nao("branches", f"main ({nome})", str(ex))
                continue
            local = git("rev-parse", "refs/heads/main", cwd=clone)
            if not remoto:
                self.diverge("branches", f"main ({nome})", "a main não existe no GitHub")
            elif local is None:
                self.nao("branches", f"main ({nome})", f"clone sem a main ({clone})")
            elif remoto == local:
                self.ok("branches", f"main ({nome})", f"igual ao clone ({local[:12]})")
            elif git("cat-file", "-e", f"{remoto}^{{commit}}", cwd=clone) is not None \
                    and git("merge-base", "--is-ancestor", remoto, local, cwd=clone) is not None:
                n = git("rev-list", "--count", f"{remoto}..{local}", cwd=clone)
                self.lembrete("branches", f"main ({nome})", f"envio pendente: o clone tem {n} commit(s) a mais")
            else:
                self.diverge("branches", f"main ({nome})", f"commit no GitHub que não saiu deste clone ({remoto[:12]})")

    def conferir_configuracoes(self):
        try:
            for nome, repo in (("código", REPO), ("site", REPO_SITE)):
                tipos = {r.get("type") for r in api(f"repos/{ORG}/{repo}/rules/branches/main") if isinstance(r, dict)}
                if {"deletion", "non_fast_forward"} <= tipos:
                    self.ok("configurações", f"main do {nome}", "regra ativa: sem apagar e sem force push")
                else:
                    self.lembrete("configurações", f"main do {nome}", "sem a regra ativa que impede apagar e force push "
                                                                      "(roteiro da conta)")
            tags = []
            for r in api(f"repos/{ORG}/{REPO}/rulesets"):
                if isinstance(r, dict) and r.get("target") == "tag" and r.get("enforcement") == "active":
                    d = api(f"repos/{ORG}/{REPO}/rulesets/{int(r['id'])}")
                    incluidas = ((d.get("conditions") or {}).get("ref_name") or {}).get("include") or []
                    tipos = {x.get("type") for x in d.get("rules") or [] if isinstance(x, dict)}
                    if any(i in ("refs/tags/v*", "~ALL") for i in incluidas) and {"deletion", "update"} <= tipos:
                        tags.append(d.get("name"))
            if tags:
                self.ok("configurações", "tags v*", f"regra ativa: sem apagar e sem mover ({', '.join(tags)})")
            else:
                self.lembrete("configurações", "tags v*", "sem regra ativa que impede apagar e mover as tags v* (confira "
                                                          "se o Enforcement status está Active)")
            s = api(f"repos/{ORG}/{REPO_SITE}")
            ligados = [n for n in ("has_wiki", "has_issues", "has_projects") if s.get(n)]
            if ligados:
                self.lembrete("configurações", "repositório do site", "ainda ligado: " + ", ".join(ligados))
            else:
                self.ok("configurações", "repositório do site", "wiki, issues e projects desligados")
        except NaoConferido as ex:
            self.lembrete("configurações", "configurações públicas", f"não consultadas ({ex})")

    def rodar(self):
        self.conferir_releases()
        self.conferir_tags()
        self.conferir_site()
        self.conferir_branches()
        self.conferir_configuracoes()
        return self.codigo()


def gravar(v, destino=None):
    destino = destino or SAIDA_VIGIA
    os.makedirs(destino, exist_ok=True)
    d = {"quando": datetime.datetime.now().isoformat(timespec="seconds"), "codigo": v.codigo(), "itens": v.itens}
    tmp = os.path.join(destino, "ultimo.json.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(destino, "ultimo.json"))
    return d


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    v = Vigia()
    codigo = v.rodar()
    for i in v.itens:
        print(f"[{i['situacao']}] {i['area']}: {i['item']}" + (f" — {i['detalhe']}" if i["detalhe"] else ""))
    resumo = {s: sum(1 for i in v.itens if i["situacao"] == s) for s in ("ok", "DIVERGE", "não conferido", "lembrete")}
    print("\nResumo: " + ", ".join(f"{n} {s}" for s, n in resumo.items() if n))
    print({0: "Tudo certo: o que está no ar é o que foi revisado e montado aqui.",
           1: "DIVERGÊNCIA: veja os itens acima e o plano de resposta (conta invadida ou site alterado).",
           2: "Algo não pôde ser conferido (rede ou limite da API): rode de novo mais tarde."}[codigo])
    gravar(v)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
