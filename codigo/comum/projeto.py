"""Caminhos do projeto: a única fonte de onde fica cada coisa no repositório.

    codigo\\        os programas, em camadas (ver codigo\\__init__.py)
    conteudo\\      o que se edita: desenho\\ (janelas XML), arte\\, receitas\\ (.json), site\\, revisoes\\
    entradas\\      arquivos do jogo, do servidor e de terceiros que a montagem lê (não podem ser abertos)
        servidor\\   elementos (elements.data e shaders.pck do servidor), instancias, coberturas, efeitos\\servidor, logo
        base\\       dados\\ (pacote de dados da base: base.json, <pacote>.idx, <pacote>.dados.NNN) e efeitos\\base
        referencia\\ efeitos\\referencia e tiles do mapa detalhado (da interface de referência)
        estilo\\     referência de estilo das artes
        ferramentas\\python_embutido
    testes\\        espelha codigo\\
    ferramentas\\   conferidor, backup, chaves e atalhos .bat
    distribuicao\\  publica\\vX.Y.Z e extras\\vX.Y.Z (versões montadas), fora do git
    saida\\         base\\ (base recriada), tema\\, instalador\\, pagina\\, extensoes\\ (tudo que é gerado), fora do git
    extras\\        pasta local opcional, fora do git
    local\\         local.json deste PC (opcional), fora do git

As instalações do jogo ficam em conteudo\\receitas\\tema.json (caminhos.*). local\\local.json pode trocar as pastas
({"pastas": {"entradas": "D:\\\\entradas", "material": "..\\\\material_tema"}}) e ter os caminhos e extras do tema.
"""
import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_LOCAL = os.path.join(RAIZ, "local", "local.json")
LOCAL = {}
if os.path.isfile(_LOCAL):
    with open(_LOCAL, encoding="utf-8") as _f:
        LOCAL = json.load(_f)
_PASTAS = LOCAL.get("pastas") or {}


def _pasta(chave, padrao):
    return os.path.normpath(os.path.join(RAIZ, _PASTAS.get(chave) or padrao))


ENTRADAS = _pasta("entradas", "entradas")
SAIDA = _pasta("saida", "saida")
DISTRIBUICAO = _pasta("distribuicao", "distribuicao")
MATERIAL = _pasta("material", os.path.join("..", "material_tema"))  # variantes geradas, pranchas, prints (fora daqui)
EXTRAS = os.path.join(RAIZ, "extras")

CODIGO = os.path.join(RAIZ, "codigo")
MOTOR = os.path.join(CODIGO, "motor")                    # o que roda no PC do jogador
CONFIGURADOR = os.path.join(CODIGO, "configurador")
COMUM = os.path.join(CODIGO, "comum")
ITENS = os.path.join(CODIGO, "tema", "itens")
INSTALADOR = os.path.join(CODIGO, "instalador")
SITE = os.path.join(CODIGO, "site")                      # gerador da página, modelo, estilo e script
TESTES = os.path.join(RAIZ, "testes")
APOIO = os.path.join(RAIZ, "ferramentas")                # conferidor, chaves, atalhos

CONTEUDO = os.path.join(RAIZ, "conteudo")
RECEITAS = os.path.join(CONTEUDO, "receitas")            # .json que descrevem o que a montagem faz
ARTE = os.path.join(CONTEUDO, "arte")                    # arte própria: aprovada, opcoes e torres
DESENHO = os.path.join(CONTEUDO, "desenho")              # janelas do desenho do tema (o que vai sobre as do servidor)
REVISOES = os.path.join(CONTEUDO, "revisoes")            # revisão de segurança aprovada por versão
CONTEUDO_SITE = os.path.join(CONTEUDO, "site")           # textos, fonte e prints da página

SERVIDOR = os.path.join(ENTRADAS, "servidor")
BASE = os.path.join(ENTRADAS, "base")
REFERENCIA = os.path.join(ENTRADAS, "referencia")
FERRAMENTAS = os.path.join(ENTRADAS, "ferramentas")
BASE_DADOS = os.path.join(BASE, "dados")                 # pacote de dados da base (diferença do servidor)

ELEMENTOS = os.path.join(SERVIDOR, "elementos")          # elements.data e pacote de apoio do servidor (+ base/apoio.json)
INSTANCIAS = os.path.join(SERVIDOR, "instancias")        # mapas de instância (servidor + marcações do tema)
COBERTURAS = os.path.join(SERVIDOR, "coberturas")        # recortes do mapa do servidor (*_origem.png)
LOGO = os.path.join(SERVIDOR, "logo")                    # logo do clã (já está no servidor)
TILES = os.path.join(REFERENCIA, "tiles")                # tiles do mapa detalhado (interface de referência)
REFERENCIA_ESTILO = os.path.join(ENTRADAS, "estilo")     # referência de estilo das artes
PYTHON_EMBUTIDO = os.path.join(FERRAMENTAS, "python_embutido")

DIST_PUBLICA = os.path.join(DISTRIBUICAO, "publica")
DIST_EXTRAS = os.path.join(DISTRIBUICAO, "extras")

SAIDA_BASE = os.path.join(SAIDA, "base")                 # base recriada: servidor + pacote de dados
SAIDA_TEMA = os.path.join(SAIDA, "tema")
SAIDA_INSTALADOR = os.path.join(SAIDA, "instalador")
SAIDA_PAGINA = os.path.join(SAIDA, "pagina")
SAIDA_EXTENSOES = os.path.join(SAIDA, "extensoes")


def pasta_efeitos(grupo):
    """Pasta dos arquivos de um grupo de efeitos ('servidor', 'base' ou 'referencia')."""
    return os.path.join({"servidor": SERVIDOR, "base": BASE}.get(grupo, REFERENCIA), "efeitos", grupo)


# ------------------------------------------------------------------ ambiente da montagem
VENV_MONTAGEM = os.path.join(RAIZ, ".venv-montagem")
REQUISITOS_MONTAGEM = os.path.join(APOIO, "requirements-montagem.txt")


def no_ambiente_da_montagem():
    """True quando o Python em uso é o do ambiente próprio da montagem (.venv-montagem)."""
    return os.path.normcase(os.path.abspath(sys.prefix)) == os.path.normcase(os.path.abspath(VENV_MONTAGEM))


def exigir_ambiente_da_montagem(para_publicar):
    """Montagem para publicar só no ambiente próprio, com os pacotes fixados por hash; a de teste só avisa."""
    if no_ambiente_da_montagem():
        return
    msg = ("Esta montagem não está no ambiente próprio da montagem (.venv-montagem). Para criar (uma vez): "
           "python -m venv .venv-montagem e depois "
           ".venv-montagem\\Scripts\\python -m pip install --require-hashes -r ferramentas\\requirements-montagem.txt. "
           "Depois, rode com .venv-montagem\\Scripts\\python.")
    if para_publicar:
        raise SystemExit(msg + " Nada foi montado.")
    print("aviso: " + msg, file=sys.stderr)
