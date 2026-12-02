"""Recursos do instalador. Cada módulo diz a edição, as opções e o que quer no jogo para as opções escolhidas.

Os módulos só contribuem para um plano (o que cada arquivo do jogo deve ter). Aplicar, desfazer, conferir, reparar e
atualizar são a mesma operação do núcleo: levar o jogo do estado atual ao plano.
"""
import struct

import conteudo as CT
import dados_jogo as D
import radar as R
import skins_armas as SA
import skins_avancadas as SKA

MINIMAPAS = ("original", "compacto", "grande")


class Plano:
    """O que o jogo deve ter. camadas: {pacote: [Camada]}; inteiros: {arquivo: função que devolve os bytes};
    campos: {arquivo: [(texto da opção, função(dados) -> [(posição, bytes)])]}; soltos: {arquivo: (função, sha256)};
    interfaces_extra: {nome no interfaces.pck: bytes} que os módulos pedem por cima da camada do tema (camada 'opcoes')."""

    def __init__(self):
        self.camadas = {}
        self.inteiros = {}
        self.campos = {}
        self.soltos = {}
        self.interfaces_extra = {}
        self.abertos = []
        self.avisos = []        # avisos que não impedem (ex.: skin do modo Avançado que deixou de valer)
        self.jogo = None        # pasta do jogo, posta pelo núcleo antes de planejar
        self._pacotes = None

    def pacotes(self):
        """Pacotes do jogo para conferir modelos (abertos uma vez, avisos na lista, nunca na saída)."""
        if self._pacotes is None:
            self._pacotes = SA.Pacotes(self.jogo, aviso=lambda m: None)
        return self._pacotes

    def fechar(self):
        for f in self.abertos:
            f.close()
        self.abertos = []
        if self._pacotes is not None:
            self._pacotes.fechar()
            self._pacotes = None


class Modulo:
    id = ""
    edicao = "publica"      # 'publica' ou 'completa'
    opcoes = {}             # {nome: {"valores": [...], "padrao": x, "texto": ...}}
    proibido_na_publica = ()  # extras: textos/arquivos que não podem aparecer na edição pública

    @staticmethod
    def contribuir(plano, opcoes, conteudo):
        raise NotImplementedError


class Tema(Modulo):
    """Interface Yakuza: surfaces.pck e interfaces.pck por diferenças, com o minimapa escolhido."""
    id = "tema"
    opcoes = {"minimapa": {"valores": list(MINIMAPAS), "padrao": "original", "texto": "Tamanho do minimapa"},
              # Tela do jogo com a escala da interface ligada ("1920x1080"); "" = escala desligada, nada a ajustar.
              "tela": {"formato": "tela", "padrao": "", "texto": "Tela do jogo"}}

    @staticmethod
    def contribuir(plano, opcoes, conteudo):
        tam = opcoes["minimapa"]
        base = conteudo.info.get("minimapa_base", "grande")  # o tamanho que já vem nos pacotes da versão
        plano.camadas["surfaces.pck"] = [CT.camada_do_tema(conteudo, "surfaces.pck", plano.abertos)]
        if tam != base:
            tga = conteudo.ler(f"minimapa/{tam}/minimapdir.tga")
            plano.camadas["surfaces.pck"].append(
                CT.camada_de_arquivos("opcoes", {"surfaces\\ingame\\minimapdir.tga": tga}))

        # interfaces.pck por diferenças, como o surfaces.pck: a camada do tema (com as entradas que a versão tira) e,
        # por cima, a camada 'opcoes' (map.xml escolhido + interfaces_extra), fechada depois de todos os módulos
        plano.camadas["interfaces.pck"] = [CT.camada_do_tema(conteudo, "interfaces.pck", plano.abertos)]
        do_tema = CT.ler_do_tema(conteudo, "interfaces.pck", "interfaces\\map.xml")
        mapa = do_tema if tam == base else conteudo.ler(f"minimapa/{tam}/map.xml")
        if opcoes["tela"]:
            mapa = R.ajustar_mapa(mapa, *(int(v) for v in opcoes["tela"].split("x")))
        if mapa != do_tema:
            plano.interfaces_extra["interfaces\\map.xml"] = mapa


class Visual(Modulo):
    """Fundos dos painéis, imagem do grupo, faixa embaixo do HP/MP e ícones de chi.

    Uma camada 'visual' no surfaces.pck, depois da do tema, só com as texturas que diferem do padrão: com tudo no
    padrão, nada a mais é gravado (byte a byte o de hoje). As texturas vêm do conteúdo (visual\\visual.json, gerado
    por tema_yakuza\\visual.py)."""
    id = "visual"
    # opção -> painel no visual.json
    PAINEIS = {"fundo_equipe": "equipe_fundo", "fundo_inventario": "inventario", "fundo_personagem": "personagem",
               "fundo_habilidades": "habilidades", "fundo_cla": "cla", "grupo": "grupo_mascote", "status": "quadro_alvo", "chi": "icone_chi"}
    _FUNDO = ["original", "tinta", "sombra"]
    opcoes = {"fundo_equipe": {"valores": _FUNDO, "padrao": "original", "texto": "Fundo da equipe"},
              "fundo_inventario": {"valores": _FUNDO, "padrao": "original", "texto": "Fundo do inventário"},
              "fundo_personagem": {"valores": _FUNDO, "padrao": "original", "texto": "Fundo do personagem"},
              "fundo_habilidades": {"valores": _FUNDO, "padrao": "original", "texto": "Fundo das habilidades"},
              "fundo_cla": {"valores": _FUNDO, "padrao": "original", "texto": "Fundo do clã"},
              "grupo": {"valores": ["torii", "katanas", "dragao", "nenhuma"], "padrao": "torii",
                        "texto": "Imagem do grupo"},
              "status": {"valores": ["original", "yakuza", "serpente"], "padrao": "original",
                         "texto": "Imagem do HP e MP"},
              "chi": {"valores": ["original", "chama", "sakura"], "padrao": "original", "texto": "Ícones de chi"}}

    @staticmethod
    def arquivos(opcoes, conteudo):
        """{nome no surfaces.pck: rel no conteúdo} das escolhas fora do padrão."""
        man = conteudo.json("visual/visual.json")
        r = {}
        for opcao, painel in Visual.PAINEIS.items():
            escolha = opcoes[opcao]
            if escolha == Visual.opcoes[opcao]["padrao"]:
                continue
            for caminho, a in man["paineis"][painel]["estilos"][escolha]["arquivos"].items():
                r[caminho.lower()] = "visual/" + a["arquivo"]
        return r

    @staticmethod
    def contribuir(plano, opcoes, conteudo):
        arqs = Visual.arquivos(opcoes, conteudo)
        # texturas vão numa camada do surfaces.pck; XML (o teammain.xml do grupo sem imagem) por cima do interfaces.pck
        sup = {n: conteudo.ler(rel) for n, rel in arqs.items() if n.startswith("surfaces\\")}
        plano.interfaces_extra.update({n: conteudo.ler(rel) for n, rel in arqs.items() if n.startswith("interfaces\\")})
        if sup:
            plano.camadas.setdefault("surfaces.pck", []).append(CT.camada_de_arquivos("visual", sup))


class Gfx(Modulo):
    """Efeitos do gfx.pck, cada um escolhido à parte. Uma camada só, com as entradas dos escolhidos."""
    id = "gfx"
    opcoes = {"gfx": {"formato": "lista", "valores": [], "padrao": [], "texto": "Efeitos visuais"}}  # valores: do conteúdo

    @staticmethod
    def contribuir(plano, opcoes, conteudo):
        ligados = opcoes["gfx"]
        if ligados:
            nomes = {n for e in conteudo.json("gfx/efeitos.json")["efeitos"] if e["id"] in ligados for n in e["arquivos"]}
            plano.camadas["gfx.pck"] = [CT.camada_do_tema(conteudo, "gfx.pck", plano.abertos, nomes)]


class Arvores(Modulo):
    id = "trees"
    opcoes = {"trees": {"valores": [True, False], "padrao": False, "texto": "Árvores simplificadas"}}

    @staticmethod
    def contribuir(plano, opcoes, conteudo):
        if opcoes["trees"]:
            plano.camadas["trees.pck"] = [CT.camada_do_tema(conteudo, "trees.pck", plano.abertos)]


class Aneis(Modulo):
    """Anéis das torres: campos do elements.data, entradas no shaders.pck e arquivos soltos, sempre juntos.

    Valores: 0 (nenhum), 30 ou 35 (um anel nas torres de nível 1, o escolhido) e 2 (os dois). As torres de nível 2 e 3
    têm o anel delas sempre que houver anel. O 1 de versões anteriores é o 30 (conteudo.MIGRACOES)."""
    id = "aneis"
    opcoes = {"aneis": {"valores": [0, 30, 35, 2], "padrao": 0, "texto": "Anéis das torres"}}

    @staticmethod
    def contribuir(plano, opcoes, conteudo):
        n = opcoes["aneis"]
        if not n:
            return
        rec = conteudo.json("aneis/receita.json")
        plano.camadas["shaders.pck"] = [CT.camada_indexada("aneis", conteudo, f"aneis/{n}.idx", "aneis/shaders.dados",
                                                           plano.abertos)]
        plano.campos.setdefault(D.ARQUIVO, []).append(
            ("os anéis das torres", lambda dados: D.faixas_das_torres(dados, rec["torres"])))
        for rel, arq in rec["soltos"][str(n)].items():
            plano.soltos[rel] = (lambda a=arq: conteudo.ler(a), conteudo.sha(arq))


class Bestas(Modulo):
    """Skins das três bestas endgame (receita pública do tema), cada uma escolhida à parte."""
    id = "bestas"
    opcoes = {"bestas": {"formato": "lista", "valores": [], "padrao": [], "texto": "Skins das bestas"}}  # valores: do conteúdo

    @staticmethod
    def contribuir(plano, opcoes, conteudo):
        if opcoes.get("skins_modo", "preset") == "preset" and opcoes["bestas"]:
            skins = [s for s in conteudo.json("bestas/receita.json")["skins"] if s["alvo"] in opcoes["bestas"]]
            plano.campos.setdefault(D.ARQUIVO, []).append(
                ("as skins das bestas", lambda dados: D.faixas_das_skins(dados, skins)))


class SkinsAvancadas(Modulo):
    """Modo Avançado das skins: trocas escolhidas pelo jogador entre as armas do próprio jogo (exclusivo com o Preset)."""
    id = "skins_avancadas"
    opcoes = {"skins_modo": {"valores": ["preset", "avancado"], "padrao": "preset", "texto": "Modo das skins"},
              "skins_avancadas": {"formato": "trocas", "padrao": [], "texto": "Skins do modo Avançado"}}

    @staticmethod
    def contribuir(plano, opcoes, conteudo):
        trocas = opcoes.get("skins_avancadas") or []
        if opcoes.get("skins_modo") == "avancado" and trocas:
            def gerar(dados):
                try:
                    return SKA.faixas(dados, trocas, plano.pacotes(), plano.avisos)
                except (ValueError, struct.error) as ex:
                    raise D.Incompativel(f"o elements.data do jogo não é de um formato conhecido ({ex})")
            plano.campos.setdefault(D.ARQUIVO, []).append(("as skins do modo Avançado", gerar))


TODOS = (Tema, Visual, Gfx, Arvores, Aneis, Bestas, SkinsAvancadas)  # Visual depois de Tema: a camada dele vem depois da do tema


def da_edicao(edicao):
    """Módulos da edição. A privada inclui os públicos."""
    if edicao not in ("publica", "completa"):
        raise ValueError(f"edição desconhecida: {edicao}")
    return [m for m in TODOS if m.edicao == "publica" or edicao == "completa"]


def opcoes_dos(modulos):
    r = {}
    for m in modulos:
        for k, v in m.opcoes.items():
            r[k] = dict(v, modulo=m.id)
    return r


def por_ids(ids):
    mapa = {m.id: m for m in TODOS}
    return [mapa[i] for i in ids]


def montar_plano(conteudo, opcoes, jogo=None):
    plano = Plano()
    plano.jogo = jogo
    try:
        for m in por_ids(conteudo.info["modulos"]):
            m.contribuir(plano, opcoes, conteudo)
        for e in getattr(conteudo, "extensoes", []):  # depois dos módulos do instalador
            e.contribuir(plano, opcoes)
        if plano.interfaces_extra and "interfaces.pck" in plano.camadas:
            plano.camadas["interfaces.pck"].append(CT.camada_de_arquivos("opcoes", plano.interfaces_extra))
    except BaseException:
        plano.fechar()
        raise
    return plano
