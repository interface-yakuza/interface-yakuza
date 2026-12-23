"""Testes do pacote público (arquivos individuais) e da verificação do site, usando versões falsas em pasta temporária.

    python testar.py
"""
import contextlib
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pagina as montar


def criar_versao(raiz, versao="v9.9.9", conteudos=None, skins=None):
    """Versão falsa em raiz/versao. conteudos: {arquivo: texto} para escolher o que muda entre versões.
    skins: texto do elements.data público (registrado em skins_publicas), ou None para não ter."""
    conteudos = conteudos or {}
    pasta = Path(raiz) / versao
    pasta.mkdir(parents=True)
    pacotes = {}
    for nome in (*montar.ARQUIVOS_PUBLICOS, "elements.data"):
        dados = conteudos.get(nome, f"conteudo de {nome}").encode()
        (pasta / nome).write_bytes(dados)
        pacotes[nome] = {"tamanho": len(dados), "sha256": hashlib.sha256(dados).hexdigest()}
    meta = {"versao": versao, "data": "2026-11-03T20:19:10", "pacotes": pacotes,
            "servidor": {"sincronizado_em": "2026-11-03T20:11:33"}}
    if skins is not None:
        (pasta / "elements.data").write_bytes(skins.encode())  # o público substitui o arquivo falso acima
        meta["skins_publicas"] = {"arquivo": "elements.data", "tamanho": len(skins.encode()),
                                  "sha256": hashlib.sha256(skins.encode()).hexdigest(),
                                  "detalhes": [{"alvo": 1, "nome": "★Arma", "tipo": "Besta", "origem": 2,
                                                "origem_nome": "Visual Novo",
                                                "subtipo": "Arco", "nota": "não pode aparecer"},
                                               {"alvo": 3, "nome": "Outra", "origem": 4, "origem_nome": "Outro Visual"}]}
    (pasta / "versao.json").write_text(json.dumps(meta), encoding="utf-8")
    return pasta


def foto_da_pasta(pasta):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(pasta).iterdir()}


def espera_erro(funcao, *args, **kwargs):
    try:
        funcao(*args, **kwargs)
    except montar.ErroMontagem as erro:
        return str(erro)
    raise AssertionError("era esperado um erro de montagem")


ANTIGA = "v1.2.1"  # versão com os 4 pacotes avulsos


def teste_pacote_so_com_publicos(raiz):
    pasta = criar_versao(raiz / "dist", ANTIGA)
    antes = foto_da_pasta(pasta)
    dados = montar.gerar_pacote(ANTIGA, raiz / "dist", raiz / "saida")
    assert sorted(dados["arquivos"]) == sorted(montar.ARQUIVOS_PUBLICOS)
    assert not list((raiz / "saida").glob("*.zip")), "não deve gerar zip"
    assert foto_da_pasta(pasta) == antes, "a pasta da versão mudou"
    texto = (raiz / "saida" / "pacote.json").read_text(encoding="utf-8")
    assert "elements" not in texto and "versao.json" not in texto
    assert dados["tamanho_total"] == sum(d["tamanho"] for d in dados["arquivos"].values())


def teste_hash_alterado(raiz):
    pasta = criar_versao(raiz / "dist", ANTIGA)
    (pasta / "gfx.pck").write_bytes(b"alterado")
    espera_erro(montar.gerar_pacote, ANTIGA, raiz / "dist", raiz / "saida")
    assert not (raiz / "saida" / "pacote.json").exists()


def teste_versao_inexistente(raiz):
    assert "não existe" in espera_erro(montar.gerar_pacote, "v0.0.0", raiz, raiz / "saida")


def teste_limite(raiz):
    criar_versao(raiz / "dist", ANTIGA)
    espera_erro(montar.gerar_pacote, ANTIGA, raiz / "dist", raiz / "saida", limite=10)
    assert not (raiz / "saida" / "pacote.json").exists(), "não deve sobrar pacote.json"


def teste_pacote_so_com_os_avulsos(raiz):
    """Desde a v1.3.0-beta2: os quatro .pck, sem o elements.data, mesmo com ele na pasta da versão."""
    criar_versao(raiz / "dist", "v1.3.0-beta2", skins="skins")
    dados = montar.gerar_pacote("v1.3.0-beta2", raiz / "dist", raiz / "saida")
    assert sorted(dados["arquivos"]) == sorted(montar.AVULSOS_DA_VERSAO) and dados["skins"] == []
    assert montar.sem_avulsos("v1.3.0-beta") and not montar.sem_avulsos("v1.3.0-beta2")
    assert montar.arquivos_publicos("v1.2.2") == montar.ARQUIVOS_PUBLICOS


def teste_mudou_e_atualiza_de(raiz):
    # v1: base; v2: só surfaces muda; v3 (anunciada): surfaces e interfaces mudam. gfx/trees iguais em todas.
    criar_versao(raiz / "dist", "v1")
    criar_versao(raiz / "dist", "v2", {"surfaces.pck": "s2"})
    criar_versao(raiz / "dist", "v3", {"surfaces.pck": "s3", "interfaces.pck": "i3"})
    dados = montar.gerar_pacote("v3", raiz / "dist", raiz / "saida", anunciadas=["v3", "v2", "v1"])
    assert dados["anterior"] == "v2"
    mudou = {n: d["mudou"] for n, d in dados["arquivos"].items()}
    assert mudou == {"surfaces.pck": True, "interfaces.pck": True, "gfx.pck": False, "trees.pck": False}, mudou
    assert dados["atualiza_de"] == ["v2", "v1"], dados["atualiza_de"]


def teste_versao_antiga_com_outro_arquivo(raiz):
    # v1 tem gfx diferente: não pode atualizar só com surfaces/interfaces
    criar_versao(raiz / "dist", "v1", {"gfx.pck": "gfx velho"})
    criar_versao(raiz / "dist", "v2")
    criar_versao(raiz / "dist", "v3", {"surfaces.pck": "s3"})
    dados = montar.gerar_pacote("v3", raiz / "dist", raiz / "saida", anunciadas=["v3", "v2", "v1"])
    assert dados["atualiza_de"] == ["v2"], dados["atualiza_de"]


def teste_sem_versao_anterior(raiz):
    criar_versao(raiz / "dist", "v3")
    for anunciadas in (["v3"], ["v3", "v_inexistente"]):
        dados = montar.gerar_pacote("v3", raiz / "dist", raiz / "saida", anunciadas=anunciadas)
        assert dados["anterior"] is None and dados["atualiza_de"] == []
        assert all(d["mudou"] for d in dados["arquivos"].values())


def teste_conteudo_extra(raiz):
    (raiz / "index.html").write_text("<p>Interface Yakuza</p>", encoding="utf-8")
    montar.verificar_conteudo_extra(raiz)
    for texto in ("anel da Torre", "alcance das torres", "yakuza_alcance", "shaders.pck", "em C:\\Users", "em c:/users"):
        (raiz / "index.html").write_text(texto, encoding="utf-8")
        espera_erro(montar.verificar_conteudo_extra, raiz)


def pacote_teste(mudou=("surfaces.pck",), atualiza_de=("v9.9.8",)):
    arquivos = {n: {"tamanho": 1_000_000 * (i + 1), "sha256": f"{i}" * 64, "mudou": n in mudou}
                for i, n in enumerate(montar.ARQUIVOS_PUBLICOS)}
    return {"versao": "v9.9.9", "data": "2026-11-03", "sincronizado_em": "2026-11-03", "anterior": "v9.9.8",
            "atualiza_de": list(atualiza_de), "tamanho_total": 10_000_000, "arquivos": arquivos}


def conteudo_teste(pacote):
    downloads = {}
    for n in montar.ARQUIVOS_PUBLICOS:
        sha = pacote["arquivos"][n]["sha256"]
        downloads[n] = [
            {"servico": "Um", "url": f"https://um.test/{n}?x=1&y=2", "sha256": sha},
            {"servico": "Dois", "url": f"https://dois.test/{n}", "sha256": sha},
        ]
    arquivos = {n: {"instalacao": "Obrigatório" if n in ("surfaces.pck", "interfaces.pck") else "Opcional"}
                for n in montar.ARQUIVOS_PUBLICOS}
    return {"versao": "v1.1.9", "downloads": downloads, "arquivos": arquivos}  # antes da v1.2.0: vários serviços


def cartao(html, nome):
    return next(l for l in html.splitlines() if f">{nome}</code>" in l)


def teste_cartoes_por_arquivo(raiz):
    pacote = pacote_teste()
    html = montar.render_downloads(conteudo_teste(pacote), pacote)
    assert len(html.splitlines()) == 4
    s = cartao(html, "surfaces.pck")
    assert "Mudou nesta versão" in s and "Obrigatório" in s and "0" * 64 in s
    assert 'href="https://um.test/surfaces.pck?x=1&amp;y=2"' in s
    assert s.index("Baixar · Um") < s.index("Espelho · Dois")
    g = cartao(html, "gfx.pck")
    assert "Mudou nesta versão" not in g and "Opcional" in g


def teste_link_de_outro_sha(raiz):
    pacote = pacote_teste()
    conteudo = conteudo_teste(pacote)
    conteudo["downloads"]["surfaces.pck"][0]["sha256"] = "f" * 64  # link de um surfaces.pck antigo
    s = cartao(montar.render_downloads(conteudo, pacote), "surfaces.pck")
    trecho = s[s.index("Baixar · Um") - 80:s.index("Baixar · Um") + 60]
    assert "botao-em-breve" in trecho and "(em breve)" in trecho and "https://um.test/surfaces" not in s
    avisos = montar.pendencias_download(conteudo, pacote)
    assert len(avisos) == 1 and "surfaces.pck" in avisos[0] and "Um" in avisos[0] and "SHA-256" in avisos[0]


def teste_link_reaproveitado(raiz):
    # gfx não mudou: o link registrado com o mesmo sha continua clicável, sem pendência
    pacote = pacote_teste()
    conteudo = conteudo_teste(pacote)
    g = cartao(montar.render_downloads(conteudo, pacote), "gfx.pck")
    assert "https://um.test/gfx.pck" in g and "em breve" not in g
    assert montar.pendencias_download(conteudo, pacote) == []


def teste_opcao_em_breve(raiz):
    pacote = pacote_teste()
    conteudo = conteudo_teste(pacote)
    conteudo["downloads"]["trees.pck"][1]["url"] = ""
    t = cartao(montar.render_downloads(conteudo, pacote), "trees.pck")
    assert "Espelho · Dois <small>(em breve)</small>" in t and "https://dois.test/trees" not in t
    avisos = montar.pendencias_download(conteudo, pacote)
    assert avisos == ["trees.pck · Dois sem link: aparece na página como (em breve)"], avisos


def teste_downloads_invalidos(raiz):
    pacote = pacote_teste()
    for downloads in ({}, [], {"surfaces.pck": []}):
        conteudo = conteudo_teste(pacote)
        conteudo["downloads"] = downloads
        assert "download" in espera_erro(montar.render_downloads, conteudo, pacote)


def teste_orientacao(raiz):
    texto = montar.render_orientacao(pacote_teste(atualiza_de=("v1", "v2")))
    assert "Possui as versões anteriores?" in texto and "Mudou nesta versão" in texto
    assert "Tem outra versão" not in texto and "mesma versão" not in texto
    sem = montar.render_orientacao(pacote_teste(atualiza_de=()))
    assert "Possui as versões anteriores" not in sem and "Primeira instalação" in sem


def teste_conteudo_real_ordem(raiz):
    conteudo = json.loads((montar.CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))
    assert set(conteudo["downloads"]) == set(conteudo["arquivos"]) == set(montar.AVULSOS_DA_VERSAO)
    for opcoes in (*conteudo["downloads"].values(), conteudo["instalador"]["links"]):
        assert [o["servico"] for o in opcoes] == ["GitHub"]
    assert conteudo["instalador"]["versao"] == conteudo["versao"]


def teste_skins_liberadas(raiz):
    (raiz / "index.html").write_text("<p>Skins de armas no elements.data</p>", encoding="utf-8")
    montar.verificar_conteudo_extra(raiz)  # skin e elements.data são públicos desde a v1.0.0


def teste_elements_publico(raiz):
    criar_versao(raiz / "dist", "v1")
    criar_versao(raiz / "dist", "v2", {"surfaces.pck": "s2"}, skins="skins v2")
    dados = montar.gerar_pacote("v2", raiz / "dist", raiz / "saida", anunciadas=["v2", "v1"])
    assert list(dados["arquivos"])[-1] == montar.ARQUIVO_SKINS, list(dados["arquivos"])
    assert dados["arquivos"][montar.ARQUIVO_SKINS]["novo"], "não existia na v1: novo"
    assert not dados["arquivos"]["surfaces.pck"]["novo"] and dados["arquivos"]["surfaces.pck"]["mudou"]
    assert dados["atualiza_de"] == ["v1"], "o elements.data opcional não impede atualizar só com os .pck"
    assert dados["skins"][0] == {"alvo": 1, "nome": "★Arma", "tipo": "Besta", "origem_nome": "Visual Novo",
                                 "subtipo": "Arco"}
    assert "nota" not in (raiz / "saida" / "pacote.json").read_text(encoding="utf-8")
    # versão seguinte com o mesmo elements.data: não mudou
    criar_versao(raiz / "dist", "v3", {"surfaces.pck": "s3"}, skins="skins v2")
    d3 = montar.gerar_pacote("v3", raiz / "dist", raiz / "saida", anunciadas=["v3", "v2", "v1"])
    assert not d3["arquivos"][montar.ARQUIVO_SKINS]["mudou"] and not d3["arquivos"][montar.ARQUIVO_SKINS]["novo"]
    # versão seguinte com outro elements.data: mudou, não novo
    criar_versao(raiz / "dist", "v4", {"surfaces.pck": "s3"}, skins="skins v4")
    d4 = montar.gerar_pacote("v4", raiz / "dist", raiz / "saida", anunciadas=["v4", "v3", "v2", "v1"])
    assert d4["arquivos"][montar.ARQUIVO_SKINS]["mudou"] and not d4["arquivos"][montar.ARQUIVO_SKINS]["novo"]
    # selo na página: "Novo arquivo" na v2, "Mudou nesta versão" na v4
    pagina = {"downloads": {n: [{"servico": "Um", "url": "", "sha256": ""}] for n in dados["arquivos"]},
              "arquivos": {n: {"instalacao": "Opcional"} for n in dados["arquivos"]}}
    c2 = cartao(montar.render_downloads(pagina, dados), montar.ARQUIVO_SKINS)
    c4 = cartao(montar.render_downloads(pagina, d4), montar.ARQUIVO_SKINS)
    assert "Novo arquivo" in c2 and "Mudou nesta versão" not in c2, c2
    assert "Mudou nesta versão" in c4 and "Novo arquivo" not in c4, c4


def teste_elements_publico_alterado(raiz):
    pasta = criar_versao(raiz / "dist", "v2", skins="skins")
    (pasta / "elements.data").write_bytes(b"outro")
    espera_erro(montar.gerar_pacote, "v2", raiz / "dist", raiz / "saida")


def teste_secao_skins(raiz):
    criar_versao(raiz / "dist", "v2", skins="skins v2")
    dados = montar.gerar_pacote("v2", raiz / "dist", raiz / "saida")
    html = montar.render_skins(dados)
    assert 'id="skins"' in html and "★Arma" in html and "Novo visual:</span> Visual Novo" in html
    assert "não pode aparecer" not in html and ".ecm" not in html and 'href="#download"' in html
    assert montar.render_skins({"skins": []}) == ""
    # agrupamento: um título por tipo + animação, sem repetir nos cartões
    skins = [{"nome": f"B{i}", "tipo": "Besta", "origem_nome": "Arco: Andrômeda", "subtipo": "Arco"} for i in range(3)]
    skins.append({"nome": "Sem troca", "origem_nome": "Outro"})
    auto = montar.render_skins({"skins": skins})
    assert auto.count('class="skins-grupo"') == 1 and "Bestas com animação de arco" in auto
    assert auto.count('class="grupo-skins"') == 2, "as skins sem troca de animação ficam num grupo sem título"
    assert auto.lower().count("animação de arco") == 1, "nada repetido nos cartões"
    assert "Arco Andrômeda" in auto and "Arco: Andrômeda" not in auto, "nome do visual sem ':'"
    definido = montar.render_skins({"skins": skins}, {"skins_grupos": {"Besta>Arco": "Bestas (arco)"}})
    assert "Bestas (arco)" in definido and "Bestas com animação de arco" not in definido
    assert montar.plural("Lâminas Duplas") == "Lâminas Duplas" and montar.plural("Funda") == "Fundas"


def teste_links_nova_aba(raiz):
    pacote = pacote_teste()
    html = montar.render_downloads(conteudo_teste(pacote), pacote)
    links = html.split("<a ")[1:]
    assert links and all('target="_blank"' in l and 'rel="noopener noreferrer"' in l for l in links)


SHA_INST = "a" * 64


def conteudo_instalador(**k):
    inst = {"versao": "v1.1.9", "novidades": ["Minimapa em três tamanhos"], "passos": [{"titulo": "Baixe", "texto": "e abra"}],
            "links": [{"servico": "Pixeldrain", "url": "https://pixeldrain.com/u/teste", "sha256": SHA_INST},
                      {"servico": "Mega", "url": "", "sha256": ""}]}
    inst.update(k)
    return {"versao": inst["versao"], "instalador": inst}


def aprovado(versao):
    return [], {"versao": versao, "nome": f"Instalador-Yakuza-{versao}.exe", "tamanho": 197_000_000, "sha256": SHA_INST,
                "data": "2026-12-01", "sincronizado_em": "2026-11-30"}


@contextlib.contextmanager
def avulsos_prontos(raiz, conteudo):
    """Pacote falso com os arquivos da versão, os links registrados e o instalador aprovado que os conferiu.
    Entrega (conferir do instalador, pacote)."""
    versao = conteudo["versao"]
    criar_versao(Path(raiz) / "dist", versao)
    pacote = montar.gerar_pacote(versao, Path(raiz) / "dist", Path(raiz) / "pacote")
    shas = {n: d["sha256"] for n, d in pacote["arquivos"].items()}

    def conferir(v):
        problemas, dados = aprovado(v)
        return problemas, dict(dados, avulsos=shas)

    montar.registrar_release(conteudo, pacote, conferir(versao)[1])
    with patch.object(montar, "PACOTE", Path(raiz) / "pacote"):
        yield conferir, pacote


def teste_sem_instalador(raiz):
    assert montar.preparar_instalador({"versao": "v9.9.9"}) is None
    assert montar.render_instalador(None) == "" and montar.arquivo_de_versao(None) is None
    assert montar.pendencias_instalador(None) == []


def teste_instalador_suspenso(raiz):
    c = conteudo_instalador()
    assert montar.suspensao(c) is None
    c["instalador"]["suspenso"] = {"titulo": "Instalador indisponível", "texto": "Use os avulsos.", "itens": ["Um"]}
    c["versao"] = "v9.9.9"  # a página pode anunciar versão maior que a do instalador
    html = montar.render_suspenso(montar.suspensao(c))
    assert "Instalador indisponível" in html and "<li>Um</li>" in html and ".exe" not in html and "href" not in html
    for ruim in ({}, {"titulo": "x"}, "sim"):
        c["instalador"]["suspenso"] = ruim
        espera_erro(montar.suspensao, c)
    del c["instalador"]["suspenso"]
    espera_erro(montar.preparar_instalador, c, aprovado)  # restaurar exige a mesma versão


def teste_instalador_aprovado(raiz):
    inst = montar.preparar_instalador(conteudo_instalador(), aprovado)
    html = montar.render_instalador(inst)
    assert SHA_INST in html and "197 MB" in html and "virustotal" not in html.lower()
    assert 'href="https://pixeldrain.com/u/teste"' in html and "Espelho · Mega <small>(em breve)" in html
    assert html.index("Pixeldrain") < html.index("Mega") and "Arquivos avulsos</h3>" not in html
    links = [l for l in html.split("<a ")[1:] if l.startswith('href="http') or l.startswith('class="botao')]
    assert links and all('target="_blank"' in l and 'rel="noopener noreferrer"' in l for l in links)
    assert 'href="#recursos"' in html, "link interno para as opções, na mesma aba"
    assert "editor desconhecido" in html and "Copiar comando" in html and "assinatura digital paga" not in html
    assert "É possível conferir se o arquivo é o mesmo que publicamos em três passos." in html
    assert "Executar assim mesmo</strong>.</p>\n    </details>" in html
    assert "Get-FileHash" in html and "100%" not in html
    assert len(montar.pendencias_instalador(inst)) == 1


def teste_instalador_json(raiz):
    inst = montar.preparar_instalador(conteudo_instalador(), aprovado)
    d = json.loads(montar.arquivo_de_versao(inst))
    assert d == {"formato": 1, "versao": "v1.1.9", "data": "2026-12-01", "novidades": ["Minimapa em três tamanhos"]}
    outro = montar.preparar_instalador(conteudo_instalador(links=[
        {"servico": "Pixeldrain", "url": "https://pixeldrain.com/u/x", "sha256": "b" * 64}]), aprovado)
    assert montar.arquivo_de_versao(outro) is None, "link de outro SHA-256 não anuncia a versão"
    assert any("ninguém será avisado" in p for p in montar.pendencias_instalador(outro))


def teste_instalador_reprovado(raiz):
    espera_erro(montar.preparar_instalador, conteudo_instalador(), lambda v: (["o .exe não confere com o relatório da montagem"], None))
    c = conteudo_instalador()
    c["instalador"]["versao"] = "v1.1.8"
    espera_erro(montar.preparar_instalador, c, aprovado)
    espera_erro(montar.preparar_instalador, conteudo_instalador(links=[]), aprovado)
    espera_erro(montar.preparar_instalador, conteudo_instalador(novidades=["x"] * 6), aprovado)
    espera_erro(montar.preparar_instalador, conteudo_instalador(novidades=["x" * 121]), aprovado)
    for ruim in ("veja https://site.example", "www.site.example", "<b>oi</b>", "linha\nnova", "", r"C:\pasta"):
        espera_erro(montar.preparar_instalador, conteudo_instalador(novidades=[ruim]), aprovado)
    espera_erro(montar.preparar_instalador, conteudo_instalador(video={"url": "javascript:alert(1)"}), aprovado)


def teste_instalador_porta_real(raiz):
    """A conferência de verdade reprova um instalador que não está montado."""
    problemas, _dados = montar.conferir_instalador("v0.0.1")
    assert problemas


def teste_instalador_video(raiz):
    inst = montar.preparar_instalador(conteudo_instalador(video={"url": "https://video.example/x", "titulo": "Vídeo <1>"}), aprovado)
    html = montar.render_instalador(inst)
    assert "instalador-video" in html and "Vídeo &lt;1&gt;" in html and "<iframe" not in html


# Opções públicas como o instalador montado as grava em pacote\conteudo\conteudo.json ("tela" é ajuste automático).
OPCOES_INSTALADOR = {
    "minimapa": {"valores": ["original", "compacto", "grande"], "padrao": "original"},
    "tela": {"formato": "tela", "padrao": ""},
    "gfx": {"formato": "lista", "valores": ["atordoamento", "bolhas_sacerdote", "catapulta"], "padrao": []},
    "trees": {"valores": [True, False], "padrao": False},
    "aneis": {"valores": [0, 30, 35, 2], "padrao": 0},
    "bestas": {"formato": "lista", "valores": [14891, 14887, 14892], "padrao": []},
    "skins_modo": {"valores": ["preset", "avancado"], "padrao": "preset"},
    "skins_avancadas": {"formato": "trocas", "padrao": []},
    **{f"fundo_{p}": {"valores": ["original", "tinta", "sombra"], "padrao": "original"}
       for p in ("equipe", "inventario", "personagem", "cla")},
    "grupo": {"valores": ["torii", "katanas", "dragao", "nenhuma"], "padrao": "torii"},
    "status": {"valores": ["original", "yakuza", "serpente"], "padrao": "original"},
    "chi": {"valores": ["original", "chama", "sakura"], "padrao": "original"},
}
# prévias do visual citadas pelo rascunho da página (as do instalador real ficam em previa/visual/<painel>/<estilo>.png)
PREVIAS_VISUAL = tuple(f"visual/{p}/{e}" for p, es in (("cla", ("original", "tinta", "sombra")),
                                                       ("grupo_mascote", ("torii", "katanas", "dragao")),
                                                       ("quadro_alvo", ("original", "yakuza", "serpente"))) for e in es)


def saida_instalador(raiz, versao="v9.9.9", opcoes=None, previas=("original", "compacto", "grande", "aneis_2") + PREVIAS_VISUAL,
                     edicao="publica"):
    """Saída falsa do instalador: relatório da montagem com o SHA-256 do conteudo.json e das prévias do pacote."""
    from PIL import Image, ImageDraw
    saida = Path(raiz) / "instalador_saida"
    pacote = saida / "pacote"
    (pacote / "conteudo").mkdir(parents=True)
    (pacote / "previa").mkdir()
    arquivos = {}

    def grava(nome, dados):
        (pacote / nome).write_bytes(dados)
        arquivos[nome] = hashlib.sha256(dados).hexdigest()

    grava("conteudo/conteudo.json", json.dumps({"versao": versao, "edicao": edicao,
                                                "opcoes": opcoes or OPCOES_INSTALADOR}).encode())
    (pacote / "conteudo" / "bestas").mkdir()
    grava("conteudo/bestas/receita.json", json.dumps({"skins": [
        {"alvo": a, "nome": f"★Besta {a}", "visual": "Arco: Andrômeda", "origem": {"id": 1, "nome": "x"},
         "campos": [[80, "str", "a", "b"], [8, "u32", 209, 96]]} for a in (14891, 14887, 14892)]}).encode())
    for i, nome in enumerate(previas):
        imagem = Image.new("RGBA", (60, 40), (0, 0, 0, 0))
        ImageDraw.Draw(imagem).ellipse((30 - 4 * i, 4, 50, 20 + 4 * i), fill=(200, 0, 0, 255))
        caminho = pacote / "previa" / f"{nome}.png"
        caminho.parent.mkdir(parents=True, exist_ok=True)
        imagem.save(caminho)
        grava(f"previa/{nome}.png", caminho.read_bytes())
    (saida / f"Instalador-Yakuza-{versao}.relatorio.json").write_text(json.dumps({"arquivos": arquivos}), encoding="utf-8")
    return saida


def prints_falsos(raiz, aprovado=True, faltando=()):
    """Pasta de prints com manifesto, como a do prints_configurador.ps1."""
    from PIL import Image
    pasta = Path(raiz) / "prints"
    pasta.mkdir(parents=True, exist_ok=True)
    abas = {}
    for i, (aba, _nome) in enumerate(montar.ABAS_CONFIGURADOR):
        if aba in faltando:
            continue
        if aba == "interface":  # animação (WebP animado), como as do prints_configurador.ps1
            caminho = pasta / f"{aba}.webp"
            quadros = [Image.new("RGB", (120, 90), (20, 10 + 40 * k, 10)) for k in range(3)]
            quadros[0].save(caminho, "WEBP", save_all=True, append_images=quadros[1:], duration=[500, 150, 900], loop=0)
        else:
            caminho = pasta / f"{aba}.png"
            Image.new("RGB", (120, 90), (20 + 10 * i, 10, 10)).save(caminho)
        abas[aba] = {"arquivo": caminho.name, "sha256": hashlib.sha256(caminho.read_bytes()).hexdigest(),
                     "versao": "v9.9.9", "aprovado": aprovado}
    (pasta / "prints.json").write_text(json.dumps({"abas": abas}), encoding="utf-8")
    return pasta


def tamanhos_falsos(rec, features=()):
    t = {f"recurso-{r['arte']}": (16, 9) for r in list(rec.get("interface", [])) + list(features) if "arte" in r}
    t.update({f"previa-{p['nome']}": (4, 3) for a in rec["abas"] for p in a.get("previas", [])})
    t.update({f"print-{a['id']}": (120, 90) for a in rec["abas"]})
    return t


def rascunho():
    return json.loads((montar.CONTEUDO / "instalador_rascunho.json").read_text(encoding="utf-8"))


def conteudo_com_recursos(recursos=None):
    c = conteudo_instalador(recursos=recursos if recursos is not None else rascunho()["instalador"]["recursos"],
                            skins_grupos=rascunho()["instalador"]["skins_grupos"])
    c["features"] = [{"arte": "a", "titulo": "Bloco", "texto": "t", "itens": ["i"]}]
    return c


def inst_aprovado(conteudo):
    return montar.preparar_instalador(conteudo, aprovado)


def teste_recursos_sem_instalador(raiz):
    c = conteudo_com_recursos()
    del c["instalador"]
    assert montar.preparar_recursos(c, None) is None
    html = montar.render_o_que_vem(c, None, {"recurso-a": (16, 9)})
    assert html == montar.render_recursos(c["features"], {"recurso-a": (16, 9)})
    assert "selo-recurso" not in html and "data-abas" not in html and "opcoes-grade" not in html


def teste_recursos_com_instalador(raiz):
    c = conteudo_com_recursos()
    dados = montar.dados_do_instalador("v9.9.9", saida_instalador(raiz))
    assert "tela" not in dados["opcoes"] and dados["opcoes"]["trees"] is None
    rec = montar.preparar_recursos(c, inst_aprovado(c), dados)
    img = Path(raiz) / "img"
    img.mkdir()
    tamanhos = montar.gerar_previas(rec["abas"], dados, img)
    assert sorted(p.name for p in img.iterdir()) == sorted(
        ["previa-aneis_2.webp", "previa-compacto.webp", "previa-grande.webp", "previa-original.webp"])
    assert len({tamanhos[f"previa-{n}"] for n in ("original", "compacto", "grande")}) == 1, "mesmo quadro para as três"
    tamanhos = tamanhos_falsos(rec, c["features"])
    pacote = dict(pacote_teste(), tamanho_total=1_769_000_000)
    skins = montar.skins_do_instalador(dados, c)
    html = montar.render_o_que_vem(c, rec, tamanhos, pacote, inst_aprovado(c), skins)
    inst_html = html[html.index('id="recursos-instalador"'):html.index('id="recursos-avulsos"')]
    avulsos = html[html.index('id="recursos-avulsos"'):]
    assert 'data-rotulo="Instalador"' in html and 'data-rotulo="Arquivos avulsos"' in html
    assert "Bloco" in avulsos and "selo-recurso" not in avulsos and "aba-cartao" not in avulsos
    # três blocos, nesta ordem
    i_porque, i_interface, i_config = (inst_html.index('class="porque"'), inst_html.index('class="bloco-titulo"'),
                                       inst_html.index('class="configurador"'))
    assert i_porque < i_interface < i_config
    interface = inst_html[i_interface:i_config]
    assert "<img" not in interface and interface.count('class="opcao-cartao"') == 3, "A interface: três cartões de texto, sem arte"
    assert "197 MB" in inst_html and "1,77 GB" in inst_html and "{tamanho" not in inst_html, "tamanhos da montagem"
    cartoes = re.findall(r'<article class="aba-cartao" id="aba-(\w+)"', inst_html)
    assert cartoes == [i for i, _n in montar.ABAS_CONFIGURADOR], cartoes
    assert inst_html.count("Só no instalador") == 1, "uma tag só, no bloco do Configurador"
    assert all(f'src="img/print-{a}.webp"' in inst_html for a, _n in montar.ABAS_CONFIGURADOR)
    tesouro = inst_html[inst_html.index('id="aba-tesouro"'):inst_html.index('id="aba-resumo"')]
    assert "selo-bonus" in tesouro and "selo-bonus" not in inst_html.replace(tesouro, "")
    skins_cartao = inst_html[inst_html.index('id="aba-skins"'):inst_html.index('id="aba-resolucao"')]
    assert skins_cartao.count('class="skin"') == 3 and "Bestas com animação de arco" in skins_cartao
    assert "Avançado" in skins_cartao and "elements.data" not in skins_cartao
    assert 'src="img/previa-aneis_2.webp"' in html and "img/previa-aneis_1" not in html


def teste_skins_nas_abas(raiz):
    """Até a v1.1.0 (elements.data público), a aba Arquivos avulsos ainda mostra a lista; desde a v1.2.0, não."""
    c = conteudo_com_recursos()
    rec = c["instalador"]["recursos"]
    tamanhos = tamanhos_falsos(rec, c["features"])
    antigo = {"skins": [{"nome": f"★B{i}", "tipo": "Besta", "origem_nome": "Arco: Andrômeda", "subtipo": "Arco"}
                        for i in range(3)], "tamanho_total": 10}
    inst = inst_aprovado(c)
    html = montar.render_o_que_vem(c, rec, tamanhos, antigo, inst, [])
    avulsos = html[html.index('id="recursos-avulsos"'):]
    assert avulsos.count('class="skin"') == 3 and "vêm juntas no <code>elements.data</code>" in avulsos
    novo = montar.render_o_que_vem(c, rec, tamanhos, {"skins": [], "tamanho_total": 10}, inst, [])
    assert 'id="skins"' not in novo and "elements.data" not in novo[novo.index('id="recursos-avulsos"'):]
    assert "Falta o título" in espera_erro(montar.skins_do_instalador, {"skins": [{"alvo": 1, "nome": "x",
                                                                                   "origem_nome": "y", "chave": "1>2"}]}, c)


def teste_opcoes_que_faltam_ou_sobram(raiz):
    c = conteudo_com_recursos()
    inst = inst_aprovado(c)
    dados = montar.dados_do_instalador("v9.9.9", saida_instalador(raiz))
    recursos = c["instalador"]["recursos"]["abas"]
    sem_arvores = json.loads(json.dumps(recursos))
    del next(r for r in sem_arvores if r["id"] == "efeitos")["cobre"]["trees"]
    assert "falta na página a opção trees" in espera_erro(montar.conferir_recursos, sem_arvores, dados["opcoes"])
    com_extra = recursos + [{"id": "x", "titulo": "X", "texto": "x", "cobre": {"cores": []}}]
    assert "cores, que o instalador não tem" in espera_erro(montar.conferir_recursos, com_extra, dados["opcoes"])
    sem_valor = json.loads(json.dumps(recursos))
    next(r for r in sem_valor if r["id"] == "efeitos")["cobre"]["gfx"].remove("catapulta")
    assert "valor catapulta da opção gfx" in espera_erro(montar.conferir_recursos, sem_valor, dados["opcoes"])
    duplicado = recursos + [{"id": "y", "titulo": "Y", "texto": "y", "cobre": {"trees": []}}]
    assert "mais de um recurso" in espera_erro(montar.conferir_recursos, duplicado, dados["opcoes"])
    # o instalador ganhou um tamanho de minimapa: a página tem de ser reequalizada
    opcoes = json.loads(json.dumps(OPCOES_INSTALADOR))
    opcoes["minimapa"]["valores"].append("enorme")
    outra = montar.dados_do_instalador("v9.9.9", saida_instalador(raiz / "b", opcoes=opcoes))
    assert "valor enorme da opção minimapa" in espera_erro(montar.preparar_recursos, c, inst, outra)


def teste_estrutura_das_abas(raiz):
    c = conteudo_com_recursos()
    inst = inst_aprovado(c)
    dados = montar.dados_do_instalador("v9.9.9", saida_instalador(raiz))

    def com(mudar):
        rec = json.loads(json.dumps(c["instalador"]["recursos"]))
        mudar(rec)
        return conteudo_com_recursos(rec)
    assert "nessa ordem" in espera_erro(montar.preparar_recursos, com(lambda r: r["abas"].reverse()), inst, dados)
    assert "nessa ordem" in espera_erro(montar.preparar_recursos, com(lambda r: r["abas"].pop()), inst, dados)
    assert "Por que o instalador" in espera_erro(montar.preparar_recursos, com(lambda r: r.pop("porque")), inst, dados)
    assert "cobre opções" in espera_erro(montar.preparar_recursos,
                                         com(lambda r: r["interface"][0].update(cobre={"trees": []})), inst, dados)
    assert "print da aba" in espera_erro(montar.preparar_recursos,
                                         com(lambda r: r["abas"][3].update(arte="x")), inst, dados)
    assert "instalador.recursos" in espera_erro(montar.preparar_recursos, conteudo_com_recursos([]), inst, dados)
    c2 = conteudo_com_recursos()
    c2["features"][0]["itens"].append("Anéis das torres")
    assert "só do instalador" in espera_erro(montar.preparar_recursos, c2, inst, dados), "avulsos não citam os anéis"


def teste_prints_do_configurador(raiz):
    c = conteudo_com_recursos()
    abas = c["instalador"]["recursos"]["abas"]
    img = Path(raiz) / "img"
    img.mkdir()
    tamanhos = montar.gerar_prints(abas, img, prints_falsos(raiz / "a"))
    assert set(tamanhos) == {f"print-{a}" for a, _n in montar.ABAS_CONFIGURADOR} | {"print-interface-0"}
    assert (img / "print-skins.webp").is_file() and not (img / "print-skins-0.webp").exists()
    from PIL import Image
    assert Image.open(img / "print-interface.webp").n_frames == 3, "a animação vai como está"
    assert Image.open(img / "print-interface-0.webp").n_frames == 1, "1º quadro, parado"
    rec = c["instalador"]["recursos"]
    html = montar.render_abas_configurador(rec, dict(tamanhos_falsos(rec), **tamanhos))
    cartao = html[html.index('id="aba-interface"'):html.index('id="aba-efeitos"')]
    assert '<source media="(prefers-reduced-motion: reduce)" srcset="img/print-interface-0.webp">' in cartao
    assert "prefers-reduced-motion" not in html[html.index('id="aba-efeitos"'):], "prints fixos sem <picture>"
    assert "Faltam os prints" in espera_erro(montar.gerar_prints, abas, img, Path(raiz) / "nada")
    assert "aba yokebones" in espera_erro(montar.gerar_prints, abas, img, prints_falsos(raiz / "b", faltando=("yokebones",)))
    assert "aprovar" in espera_erro(montar.gerar_prints, abas, img, prints_falsos(raiz / "c", aprovado=False))
    p = prints_falsos(raiz / "d")
    (p / "resumo.png").write_bytes(b"trocado")
    assert "mudou depois do manifesto" in espera_erro(montar.gerar_prints, abas, img, p)


def teste_avulsos_sem_skins(raiz):
    """v1.2.0: o pacote público ignora o elements.data, e os avulsos não podem citar as skins."""
    criar_versao(raiz / "dist", "v1.1.0", skins="skins")
    criar_versao(raiz / "dist", "v1.2.0", {"surfaces.pck": "s2"}, skins="skins")
    d = montar.gerar_pacote("v1.2.0", raiz / "dist", raiz / "saida", anunciadas=["v1.2.0", "v1.1.0"])
    assert montar.ARQUIVO_SKINS not in d["arquivos"] and d["skins"] == [], "v1.2.0 sem o elements.data"
    assert "elements" not in (raiz / "saida" / "pacote.json").read_text(encoding="utf-8")
    d11 = montar.gerar_pacote("v1.1.0", raiz / "dist", raiz / "saida", anunciadas=["v1.1.0"])
    assert montar.ARQUIVO_SKINS in d11["arquivos"], "a v1.1.0 continua com o elements.data"
    assert [montar.oferece_elements(v) for v in ("v1.0.0", "v1.1.0", "v1.2.0-beta", "v1.2.0", "v2.0.0", "v2")] == \
        [True, True, False, False, False, True]
    sem = {"skins": [], "arquivos": {n: {} for n in montar.ARQUIVOS_PUBLICOS}}
    montar.conferir_avulsos_sem_skins({"features": [{"itens": ["Barra de skills"]}], "passos": []}, sem)
    for texto in ("Skins de armas (opcional)", "copie o elements.data"):
        espera_erro(montar.conferir_avulsos_sem_skins, {"features": [{"itens": [texto]}], "passos": []}, sem)
    montar.conferir_avulsos_sem_skins({"features": [{"itens": ["Skins"]}], "passos": []},
                                      {"skins": [{"nome": "x"}], "arquivos": {}})


def teste_dados_do_instalador_conferidos(raiz):
    saida = saida_instalador(raiz / "a", previas=("original", "compacto", "grande") + PREVIAS_VISUAL)
    dados = montar.dados_do_instalador("v9.9.9", saida)
    assert "prévia aneis_2" in espera_erro(dados["previa"], "aneis_2")
    c = conteudo_com_recursos()
    recursos = montar.preparar_recursos(c, inst_aprovado(c), dados)
    img = Path(raiz) / "img"
    img.mkdir()
    assert "prévia aneis_2" in espera_erro(montar.gerar_previas, recursos["abas"], dados, img)
    assert [s["chave"] for s in dados["skins"]] == ["209>96"] * 3, "skins do preset vindas da receita do instalador"
    (saida / "pacote" / "previa" / "grande.png").write_bytes(b"trocada")
    assert "não confere" in espera_erro(dados["previa"], "grande")
    saida = saida_instalador(raiz / "b")
    (saida / "pacote" / "conteudo" / "conteudo.json").write_text("{}", encoding="utf-8")
    assert "não confere" in espera_erro(montar.dados_do_instalador, "v9.9.9", saida)
    assert "edição pública" in espera_erro(montar.dados_do_instalador, "v9.9.9", saida_instalador(raiz / "c", edicao="completa"))
    assert "não encontrado" in espera_erro(montar.dados_do_instalador, "v9.9.7", saida_instalador(raiz / "e"))


def teste_comparacao(raiz):
    c = conteudo_com_recursos()
    recursos = montar.blocos_com_comparacao(c["instalador"]["recursos"])
    assert montar.render_comparacao(recursos, None, pacote_teste()) == ""
    html = montar.render_comparacao(recursos, inst_aprovado(c), pacote_teste())
    assert 'id="comparar"' in html and "Qual escolher?" in html and ">Download</th>" in html
    assert "Não tem" in html[html.index(">Skins de armas</th>"):][:300]
    for rotulo in ("Minimapa", "Efeitos visuais", "Skins de armas", "Anéis das torres", "Depois de uma atualização do launcher"):
        assert f">{rotulo}</th>" in html, rotulo
    assert "Nenhum <code>.exe</code>" in html and "197 MB" in html


def teste_caminhos_de_instalacao(raiz):
    c = dict(conteudo_com_recursos(), passos=[{"titulo": "Copie", "texto": "à mão"}],
             arquivos={n: {"funcao": "f", "instalacao": "Obrigatório", "destino": "raiz"} for n in montar.ARQUIVOS_PUBLICOS})
    manual = montar.render_instalacao(c, None, pacote_teste())
    assert "data-abas" not in manual and montar.INTRO_MANUAL in manual and "Copie" in manual
    html = montar.render_instalacao(c, inst_aprovado(c), pacote_teste())
    assert "data-abas" in html and html.index('id="instalar-instalador"') < html.index('id="instalar-avulsos"')
    assert "Baixe" in html and "Copie" in html and 'class="arquivos"' in html and montar.INTRO_SEM_INSTALADOR in html


def teste_acoes_do_topo(raiz):
    pacote = pacote_teste()
    sem = montar.render_acoes_hero("v9.9.9", None, pacote)
    assert 'href="#download">Baixar v9.9.9 <small>0,01 GB</small>' in sem and 'href="#instalacao">Como instalar' in sem
    com = montar.render_acoes_hero("v9.9.9", inst_aprovado(conteudo_com_recursos()), pacote)
    assert 'href="#instalador">Baixar o instalador v9.9.9' in com and 'href="#instalar-avulsos">Ou use os arquivos avulsos' in com


def teste_site_completo_com_instalador(raiz):
    """A página atual: o instalador em primeiro lugar, os arquivos avulsos como alternativa e o aviso assinado."""
    conteudo = json.loads((montar.CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))
    assinar, kp, _ = chave_de_teste(raiz)
    saida = saida_instalador(raiz, versao=conteudo["versao"])
    destino = Path(raiz) / "site"
    with avulsos_prontos(raiz, conteudo) as (conferir, pacote):
        montar.montar_site(destino, conteudo, conferir, saida, prints_falsos(raiz), assinar=assinar, publica=kp)
    html = (destino / "index.html").read_text(encoding="utf-8")
    for trecho in ('href="#instalador">Baixar o instalador', 'href="#instalar-avulsos"', SHA_INST,
                   "img/previa-grande.webp", "img/print-skins.webp", 'class="porque"', 'id="comparar"',
                   'class="lista-arquivos"', "recursos-avulsos", "Só no instalador", "os arquivos obrigatórios e os opcionais",
                   *(d["sha256"] for d in pacote["arquivos"].values()),
                   *(f'{montar.RELEASES}{conteudo["versao"]}/{n}"' for n in montar.AVULSOS_DA_VERSAO)):
        assert trecho in html, trecho
    assert html.index('id="instalador"') < html.index('class="lista-arquivos"'), "instalador antes dos avulsos"
    for trecho in ('shaders.pck"', 'elements.data"', "(em breve)", "pixeldrain", "mega.nz"):
        assert trecho not in html, trecho
    avulsos = html[html.index('id="recursos-avulsos"'):html.index('id="comparar"')]
    assert "skin estendida" not in avulsos.lower() and "skins de" not in avulsos.lower(), "avulsos sem skins"
    assert (destino / "img" / "previa-aneis_2.webp").is_file() and (destino / "img" / "print-resumo.webp").is_file()
    assert '<section class="secao" id="skins">' not in html and '<a href="#skins">Skins</a>' not in html
    assert 'id="skins"' not in html, "v1.2.0: sem a lista das skins nos arquivos avulsos"


def teste_avulsos_bloqueios(raiz):
    """Sem os dois arquivos aprovados e com o link oficial, a página não é montada."""
    assinar, kp, _ = chave_de_teste(raiz)
    conteudo = conteudo_com_link()
    saida, prints = saida_instalador(raiz, versao=conteudo["versao"]), prints_falsos(raiz)

    with avulsos_prontos(raiz, conteudo) as (conferir, pacote):
        def montar_em(c, conferir=conferir):
            montar.montar_site(Path(raiz) / "site", c, conferir, saida, prints, assinar=assinar, publica=kp)

        def mudado(**mudancas):
            c = json.loads(json.dumps(conteudo))
            c["downloads"]["interfaces.pck"][0].update(mudancas)
            return c

        base = montar.RELEASES
        for ruim in ({"url": ""}, {"sha256": "0" * 64}, {"url": f"{base}v1.3.0-beta/interfaces.pck"},
                     {"url": f"{base}{conteudo['versao']}/surfaces.pck"}, {"url": "https://exemplo.invalid/interfaces.pck"}):
            assert "interfaces.pck" in espera_erro(montar_em, mudado(**ruim)), ruim
        assert "não é o conferido" in espera_erro(montar_em, conteudo, aprovado)

        # registrar-release: os dois arquivos, e os mesmos que o instalador conferiu
        dados = conferir(conteudo["versao"])[1]
        um = dict(pacote, arquivos={"interfaces.pck": pacote["arquivos"]["interfaces.pck"]})
        espera_erro(montar.registrar_release, conteudo, um, dados)
        espera_erro(montar.registrar_release, conteudo, {"arquivos": {}}, dados)
        espera_erro(montar.registrar_release, conteudo, pacote, aprovado(conteudo["versao"])[1])
        assert not (Path(raiz) / "site").exists()

        # arquivo igual ao de uma release anterior com avulsos: o link pode ser reaproveitado
        nova = json.loads(json.dumps(conteudo))
        nova["versao"] = nova["instalador"]["versao"] = "v1.3.0-beta3"
        nova["instalador"]["links"][0]["url"] = f"{base}v1.3.0-beta3/Instalador-Yakuza-v1.3.0-beta3.exe"
        pacote3 = dict(pacote, versao="v1.3.0-beta3")
        (Path(raiz) / "pacote" / "pacote.json").write_text(json.dumps(pacote3), encoding="utf-8")
        saida3 = saida_instalador(Path(raiz) / "b3", versao="v1.3.0-beta3")
        montar.montar_site(Path(raiz) / "site3", nova, conferir, saida3, prints, assinar=assinar, publica=kp)
        html = (Path(raiz) / "site3" / "index.html").read_text(encoding="utf-8")
        assert f"{base}{conteudo['versao']}/interfaces.pck" in html


def teste_site_instalador_suspenso(raiz):
    """Bloqueia a suspensão e o link trocado sem recorrer a avulsos."""
    assinar, kp, _ED = chave_de_teste(raiz)
    conteudo = conteudo_com_link()
    saida, prints = saida_instalador(raiz, versao=conteudo["versao"]), prints_falsos(raiz)

    with avulsos_prontos(raiz, conteudo) as (conferir, _pacote):
        def montar_em(nome, c):
            destino = Path(raiz) / nome
            montar.montar_site(destino, c, conferir, saida, prints, assinar=assinar, publica=kp)
            return (destino / "index.html").read_text(encoding="utf-8"), (destino / "instalador.json").read_bytes()

        antes, versao_antes = montar_em("antes", conteudo)
        suspenso = json.loads(json.dumps(conteudo))
        suspenso["instalador"]["suspenso"] = {"titulo": "Instalador indisponível", "texto": "Faça Desfazer antes."}
        espera_erro(montar_em, "suspenso", suspenso)
        conteudo["instalador"]["links"][0]["url"] += ".outro"
        espera_erro(montar_em, "divergente", conteudo)


def problemas_falsos(n):
    return [{"pergunta": f"Pergunta {i}", "resposta": f"Resposta {i}"} for i in range(n)]


def teste_historico_recolhido(raiz):
    """A versão atual à vista; as anteriores atrás de "Ver versões anteriores (N)", com o texto no HTML."""
    seis = {"changelog": [{"versao": f"v1.{i}", "texto": f"texto {i}"} for i in range(5, -1, -1)]}
    h = montar.render_changelog(seis)
    assert h.count('<details class="mais">') == 1 and "Ver versões anteriores (5)</summary>" in h, h
    assert h.index("v1.5") < h.index('<details class="mais">') < h.index("v1.4"), "só a atual fora do bloco"
    assert all(f"texto {i}" in h for i in range(6)), "o texto recolhido continua no HTML (busca do navegador)"
    um = montar.render_changelog({"changelog": seis["changelog"][:1]})
    assert "<details" not in um and "v1.5" in um, um
    assert "<details" not in montar.render_changelog({"changelog": []})


def teste_problemas_recolhidos(raiz):
    """Os problemas_visiveis primeiros abertos; o resto atrás de "Ver mais problemas (N)"."""
    h = montar.render_problemas({"problemas": problemas_falsos(14)})
    antes, depois = h.split('<details class="mais">')
    assert antes.count("<details>") == 4 and "Ver mais problemas (10)</summary>" in depois and depois.count("<details>") == 10
    assert all(f"Resposta {i}" in h for i in range(14)), "o texto recolhido continua no HTML"
    assert "mais" not in montar.render_problemas({"problemas": problemas_falsos(3)}), "3 de 4: sem controle"
    assert "mais" not in montar.render_problemas({"problemas": problemas_falsos(4)}), "4 de 4: sem controle"
    h2 = montar.render_problemas({"problemas": problemas_falsos(5), "problemas_visiveis": 2})
    assert "Ver mais problemas (3)</summary>" in h2, h2
    for ruim in (0, -1, 2.5, "4", True, None):
        try:
            montar.render_problemas({"problemas": problemas_falsos(5), "problemas_visiveis": ruim})
            raise AssertionError(f"problemas_visiveis={ruim!r} aceito")
        except montar.ErroMontagem as e:
            assert "problemas_visiveis" in str(e), e
    conteudo = json.loads((montar.CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))
    assert conteudo.get("problemas_visiveis") == 4, "conteudo.json com problemas_visiveis"


def teste_termos_com_e_sem_instalador(raiz):
    pagina = Path(raiz) / "index.html"
    for texto, com, sem in (("anéis das torres e a distância de alcance", True, False), ("skins e elements.data", True, True),
                            ("importe a extensão .yakext", False, False), ("gfx/yakuza_alcance", False, False),
                            ("copie o shaders.pck", False, False), ("C:\\\\Users", False, False)):
        pagina.write_text(texto, encoding="utf-8")
        for modo, passa in ((True, com), (False, sem)):
            try:
                montar.verificar_conteudo_extra(raiz, modo)
                ok = True
            except montar.ErroMontagem:
                ok = False
            assert ok == passa, (texto, modo)


def teste_versao_sem_arquivo_alterado(raiz):
    pacote = pacote_teste(mudou=())
    pacote["anterior"] = "v9.9.8"
    html = montar.render_orientacao(pacote)
    assert "Já tem a v9.9.8" in html and "não é preciso baixar nada" in html and "Mudou nesta versão" not in html
    pacote = pacote_teste()
    pacote["anterior"] = "v9.9.8"
    assert "Mudou nesta versão" in montar.render_orientacao(pacote)


def teste_rascunho_do_instalador(raiz):
    r = json.loads((montar.CONTEUDO / "instalador_rascunho.json").read_text(encoding="utf-8"))
    cfg = r["instalador"]
    conteudo = {"versao": cfg["versao"], "instalador": cfg}
    inst = montar.preparar_instalador(conteudo, lambda v: ([], dict(aprovado(v)[1], versao=v)))
    texto = (montar.render_instalador(inst) + json.dumps(r["changelog"], ensure_ascii=False)
             + json.dumps(cfg["problemas"], ensure_ascii=False) + json.dumps(cfg["recursos"], ensure_ascii=False)
             + json.dumps(cfg["passos"], ensure_ascii=False)).lower()
    assert not [t for t in montar.TERMOS_EXTRAS if t in texto]
    assert "recursos exclusivos" in texto and "anéis das torres" in texto and "skins de armas" in texto
    assert montar.arquivo_de_versao(inst) is None, "sem link, ninguém é avisado"


def chave_de_teste(raiz):
    """Par de chaves de teste (semente em hex) e o assinador do aviso que usa o processo isolado com ela."""
    import os
    import ed25519 as ED
    semente = os.urandom(32)
    k, kp = Path(raiz) / "teste.key", Path(raiz) / "teste.pub"
    k.write_text(semente.hex(), encoding="ascii")
    kp.write_text(ED.chave_publica(semente).hex(), encoding="ascii")
    return (lambda b: montar.AS.assinar(b, "aviso", arquivo_chave=str(k))), kp, ED


def conteudo_com_link():
    conteudo = json.loads((montar.CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))
    v = conteudo["versao"]
    conteudo["instalador"] = dict(rascunho()["instalador"], versao=v, links=[
        {"servico": "GitHub", "url": f"{montar.RELEASES}{v}/Instalador-Yakuza-{v}.exe", "sha256": SHA_INST}])
    return conteudo


def teste_site_assina_arquivo_de_versao(raiz):
    """Com link válido, o site leva o instalador.json e o instalador.sig, que confere com a chave pública."""
    assinar, kp, ED = chave_de_teste(raiz)
    conteudo = conteudo_com_link()
    with avulsos_prontos(raiz, conteudo) as (conferir, _pacote):
        destino = Path(raiz) / "site"
        montar.montar_site(destino, conteudo, conferir, saida_instalador(raiz, versao=conteudo["versao"]),
                           prints_falsos(raiz), assinar=assinar, publica=kp)
        dados, sig = (destino / "instalador.json").read_bytes(), (destino / "instalador.sig").read_bytes()
        pub = bytes.fromhex(kp.read_text(encoding="ascii"))
        assert len(sig) == 64 and ED.verificar(pub, b"yakuza-aviso-v1\n" + dados, sig), "assinatura do aviso"
        assert not ED.verificar(pub, dados, sig), "a assinatura do aviso não vale como manifesto"
        assert json.loads(dados)["versao"] == conteudo["versao"]
        assert montar.registro_da_montagem(destino).is_file() and not (destino / "site.montagem.json").exists()
        montar.conferir_montagem(destino, exigir_ambiente=False)
        # assinatura que não confere com a chave pública do programa: nada é gravado
        outra = Path(raiz) / "outra.pub"
        outra.write_text(ED.chave_publica(b"\x01" * 32).hex(), encoding="ascii")
        antes = (destino / "index.html").read_bytes()
        erro = espera_erro(montar.montar_site, destino, conteudo, conferir,
                           saida_instalador(Path(raiz) / "b", versao=conteudo["versao"]), prints_falsos(Path(raiz) / "b"),
                           assinar=assinar, publica=outra)
        assert "não confere" in erro and (destino / "index.html").read_bytes() == antes


def teste_site_sem_chave_nao_monta(raiz):
    """Sem a chave das atualizações, o site com arquivo de versão não é montado e o anterior fica."""
    destino = Path(raiz) / "site"
    destino.mkdir()
    (destino / "index.html").write_text("anterior", encoding="utf-8")
    conteudo = conteudo_com_link()

    with avulsos_prontos(raiz, conteudo) as (conferir, _pacote):
        def sem_chave(_b):
            raise montar.AS.ErroAssinatura("A chave privada (atualizacoes) não está em X.")
        erro = espera_erro(montar.montar_site, destino, conteudo, conferir,
                           saida_instalador(raiz, versao=conteudo["versao"]), prints_falsos(raiz), assinar=sem_chave)
        assert "não pôde ser assinado" in erro and "ignoram o aviso" in erro
        assert (destino / "index.html").read_text(encoding="utf-8") == "anterior"
        assert not list(Path(raiz).glob("site*.tmp*")), "sem sobra da montagem"


def teste_site_anterior_preservado(raiz):
    """Instalador reprovado: a montagem aborta antes de tocar no site que já existe."""
    destino = Path(raiz) / "site"
    destino.mkdir()
    (destino / "index.html").write_text("anterior", encoding="utf-8")
    conteudo = json.loads((montar.CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))
    conteudo["instalador"] = dict(conteudo_instalador()["instalador"], versao=conteudo["versao"])
    with avulsos_prontos(raiz, conteudo):
        erro = espera_erro(montar.montar_site, destino, conteudo, lambda v: (["não confere"], None))
    assert "não confere" in erro, erro
    assert (destino / "index.html").read_text(encoding="utf-8") == "anterior"


# ---------------------------------------------------------------- GitHub

def gh(nome, sha, versao="v1.2.0"):
    return {"servico": "GitHub", "url": f"{montar.RELEASES}{versao}/{nome}", "sha256": sha}


def teste_so_github_desde_v120(raiz):
    pacote = pacote_teste()
    conteudo = conteudo_teste(pacote)
    conteudo["versao"] = "v1.2.0"
    for n in montar.ARQUIVOS_PUBLICOS:
        conteudo["downloads"][n].append(gh(n, pacote["arquivos"][n]["sha256"]))
    html = montar.render_downloads(conteudo, pacote)
    s = cartao(html, "surfaces.pck")
    assert "Baixar · GitHub" in s and "um.test" not in s and "dois.test" not in s and "Espelho" not in s
    assert f'href="{montar.RELEASES}v1.2.0/surfaces.pck"' in s and montar.pendencias_download(conteudo, pacote) == []
    for n in montar.ARQUIVOS_PUBLICOS:  # sem o link do GitHub: (em breve), mesmo com Pixeldrain e Mega registrados
        conteudo["downloads"][n] = [o for o in conteudo["downloads"][n] if o["servico"] != "GitHub"]
    s = cartao(montar.render_downloads(conteudo, pacote), "surfaces.pck")
    assert "Baixar · GitHub <small>(em breve)" in s and "um.test" not in s
    conteudo["downloads"]["surfaces.pck"] = [{"servico": "GitHub", "url": "https://outro.example/surfaces.pck",
                                             "sha256": pacote["arquivos"]["surfaces.pck"]["sha256"]}]
    s = cartao(montar.render_downloads(conteudo, pacote), "surfaces.pck")
    assert "(em breve)" in s and "outro.example" not in s, "link do GitHub precisa ser de uma release"


def teste_instalador_github_e_desligar(raiz):
    c = conteudo_instalador(versao="v1.2.0", links=[{"servico": "Pixeldrain", "url": "https://pixeldrain.com/u/x", "sha256": SHA_INST},
                                                    gh("Instalador-Yakuza-v1.2.0.exe", SHA_INST)])
    inst = montar.preparar_instalador(c, aprovado)
    html = montar.render_instalador(inst)
    assert "Baixar instalador · GitHub" in html and "pixeldrain" not in html and "Espelho" not in html
    assert "Atualizar automaticamente" in html and "Só avisar" in html and "Não verificar" in html
    d = json.loads(montar.arquivo_de_versao(inst))
    assert "atualizacao_automatica" not in d, "ligada: o campo nem aparece"
    c["instalador"]["atualizacao_automatica"] = False
    d = json.loads(montar.arquivo_de_versao(montar.preparar_instalador(c, aprovado)))
    assert d["atualizacao_automatica"] is False and d["versao"] == "v1.2.0" and set(d) == {"formato", "versao", "data", "novidades", "atualizacao_automatica"}
    c["instalador"]["atualizacao_automatica"] = "nao"
    espera_erro(montar.preparar_instalador, c, aprovado)


def teste_extensoes_revogadas(raiz):
    h = "e" * 64
    assert montar.conferir_revogadas([h, h]) == [h]
    for ruim in (["E" * 64], ["x"], "texto", [f"{i:064x}" for i in range(65)]):
        try:
            montar.conferir_revogadas(ruim)
            raise AssertionError(f"aceitou {str(ruim)[:30]}")
        except montar.ErroMontagem:
            pass
    inst = {"versao": "v1.2.0", "data": "2026-12-02", "novidades": ["x"], "sha256": "f" * 64,
            "links": [{"servico": "Espelho", "url": "https://exemplo.test/x", "sha256": "f" * 64}], "extensoes_revogadas": [h]}
    d = json.loads(montar.arquivo_de_versao(inst))
    assert d["extensoes_revogadas"] == [h]
    inst["extensoes_revogadas"] = []
    assert "extensoes_revogadas" not in json.loads(montar.arquivo_de_versao(inst))


def teste_links_so_https(raiz):
    sha = "a" * 64
    assert not montar.link_valido({"servico": "Espelho", "url": "http://exemplo.test/x", "sha256": sha}, sha)
    assert not montar.link_valido({"servico": "Espelho", "url": "javascript:alert(1)", "sha256": sha}, sha)
    assert montar.link_valido({"servico": "Espelho", "url": "https://exemplo.test/x", "sha256": sha}, sha)


def teste_registrar_release(raiz):
    pacote = pacote_teste()
    conteudo = conteudo_teste(pacote)
    conteudo["versao"] = "v1.2.3"
    conteudo["downloads"]["gfx.pck"].insert(0, gh("gfx.pck", pacote["arquivos"]["gfx.pck"]["sha256"], "v1.2.0"))
    conteudo["instalador"] = {"links": [{"servico": "GitHub", "url": "", "sha256": ""}]}
    enviar = montar.registrar_release(conteudo, pacote, {"nome": "Instalador-Yakuza-v1.2.3.exe", "sha256": SHA_INST})
    nomes = [n for n, _ in enviar]
    assert "gfx.pck" not in nomes and "surfaces.pck" in nomes and "Instalador-Yakuza-v1.2.3.exe" in nomes
    assert conteudo["downloads"]["gfx.pck"][0]["url"].endswith("/v1.2.0/gfx.pck"), "o que não mudou fica na release antiga"
    assert conteudo["downloads"]["surfaces.pck"][0] == gh("surfaces.pck", pacote["arquivos"]["surfaces.pck"]["sha256"], "v1.2.3")
    assert conteudo["instalador"]["links"][0]["url"] == f"{montar.RELEASES}v1.2.3/Instalador-Yakuza-v1.2.3.exe"
    assert montar.registrar_release(conteudo, pacote, {"nome": "Instalador-Yakuza-v1.2.3.exe", "sha256": SHA_INST}) == []

    conteudo["versao"] = "v1.3.0-beta"
    espera_erro(montar.registrar_release, conteudo, pacote, aprovado(conteudo["versao"])[1])
    espera_erro(montar.registrar_release, conteudo, {"arquivos": {}}, aprovado("v1.2.2")[1])


def teste_redirecionamento(raiz):
    d = montar.gerar_redirecionamento("https://interface-yakuza.github.io/", raiz / "redir")
    assert (d / "_redirects").read_text(encoding="utf-8") == "/* https://interface-yakuza.github.io/:splat 301\n"
    assert 'url=https://interface-yakuza.github.io/' in (d / "index.html").read_text(encoding="utf-8")


def teste_textos_github(raiz):
    modelo = (montar.BASE / "modelo.html").read_text(encoding="utf-8")
    assert "{{repositorio}}" in modelo and "tente o outro" not in modelo and "baixe de novo" in modelo
    c = json.loads((montar.CONTEUDO / "conteudo.json").read_text(encoding="utf-8"))
    assert c["site_url"] == "https://interface-yakuza.github.io"
    assert all(o["servico"] == "GitHub" for o in c["instalador"]["links"])
    assert not any("outra opção" in p["resposta"] for p in c["problemas"])


def teste_site_github(raiz):
    from unittest.mock import patch
    import os
    import subprocess
    remoto = raiz / "site.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True, capture_output=True)
    site = raiz / "site"
    (site / "img").mkdir(parents=True)
    (site / "index.html").write_text("<p>oi</p>", encoding="utf-8")
    (site / "img" / "a.webp").write_bytes(b"x")
    destino = raiz / "clone"
    env = dict(os.environ, GIT_AUTHOR_NAME="Teste", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="Teste", GIT_COMMITTER_EMAIL="t@example.invalid")
    antigo = dict(os.environ)
    os.environ.update(env)
    try:
        assert "Monte o site de novo" in espera_erro(montar.preparar_site_github, site, destino, remoto, False)
        with patch.object(montar.PJ, "no_ambiente_da_montagem", return_value=False):
            montar.registrar_montagem(site)
        assert "fora do ambiente" in espera_erro(montar.preparar_site_github, site, destino, remoto)
        (site / "img" / "a.webp").write_bytes(b"y")
        assert "mudou depois da montagem" in espera_erro(montar.preparar_site_github, site, destino, remoto, False)
        (site / "img" / "a.webp").write_bytes(b"x")
        (site / "instalador.json").write_bytes(b"{}")
        montar.registrar_montagem(site)
        assert "sem o instalador.sig" in espera_erro(montar.preparar_site_github, site, destino, remoto, False)
        (site / "instalador.json").unlink()
        montar.registrar_montagem(site)
        ref = montar.preparar_site_github(site, destino, remoto, False)
        arquivos = subprocess.run(["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=destino, capture_output=True, text=True).stdout.split()
        assert ref and sorted(arquivos) == [".nojekyll", "img/a.webp", "index.html"], arquivos
        ramo = subprocess.run(["git", "branch", "--show-current"], cwd=destino, capture_output=True, text=True).stdout.strip()
        assert ramo == "main", ramo
        assert montar.preparar_site_github(site, destino, remoto, False) is None, "sem mudança, sem commit"
        (site / "index.html").write_text("<p>novo</p>", encoding="utf-8")
        montar.registrar_montagem(site)
        assert montar.preparar_site_github(site, destino, remoto, False)
    finally:
        os.environ.clear()
        os.environ.update(antigo)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    testes = [v for k, v in globals().items() if k.startswith("teste_")]
    for teste in testes:
        with tempfile.TemporaryDirectory() as pasta:
            teste(Path(pasta))
        print(f"OK  {teste.__name__}")
    print(f"{len(testes)} testes passaram")


if __name__ == "__main__":
    main()
