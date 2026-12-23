"""Monta o pacote público e o site da Interface Yakuza.

    python -m codigo.site.pagina pacote   confere os .pck da versão (arquivos individuais, sem zip) e gera pacote\\pacote.json
    python -m codigo.site.pagina site     gera site\\ a partir de modelo.html, conteudo.json e pacote.json
    python -m codigo.site.pagina tudo     os dois, nessa ordem

O instalador.json (arquivo de versão lido pelo Configurador) sai com o instalador.sig, assinado com a chave das
atualizações no processo isolado de codigo\\publicacao\\assinar.py. Sem a chave, a montagem para: sem assinatura, os programas
publicados ignorariam o aviso.

A versão anunciada é definida só em conteudo.json ("versao").
"""
import argparse
import hashlib
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageFilter

BASE = Path(__file__).resolve().parent
import projeto as PJ  # noqa: E402
RAIZ = Path(PJ.RAIZ)
CONTEUDO = Path(PJ.CONTEUDO_SITE)  # textos, fonte e prints da página (o modelo, o estilo e o script ficam ao lado)
from publicar import AVULSOS_DA_VERSAO, leva_avulsos, somente_instalador  # noqa: E402
import assinar as AS  # noqa: E402
DISTRIBUICAO = Path(PJ.DIST_PUBLICA)
CHAVE_ATUALIZACOES_PUB = Path(PJ.MOTOR) / "chave_atualizacoes.pub"
ARTE = Path(PJ.ARTE) / "aprovada"
LOGO = Path(PJ.LOGO) / "24_oni_original.png"
PACOTE = Path(PJ.SAIDA_PAGINA) / "pacote"
SITE = Path(PJ.SAIDA_PAGINA) / "site"
INSTALADOR_SAIDA = Path(PJ.SAIDA_INSTALADOR)  # relatório da montagem e pacote\ (opções e prévias do Configurador)
# Downloads pelas Releases do GitHub: a partir da v1.2.0, só esta opção
RELEASES = "https://github.com/interface-yakuza/interface-yakuza/releases/download/"
REPOSITORIO = "https://github.com/interface-yakuza/interface-yakuza"
GITHUB = "GitHub"
SO_GITHUB_DESDE = (1, 2, 0)

# Lista permitida: os 4 .pck e, desde a v1.0.0, o elements.data público (skins_armas_public.json, sem o anel),
# registrado em versao.json -> skins_publicas. Qualquer outro arquivo da versão (versao.json...) fica de fora.
ARQUIVOS_PUBLICOS = ("surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck")
ARQUIVO_SKINS = "elements.data"
LIMITE_ARQUIVO = 4_000_000_000  # por arquivo
# a partir da v1.2.0, as skins ficam só no instalador: o elements.data público não é oferecido, mesmo que a pasta da
# versão o tenha
PRIMEIRA_SEM_SKINS = (1, 2, 0)


def arquivos_publicos(versao):
    """Os pacotes que a página oferece: os 4; desde a v1.3.0-beta2, os avulsos da release."""
    return tuple(n for n in ARQUIVOS_PUBLICOS if n in AVULSOS_DA_VERSAO) if leva_avulsos(versao) else ARQUIVOS_PUBLICOS


def sem_avulsos(versao):
    """A versão sai só pelo instalador (v1.3.0-beta): a página não oferece arquivo avulso nenhum."""
    return somente_instalador(versao) and not leva_avulsos(versao)


def chave_versao(versao):
    """(números, 0 se tem rótulo como -beta, senão 1), ou None fora do formato vX.Y.Z: a beta vem antes da final."""
    m = re.match(r"v(\d+)\.(\d+)\.(\d+)(-.+)?$", versao)
    return (tuple(int(x) for x in m.groups()[:3]), 0 if m.group(4) else 1) if m else None


def oferece_elements(versao):
    """A página oferece o elements.data público da versão? Só até a v1.1.0 (fora do formato: como antes)."""
    chave = chave_versao(versao)
    return chave is None or chave < (PRIMEIRA_SEM_SKINS, 0)
# sempre fora da página: extensões, nomes internos dos anéis, caminhos locais e as marcas dos recursos extras
# (extras\marcas.json, quando a pasta extras está no disco)
MARCAS_PROIBIDAS = os.path.join(PJ.EXTRAS, "marcas.json")


def _marcas_proibidas(caminho=MARCAS_PROIBIDAS):
    if not os.path.isfile(caminho):
        return ()
    with open(caminho, encoding="utf-8") as f:
        rec = json.load(f)["recursos"].values()
    return tuple(sorted({m.lower() for r in rec for m in r.get("marcas", []) + r.get("so_texto", [])}))


TERMOS_EXTRAS = ("yakuza_alcance", "shaders.pck", ".yakext", "importar extensão", "c:\\", "c:/") + _marcas_proibidas()
# os anéis das torres só podem ser citados como recurso do instalador (desde a v1.2.0)
TERMOS_SEM_INSTALADOR = ("torre", "alcance")
TERMOS_PROIBIDOS = TERMOS_SEM_INSTALADOR + TERMOS_EXTRAS
EXTENSOES_TEXTO = {".html", ".css", ".js", ".json", ".xml"}


class ErroMontagem(Exception):
    pass


def sha256_arquivo(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while bloco := f.read(1024 * 1024):
            h.update(bloco)
    return h.hexdigest()


# ---------------------------------------------------------------- pacote público

def ler_versao(distribuicao, versao):
    """versao.json de uma versão publicada, ou None se ela não existir."""
    arquivo = Path(distribuicao) / versao / "versao.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.is_file() else None


def gerar_pacote(versao, distribuicao=DISTRIBUICAO, destino=PACOTE, limite=LIMITE_ARQUIVO, anunciadas=()):
    """Confere os .pck públicos da versão (arquivos individuais, sem zip) e grava pacote.json para a página.

    anunciadas: versões do changelog, da mais nova para a mais antiga. A anterior à anunciada define o que
    "mudou nesta versão"; atualiza_de lista as versões anunciadas em que os arquivos que não mudaram são iguais.
    """
    pasta = Path(distribuicao) / versao
    meta = ler_versao(distribuicao, versao)
    if meta is None:
        raise ErroMontagem(f"A versão {versao} não existe em distribuicao.")

    print(f"Conferindo os arquivos da {versao}...")
    arquivos = {}
    publicos = arquivos_publicos(versao)
    for nome in publicos:
        caminho = pasta / nome
        esperado = meta.get("pacotes", {}).get(nome)
        if not caminho.is_file() or not esperado:
            raise ErroMontagem(f"{nome} não está na {versao}.")
        tamanho = caminho.stat().st_size
        sha = sha256_arquivo(caminho)
        if sha != esperado["sha256"] or tamanho != esperado["tamanho"]:
            raise ErroMontagem(f"{nome} da {versao} não confere com o versao.json. Nada foi gravado.")
        if tamanho > limite:
            raise ErroMontagem(f"{nome} tem {tamanho:,} bytes e passa do limite de {limite:,}. Nada foi gravado.")
        arquivos[nome] = {"tamanho": tamanho, "sha256": sha}
    skins = meta.get("skins_publicas") if oferece_elements(versao) else None
    if skins:  # elements.data público (até a v1.1.0): conferido pelo registro skins_publicas
        caminho = pasta / ARQUIVO_SKINS
        if not caminho.is_file():
            raise ErroMontagem(f"{ARQUIVO_SKINS} público não está na {versao}.")
        tamanho, sha = caminho.stat().st_size, sha256_arquivo(caminho)
        if sha != skins["sha256"] or tamanho != skins["tamanho"]:
            raise ErroMontagem(f"{ARQUIVO_SKINS} da {versao} não confere com o versao.json. Nada foi gravado.")
        if tamanho > limite:
            raise ErroMontagem(f"{ARQUIVO_SKINS} passa do limite de {limite:,} bytes. Nada foi gravado.")
        arquivos[ARQUIVO_SKINS] = {"tamanho": tamanho, "sha256": sha}

    anunciadas = list(anunciadas)
    anterior = None
    if versao in anunciadas and anunciadas.index(versao) + 1 < len(anunciadas):
        anterior = anunciadas[anunciadas.index(versao) + 1]
    meta_anterior = ler_versao(distribuicao, anterior) if anterior else None
    if anterior and meta_anterior is None:
        print(f"  aviso: a versão anterior {anterior} não existe em distribuicao; todos os arquivos contam como alterados")
        anterior = None
    for nome, dados in arquivos.items():
        if nome == ARQUIVO_SKINS:
            antes = ((meta_anterior or {}).get("skins_publicas") or {}).get("sha256")
        else:
            antes = (meta_anterior or {}).get("pacotes", {}).get(nome, {}).get("sha256")
        dados["mudou"] = antes != dados["sha256"]
        # arquivo que não existia na versão anterior: "Novo arquivo" em vez de "Mudou nesta versão"
        dados["novo"] = bool(meta_anterior) and antes is None

    # o elements.data é opcional: não impede que uma versão atualize só com os .pck alterados
    iguais = [n for n in publicos if not arquivos[n]["mudou"]]
    atualiza_de = []
    if anterior and iguais:
        for outra in anunciadas:
            if outra == versao:
                continue
            m = ler_versao(distribuicao, outra)
            if m and all(m.get("pacotes", {}).get(n, {}).get("sha256") == arquivos[n]["sha256"] for n in iguais):
                atualiza_de.append(outra)

    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    dados = {
        "versao": versao,
        "data": meta["data"][:10],
        "sincronizado_em": (meta.get("servidor") or {}).get("sincronizado_em", meta["data"])[:10],
        "anterior": anterior,
        "atualiza_de": atualiza_de,
        "tamanho_total": sum(d["tamanho"] for d in arquivos.values()),
        "arquivos": arquivos,
        # seção de skins do site: só os campos amigáveis (nunca a nota da receita nem o modelo)
        "skins": [{k: d[k] for k in ("alvo", "nome", "tipo", "origem_nome", "subtipo") if d.get(k)}
                  for d in (skins or {}).get("detalhes", [])],
    }
    temporario = destino / "pacote.json.novo"
    temporario.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporario, destino / "pacote.json")
    for nome, d in arquivos.items():
        marca = "novo" if d["novo"] else "mudou" if d["mudou"] else "igual"
        print(f"  ok  {nome:15s} {d['tamanho']:>13,} bytes  {marca:5s}  sha256 {d['sha256']}")
    print(f"Versão anterior anunciada: {anterior or '(nenhuma)'}")
    print(f"Podem atualizar só com os alterados: {', '.join(atualiza_de) or '(nenhuma)'}")
    return dados


# ---------------------------------------------------------------- imagens

def carregar_logo():
    """Logo oni sem o fundo xadrez: apaga os tons claros e neutros ligados à borda da imagem.

    Branco e cinza do rosto ficam, porque o contorno preto os separa do fundo.
    """
    imagem = Image.open(LOGO).convert("RGB")
    largura, altura = imagem.size
    pixels = imagem.load()

    def eh_fundo(x, y):
        r, g, b = pixels[x, y]
        return min(r, g, b) > 150 and max(r, g, b) - min(r, g, b) < 40

    mascara = Image.new("L", imagem.size, 255)
    alpha = mascara.load()
    pilha = [(x, y) for x in range(largura) for y in (0, altura - 1)]
    pilha += [(x, y) for y in range(altura) for x in (0, largura - 1)]
    while pilha:
        x, y = pilha.pop()
        if 0 <= x < largura and 0 <= y < altura and alpha[x, y] and eh_fundo(x, y):
            alpha[x, y] = 0
            pilha += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]

    # Encolhe a máscara para não sobrar halo claro do xadrez em volta do contorno.
    mascara = mascara.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
    imagem.putalpha(mascara)
    return imagem.crop(mascara.point(lambda v: 255 if v > 16 else 0).getbbox())


def salvar_webp(imagem, destino, largura=None, qualidade=82):
    imagem = imagem.copy()
    if largura and imagem.width > largura:
        imagem = imagem.resize((largura, round(imagem.height * largura / imagem.width)), Image.LANCZOS)
    imagem.save(destino, "WEBP", quality=qualidade, method=6)
    return imagem.size


def gerar_imagens(conteudo, img, recursos=None):
    """recursos: blocos de "O que vem na interface" (padrão: conteudo["features"]); só os que têm arte geram imagem."""
    img.mkdir(parents=True)
    tamanhos = {}

    def arte(nome):
        return Image.open(ARTE / f"{nome}.png")

    # Hero e compartilhamento, sem a faixa preta de baixo. O compartilhamento usa a arte com o título YAKUZA.
    hero = arte(conteudo["arte_hero"]).convert("RGB").crop((0, 0, 1536, 810))
    salvar_webp(hero, img / "hero.webp", qualidade=84)
    salvar_webp(hero, img / "hero-p.webp", largura=800, qualidade=80)
    compartilhar = arte(conteudo["arte_compartilhar"]).convert("RGB").crop((0, 64, 1536, 870))
    compartilhar.resize((1200, 630), Image.LANCZOS).save(img / "compartilhar.jpg", quality=86, optimize=True)

    # Logo do clã: rodapé e topo; o favicon é o mesmo logo em um quadrado transparente.
    logo = carregar_logo()
    tamanhos["logo"] = salvar_webp(logo, img / "logo.webp", qualidade=90)
    icone = logo.copy()
    icone.thumbnail((64, 64), Image.LANCZOS)
    quadrado = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    quadrado.paste(icone, ((64 - icone.width) // 2, (64 - icone.height) // 2), icone)
    quadrado.save(img / "icone.png", optimize=True)

    # Faixas de largura total.
    for nome, recorte in conteudo["bandas"].items():
        imagem = arte(nome).convert("RGB").crop(tuple(recorte))
        tamanhos[f"banda-{nome}"] = salvar_webp(imagem, img / f"banda-{nome}.webp", qualidade=84)
        salvar_webp(imagem, img / f"banda-{nome}-p.webp", largura=800, qualidade=80)

    for bloco in (conteudo["features"] if recursos is None else recursos):
        if "arte" not in bloco:
            continue
        imagem = arte(bloco["arte"]).convert("RGB")
        if "recorte" in bloco:
            imagem = imagem.crop(tuple(bloco["recorte"]))
        tamanhos[f"recurso-{bloco['arte']}"] = salvar_webp(imagem, img / f"recurso-{bloco['arte']}.webp", largura=900)

    return tamanhos


# ---------------------------------------------------------------- renderização

def formatar_gb(bytes_):
    return f"{bytes_ / 1_000_000_000:.2f}".replace(".", ",") + " GB"


def formatar_mb(bytes_):
    valor = bytes_ / 1_000_000
    return (f"{valor:.1f}".replace(".", ",") if valor < 10 else f"{valor:.0f}") + " MB"


def formatar_data(iso):
    ano, mes, dia = iso.split("-")
    return f"{dia}/{mes}/{ano}"


def so_github(versao):
    m = re.match(r"v(\d+)\.(\d+)\.(\d+)", versao or "")
    return bool(m) and tuple(int(x) for x in m.groups()) >= SO_GITHUB_DESDE


def filtrar_servicos(opcoes, versao):
    """A partir da v1.2.0, só a opção das Releases do GitHub (links antigos de Pixeldrain e Mega ficam de fora);
    sem ela, uma opção vazia, que aparece como (em breve)."""
    if not so_github(versao):
        return opcoes
    gh = [o for o in opcoes if o.get("servico") == GITHUB]
    return gh[:1] or [{"servico": GITHUB, "url": "", "sha256": ""}]


def opcoes_do_arquivo(conteudo, nome, esperados=ARQUIVOS_PUBLICOS):
    """Opções de download registradas para um arquivo (até a v1.1.0: Pixeldrain primeiro; desde a v1.2.0: só o
    GitHub). esperados = arquivos públicos da versão (os 4 .pck e, quando houver, o elements.data público)."""
    downloads = conteudo.get("downloads")
    if not isinstance(downloads, dict) or not downloads:
        raise ErroMontagem("Nenhuma opção de download em conteudo.json (downloads, por arquivo).")
    faltam = sorted(set(esperados) - set(downloads))
    if faltam:
        raise ErroMontagem("Os downloads do conteudo.json não têm todos os arquivos públicos: " + ", ".join(faltam))
    opcoes = filtrar_servicos(downloads[nome], conteudo.get("versao"))
    if not opcoes:
        raise ErroMontagem(f"Nenhuma opção de download para {nome} em conteudo.json.")
    return opcoes


def link_valido(opcao, sha256):
    """Um link só vale para o arquivo com o SHA-256 registrado junto dele; o do GitHub, só se for de uma release."""
    if opcao.get("servico") == GITHUB and not str(opcao.get("url", "")).startswith(RELEASES):
        return False
    return str(opcao.get("url", "")).startswith("https://") and opcao.get("sha256") == sha256


def render_orientacao(pacote):
    quais = ("os dois arquivos" if len(pacote["arquivos"]) == 2
             else "os arquivos obrigatórios e os opcionais que quiser")
    partes = [f"<li><strong>Primeira instalação:</strong> baixe {quais}.</li>"]
    if pacote.get("anterior") and not any(d["mudou"] for d in pacote["arquivos"].values()):
        partes.append(f"<li><strong>Já tem a {html.escape(pacote['anterior'])} instalada à mão?</strong> "
                      "Os arquivos são os mesmos: não é preciso baixar nada.</li>")
    elif pacote.get("atualiza_de"):  # só aparece quando alguma versão anunciada pode atualizar com os alterados
        partes.append("<li><strong>Possui as versões anteriores?</strong> "
                      "Baixe só os arquivos marcados com: <em>Mudou nesta versão</em>.</li>")
    return '<ul class="orientacao-download">' + "".join(partes) + "</ul>"


def render_downloads(conteudo, pacote):
    """Um cartão por arquivo: o primeiro serviço é a opção principal, os demais são espelhos. Sem link válido
    (vazio ou registrado para outro SHA-256), a opção aparece como (em breve), sem ser clicável."""
    cartoes = []
    for nome in pacote["arquivos"]:
        opcoes = opcoes_do_arquivo(conteudo, nome, pacote["arquivos"])
        dados = pacote["arquivos"][nome]
        obrigatorio = conteudo["arquivos"][nome]["instalacao"]
        selos = f'<span class="selo-instalacao">{html.escape(obrigatorio)}</span>'
        if dados.get("novo"):
            selos += '<span class="selo-mudou">Novo arquivo</span>'
        elif dados["mudou"]:
            selos += '<span class="selo-mudou">Mudou nesta versão</span>'
        botoes = []
        for posicao, opcao in enumerate(opcoes):
            servico = html.escape(opcao["servico"])
            numero = f" {posicao}" if len(opcoes) > 2 else ""
            rotulo = f"Baixar · {servico}" if posicao == 0 else f"Espelho{numero} · {servico}"
            classe = "botao" if posicao == 0 else "botao botao-linha"
            if link_valido(opcao, dados["sha256"]):
                botoes.append(f'<a class="{classe}" href="{html.escape(opcao["url"], quote=True)}" '
                              f'target="_blank" rel="noopener noreferrer">{rotulo}</a>')
            else:
                botoes.append(f'<span class="{classe} botao-em-breve">{rotulo} <small>(em breve)</small></span>')
        cartoes.append(
            '<article class="arquivo-download">'
            f'<div class="arquivo-cabecalho"><code class="arquivo-nome">{nome}</code>{selos}'
            f'<span class="arquivo-tamanho">{formatar_mb(dados["tamanho"])}</span></div>'
            f'<p class="arquivo-hash">SHA-256 <code class="hash">{dados["sha256"]}</code></p>'
            f'<div class="arquivo-botoes">{"".join(botoes)}</div></article>'
        )
    return "\n".join(f"    {c}" for c in cartoes)


def conferir_downloads_avulsos(conteudo, pacote, inst):
    """Desde a v1.3.0-beta2 a página só é montada com o instalador e os arquivos avulsos aprovados: cada um com link de uma
    release que o tenha, o SHA-256 do pacote e o mesmo conteúdo que a montagem do instalador conferiu."""
    for nome, dados in pacote["arquivos"].items():
        if (inst.get("avulsos") or {}).get(nome) != dados["sha256"]:
            raise ErroMontagem(f"O {nome} da página não é o conferido na montagem do instalador. Monte o instalador de "
                               "novo e rode: python -m codigo.site.pagina pacote")
        opcao = opcoes_do_arquivo(conteudo, nome, pacote["arquivos"])[0]
        url = str(opcao.get("url", ""))
        partes = url[len(RELEASES):].split("/")
        if not link_valido(opcao, dados["sha256"]) or partes[1:] != [nome] or not leva_avulsos(partes[0]):
            raise ErroMontagem(f"Registre o link oficial e o SHA-256 do {nome} aprovado.")


def pendencias_download(conteudo, pacote):
    avisos = []
    for nome in pacote["arquivos"]:
        sha = pacote["arquivos"][nome]["sha256"]
        for opcao in opcoes_do_arquivo(conteudo, nome, pacote["arquivos"]):
            if not opcao.get("url"):
                avisos.append(f'{nome} · {opcao["servico"]} sem link: aparece na página como (em breve)')
            elif opcao.get("sha256") != sha:
                avisos.append(f'{nome} · {opcao["servico"]}: o link é de outra versão do arquivo (SHA-256 diferente); '
                              "envie o arquivo novo e atualize o link")
    return avisos


# ---------------------------------------------------------------- instalador

# limites aceitos pelo Configurador (instalador\\configurador\\Versoes.cs)
LIMITE_NOVIDADES, LIMITE_LINHA, LIMITE_JSON = 5, 120, 64 * 1024
INTRO_MANUAL = "A instalação é só copiar arquivos: sem instalador e sem nenhum <code>.exe</code>."
INTRO_SEM_INSTALADOR = "Com os arquivos avulsos, é só copiar arquivos, sem nenhum <code>.exe</code>."


def conferir_instalador(versao):
    """(problemas, dados) da conferência de publicação (codigo\\publicacao\\publicar.py): arquivo exato e edição pública."""
    import publicar
    try:
        return [], publicar.conferir(versao)
    except publicar.ErroPublicacao as ex:
        return [str(ex)], None


def preparar_instalador(conteudo, conferir=conferir_instalador):
    """None sem instalador configurado; senão, os dados conferidos. Aborta se não puder ser publicado."""
    cfg = conteudo.get("instalador")
    if not cfg:
        return None
    if cfg.get("versao") != conteudo["versao"]:
        raise ErroMontagem(f"O instalador é da {cfg.get('versao')}, e a página anuncia a {conteudo['versao']}.")
    novidades = cfg.get("novidades", [])
    if not isinstance(novidades, list) or len(novidades) > LIMITE_NOVIDADES:
        raise ErroMontagem(f"As novidades do instalador passam de {LIMITE_NOVIDADES} linhas.")
    for n in novidades:
        if not isinstance(n, str) or not n.strip() or len(n) > LIMITE_LINHA or not n.isprintable():
            raise ErroMontagem(f"Novidade do instalador inválida (texto de 1 a {LIMITE_LINHA} letras): {str(n)[:40]!r}")
        if re.search(r"https?:|www\.|[A-Za-z]:[\\/]|[<>]", n):
            raise ErroMontagem(f"As novidades não podem ter links, caminhos ou marcação: {n[:40]!r}")
    if not cfg.get("links"):
        raise ErroMontagem("O instalador não tem opções de download (instalador.links).")
    video = cfg.get("video")
    if video and not re.match(r"https://", video.get("url", "")):
        raise ErroMontagem("O vídeo do instalador precisa de um link https.")
    problemas, dados = conferir(cfg["versao"])
    if problemas:
        raise ErroMontagem("O instalador não pode ser publicado: " + "; ".join(problemas))
    if not cfg.get("passos"):
        raise ErroMontagem("O instalador não tem os passos de instalação da página (instalador.passos).")
    automatica = cfg.get("atualizacao_automatica", True)
    if not isinstance(automatica, bool):
        raise ErroMontagem("instalador.atualizacao_automatica precisa ser true ou false.")
    revogadas = conferir_revogadas(cfg.get("extensoes_revogadas", []))
    return dict(dados, links=filtrar_servicos(cfg["links"], cfg["versao"]), novidades=novidades, video=video,
                problemas=cfg.get("problemas", []), passos=cfg["passos"], atualizacao_automatica=automatica,
                extensoes_revogadas=revogadas)


def suspensao(conteudo):
    """O bloco instalador.suspenso conferido (titulo, texto e itens do aviso), ou None. Suspenso, o instalador continua no
    conteúdo, mas a página é montada sem ele; o instalador.json segue anunciando a versão dele."""
    s = (conteudo.get("instalador") or {}).get("suspenso")
    if s is None:
        return None
    if not isinstance(s, dict) or not all(isinstance(s.get(k), str) and s[k].strip() for k in ("titulo", "texto")) \
            or not isinstance(s.get("itens", []), list):
        raise ErroMontagem("instalador.suspenso precisa de titulo e texto (e, se quiser, a lista itens).")
    return s


def render_suspenso(aviso):
    itens = "".join(f"<li>{i}</li>" for i in aviso.get("itens", []))
    return f"""
  <div class="instalador aviso-suspenso">
    <h3>{html.escape(aviso["titulo"])}</h3>
    <p>{aviso["texto"]}</p>{f"<ol>{itens}</ol>" if itens else ""}
  </div>"""


def conferir_revogadas(lista):
    """Extensões revogadas: SHA-256 do manifesto (64 caracteres hexadecimais minúsculos), até 64."""
    if not isinstance(lista, list) or len(lista) > 64 or not all(
            isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) for x in lista):
        raise ErroMontagem("instalador.extensoes_revogadas precisa ser uma lista de até 64 SHA-256 em hexadecimal "
                           "minúsculo (o identificador que o gerador de extensões mostra).")
    return sorted(set(lista))


def dados_do_instalador(versao, saida=INSTALADOR_SAIDA):
    """Opções públicas e prévias do instalador montado, conferidas pelo SHA-256 com o relatório da montagem.

    Devolve {"opcoes": {nome: [valores] ou None}, "previa": função(nome) -> Path}. Valores None = opção sem lista
    a conferir (liga/desliga). A opção de formato "tela" é um ajuste automático, não um recurso, e fica de fora.
    """
    saida = Path(saida)
    relatorio = saida / f"Instalador-Yakuza-{versao}.relatorio.json"
    if not relatorio.is_file():
        raise ErroMontagem(f"Relatório da montagem do instalador da {versao} não encontrado em {saida.name}.")
    arquivos = json.loads(relatorio.read_text(encoding="utf-8")).get("arquivos", {})

    def conferido(nome):
        caminho = saida / "pacote" / nome
        if nome not in arquivos or not caminho.is_file() or sha256_arquivo(caminho) != arquivos[nome]:
            raise ErroMontagem(f"{nome} do instalador não confere com a montagem da {versao}. Monte o instalador de novo.")
        return caminho

    info = json.loads(conferido("conteudo/conteudo.json").read_text(encoding="utf-8"))
    if info.get("versao") != versao or info.get("edicao") != "publica":
        raise ErroMontagem(f"O conteúdo do instalador montado não é o da edição pública da {versao}.")
    opcoes = {}
    for nome, opcao in info.get("opcoes", {}).items():
        if opcao.get("formato") == "tela":
            continue
        valores = opcao.get("valores") or []
        opcoes[nome] = None if all(isinstance(v, bool) for v in valores) else [str(v) for v in valores]

    def previa(nome):
        achados = [a for a in arquivos if a.rsplit(".", 1)[0] == f"previa/{nome}"]
        if len(achados) != 1:
            raise ErroMontagem(f"O instalador da {versao} não tem a prévia {nome}.")
        return conferido(achados[0])

    # skins do preset: a lista da página vem da receita das bestas do instalador,
    # só com os campos amigáveis; "chave" = subtipo antes>depois quando a receita troca a animação (posição 8)
    skins = []
    if RECEITA_BESTAS in arquivos:
        for s in json.loads(conferido(RECEITA_BESTAS).read_text(encoding="utf-8")).get("skins", []):
            troca = next((c for c in s.get("campos", []) if c[0] == 8 and c[1] == "u32"), None)
            skins.append({"alvo": s["alvo"], "nome": s["nome"], "origem_nome": s["visual"],
                          "chave": f"{troca[2]}>{troca[3]}" if troca else None})
    return {"opcoes": opcoes, "previa": previa, "skins": skins}


RECEITA_BESTAS = "conteudo/bestas/receita.json"
# abas do Configurador, na ordem dele: um card por aba no bloco "O Configurador, aba por aba"
ABAS_CONFIGURADOR = (("interface", "Interface"), ("efeitos", "Efeitos"), ("skins", "Skins"), ("resolucao", "Resolução"),
                     ("yokebones", "Yokebones"), ("tesouro", "Caça ao Tesouro"), ("resumo", "Resumo"))
PRINTS = CONTEUDO / "prints"  # prints das abas (testes\instalador\prints_configurador.ps1) e o manifesto prints.json


def conferir_recursos(recursos, opcoes):
    """Aborta se a página citar opção que o instalador não tem, ou deixar de citar uma opção pública dele."""
    cobertas = {}
    for r in recursos:
        for nome, valores in (r.get("cobre") or {}).items():
            if nome in cobertas:
                raise ErroMontagem(f"A opção {nome} aparece em mais de um recurso da página.")
            cobertas[nome] = sorted(str(v) for v in valores)
    problemas = [f"falta na página a opção {n} do instalador" for n in sorted(set(opcoes) - set(cobertas))]
    problemas += [f"a página cita a opção {n}, que o instalador não tem" for n in sorted(set(cobertas) - set(opcoes))]
    for nome in sorted(set(opcoes) & set(cobertas)):
        if opcoes[nome] is None:
            continue
        faltam, sobram = set(opcoes[nome]) - set(cobertas[nome]), set(cobertas[nome]) - set(opcoes[nome])
        if faltam:
            problemas.append(f"falta na página o valor {', '.join(sorted(faltam))} da opção {nome}")
        if sobram:
            problemas.append(f"a página cita o valor {', '.join(sorted(sobram))} da opção {nome}, que o instalador não tem")
    if problemas:
        raise ErroMontagem("A página não bate com as opções do instalador (ajuste instalador.recursos): "
                           + "; ".join(problemas))


def preparar_recursos(conteudo, inst, dados=None):
    """Blocos de "O que vem na interface" da aba Instalador: a lista instalador.recursos, conferida com as opções do
    instalador montado (dados_do_instalador). Sem instalador, não há aba: None. A aba Arquivos avulsos (e a página sem
    instalador) usa conteudo["features"], que nunca pode citar os anéis."""
    if not inst:
        return None
    citados = [t for b in conteudo.get("features", []) for t in TERMOS_SEM_INSTALADOR
               if t in json.dumps(b, ensure_ascii=False).lower()]
    if citados:
        raise ErroMontagem("O que vem nos arquivos avulsos (features) cita recurso só do instalador: " + ", ".join(citados))
    rec = conteudo["instalador"].get("recursos")
    if not isinstance(rec, dict) or not rec.get("abas"):
        raise ErroMontagem("O instalador não tem os blocos da página (instalador.recursos: porque, interface e abas).")
    porque = rec.get("porque") or {}
    if not porque.get("titulo") or not (porque.get("texto") or porque.get("itens")):
        raise ErroMontagem('O bloco "Por que o instalador" (instalador.recursos.porque) precisa de título e de texto ou itens.')
    for r in rec.get("interface", []):
        if not r.get("titulo") or not r.get("texto"):
            raise ErroMontagem(f"Bloco da interface sem título ou sem texto: {r.get('id')!r}")
        if r.get("cobre"):
            raise ErroMontagem(f"O bloco {r.get('id')!r} de \"A interface\" cobre opções: elas ficam nos cards das abas.")
    ids = [a.get("id") for a in rec["abas"]]
    esperados = [i for i, _n in ABAS_CONFIGURADOR]
    if ids != esperados:
        raise ErroMontagem(f"Os cards das abas do Configurador têm de ser {', '.join(esperados)}, nessa ordem "
                           f"(estão: {', '.join(str(i) for i in ids)}).")
    for a in rec["abas"]:
        if not a.get("titulo") or not a.get("texto"):
            raise ErroMontagem(f"Card da aba {a['id']!r} sem título ou sem texto.")
        if "arte" in a:
            raise ErroMontagem(f"O card da aba {a['id']!r} mostra o print da aba: tire a arte.")
    # todas as opções ficam nos cards das abas (o bloco inteiro é só do instalador)
    conferir_recursos(rec["abas"], dados["opcoes"])
    return rec


def blocos_com_comparacao(rec):
    """Blocos da aba Instalador que podem ter linhas de "Qual escolher?"."""
    return list(rec.get("interface", [])) + list(rec["abas"]) if rec else []


def arquivo_previa(nome):
    """Nome do arquivo da prévia: as do visual vêm de subpastas (visual/cla/sombra -> visual-cla-sombra)."""
    return nome.replace("/", "-")


def gerar_prints(abas, img, pasta=PRINTS):
    """Prints das abas do Configurador em WebP (img/print-ABA.webp), conferidos com o manifesto prints.json: o print
    existe, bate com o sha256 e foi aprovado pelo usuário. Devolve os tamanhos para o HTML."""
    pasta = Path(pasta)
    manifesto = pasta / "prints.json"
    if not manifesto.is_file():
        raise ErroMontagem(f"Faltam os prints do Configurador ({manifesto.parent.name}\\prints.json). Rode o "
                           "testes\\instalador\\prints_configurador.ps1 e aprove os prints.")
    registro = json.loads(manifesto.read_text(encoding="utf-8")).get("abas", {})
    tamanhos, faltam = {}, []
    for a in abas:
        r = registro.get(a["id"])
        caminho = pasta / r["arquivo"] if r else None
        if not r or not caminho.is_file():
            raise ErroMontagem(f"Falta o print da aba {a['id']} do Configurador.")
        if sha256_arquivo(caminho) != r.get("sha256"):
            raise ErroMontagem(f"O print da aba {a['id']} mudou depois do manifesto (sha256 diferente). Gere de novo.")
        if a["id"] == "interface" and not somente_instalador(r.get("versao", "v0.0.0")):
            raise ErroMontagem("Atualize o print da aba Interface sem o fundo de Habilidades.")
        if r.get("aprovado") is not True:
            faltam.append(a["id"])
            continue
        imagem = Image.open(caminho)
        if getattr(imagem, "n_frames", 1) > 1:
            # animação (WebP animado do prints_configurador.ps1): vai como está, mais o 1º quadro para quem pede
            # menos movimento (prefers-reduced-motion)
            shutil.copyfile(caminho, img / f"print-{a['id']}.webp")
            imagem.seek(0)
            tamanhos[f"print-{a['id']}-0"] = salvar_webp(imagem.convert("RGB"), img / f"print-{a['id']}-0.webp", qualidade=86)
            tamanhos[f"print-{a['id']}"] = imagem.size
            continue
        tamanhos[f"print-{a['id']}"] = salvar_webp(imagem.convert("RGB"), img / f"print-{a['id']}.webp",
                                                   largura=min(imagem.width, 900), qualidade=86)
    if faltam:
        raise ErroMontagem("Falta aprovar os prints destas abas do Configurador: " + ", ".join(faltam))
    return tamanhos


def gerar_previas(recursos, dados, img):
    """Prévias do Configurador em WebP (img/previa-NOME.webp); devolve os tamanhos para o HTML."""
    tamanhos = {}
    for r in recursos:
        imagens = {}
        for p in r.get("previas", []):
            imagem = Image.open(dados["previa"](p["nome"]))
            imagens[p["nome"]] = imagem.convert("RGBA" if imagem.mode in ("RGBA", "LA", "P") else "RGB")
        # Prévias com fundo transparente (minimapa) são recortadas no mesmo quadro, o que cobre todas: a diferença de
        # tamanho entre elas continua à vista, sem o vazio em volta.
        caixas = [i.getchannel("A").getbbox() for i in imagens.values() if i.mode == "RGBA"]
        if caixas and None not in caixas and len({i.size for i in imagens.values()}) == 1:
            m, (largura, altura) = 8, next(iter(imagens.values())).size
            caixa = (max(0, min(c[0] for c in caixas) - m), max(0, min(c[1] for c in caixas) - m),
                     min(largura, max(c[2] for c in caixas) + m), min(altura, max(c[3] for c in caixas) + m))
            imagens = {n: i.crop(caixa) for n, i in imagens.items()}
        for nome, imagem in imagens.items():
            tamanhos[f"previa-{nome}"] = salvar_webp(imagem, img / f"previa-{arquivo_previa(nome)}.webp", largura=960,
                                                     qualidade=84)
    return tamanhos


def render_instalador(inst, tamanhos=None):
    if not inst:
        return ""
    botoes = []
    for posicao, opcao in enumerate(inst["links"]):
        servico = html.escape(opcao["servico"])
        rotulo = f"Baixar instalador · {servico}" if posicao == 0 else f"Espelho · {servico}"
        classe = "botao" if posicao == 0 else "botao botao-linha"
        if link_valido(opcao, inst["sha256"]):
            botoes.append(f'<a class="{classe}" href="{html.escape(opcao["url"], quote=True)}" '
                          f'target="_blank" rel="noopener noreferrer">{rotulo}</a>')
        else:
            botoes.append(f'<span class="{classe} botao-em-breve">{rotulo} <small>(em breve)</small></span>')
    video = ""
    if inst.get("video"):
        v = inst["video"]
        titulo = html.escape(v.get("titulo") or "Ver o vídeo de apresentação")
        dentro = titulo
        if tamanhos and "video" in tamanhos:
            l, a = tamanhos["video"]
            dentro = f'<img src="img/video.webp" alt="" width="{l}" height="{a}" loading="lazy"><span>{titulo}</span>'
        video = (f'<a class="instalador-video" href="{html.escape(v["url"], quote=True)}" target="_blank" '
                 f'rel="noopener noreferrer">{dentro}</a>')
    return f"""
  <div class="instalador" id="instalador">
    <div class="arquivo-cabecalho"><h3>Instalador</h3><span class="selo-instalacao">Recomendado</span><span class="arquivo-tamanho">{formatar_mb(inst["tamanho"])}</span></div>
    <p>Um arquivo só, para Windows 10 e 11 de 64 bits. Você escolhe o tamanho do minimapa e os opcionais (veja <a href="#recursos">O que vem na interface</a>), e pode mudar, reparar ou desfazer quando quiser. Feche o jogo e o launcher antes.</p>
    <div class="arquivo-botoes">{"".join(botoes)}</div>
    <p class="arquivo-hash">SHA-256 <code class="hash">{inst["sha256"]}</code></p>
    {video}
    <details><summary>O Windows mostrou "editor desconhecido". E agora?</summary>
      <p>O Windows mostra esse aviso quando não consegue identificar quem criou o programa. O instalador Yakuza ainda não tem assinatura digital. É possível conferir se o arquivo é o mesmo que publicamos em três passos.</p>
      <ol>
        <li>Abra a pasta onde salvou o instalador. Clique na barra de endereço, digite <code>powershell</code> e pressione <strong>Enter</strong>.</li>
        <li>Copie o comando abaixo, cole na janela que abriu e pressione <strong>Enter</strong>.<p><code>Get-FileHash .\\{html.escape(inst["nome"])}</code></p><button class="copiar" type="button" data-copiar="Get-FileHash .\\{html.escape(inst["nome"])}" hidden>Copiar comando</button></li>
        <li>Compare o código que aparece na coluna <strong>Hash</strong> com o <strong>SHA-256</strong> desta página. Letras maiúsculas e minúsculas valem o mesmo.</li>
      </ol>
      <p>Se os códigos forem iguais, você baixou o arquivo oficial. Basta voltar ao aviso e clicar em <strong>Mais informações</strong> e depois em <strong>Executar assim mesmo</strong>.</p>
    </details>
    <details><summary>O programa usa a internet?</summary><p>A instalação não baixa nada e funciona sem internet. Ao abrir, o Configurador consulta este site para saber se há versão nova. Por padrão, ele mesmo baixa a versão nova do GitHub, confere a assinatura de cada arquivo e instala quando você reabrir; o jogo só muda quando você aplicar. Nada do seu PC é enviado. No painel dele você escolhe <strong>Atualizar automaticamente</strong>, <strong>Só avisar</strong> ou <strong>Não verificar</strong> (nenhum acesso à internet).</p></details>
  </div>"""


def arquivo_de_versao(inst):
    """Bytes do instalador.json lido pelo Configurador; None se ainda não houver link válido."""
    if not inst or not any(link_valido(o, inst["sha256"]) for o in inst["links"]):
        return None
    d = {"formato": 1, "versao": inst["versao"], "data": inst["data"], "novidades": inst["novidades"]}
    if inst.get("atualizacao_automatica") is False:  # só desliga: os programas publicados passam a só avisar
        d["atualizacao_automatica"] = False
    if inst.get("extensoes_revogadas"):  # só desliga extensões; nada liga
        d["extensoes_revogadas"] = inst["extensoes_revogadas"]
    dados = json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8")
    if len(dados) > LIMITE_JSON:
        raise ErroMontagem("O arquivo de versão passa do limite do Configurador.")
    return dados


def assinar_arquivo_de_versao(dados, assinar=None, publica=CHAVE_ATUALIZACOES_PUB):
    """instalador.sig: assinatura do aviso (com o prefixo próprio) sobre os bytes exatos do instalador.json, conferida com
    a chave pública que vai nos programas. assinar só é passado nos testes."""
    try:
        sig = (assinar or (lambda b: AS.assinar(b, "aviso")))(dados)
    except AS.ErroAssinatura as ex:
        raise ErroMontagem(f"O arquivo de versão não pôde ser assinado ({ex}). Sem a assinatura, os programas publicados "
                           "ignoram o aviso. Nada foi gravado.")
    import ed25519 as ED
    pub = bytes.fromhex(Path(publica).read_text(encoding="ascii").split()[0])
    if len(sig) != 64 or not ED.verificar(pub, AS.mensagem("aviso", dados), sig):
        raise ErroMontagem("A assinatura do arquivo de versão não confere com a chave pública do programa. Nada foi gravado.")
    return sig


def pendencias_instalador(inst):
    if not inst:
        return []
    r = [f'instalador · {o["servico"]} sem link válido para o SHA-256 {inst["sha256"][:12]}…' for o in inst["links"]
         if not link_valido(o, inst["sha256"])]
    if arquivo_de_versao(inst) is None:
        r.append("instalador sem nenhum link válido: o arquivo de versão não foi gerado, e ninguém será avisado")
    return r


SELO_SO_INSTALADOR = '<p class="selo-linha"><span class="selo-recurso selo-instalador">Só no instalador</span></p>'
SELO_BONUS = '<span class="selo-recurso selo-bonus">bônus</span>'
CONFIGURADOR_PADRAO = {"titulo": "O Configurador, aba por aba",
                       "texto": "O instalador traz o Configurador Yakuza: é nele que você escolhe as opções, na instalação "
                                "e quando quiser mudar."}


def trocar_tamanhos(texto, inst, pacote):
    """Marcadores de "Por que o instalador": o tamanho do .exe e o total dos arquivos avulsos da versão."""
    return (texto.replace("{tamanho_instalador}", formatar_mb(inst["tamanho"]))
            .replace("{tamanho_avulsos}", formatar_gb(pacote["tamanho_total"])))


def render_porque(porque, inst, pacote):
    itens = "".join(f"<li>{trocar_tamanhos(i, inst, pacote)}</li>" for i in porque.get("itens", []))
    texto = f'<p>{trocar_tamanhos(porque["texto"], inst, pacote)}</p>' if porque.get("texto") else ""
    return ('<div class="porque">'
            f'<h3>{html.escape(porque["titulo"])}</h3>{texto}'
            + (f"<ul>{itens}</ul>" if itens else "") + "</div>")


def render_previas(bloco, tamanhos):
    previas = ""
    for p in bloco.get("previas", []):
        largura, altura = tamanhos[f"previa-{p['nome']}"]
        previas += (f'<figure><img src="img/previa-{arquivo_previa(p["nome"])}.webp" alt="{html.escape(p["legenda"], quote=True)}" '
                    f'width="{largura}" height="{altura}" loading="lazy">'
                    f'<figcaption>{html.escape(p["legenda"])}</figcaption></figure>')
    return f'<div class="previas previas-{len(bloco["previas"])}">{previas}</div>' if previas else ""


def render_abas_configurador(rec, tamanhos, skins=""):
    """Bloco "O Configurador, aba por aba": um card por aba, com o print, o resumo, as prévias e (Skins) a lista."""
    cfg = dict(CONFIGURADOR_PADRAO, **(rec.get("configurador") or {}))
    nomes = dict(ABAS_CONFIGURADOR)
    cartoes = []
    for a in rec["abas"]:
        largura, altura = tamanhos[f"print-{a['id']}"]
        nome = nomes[a["id"]]
        itens = "".join(f"<li>{i}</li>" for i in a.get("itens", []))
        lista = skins if a["id"] == "skins" else ""
        alt = f"Aba {html.escape(nome, quote=True)} do Configurador Yakuza"
        imagem = (f'<img src="img/print-{a["id"]}.webp" alt="{alt}" width="{largura}" height="{altura}" loading="lazy">')
        if f"print-{a['id']}-0" in tamanhos:  # animação: parada para quem pede menos movimento
            imagem = (f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="img/print-{a["id"]}-0.webp">'
                      f'{imagem[:-1]} class="animado"></picture>')
        cartoes.append(
            f'<article class="aba-cartao" id="aba-{a["id"]}">'
            f'<figure class="aba-print">{imagem}</figure>'
            f'<div class="aba-texto"><p class="aba-nome">Aba {html.escape(nome)}{" " + SELO_BONUS if a.get("bonus") else ""}</p>'
            f'<h4>{html.escape(a["titulo"])}</h4><p>{a["texto"]}</p>'
            + (f"<ul>{itens}</ul>" if itens else "") + render_previas(a, tamanhos) + lista + "</div></article>")
    return (f'<div class="configurador">{SELO_SO_INSTALADOR}<h3>{html.escape(cfg["titulo"])}</h3>'
            f'<p class="configurador-intro">{cfg["texto"]}</p>\n' + "\n".join(cartoes) + "\n</div>")


def render_recursos(recursos, tamanhos, skins=""):
    """Blocos com arte (texto ao lado) e, depois, cartões das opções (com prévias do Configurador, quando houver).
    skins: lista das skins (grupos_skins) para o recurso marcado com "lista_skins"."""
    blocos, cartoes = [], []
    for bloco in recursos:
        itens = "".join(f"<li>{i}</li>" for i in bloco.get("itens", []))
        itens = f"<ul>{itens}</ul>" if itens else ""
        selo = SELO_SO_INSTALADOR if bloco.get("so_instalador") else ""
        texto = f'{selo}<h3>{html.escape(bloco["titulo"])}</h3><p>{bloco["texto"]}</p>{itens}'
        if "arte" in bloco:
            largura, altura = tamanhos[f"recurso-{bloco['arte']}"]
            blocos.append(
                '<article class="feature">'
                f'<img src="img/recurso-{bloco["arte"]}.webp" alt="" width="{largura}" height="{altura}" loading="lazy">'
                f'<div>{texto}</div></article>'
            )
            continue
        previas = ""
        for p in bloco.get("previas", []):
            largura, altura = tamanhos[f"previa-{p['nome']}"]
            previas += (f'<figure><img src="img/previa-{arquivo_previa(p["nome"])}.webp" alt="{html.escape(p["legenda"], quote=True)}" '
                        f'width="{largura}" height="{altura}" loading="lazy">'
                        f'<figcaption>{html.escape(p["legenda"])}</figcaption></figure>')
        classe = "opcao-cartao opcao-larga" if previas else "opcao-cartao"
        if bloco.get("lista_skins") and skins:
            classe, texto = "opcao-cartao opcao-skins", texto + skins
        previas = f'<div class="previas previas-{len(bloco["previas"])}">{previas}</div>' if previas else ""
        cartoes.append(f'<article class="{classe}">{previas}<div class="opcao-texto">{texto}</div></article>')
    partes = blocos
    if cartoes:
        partes.append('<div class="opcoes-grade">\n' + "\n".join(cartoes) + "\n</div>")
    return "\n".join(partes)


def abas(rotulo, paineis):
    """Painéis (id, rótulo da aba, título sem script, conteúdo). O script.js os transforma em abas; sem ele, aparecem um
    depois do outro, cada um com o seu título."""
    partes = "\n".join(
        f'  <div class="caminho" id="{id_}" data-rotulo="{html.escape(aba, quote=True)}">\n'
        f'  <h3 class="caminho-titulo">{html.escape(titulo)}</h3>\n{corpo}\n  </div>'
        for id_, aba, titulo, corpo in paineis
    )
    return f'  <div class="caminhos" data-abas="{html.escape(rotulo, quote=True)}">\n{partes}\n  </div>'


def skins_do_instalador(dados, conteudo):
    """Lista do preset (receita do instalador) no formato de grupos_skins, com o título do grupo vindo de
    instalador.skins_grupos (a receita só tem os números dos subtipos: "209>96" -> "Bestas com animação de arco")."""
    titulos = (conteudo.get("instalador") or {}).get("skins_grupos", {})
    lista = []
    for s in (dados or {}).get("skins", []):
        if s.get("chave") and s["chave"] not in titulos:
            raise ErroMontagem(f"Falta o título do grupo de skins {s['chave']} (instalador.skins_grupos).")
        lista.append(dict(s, grupo_chave=s.get("chave"), grupo_titulo=titulos.get(s.get("chave"))))
    return lista


def render_o_que_vem(conteudo, rec, tamanhos, pacote=None, inst=None, skins_inst=None):
    """Sem instalador, os blocos de sempre; com ele, as abas Instalador (aberta: "Por que o instalador", "A interface" e
    "O Configurador, aba por aba", com a lista do preset no card Skins) e Arquivos avulsos (com a lista das skins só
    quando a versão oferece o elements.data público, até a v1.1.0)."""
    avulsos = "" if (pacote or {}).get("exclusivo") else render_recursos(conteudo["features"], tamanhos)
    if rec is None:
        return avulsos
    pacote = pacote or {}
    if pacote.get("skins"):
        avulsos += "\n" + cartao_skins_avulsos(pacote, conteudo)
    skins = "".join(grupos_skins({"skins": skins_inst or []}, conteudo, "h5"))
    interface = rec.get("interface", [])
    instalador = (render_porque(rec["porque"], inst, pacote)
                  + (f'\n<h3 class="bloco-titulo">{html.escape(rec.get("interface_titulo", "A interface"))}</h3>\n'
                     + render_recursos(interface, tamanhos) if interface else "")
                  + "\n" + render_abas_configurador(rec, tamanhos, skins))
    if pacote.get("exclusivo"):
        return instalador.replace(SELO_SO_INSTALADOR, "")
    return abas("O que vem na interface", [
        ("recursos-instalador", "Instalador", "No instalador", instalador),
        ("recursos-avulsos", "Arquivos avulsos", "Nos arquivos avulsos", avulsos),
    ])


def render_comparacao(recursos, inst, pacote):
    """Seção "Qual escolher?": linhas dos recursos (campo comparar), o tamanho do download e o .exe. Vazia sem instalador."""
    if not inst:
        return ""
    linhas = [("Download", f"Um arquivo, {formatar_mb(inst['tamanho'])}",
               f"{len(pacote['arquivos'])} arquivos, {formatar_gb(pacote['tamanho_total'])} ao todo")]
    linhas += [(c["rotulo"], c["instalador"], c["manual"]) for r in recursos for c in r.get("comparar", [])]
    linhas.append(("Programa (<code>.exe</code>)", "O instalador e o Configurador Yakuza",
                   "Nenhum <code>.exe</code>: é só copiar arquivos"))
    corpo = "\n".join(
        f'      <tr><th scope="row">{rotulo if "<code>" in rotulo else html.escape(rotulo)}</th>'
        f'<td data-rotulo="Instalador">{a}</td><td data-rotulo="Arquivos avulsos">{b}</td></tr>'
        for rotulo, a, b in linhas
    )
    return f"""
<section class="secao" id="comparar">
  <h2>Qual escolher?</h2>
  <p class="intro">Os dois instalam a mesma interface. O instalador deixa escolher cada opção e cuida do resto; com os arquivos avulsos, é só copiar arquivos.</p>
  <table class="comparacao">
    <thead><tr><th scope="col"><span class="oculto">Item</span></th><th scope="col">Instalador</th><th scope="col">Arquivos avulsos</th></tr></thead>
    <tbody>
{corpo}
    </tbody>
  </table>
</section>
"""


def render_acoes_hero(versao, inst, pacote):
    if not inst:
        return (f'<a class="botao" href="#download">Baixar {versao} <small>{formatar_gb(pacote["tamanho_total"])}</small></a>\n'
                '      <a class="botao botao-linha" href="#instalacao">Como instalar</a>')
    if pacote.get("exclusivo"):
        return (f'<a class="botao" href="#instalador">Baixar o instalador {versao} <small>{formatar_mb(inst["tamanho"])}</small></a>'
                '<a class="botao botao-linha" href="#instalacao">Como instalar</a>')
    return (f'<a class="botao" href="#instalador">Baixar o instalador {versao} <small>{formatar_mb(inst["tamanho"])}</small></a>\n'
            '      <a class="botao botao-linha" href="#instalar-avulsos">Ou use os arquivos avulsos</a>')


def render_banda(conteudo, tamanhos, nome):
    largura, altura = tamanhos[f"banda-{nome}"]
    return (
        f'<picture><source media="(max-width: 700px)" srcset="img/banda-{nome}-p.webp">'
        f'<img src="img/banda-{nome}.webp" alt="" width="{largura}" height="{altura}" loading="lazy"></picture>'
    )


def render_passos(passos):
    return "\n".join(
        f'<li><h3>{html.escape(p["titulo"])}</h3><p>{p["texto"]}</p></li>' for p in passos
    )


def render_instalacao(conteudo, inst, pacote):
    """Corpo de "Como instalar": só o manual (como antes) ou os caminhos Instalador (aberto) e Manual.
    Sem JavaScript, os dois caminhos aparecem um depois do outro; o script.js os transforma em abas."""
    if pacote.get("exclusivo"):
        return f'<ol class="passos">{render_passos(inst["passos"])}</ol>'
    manual = f"""  <p class="intro">{INTRO_SEM_INSTALADOR if inst else INTRO_MANUAL}</p>
  <ol class="passos">
{render_passos(conteudo["passos"])}
  </ol>
  <h3 class="tabela-titulo">O que cada arquivo faz</h3>
  <table class="arquivos">
    <thead><tr><th scope="col">Arquivo</th><th scope="col">O que faz</th><th scope="col">Instalação</th><th scope="col">Destino</th><th scope="col">Tamanho</th></tr></thead>
    <tbody>
{render_arquivos(conteudo, pacote)}
    </tbody>
  </table>"""
    if not inst:
        return manual
    return abas("Como instalar", [
        ("instalar-instalador", "Instalador", "Com o instalador",
         f'  <ol class="passos">\n{render_passos(inst["passos"])}\n  </ol>'),
        ("instalar-avulsos", "Arquivos avulsos", "Com os arquivos avulsos", manual),
    ])


def render_arquivos(conteudo, pacote):
    faltam = sorted(set(pacote["arquivos"]) - set(conteudo["arquivos"]))
    if faltam or not set(arquivos_publicos(pacote.get("versao", "v0.0.0"))) <= set(conteudo["arquivos"]):
        raise ErroMontagem("A tabela de arquivos do conteudo.json não bate com os arquivos do pacote: "
                           + ", ".join(faltam))
    linhas = []
    for nome in pacote["arquivos"]:
        item = conteudo["arquivos"][nome]
        tamanho = formatar_mb(pacote["arquivos"][nome]["tamanho"])
        linhas.append(
            f'<tr><th scope="row"><code>{nome}</code></th>'
            f'<td data-rotulo="O que faz">{html.escape(item["funcao"])}</td>'
            f'<td data-rotulo="Instalação">{html.escape(item["instalacao"])}</td>'
            f'<td data-rotulo="Destino">{html.escape(item["destino"])}</td>'
            f'<td data-rotulo="Tamanho">{tamanho}</td></tr>'
        )
    return "\n".join(linhas)


def plural(texto):
    """Plural simples, palavra por palavra (Besta -> Bestas, Arco -> arcos); fallback dos títulos dos grupos."""
    def uma(p):
        if p.endswith("s"):
            return p
        return p + ("s" if p[-1:].lower() in "aeiouáéíóúâêôã" else "es")
    return " ".join(uma(p) for p in texto.split())


def nome_visual(nome):
    """Nome do visual como aparece na página: sem ':' (pedido do usuário: "Arco: Andrômeda" -> "Arco Andrômeda")."""
    return " ".join(nome.replace(":", " ").split())


def chave_grupo(s):
    if "grupo_chave" in s:  # skins do instalador: subtipos em número, título já resolvido (skins_do_instalador)
        return s["grupo_chave"]
    return f'{s["tipo"]}>{s["subtipo"]}' if s.get("tipo") and s.get("subtipo") else None


def titulo_grupo(s, conteudo):
    """Título do grupo de skins com o mesmo tipo e a mesma animação: conteudo.json -> skins_grupos, ou automático."""
    if s.get("grupo_titulo"):
        return s["grupo_titulo"]
    definido = (conteudo or {}).get("skins_grupos", {}).get(chave_grupo(s))
    if definido:
        return definido
    # discreto (pedido do usuário): o visual já aparece em cada cartão; o título só diz a animação
    return f'{plural(s["tipo"])} com animação de {s["subtipo"].lower()}'


def grupos_skins(pacote, conteudo=None, titulo_tag="h3"):
    """Lista das skins (nome da arma e novo visual), agrupadas por tipo + animação: um título discreto por grupo, sem
    repetir a informação em cada cartão. [] sem o elements.data público."""
    grupos = {}
    for s in pacote.get("skins") or []:
        grupos.setdefault(chave_grupo(s), []).append(s)
    blocos = []
    for chave, lista in grupos.items():
        cartoes = "".join(
            '<li class="skin">'
            f'<p class="skin-arma">{html.escape(s["nome"])}</p>'
            f'<p class="skin-visual"><span>Novo visual:</span> {html.escape(nome_visual(s["origem_nome"]))}</p></li>'
            for s in lista
        )
        titulo = (f'<{titulo_tag} class="skins-grupo">{html.escape(titulo_grupo(lista[0], conteudo))}</{titulo_tag}>'
                  if chave else "")
        blocos.append(f'  <div class="grupo-skins">{titulo}<ul class="lista-skins">{cartoes}</ul></div>')
    return blocos


def render_skins(pacote, conteudo=None):
    """Seção "Skins de armas" da página sem instalador. Vazia sem o elements.data público. Com o instalador, a lista vai
    para dentro das abas de "O que vem na interface" (render_o_que_vem)."""
    blocos = grupos_skins(pacote, conteudo)
    if not blocos:
        return ""
    intro = ('Opcionais: vêm no <code>elements.data</code>, que vai na pasta <code>data</code> '
             'do jogo. Só você vê as armas com o visual novo. <a href="#download">Baixar o elements.data</a>')
    return (
        '<section class="secao" id="skins">\n'
        "  <h2>Skins de armas</h2>\n"
        f'  <p class="intro">{intro}</p>\n'
        + "\n".join(blocos) + "\n</section>"
    )


def cartao_skins_avulsos(pacote, conteudo):
    """Cartão "Skins de armas" da aba Arquivos avulsos (âncora #skins, citada nos blocos de features)."""
    blocos = grupos_skins(pacote, conteudo, "h4")
    if not blocos:
        return ""
    return ('<div class="opcoes-grade">\n<article class="opcao-cartao opcao-skins" id="skins"><div class="opcao-texto">'
            '<h3>Skins de armas</h3><p>Opcionais: vêm juntas no <code>elements.data</code>, que vai na pasta '
            '<code>data</code> do jogo. Só você vê as armas com o visual novo.</p>'
            + "".join(blocos) + "</div></article>\n</div>")


PROBLEMAS_VISIVEIS = 4  # padrão de conteudo.json -> problemas_visiveis


def problemas_visiveis(conteudo):
    """Quantos problemas ficam abertos na página (inteiro >= 1; padrão PROBLEMAS_VISIVEIS)."""
    n = conteudo.get("problemas_visiveis", PROBLEMAS_VISIVEIS)
    if type(n) is not int or n < 1:
        raise ErroMontagem(f"problemas_visiveis no conteudo.json tem de ser um número inteiro de 1 para cima (está {n!r}). "
                           "Nada foi gravado.")
    return n


def recolhidos(titulo, quantos, corpo):
    """Bloco "Ver ... (N)" que abre o resto da lista, sem JavaScript."""
    return f'<details class="mais"><summary>{html.escape(titulo)} ({quantos})</summary>\n{corpo}\n</details>'


def render_problemas(conteudo):
    """Os primeiros problemas abertos; os outros atrás de "Ver mais problemas (N)"."""
    n = problemas_visiveis(conteudo)
    itens = [f'<details><summary>{html.escape(p["pergunta"])}</summary><p>{p["resposta"]}</p></details>'
             for p in conteudo["problemas"]]
    resto = itens[n:]
    return "\n".join(itens[:n] + ([recolhidos("Ver mais problemas", len(resto), "\n".join(resto))] if resto else []))


def render_changelog(conteudo):
    """A versão atual à vista; as anteriores atrás de "Ver versões anteriores (N)"."""
    itens = [f'<li><strong>{html.escape(c["versao"])}</strong> {html.escape(c["texto"])}</li>' for c in conteudo["changelog"]]
    atual = f'<ul class="changelog">\n{itens[0]}\n</ul>' if itens else '<ul class="changelog"></ul>'
    resto = itens[1:]
    if not resto:
        return atual
    return atual + "\n" + recolhidos("Ver versões anteriores", len(resto),
                                      '<ul class="changelog">\n' + "\n".join(resto) + "\n</ul>")


def render_recrutamento(conteudo):
    dados = conteudo["recrutamento"]
    passos = "".join(f"<li>{html.escape(p)}</li>" for p in dados["passos"])
    botao = ""
    if dados["contato_url"]:
        botao = (
            f'<a class="botao" href="{html.escape(dados["contato_url"], quote=True)}" target="_blank" rel="noopener">'
            f'{html.escape(dados["contato_texto"])}</a>'
        )
    return (
        '<div class="recrutamento-texto">'
        f'<p class="recrutamento-chamada">{html.escape(dados["chamada"])}</p>'
        f'<h2>{html.escape(dados["titulo"])}</h2>'
        f'<p>{html.escape(dados["texto"])}</p>'
        f'<ol>{passos}</ol>{botao}</div>'
    )


def verificar_conteudo_extra(pasta, com_instalador=False):
    """Aborta se um arquivo de texto do site citar conteúda pasta extras (ou os anéis, sem o instalador configurado)."""
    termos = TERMOS_EXTRAS if com_instalador else TERMOS_PROIBIDOS
    achados = []
    for caminho in Path(pasta).rglob("*"):
        if caminho.is_file() and caminho.suffix.lower() in EXTENSOES_TEXTO:
            texto = caminho.read_text(encoding="utf-8").lower()
            achados += [f"{caminho.name}: {t}" for t in termos if t in texto]
    if achados:
        raise ErroMontagem("Conteúda pasta extras nos arquivos do site: " + "; ".join(achados))


def conferir_avulsos_sem_skins(conteudo, pacote):
    """Sem o elements.data público (a partir da v1.2.0), o que vem e os passos dos arquivos avulsos não citam skins nem
    o elements.data (os Problemas podem citá-lo, para quem copiou o de uma versão antiga)."""
    if pacote.get("skins") or ARQUIVO_SKINS in pacote.get("arquivos", {}):
        return
    texto = json.dumps([conteudo.get("features", []), conteudo.get("passos", [])], ensure_ascii=False).lower()
    citados = [t for t in ("skin", "elements.data") if re.search(t + r"(?!l)", texto)]  # "skill" não conta
    if citados:
        raise ErroMontagem("Os arquivos avulsos não têm mais as skins: tire de features e passos: " + ", ".join(citados))


def montar_site(destino=SITE, conteudo=None, conferir=conferir_instalador, instalador_saida=INSTALADOR_SAIDA,
                prints=PRINTS, assinar=None, publica=CHAVE_ATUALIZACOES_PUB):
    """conteudo/conferir/instalador_saida/prints/assinar/publica só são passados nos testes e nas prévias."""
    PJ.exigir_ambiente_da_montagem(para_publicar=False)  # a publicação (site-github) exige; aqui só avisa
    conteudo = conteudo or json.loads((CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))
    versao = conteudo["versao"]
    so_com_instalador = somente_instalador(versao)  # sem página só de avulsos
    if so_com_instalador and (not conteudo.get("instalador") or suspensao(conteudo)):
        raise ErroMontagem("Esta versão exige o instalador ativo.")
    exclusivo = sem_avulsos(versao)
    if exclusivo:
        downloads = ""
    else:
        arquivo_pacote = PACOTE / "pacote.json"
        if not arquivo_pacote.is_file():
            raise ErroMontagem(f"Pacote público da {versao} não encontrado. Rode: python -m codigo.site.pagina pacote")
        pacote = json.loads(arquivo_pacote.read_text(encoding="utf-8"))
        if pacote.get("versao") != versao or "arquivos" not in pacote or "tamanho_total" not in pacote:
            raise ErroMontagem(f"Os dados do pacote público não são os da {versao}. Rode: python -m codigo.site.pagina pacote")
        downloads = render_downloads(conteudo, pacote)
        conferir_avulsos_sem_skins(conteudo, pacote)
    aviso = suspensao(conteudo)
    if aviso:  # só para o instalador.json, que continua sendo o da versão do instalador
        inst, inst_aviso = None, preparar_instalador(dict(conteudo, versao=conteudo["instalador"].get("versao")), conferir)
    else:
        inst = inst_aviso = preparar_instalador(conteudo, conferir)
    if so_com_instalador:
        url = f"{RELEASES}{versao}/Instalador-Yakuza-{versao}.exe"
        if len(inst["links"]) != 1 or inst["links"][0].get("url") != url or pendencias_instalador(inst):
            raise ErroMontagem("Registre o link oficial e o SHA-256 do instalador aprovado.")
        if not inst.get("sincronizado_em"):
            raise ErroMontagem("Falta a data de sincronização no relatório do instalador.")
    if leva_avulsos(versao) and inst:
        conferir_downloads_avulsos(conteudo, pacote, inst)
    if exclusivo:
        pacote = {"data": inst["data"], "sincronizado_em": inst["sincronizado_em"][:10],
                  "arquivos": {}, "tamanho_total": 0, "exclusivo": True}
    dados_inst = dados_do_instalador(versao, instalador_saida) if inst else None
    recursos = preparar_recursos(conteudo, inst, dados_inst)
    skins_inst = skins_do_instalador(dados_inst, conteudo) if inst else None
    instalacao = render_instalacao(conteudo, inst, pacote)

    destino = Path(destino)
    temporario = destino.with_name(destino.name + ".novo")
    if temporario.exists():
        shutil.rmtree(temporario)
    temporario.mkdir(parents=True)

    print("Gerando as imagens...")
    try:
        tamanhos = gerar_imagens(conteudo, temporario / "img",
                                 ([] if exclusivo else conteudo["features"]) + (list(recursos.get("interface", [])) if recursos else []))
        if inst:
            tamanhos.update(gerar_previas(recursos["abas"], dados_inst, temporario / "img"))
            tamanhos.update(gerar_prints(recursos["abas"], temporario / "img", prints))
    except ErroMontagem:
        shutil.rmtree(temporario)
        raise
    if inst and inst.get("video") and inst["video"].get("imagem"):
        tamanhos["video"] = salvar_webp(Image.open(CONTEUDO / inst["video"]["imagem"]).convert("RGB"),
                                        temporario / "img" / "video.webp", 960)

    valores = {
        "versao": versao,
        "site_url": conteudo["site_url"].rstrip("/"),
        "repositorio": REPOSITORIO,
        "avulsos": "" if exclusivo else (
            ('<h3 class="tabela-titulo">Arquivos avulsos</h3>' if inst else "")
            + render_orientacao(pacote) + f'<div class="lista-arquivos">{downloads}</div>'),
        "acoes_hero": render_acoes_hero(versao, inst, pacote),
        "instalador": render_suspenso(aviso) if aviso else render_instalador(inst, tamanhos),
        "comparacao": "" if exclusivo else render_comparacao(blocos_com_comparacao(recursos), inst, pacote),
        "instalacao": instalacao,
        "data": formatar_data(pacote["data"]),
        "sincronizado_em": formatar_data(pacote["sincronizado_em"]),
        "cupom": conteudo["cupom"]["codigo"],
        "cupom_beneficio": html.escape(conteudo["cupom"]["beneficio"]),
        "features": render_o_que_vem(conteudo, recursos, tamanhos, pacote, inst, skins_inst),
        "banda_02": render_banda(conteudo, tamanhos, "carregamento_02"),
        "recrutamento": render_recrutamento(conteudo),
        "logo_largura": tamanhos["logo"][0],
        "logo_altura": tamanhos["logo"][1],
        "problemas": render_problemas(dict(conteudo, problemas=(inst["problemas"] if inst else []) + [
            dict(p, resposta=p.get("resposta_suspenso", p["resposta"])) if aviso else p for p in conteudo["problemas"]])),
        "changelog": render_changelog(conteudo),
        "skins": "" if inst else render_skins(pacote, conteudo),
        "nav_skins": '\n    <a href="#skins">Skins</a>' if pacote.get("skins") and not inst else "",
    }
    modelo = (BASE / "modelo.html").read_text(encoding="utf-8")

    def trocar(marca):
        chave = marca.group(1)
        if chave not in valores:
            raise ErroMontagem(f"Marcador desconhecido no modelo: {chave}")
        return str(valores[chave])

    (temporario / "index.html").write_text(re.sub(r"\{\{(\w+)\}\}", trocar, modelo), encoding="utf-8", newline="\n")
    shutil.copy(BASE / "estilo.css", temporario)
    shutil.copy(BASE / "script.js", temporario)
    versao_json = arquivo_de_versao(inst_aviso)
    if versao_json:
        try:
            sig = assinar_arquivo_de_versao(versao_json, assinar, publica)
        except ErroMontagem:
            shutil.rmtree(temporario)
            raise
        (temporario / "instalador.json").write_bytes(versao_json)
        (temporario / "instalador.sig").write_bytes(sig)
    (temporario / "fonte").mkdir()
    shutil.copy(CONTEUDO / "fonte" / "ProtestRevolution.woff2", temporario / "fonte")
    shutil.copy(CONTEUDO / "fonte" / "OFL.txt", temporario / "fonte")

    try:
        # suspenso, o instalador continua configurado: o histórico pode citar os anéis
        verificar_conteudo_extra(temporario, bool(inst_aviso))
    except ErroMontagem:
        shutil.rmtree(temporario)
        raise

    if destino.exists():
        shutil.rmtree(destino)
    os.replace(temporario, destino)
    registrar_montagem(destino)

    total = sum(f.stat().st_size for f in destino.rglob("*") if f.is_file())
    print(f"Site gerado: {destino} ({total / 1_000_000:.1f} MB)")
    print("\nPendências antes de publicar:")
    avisos = ([] if exclusivo else pendencias_download(conteudo, pacote)) + pendencias_instalador(inst_aviso)
    if not conteudo["site_url_confirmado"]:
        avisos.append("endereço do site ainda não confirmado (site_url em conteudo.json)")
    if not conteudo["launcher_validado"]:
        avisos.append("instruções do launcher ainda sem teste em instalação limpa (launcher_validado)")
    print("\n".join(f"  - {a}" for a in avisos) or "  nenhuma")
    return avisos


# ---------------------------------------------------------------- GitHub

SITE_GITHUB = Path(PJ.SAIDA_PAGINA).parent / "site-github"  # clone do repositório do site
REPO_SITE = "git@github.com:interface-yakuza/interface-yakuza.github.io.git"
REDIRECIONAMENTO = Path(PJ.SAIDA_PAGINA) / "redirecionamento"
ENDERECO_ANTIGO = "https://interface-yakuza.pages.dev"


def registrar_release(conteudo, pacote, inst_dados=None):
    """Registra no conteúdo os links das Releases do GitHub para a versão anunciada: cada arquivo cujo link do GitHub
    não confere com o SHA-256 atual passa a apontar para a release desta versão. Devolve [(arquivo, sha256)] dos que
    precisam ser enviados a ela (os outros continuam valendo na release em que foram enviados)."""
    versao = conteudo["versao"]
    if somente_instalador(versao):
        esperados = [] if sem_avulsos(versao) else sorted(AVULSOS_DA_VERSAO)
        if (sorted(pacote.get("arquivos", {})) != esperados or not inst_dados
                or inst_dados["nome"] != f"Instalador-Yakuza-{versao}.exe"):
            raise ErroMontagem("A release exige o instalador da versão, a atualização assinada e, desde a "
                               "v1.3.0-beta2, os quatro .pck (antes, nenhum arquivo avulso).")
        if any((inst_dados.get("avulsos") or {}).get(n) != d["sha256"] for n, d in pacote["arquivos"].items()):
            raise ErroMontagem("Os arquivos avulsos não são os conferidos na montagem do instalador.")
        if (conteudo.get("instalador") or {}).get("versao") != versao or suspensao(conteudo):
            raise ErroMontagem("Versão do instalador divergente.")
    enviar = []
    for nome, dados in pacote["arquivos"].items():
        opcoes = conteudo.setdefault("downloads", {}).setdefault(nome, [])
        gh = next((o for o in opcoes if o.get("servico") == GITHUB), None)
        if gh and link_valido(gh, dados["sha256"]):
            continue
        if gh is None:
            gh = {"servico": GITHUB}
            opcoes.insert(0, gh)
        gh.update(url=f"{RELEASES}{versao}/{nome}", sha256=dados["sha256"])
        enviar.append((nome, dados["sha256"]))
    if inst_dados:
        cfg = conteudo["instalador"]
        gh = next((o for o in cfg["links"] if o.get("servico") == GITHUB), None)
        if gh is None:
            gh = {"servico": GITHUB}
            cfg["links"].insert(0, gh)
        if somente_instalador(versao):
            cfg["links"] = [gh]
        if not link_valido(gh, inst_dados["sha256"]) or gh.get("url") != f"{RELEASES}{versao}/{inst_dados['nome']}":
            gh.update(url=f"{RELEASES}{versao}/{inst_dados['nome']}", sha256=inst_dados["sha256"])
            enviar.append((inst_dados["nome"], inst_dados["sha256"]))
    return enviar


def registro_da_montagem(site):
    return Path(site).with_name(Path(site).name + ".montagem.json")  # ao lado do site, nunca dentro (não é publicado)


def registrar_montagem(site):
    """Grava em que ambiente o site foi montado, com o SHA-256 de cada arquivo, para o site-github conferir."""
    arquivos = {f.relative_to(site).as_posix(): sha256_arquivo(f) for f in sorted(Path(site).rglob("*")) if f.is_file()}
    registro_da_montagem(site).write_text(json.dumps({"ambiente_da_montagem": PJ.no_ambiente_da_montagem(),
                                                      "arquivos": arquivos}, indent=1), encoding="utf-8")


def conferir_montagem(site, exigir_ambiente=True):
    """O site a publicar é o da última montagem, feita no ambiente próprio da montagem."""
    reg = registro_da_montagem(site)
    if not reg.is_file():
        raise ErroMontagem(f"Monte o site de novo (falta {reg.name}).")
    d = json.loads(reg.read_text(encoding="utf-8"))
    agora = {f.relative_to(site).as_posix(): sha256_arquivo(f) for f in sorted(Path(site).rglob("*")) if f.is_file()}
    if agora != d.get("arquivos"):
        raise ErroMontagem("O site mudou depois da montagem. Monte de novo antes de publicar.")
    if exigir_ambiente and not d.get("ambiente_da_montagem"):
        raise ErroMontagem("O site foi montado fora do ambiente próprio da montagem (.venv-montagem). Monte de novo com "
                           ".venv-montagem\\Scripts\\python -m codigo.site.pagina site.")


def git(*args, cwd):
    import subprocess
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise ErroMontagem(f"git {' '.join(args)} falhou: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def preparar_site_github(site=SITE, destino=SITE_GITHUB, remoto=REPO_SITE, exigir_ambiente=True):
    """Copia o site montado para a raiz de um clone do repositório do site (interface-yakuza.github.io) e faz o
    commit. Não envia nada: o envio é pedido à parte (git push no clone). Só aceita o site da última montagem, feita no
    ambiente próprio da montagem; com instalador.json, exige o instalador.sig."""
    if not (Path(site) / "index.html").is_file():
        raise ErroMontagem(f"Monte o site antes ({site}).")
    conferir_montagem(site, exigir_ambiente)
    if (Path(site) / "instalador.json").is_file() and not (Path(site) / "instalador.sig").is_file():
        raise ErroMontagem("O site tem o instalador.json sem o instalador.sig. Monte de novo.")
    destino = Path(destino)
    if not (destino / ".git").exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        git("clone", "-q", str(remoto), str(destino), cwd=destino.parent)
        git("symbolic-ref", "HEAD", "refs/heads/main", cwd=destino)  # o repositório pode vir vazio
    for item in destino.iterdir():
        if item.name == ".git":
            continue
        shutil.rmtree(item) if item.is_dir() else item.unlink()
    for item in Path(site).iterdir():
        alvo = destino / item.name
        shutil.copytree(item, alvo) if item.is_dir() else shutil.copy2(item, alvo)
    (destino / ".nojekyll").write_bytes(b"")  # o Pages serve os arquivos como estão
    git("add", "-A", cwd=destino)
    if not git("status", "--porcelain", cwd=destino).strip():
        return None
    versao = json.loads((CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))["versao"]
    git("commit", "-q", "--no-verify", "-m", f"Site da Interface Yakuza {versao}", cwd=destino)
    return git("rev-parse", "--short", "HEAD", cwd=destino).strip()


def gerar_redirecionamento(site_url, destino=REDIRECIONAMENTO):
    """Último deploy do endereço antigo (Cloudflare Pages): tudo vai para o site no GitHub Pages."""
    destino = Path(destino)
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    alvo = site_url.rstrip("/")
    (destino / "_redirects").write_text(f"/* {alvo}/:splat 301\n", encoding="utf-8", newline="\n")
    (destino / "index.html").write_text(
        '<!doctype html>\n<html lang="pt-BR"><head><meta charset="utf-8">'
        f'<meta http-equiv="refresh" content="0; url={html.escape(alvo, quote=True)}/">'
        f'<link rel="canonical" href="{html.escape(alvo, quote=True)}/"><title>Interface Yakuza</title></head>'
        f'<body><p>A página da Interface Yakuza mudou para <a href="{html.escape(alvo, quote=True)}/">'
        f'{html.escape(alvo)}</a>.</p></body></html>\n', encoding="utf-8", newline="\n")
    return destino


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("comando", choices=("pacote", "site", "tudo", "registrar-release", "site-github", "redirecionamento"))
    parser.add_argument("--saida", default=SITE, help="pasta do site (padrão: site)")
    args = parser.parse_args()
    conteudo = json.loads((CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))
    versao = conteudo["versao"]
    anunciadas = [c["versao"] for c in conteudo.get("changelog", [])]
    try:
        if args.comando == "pacote" and sem_avulsos(versao):
            raise ErroMontagem("Esta versão não oferece pacotes avulsos.")
        if args.comando in ("pacote", "tudo") and not sem_avulsos(versao):
            gerar_pacote(versao, anunciadas=anunciadas)
        if args.comando in ("site", "tudo"):
            montar_site(args.saida)
        if args.comando == "registrar-release":
            if sem_avulsos(versao):
                pacote = {"arquivos": {}}
            else:
                pacote = json.loads((PACOTE / "pacote.json").read_text(encoding="utf-8"))
                if pacote.get("versao") != versao:
                    raise ErroMontagem(f"O pacote da página é da {pacote.get('versao')}; rode 'pacote' antes.")
            com_instalador = conteudo.get("instalador") and not suspensao(conteudo)
            problemas, inst_dados = conferir_instalador(versao) if com_instalador else ([], None)
            if problemas:
                raise ErroMontagem("O instalador não pode ser publicado: " + "; ".join(problemas))
            enviar = registrar_release(conteudo, pacote, inst_dados)
            (CONTEUDO / "conteudo.json").write_text(json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n",
                                                encoding="utf-8", newline="\n")
            print(f"Links da release {versao} registrados em conteudo.json.")
            print("Envie à release (e confira o SHA-256 de cada um depois de baixar de volta):" if enviar
                  else "Nada novo para enviar: todos os links já conferem.")
            for nome, sha in enviar:
                print(f"  {nome}  {sha}")
        if args.comando == "site-github":
            if somente_instalador(versao):
                # Uma pasta previamente gerada pode ser da página manual ou de uma prévia.
                montar_site(args.saida, conteudo)
            ref = preparar_site_github(args.saida)
            print(f"Site: commit {ref} em {SITE_GITHUB}" if ref else "Site: nada mudou.")
            print("Para publicar: cd \"" + str(SITE_GITHUB) + "\" e git push -u origin main")
        if args.comando == "redirecionamento":
            d = gerar_redirecionamento(conteudo["site_url"])
            print(f"Redirecionamento do endereço antigo em {d} (publique no Cloudflare Pages).")
    except ErroMontagem as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
