"""Última passagem do tema. Só edita tags nos blocos originais, sem reserializar XML."""
import re

import transplante as tp


# Aprovações no jogo que ainda aparecem com 'area' na configuração.
APROVADAS = set("""
action activity arrangeteamsip auctionbuylist auctionlist auctionmyattention auctionsearch
auctionselllist character chat friendlist inputstring inputstring5 inputstring10 inventory_f
inventory_m login loginpage loginother loginserverlist loginwait loginqueuevip loginqueuenormal
manage manage2 select mark npc petlist pshop1 pshop2 qshop quest setting_game setting_quickkey
setting_system setting_video shop skill skill_pet signin guild
""".split()) | {f"skill_{n}" for n in range(10)}

# Pares conferidos no XML, inclusive traduções diferentes e títulos em outra linha.
# O controle antigo fica acessível ao cliente, mas fora da tela. Nunca ocultar por
# semelhança de texto ou proximidade (podem ser subtítulos ou valores dinâmicos).
DUPLAS = {}
for _antigo, _janelas in {
    "Control_285650307": "channelcreate goldpwdchange goldpwdinput help inputno2 inputstring3 "
                         "inputstring6 inputstring7 inputstring8 inputstring9 inputstring11",
    "Control_227224809": "cosmetic disenchase enchase friendcolor gmapbattletime identify "
                         "pethatch petrec petrename petretrain refinetrans resetprop",
    "Control_810189505": "produce_icon",
    "Control_810189504": "fittingroom_pet",
    "Control_388484460": "skilledit",
    "Control_174184687": "gmapchallenge",
    "Control_168069414": "epequip",
    "Control_3239579": "elf_transaction1",
    "Lab_01": "autohpmp",
    "Title": "equipdestroy fittingroom_f fittingroom_m",
    "title": "friendlist_blacklist friendlist_enemylist",
    "标题": "petdye",
}.items():
    DUPLAS.update({n: ("Lbl_Title", _antigo) for n in _janelas.split()})
DUPLAS.update(damagerep=("Lbl_Tltle", "Control_20909682"), viewmodel=("Lab_01", "Control_810189504"))

FAIXA = r"0ZiG\bag\titulo_inventory_expand_vermelho_fosco.tga"
FAIXAS = {FAIXA.lower(), r"0zig\bag\titulo_b_vermelho_fosco.tga"}
# Cabeçalhos independentes ou em molduras de alturas variadas. Conservar a linha
# original e centralizar só o rótulo principal. Exclui abas e painéis laterais.
OUTRAS_MOLDURAS = set("""
astrolabe astrolabeswallow earthbagrank elf_equipremove elf_geniusreset elf_refine elf_refinetrans
elf_retrain elf_skill_del elf_topill equipupensure findplayer fortress_build fortress_contrib
fortress_technology generalcard generalcardbuy goldinquire goldtrade guild_diplomacy_apply_help
mailtofriend offlineshopcreate pettrain pqrank pvpbattlelist pvpfactionregister pvphelpruleall
pvphelpruledefensetower pvphelprulemine pvphelpruleneutral pvphelpruletransfer pvprank
raceinfo5 reincarnation sellagent_buy sellagent_list sellagent_sell simplecostitemservice
solotowerchallengerank solotowerchallengerankservices stone_change stone_transfer touchshop wedding
""".split())
OUTRAS_MOLDURAS.update("version01\\" + nome for nome in OUTRAS_MOLDURAS.copy() | set("""
addexp bag channeljoin character_elf elf_skilltree1 elf_skilltree2 equipbind equipdestroy equipmark
equipslot equipundestroy explorerradio friendextra friendhistory goldaccount guildcreate mailread
mailwrite meridians rewardmanager sagedemonconverthelp
""".split()))
TITULO = re.compile(r"(?:(?:lbl|lab|label|txt|mail_send)_)?(?:title|titel|titulo)1?|titletxt|标题", re.I)
ROTULOS = set("Control_258992370 Control_842734792 Control_294452691 Control_388484460 Control_810189504 "
              "Control_227224809 Control_331332150 Control_3239579 Control_467200380 Control_3950585 "
              "Lab_exphelp Lab_UserScore Lab_Txt11 Txt_Tips Txt_Tips3 Label_626671276 Label_17459820 "
              "Lab_WikiPerfect Lab_Article Lab_Equipment Lab_Skill Lab_Task Lab_Monster Lab_RandomProperty "
              "Lab_01 Lab_MyShop Txt_Tips1 Control_823776792 Control_285650307 Control_810189505 "
              "Txt_Forcename Txt_Vendor Txt_GuildName Txt_npc Txt_Stage 人物信息 tt "
              "Label_231824550 请交易双方注意".split())
TEXTO = re.compile(r'<Text\b[^>]*>')
IMAGEM = re.compile(r'<FrameImage\b[^>]*?FileName="([^"]+)"')


def _atributos(bloco, campos):
    fim = tp._abertura(bloco)[2]
    return tp._atributos(bloco[:fim], campos, campos) + bloco[fim:]


def corrigir(janela, texto):
    """Recebe nome relativo sem extensão e devolve XML e registro de auditoria."""
    if janela in APROVADAS or janela.startswith("tc126_"):
        return texto, {"preservado": True}
    dupla = DUPLAS.get(janela)
    minusculo = texto.lower()
    avulsa = janela in OUTRAS_MOLDURAS
    if not avulsa and not dupla and not any(f in minusculo for f in FAIXAS):
        return texto, {}
    raiz, trechos, _ = tp.filhos(texto)
    largura = int(tp._abertura(raiz.group())[1].get("Width", 0))
    if largura < 120:
        return texto, {}
    controles, faixas, candidatos = {}, [], []
    for a, b in trechos:
        bloco = texto[a:b]
        tag, at, _ = tp._abertura(bloco)
        nome = at.get("Name")
        if not nome or tp.escondido(at):
            continue
        try:
            x, y, w, h = [int(at.get(k, 0)) for k in ("x", "y", "Width", "Height")]
        except ValueError:
            continue
        if not (-10 <= y <= 48 and -10 <= x < largura):
            continue
        if nome in controles:
            return texto, {"revisar": "nome repetido no cabeçalho"}
        controles[nome] = (a, b, bloco)
        im = IMAGEM.search(bloco)
        if im and im[1].lower() in FAIXAS and w >= largura * .55 and 20 <= h <= 64 and y < 40:
            faixas.append((nome, y, h))
        if tag == "LABEL" and "Command=" not in bloco and (m := TEXTO.search(bloco)):
            t = dict(tp._ATR.findall(m[0]))
            if t.get("String", "").strip():
                candidatos.append((nome, y, t))

    if not faixas and not dupla and not avulsa:
        return texto, {}
    if len(faixas) > 1:
        return texto, {"revisar": "mais de uma faixa"}
    faixa, topo, altura = faixas[0] if faixas else (None, 6, 30)
    mudancas, ocultos = {}, []
    if avulsa and not faixas:
        limite = 32 if janela == r"version01\mailread" else 24
        opcoes = [(n, y) for n, y, _ in candidatos if y <= limite and
                  (TITULO.fullmatch(n) or (janela == r"version01\findplayer" and n == "Control_331332150"))]
        if len(opcoes) != 1:
            return texto, {"revisar": "cabeçalho independente sem título único"}
        titulo, linha = opcoes[0]
    elif dupla:
        titulo, outro = dupla
        nomes = {n for n, _, _ in candidatos}
        if titulo not in nomes:
            return texto, {"revisar": "título esperado ausente"}
        if outro in nomes:
            mudancas[outro] = _atributos(controles[outro][2], {"x": -9999})
            ocultos.append(outro)
    else:
        extras = {"inputno": "Txt_Name", "inputno3": "Txt_Name", r"version01\exclusiveaward": "Control_37969000",
                  r"version01\pshopset": "Txt_Name", r"version01\quest": "2"}
        opcoes = [n for n, y, _ in candidatos if topo - 6 <= y <= topo + 18
                  and (TITULO.fullmatch(n) or n in ROTULOS or n == extras.get(janela))]
        if len(opcoes) != 1:
            return texto, {"revisar": "faixa sem título único identificável"}
        titulo = opcoes[0]
    if janela == "produce_icon":
        faixa = "Img_Title"
        if faixa not in controles or "Btn_Close" not in controles:
            return texto, {"revisar": "moldura de fabricação alterada"}
        bloco = controles[faixa][2]
        novo = IMAGEM.sub(lambda m: m[0].replace(m[1], FAIXA), bloco, count=1)
        mudancas[faixa] = _atributos(novo, dict(x=8, y=6, Width=largura-16, Height=30))
        mudancas["Btn_Close"] = _atributos(controles["Btn_Close"][2], {"y": 11})
    if janela == "inputstring7" and "Txt_Name" in controles:
        # Nome do denunciado, fornecido em tempo de execução. Reserva a linha entre os botões e o campo.
        if "DEFAULT_Txt_Input" not in controles:
            return texto, {"revisar": "campo de denúncia alterado"}
        mudancas["Txt_Name"] = _atributos(controles["Txt_Name"][2], dict(x=8, y=122, Width=largura-16, Align=1))
        campo = "DEFAULT_Txt_Input"
        mudancas[campo] = _atributos(controles[campo][2], {"Height": 78})
    dados = next(t for n, _, t in candidatos if n == titulo)
    estilo = dict(Color="255,255,255,255", FadeColor="false", OutlineColor="0,0,0,0",
                  TextUpperColor="0,0,0,0", TextLowerColor="0,0,0,0")
    if janela == "produce1":
        estilo["String"] = "Fabricar"
    # Mesmas margens que em Ações. Em títulos longos, reduzir a fonte antes de encostar no X.
    esquerda = 30
    disponivel = largura - 60
    if janela == r"version01\exclusiveaward":
        # A ilustração ocupa a lateral esquerda. Centralizar na faixa, não na ilustração.
        at = tp._abertura(controles[faixa][2])[1]
        esquerda += int(at.get("x", 0))
        disponivel = int(at["Width"]) - 60
    rotulo = estilo.get("String", dados["String"])
    tamanho = min(int(dados.get("FontSize", 16)), 16, max(10, int(disponivel / (.57 * len(rotulo)))))
    estilo["FontSize"] = tamanho
    y = topo + max(0, (min(altura, 36) - tamanho - 8) // 2)
    if avulsa and not faixas:
        y = linha
    bloco = _atributos(controles[titulo][2], dict(x=esquerda, y=y, Width=disponivel, Height=tamanho+6, Align=1))
    mudancas[titulo] = TEXTO.sub(lambda m: tp._atributos(m[0], estilo, estilo), bloco, count=1)
    novo = texto
    for nome in sorted(mudancas, key=controles.get, reverse=True):
        a, b, _ = controles[nome]
        novo = novo[:a] + mudancas[nome] + novo[b:]
    return novo, {"titulo": titulo, "ocultos": ocultos, "faixa": faixa}


# Estilo do título de Personagem (referência aprovada pelo usuário em 20/12/2026): gradiente creme e dourado, sem Color
# explícito, contorno transparente. Todos os títulos de janela seguem este.
ESTILO = dict(Outline="1", OutlineColor="110,80,58,0", FadeColor="true",
              TextUpperColor="252,234,204,0", TextLowerColor="244,194,114,0")
# Posição vertical do corpo da faixa, como fração da altura do controle, medida nas texturas e conferida no jogo.
BANDAS = {"titulo_inventory_expand_vermelho_fosco.tga": .433, "titulo_b_vermelho_fosco.tga": .452,
          "titulo_missoes.tga": .452, "titulo_tom_cla.tga": .299, "titulo.tga": .299, "title_bar_long.tga": .30}
# O texto de tamanho t ocupa visualmente de y a y + .84 t (centro). Alvo: .5 px abaixo do centro da faixa, como em Personagem.
CENTRO_TEXTO = .84
MARGEM_FAIXA = 8
TAMANHO_TITULO = 16
# Menus novos do servidor: a caixa do título tem 20-22 px de altura e 16 pt cortava a parte de baixo das letras.
TAMANHO_TITULO_NOVO = 14

PAINEIS_METALICOS = set("""
earthbagrank offlineshopbag pettrain pqrank prayforincense pvpbattlelist pvpchoosebattle
pvpcountrymapinformation pvpfactionregister pvphelpaward pvphelpjoinbattle pvphelpmatch
pvphelprank pvphelpregister pvphelprelationship pvphelpruleall pvphelpruledefensetower
pvphelprulemine pvphelpruleneutral pvphelpruletransfer pvprank solotowerchallengeaward
solotowerchallengerank solotowerchallengerankservices system viphelp1 viphelp2
""".split())
PAINEIS_CLASSE = {f"createinfo{i}" for i in range(10)}
TITULOS_ESPECIAIS = {
    "teach": "Control_388484460",
    "offlineshopbag": "Lab_MyShop", "prayforincense": "Txt_Name",
    "pvpcountrymapinformation": "Txt_Guild", "system": "Label_790296885",
    "questdone": "Control_227224809",
    **dict.fromkeys(PAINEIS_CLASSE, "Control_138698252"),
}
FAIXA_PERSONAGEM = r"0ZiG\bag\titulo_b_vermelho_fosco.tga"


TITULOS_PT = {
    "帮会名称最长九个字": "Nome do clã",
    "Рейтинг силы": "Ranking de poder",
    "Склад магазина": "Estoque da loja",
    "Питомец": "Mascote",
    "Молитва": "Oração",
    "Информация о битвах": "Informações de batalha",
    "Выбор поля боя": "Escolha do campo de batalha",
    "Регистрация": "Inscrição",
    "О наградах": "Recompensas",
    "Вход на поле боя": "Entrada no campo de batalha",
    "Механика подбора": "Seleção de adversários",
    "Рейтинг": "Classificação",
    "Описание территорий": "Descrição dos territórios",
    "Правила": "Regras",
    "Башни": "Torres",
    "Шахты": "Minas",
    "Стражи": "Guardas",
    "Порталы": "Portais",
    "Рейтинг Битвы Гильдий": "Classificação da batalha de clãs",
    "Выбор награды": "Escolha da recompensa",
    "Рейтинг башни": "Classificação da torre",
    "Панель функций": "Painel de funções",
    "VIP-система": "Sistema VIP",
    "VIP-бонусы": "Bônus VIP",
    "Quest Info": "Missões",
}

# Janelas que ainda usam a faixa original: {janela: (rótulo do título, texto de origem, português)}. O texto de origem é
# conferido; se o servidor mandar outro, o dele fica. None = o título já vem em português.
CABECALHOS = {
    "goldtrade": ("Title", None, None),
    "goldinquire": ("Title", None, None),
    "offlineshopcreate": ("Lbl_Title", "Активация магазина", "Ativar loja"),
    "offlineshopset": ("Lab_MyShop", "Управление магазином", "Gerenciar loja"),
    "qshopbuy": ("Control_595702470", "Купить", "Comprar"),
    "tokenshop": ("Lab_Title", "Десятилетие за миг", "Uma década num instante"),
    "touchshop": ("txt_title", "Город торговцев", "Cidade dos mercadores"),
    "web_myshop": ("Lab_Txt11", "Моя лавка", "Minha loja"),
    "web_viewproduct": ("Control_493420362", "Осмотреть товар", "Ver produto"),
    "elf_equipremove": ("Lbl_Title", "Снаряжение", "Equipamento"),
    "elf_geniusreset": ("Lbl_Title", "Сброс стихий", "Redefinir elementos"),
    "elf_learn": ("Txt_npc", "Имя НИП", "Nome do NPC"),
    "elf_refine": ("Lbl_Title", "Очистка вещей", "Purificar itens"),
    "elf_refinetrans": ("Lbl_Title", "Перенос", "Transferência"),
    "elf_retrain": ("TITEL", "Удаление умений джинна", "Remover habilidades do Daimon"),
    "elf_topill": ("Lbl_Title", "Разделение джинна", "Decompor Daimon"),
    "elf_xidian": ("Control_44657954", "Сброс характеристик", "Redefinir atributos"),
    "engrave": ("Lbl_Title", "Гравировка", "Gravação"),
    "generalcard": ("Lbl_Title", "Магические карты", "Cartas mágicas"),
    "generalcardbuy": ("lbl_title", "Магические карты", "Cartas mágicas"),
    "generalcardvolume": ("Label_251238330", "Справочник по картам", "Catálogo de cartas"),
    "randprop": ("标题", "Знак Злых Духов", "Marca dos Espíritos Malignos"),
    "stone_change": ("Txt_Title", "Трансформация", "Transformação"),
    "stone_transfer": ("Txt_Title", "Превращение", "Conversão"),
    "viewmodel": ("Lab_01", None, None),
    "countryreward": ("Lab_Title", None, None),
    "event": ("Txt_Tips1", "Титулы", "Títulos"),
    "event_list": ("Txt_Tips1", "События", "Eventos"),
    "exclusiveaward": ("Control_37969000", "Unique Reward", "Recompensa única"),
    "fortress_build": ("标题", "Строительство базы", "Construção da base"),
    "fortress_info": ("Lab_GuildName", "Доступно только при наличии Тирана", "Disponível só com o Tirano"),
    "fortress_war": ("Control_68593356", "Объявить войну гильдии", "Declarar guerra a um clã"),
    "questiontask": ("Lbl_Title", "Викторина", "Quiz"),
    "questlist": ("Txt_Title", "Задания Лиги", "Missões da Liga"),
    "addexp2": ("title", "Медитация", "Meditação"),
    "aircraft": ("Lab_Title", "Ускорение", "Aceleração"),
    "astrolabe": ("Lbl_Title", "Название нового Звездного диска, 9 символов", "Nome do novo Disco Estelar"),
    "astrolabeswallow": ("lbl_title", "Звездное поглощение", "Absorção estelar"),
    "fireworks": ("Lab_Title", "Фейерверки", "Fogos de artifício"),
    "mailtofriend": ("标题", "Письмо", "Carta"),
    "meridiansimpact": ("Lbl_Title", "Открытие чакры", "Abertura do chakra"),
    "previewpet": ("Lbl_Title", "Очищение разума", "Purificação da mente"),
    "reincarnation": ("Txt_Title", "Перерождение", "Renascimento"),
    "solotowerchallengeselectlayer": ("Lbl_Title", "Башня Будды", "Torre de Buda"),
    "wedding": ("Lbl_Title", "Регистрация", "Registro de casamento"),
    "wedding_invitation": ("Lbl_Title", "Приглашение", "Convite"),
}
# Faixas originais aceitas em CABECALHOS e quanto a nova desce: a de missões (96 px) tem o corpo mais baixo.
FAIXAS_ORIGINAIS = {"version02\\标题\\" + nome: desce for nome, desce in {
    "标题栏（长）.tga": 0, "标题栏（最长）.tga": 0, "标题栏mini(2).tga": 0, "标题栏1.tga": 0,
    "势力标题栏.tga": 0, "任务信息标题栏.tga": 10}.items()}
MOLDURA_JANELA = "通用一级底框.tga"
MARGEM_CABECALHO = 36  # os botões fechar e ajuda ficam fora da área do título
FIGURA = re.compile(r'<(IMAGEPICTURE|EDIT)\s[^>]*(?<!/)>.*?</\1\s*>', re.S)


class ErroCabecalho(ValueError):
    """O cabeçalho de uma janela da lista não é o conhecido; a montagem para."""


def ajustar_negociacao_e_barra(janela, texto):
    if janela not in ("trade", "winmain"):
        return texto
    raiz, partes, _ = tp.filhos(texto)
    controles = {tp._abertura(texto[a:b])[1].get("Name"): (a, b) for a, b in partes}
    trocas = {}
    if janela == "trade":
        # O título em português abre o aviso do servidor. Só o rótulo estático é redundante.
        if not {"Btn_Disclaimer", "Lab_01"} <= controles.keys():
            return texto
        a, b = controles["Btn_Disclaimer"]
        botao = texto[a:b]
        if 'Command="disclaimer"' not in botao or not re.search(r'<Text\b[^>]*String="Negociar"', botao):
            return texto
        i, j = controles["Lab_01"]
        if not texto[i:j].startswith("<LABEL ") or 'String="Trade"' not in texto[i:j]:
            return texto
        trocas[i, j] = _atributos(texto[i:j], dict(x=-9999))
        if "Img_Title" in controles:
            inicio, fim = controles["Img_Title"]
            faixa = _atributos(texto[inicio:fim], dict(x=35, y=2, Width=255, Height=28))
            trocas[inicio, fim] = IMAGEM.sub(lambda m: m[0].replace(m[1], FAIXA), faixa, count=1)
        estilo = dict(ESTILO, FontSize=16, Color="252,234,204,255")
        botao = TEXTO.sub(lambda m: tp._atributos(m[0], estilo, estilo), botao, count=1)
        trocas[a, b] = _atributos(botao, dict(x=87, y=2, Width=150, Height=28, TextOffsetX=75, TextOffsetY=14))
    else:
        if not {"Btn_Function", "Btn_ModeChange", "Chk_temp"} <= controles.keys():
            return texto
        # Reservar uma coluna após Sistema para girar e recolher sem sobrepor comandos.
        # O cliente gerencia Btn_TC126Builds. Manter o original e copiar seu comando
        # e dica para um atalho do tema com o mesmo ícone de 38 px da barra vertical.
        atalho = "Btn_YakuzaBuilds"
        mostrar_builds = atalho in controles
        if "Btn_TC126Builds" in controles and atalho not in controles:
            i, j = controles["Btn_TC126Builds"]
            origem = texto[i:j]
            if tp.escondido(tp._abertura(origem)[1]) and 'Command="HelpName_Win_TC126Builds"' in origem:
                copia = _atributos(origem, dict(Name=atalho, x=198, y=3, Width=38, Height=38))
                copia = re.sub(r'menu_h_(normal|apertado)\.tga', 'menu_v_normal.tga', copia)
                trocas[i, j] = origem + "\n\t" + copia
                mostrar_builds = True
        deslocamento = 40 if mostrar_builds else 0
        trocas[raiz.span()] = _atributos(raiz.group(), dict(Width=290 + deslocamento))
        if "Btn_System" in controles:
            a, b = controles["Btn_System"]
            trocas[a, b] = _atributos(texto[a:b], dict(x=232 + deslocamento))
        for nome, campos in (("Btn_ModeChange", dict(x=272 + deslocamento, y=3)),
                             ("Chk_temp", dict(x=270 + deslocamento, y=28)),
                             ("Btn_Function", dict(x=196 + deslocamento, y=3, Width=38, Height=38))):
            a, b = controles[nome]
            bloco = _atributos(texto[a:b], campos)
            if nome == "Btn_Function":
                bloco = re.sub(r'<Hint\b[^>]*/>', '<Hint String="Funções"/>', bloco)
                imagens = "".join(
                    f'<Frame{estado}Image FileName="version02\\系统\\主界面\\一级\\功能【{arte}】.tga"/>'
                    for estado, arte in (("Up", "常态"), ("Down", "按下"), ("OnHover", "高亮")))
                bloco = re.sub(r"<Resource>.*?</Resource>", lambda _: f"<Resource>{imagens}</Resource>",
                               bloco, count=1, flags=re.S)
            trocas[a, b] = bloco
    for (a, b), bloco in sorted(trocas.items(), reverse=True):
        texto = texto[:a] + bloco + texto[b:]
    return texto


def ajustar_aprendizado(texto):
    """Win_Teach do NPC. Os campos de cada linha são preenchidos pelo cliente."""
    raiz, partes, _ = tp.filhos(texto)
    posicoes = {
        "Edi_BG": (2, 0, 335, 541), "背景": (15, 41, 309, 485),
        "Control_91981260": (9, 5, 321, 31), "Control_388484460": (38, 8, 263, 26),
        "Btn_Close": (306, 11, 20, 20),
        "Control_35515822": (24, 48, 83, 17), "Control_35515828": (112, 48, 204, 17),
        "Control_254207477": (25, 488, 36, 17), "Txt_RestSP": (62, 484, 100, 24),
        "Control_6981450": (172, 474, 120, 17), "Chk_Skilltree": (298, 475, 15, 14),
        "Btn_Back": (199, 499, 15, 14), "Control_561259545": (222, 498, 60, 17),
        "Btn_Foward": (290, 499, 15, 14),
    }
    textos = {"Control_35515822": "Disponíveis", "Control_6981450": "Árvore de habilidades",
              "Control_561259545": "Página"}
    prata = ("148251564", "2455425", "65418184", "2303238",
             "161505355", "36886932", "554962850", "213791770")
    for i, codigo in enumerate(prata, 1):
        y = 68 + (i - 1) * 50
        moeda = "Control_" + codigo
        posicoes.update({
            f"Skill_{i}": (24, y + 8, 32, 32), f"Txt_SkillName{i}": (63, y, 181, 24),
            f"Lbl_{i}b": (249, y + 4, 31, 16), f"Txt_SkillLevel{i}": (282, y, 33, 24),
            f"Lbl_{i}a": (64, y + 28, 31, 16), f"Txt_CostSP{i}": (96, y + 24, 78, 24),
            moeda: (180, y + 28, 34, 16), f"Txt_CostMoney{i}": (216, y + 24, 99, 24),
        })
        textos[moeda] = "Prata"
        textos[f"Lbl_{i}b"] = "Nível"
    for a, b in reversed(partes):
        bloco = texto[a:b]
        nome = tp._abertura(bloco)[1].get("Name")
        if nome not in posicoes:
            continue
        campos = dict(zip(("x", "y", "Width", "Height"), posicoes[nome]))
        if nome in ("Control_388484460", "Control_561259545", "Control_6981450"):
            campos["Align"] = 1
        bloco = _atributos(bloco, campos)
        if nome == "Control_91981260":
            bloco = IMAGEM.sub(lambda m: m[0].replace(m[1], FAIXA), bloco, count=1)
        if nome == "背景":
            bloco = IMAGEM.sub(lambda m: m[0].replace(m[1], r"tc126\builds\fundo.tga"), bloco, count=1)
        if nome.startswith(("Txt_Skill", "Txt_Cost", "Txt_RestSP")):
            bloco = TEXTO.sub(lambda m: m[0].replace('FontSize="8"', 'FontSize="9"'), bloco, count=1)
        if nome in textos:
            bloco = TEXTO.sub(lambda m: tp._atributos(m[0], {"String": textos[nome]}, ("String",)),
                              bloco, count=1)
        texto = texto[:a] + bloco + texto[b:]
    return texto[:raiz.start()] + _atributos(raiz.group(), {"Height": 545}) + texto[raiz.end():]


def ajustar_painel(janela, texto):
    """Ajustes da auditoria de janelas. A faixa e o título ficam antes dos botões de ação."""
    if janela == "teach":
        return ajustar_aprendizado(texto)
    if janela not in PAINEIS_METALICOS and janela not in PAINEIS_CLASSE and janela != "questdone":
        return texto
    raiz, partes, _ = tp.filhos(texto)
    largura = int(tp._abertura(raiz.group())[1]["Width"])
    blocos = [texto[a:b] for a, b in partes]
    dados = [tp._abertura(bloco) for bloco in blocos]
    nomes = {at.get("Name"): i for i, (_, at, _) in enumerate(dados)}
    rotulo = TITULOS_ESPECIAIS.get(janela)
    if rotulo is None:
        rotulo = next(nome for nome in nomes if nome and TITULO.fullmatch(nome)
                      and dados[nomes[nome]][0] == "LABEL")
    titulo = nomes[rotulo]
    if janela in ("viphelp1", "viphelp2"):
        blocos = [b.replace('String="VIP-бонусы"', 'String="Bônus VIP"')
                   .replace('String="VIP-система"', 'String="Sistema VIP"') for b in blocos]
    # Só traduzir textos de origem conhecidos, sem sobrescrever novos títulos do servidor.
    for original, traducao in TITULOS_PT.items():
        blocos[titulo] = blocos[titulo].replace(f'String="{original}"', f'String="{traducao}"')
    if janela == "questdone":
        margem = 56  # reduzir e fechar ocupam a direita
        for linha in range(1, 10):
            botao = nomes[f"Btn_Done{linha}"]
            nome = nomes[f"Lbl_Quest{linha}"]
            exemplo = blocos[nome].replace('String="Название задания может увеличиться"', 'String="Nome da missão"')
            blocos[nome] = _atributos(exemplo, dict(Width=120))
            acao = _atributos(blocos[botao], dict(x=138, Width=66))
            blocos[botao] = acao.replace('String="Confirm"', 'String="Confirmar"')
        if "Img_FaixaMissoes" not in nomes:
            faixa = ('<IMAGEPICTURE Name="Img_FaixaMissoes" x="5" y="4" Width="210" Height="29">'
                     f'<Resource><FrameImage FileName="{FAIXA}"/></Resource></IMAGEPICTURE>')
            blocos.insert(titulo, faixa)
            partes.insert(titulo, (partes[titulo][0], partes[titulo][0]))
            titulo += 1
        banda = titulo - 1
    else:
        classe = janela in PAINEIS_CLASSE
        destino = FAIXA if classe else FAIXA_PERSONAGEM
        anterior = (r"Version01\login\2011\创建角色资源\公告上.tga" if classe
                    else r"version02\标题\势力标题栏.tga")
        banda = next(i for i, bloco in enumerate(blocos) if (im := IMAGEM.search(bloco))
                     and im[1].lower() in (anterior.lower(), destino.lower()))
        tamanho = largura - 10 if classe else min(364, largura)
        geometria = dict(x=(largura-tamanho)//2, Width=tamanho)
        if classe:
            geometria.update(y=4, Height=32)
        bloco = _atributos(blocos[banda], geometria)
        blocos[banda] = IMAGEM.sub(lambda m: m[0].replace(m[1], destino), bloco, count=1)
        margem = max(30, (largura-tamanho)//2 + 22)
    blocos[titulo] = _atributos(blocos[titulo], dict(x=margem, Width=largura-2*margem, Height=26, Align=1))
    if titulo < banda:
        # Mover apenas o rótulo. Os fundos grandes continuam atrás da faixa.
        blocos[banda] += "\n\t" + blocos[titulo]
        blocos[titulo] = ""
    for (a, b), bloco in reversed(list(zip(partes, blocos))):
        if texto[a:b] != bloco:
            texto = texto[:a] + bloco + texto[b:]
    return texto


def ajustar_cabecalho(janela, texto, fontes=None):
    """Faixa vermelha e título em português nas janelas de CABECALHOS. Devolve (texto, info).

    Trabalha nos dois blocos (faixa e título) sem analisar o resto, porque o aircraft.xml do servidor tem fechamento
    desbalanceado. Para (ErroCabecalho) se a faixa ou o título não forem os conhecidos."""
    rotulo, origem, portugues = CABECALHOS[janela]
    m = re.search(r"<DIALOG\b[^>]*>", texto)
    largura = int(tp._abertura(m[0])[1]["Width"])
    faixas, molduras = [], []
    for m in FIGURA.finditer(texto):
        _tag, at, _ = tp._abertura(m[0])
        im = IMAGEM.search(m[0])
        if not im or tp.escondido(at):
            continue
        arquivo = im[1].replace("/", "\\").lower()
        if arquivo in FAIXAS_ORIGINAIS or (arquivo == FAIXA_PERSONAGEM.lower() and int(at.get("y", 0)) <= 40):
            faixas.append((m, at, FAIXAS_ORIGINAIS.get(arquivo, 0)))
        elif arquivo.endswith("\\" + MOLDURA_JANELA):
            molduras.append(at)
    titulos = [m for m in re.finditer(r'<LABEL\s+Name="' + re.escape(rotulo) + r'"[^>]*(?<!/)>.*?</LABEL\s*>', texto, re.S)
               if TEXTO.search(m[0])]
    if len(faixas) != 1:
        raise ErroCabecalho(f"{janela}: {'nenhuma faixa conhecida' if not faixas else 'mais de uma faixa'} no cabeçalho")
    if len(titulos) != 1:
        raise ErroCabecalho(f"{janela}: o título {rotulo} {'não existe' if not titulos else 'aparece mais de uma vez'}")
    (faixa, at, desce), titulo = faixas[0], titulos[0]
    # O centro é o da moldura visível, que em algumas janelas é mais estreita ou mais larga que a janela.
    corpo_x, corpo_w = (int(molduras[0].get("x", 0)), int(molduras[0]["Width"])) if molduras else (0, largura)
    centro = corpo_x + corpo_w / 2
    w = int(min(364, corpo_w, 2 * centro, 2 * (largura - centro)))
    x, y = int(centro - w / 2), int(at.get("y", 0)) + desce
    nova_faixa = IMAGEM.sub(lambda i: i[0].replace(i[1], FAIXA_PERSONAGEM),
                            _atributos(faixa[0], dict(x=x, y=y, Width=w, Height=62)), count=1)
    bloco = titulo[0]
    if origem:
        bloco = bloco.replace(f'String="{origem}"', f'String="{portugues}"', 1)
    marca = TEXTO.search(bloco)
    texto_titulo = dict(tp._ATR.findall(marca[0])).get("String", "").strip()
    disponivel = w - 2 * MARGEM_CABECALHO
    tamanho = min(TAMANHO_TITULO, max(10, int(disponivel / (.57 * max(1, len(texto_titulo))))))
    nova = tp._atributos(marca[0], dict(ESTILO, FontSize=str(tamanho)), (*ESTILO, "FontSize", "Color"))
    for nome_fonte, forma in (fontes or {}).items():
        nova = nova.replace('FontName="%s"' % nome_fonte, 'FontName="%s"' % forma)
    bloco = bloco[:marca.start()] + nova + bloco[marca.end():]
    banda = BANDAS[FAIXA_PERSONAGEM.rsplit("\\", 1)[1]]
    y_titulo = round(y + banda * 62 + .5 - CENTRO_TEXTO * tamanho)
    bloco = _atributos(bloco, dict(x=x + MARGEM_CABECALHO, y=y_titulo, Width=disponivel, Height=26, Align=1))
    if titulo.start() < faixa.start():  # o título é desenhado por cima da faixa
        texto = (texto[:titulo.start()] + texto[titulo.end():faixa.start()] + nova_faixa + "\n\t" + bloco
                 + texto[faixa.end():])
    else:
        texto = (texto[:faixa.start()] + nova_faixa + texto[faixa.end():titulo.start()] + bloco
                 + texto[titulo.end():])
    return texto, {"titulo": rotulo, "y": y_titulo, "tamanho": tamanho, "x": x + MARGEM_CABECALHO}


def padronizar(janela, texto, fontes=None):
    """Estilo único e centro vertical do título de qualquer janela com faixa conhecida. Devolve (texto, info).
    fontes = {nome: forma que o cliente reconhece}: o nome da fonte do título passa para essa forma."""
    if janela == "trade" and 'Name="Btn_Disclaimer"' in texto:
        # O título desta janela é o próprio botão, já estilizado acima.
        return texto, {}
    try:
        raiz, trechos, _ = tp.filhos(texto)
    except ValueError:  # XML que o analisador não lê: fica como está
        return texto, {}
    largura = int(tp._abertura(raiz.group())[1].get("Width", 0))
    faixas, candidatos = [], []
    for a, b in trechos:
        bloco = texto[a:b]
        tag, at, _ = tp._abertura(bloco)
        if not at.get("Name") or tp.escondido(at):
            continue
        try:
            x, y, w, h = [int(at.get(k, 0)) for k in ("x", "y", "Width", "Height")]
        except ValueError:
            continue
        im = IMAGEM.search(bloco)
        if tag in ("IMAGEPICTURE", "EDIT") and im and -10 <= y <= 40 and w >= largura * .35:
            fração = BANDAS.get(im[1].replace("/", "\\").rsplit("\\", 1)[-1].lower())
            if fração and "0zig\\bag" in im[1].lower():
                faixas.append((y, h, fração, x, w))
        elif tag == "LABEL" and "Command=" not in bloco and (m := TEXTO.search(bloco)):
            t = dict(tp._ATR.findall(m[0]))
            nome = at["Name"]
            # Em menu novo do servidor o título pode vir vazio e ser preenchido pelo cliente.
            if (t.get("String", "").strip() or janela.startswith("tc126_")) and (TITULO.fullmatch(nome) or nome in ROTULOS or nome == TITULOS_ESPECIAIS.get(janela) or
                                                (nome == "2" and janela.endswith("quest"))):
                candidatos.append((a, b, nome, y, w, t))
    if len(faixas) > 1 or (not faixas and not janela.startswith("tc126_")):
        return texto, {}
    sem_faixa = not faixas
    # Menu novo do servidor sem faixa própria (cabeçalho vem da moldura): só estilo e fonte; posição fica.
    topo, altura, fração, faixa_x, faixa_w = faixas[0] if faixas else (0, 30, 0, 0, largura)
    ancora = [c for c in candidatos if (c[3] <= 24 if sem_faixa else topo - 10 <= c[3] <= topo + altura * .8)]
    if len(ancora) != 1:
        return texto, {"revisar": "título não identificado" if not ancora else "mais de um título"}
    a, b, nome, y, w, t = ancora[0]
    rotulo = t["String"]
    disponivel = w if w > 0 else largura - 60
    maximo = TAMANHO_TITULO_NOVO if janela.startswith("tc126_") else TAMANHO_TITULO
    tamanho = min(maximo, max(10, int(disponivel / (.57 * len(rotulo))))) if rotulo.strip() else maximo
    novo_y = y if sem_faixa else round(topo + fração * altura + .5 - CENTRO_TEXTO * tamanho)
    bloco = texto[a:b]
    m = TEXTO.search(bloco)
    estilo = dict(ESTILO, FontSize=str(tamanho))
    if janela in ("tc126_builds_janela", "tc126_builds_confirma", "tc126_builds_escolha"):
        # O editor exibe branco quando depende apenas do degradê.
        estilo.update(Color="252,234,204,255", FadeColor="false", OutlineColor="110,80,58,255")
    marca = tp._atributos(m[0], estilo, (*ESTILO, "FontSize", "Color"))
    for nome_fonte, forma in (fontes or {}).items():
        marca = marca.replace('FontName="%s"' % nome_fonte, 'FontName="%s"' % forma)
    bloco = bloco[:m.start()] + marca + bloco[m.end():]
    posicao = {"y": novo_y}
    if janela.startswith("tc126_"):
        posicao["Height"] = max(int(tp._abertura(bloco)[1].get("Height") or 0), tamanho + 10)
    atual = tp._abertura(bloco)[1]
    try:
        x_atual = int(atual.get("x", 0))
    except ValueError:
        x_atual = 0
    # Centro horizontal: o título ocupa a largura da faixa, alinhado ao centro. O que já está centrado fica como está.
    # Só quando a faixa está perto do centro da janela (até MARGEM_FAIXA px). Faixa assimétrica ou só um trecho do
    # cabeçalho: a posição horizontal original (já conferida no jogo) fica como está.
    if sem_faixa:
        return texto[:a] + _atributos(bloco, posicao) + texto[b:], {"titulo": nome, "y": novo_y, "tamanho": tamanho,
                                                                   "x": x_atual, "sem_faixa": True}
    faixa_centrada = abs(faixa_x + faixa_w / 2 - largura / 2) <= MARGEM_FAIXA
    ja_centrado = w > 0 and atual.get("Align") == "1"
    if ja_centrado:
        if faixa_centrada and abs(x_atual + w / 2 - (faixa_x + faixa_w / 2)) > 1:
            posicao.update(x=faixa_x, Width=faixa_w, Align=1)
    else:  # sem centralização própria: o centro da faixa é a referência visível
        posicao.update(x=faixa_x, Width=faixa_w, Align=1)
    bloco = _atributos(bloco, posicao)
    return texto[:a] + bloco + texto[b:], {"titulo": nome, "y": novo_y, "tamanho": tamanho,
                                           "x": posicao.get("x", x_atual)}


def aplicar(inter, tema, fontes=None):
    from tema_yakuza import decodificar_xml
    protegidas = {j["janela"] for j in tema["personalizacoes"]["janelas"] if "area" not in j}
    rel = dict(examinados=0, ajustados={}, padronizados={}, preservados=[], revisar={})
    faltam = sorted(n for n in CABECALHOS if f"interfaces\\{n}.xml" not in set(inter.names()))
    if faltam:
        raise ErroCabecalho("janelas da lista de cabeçalhos que não estão mais no pacote: " + ", ".join(faltam))
    for caminho in sorted(inter.names()):
        if not caminho.endswith(".xml"):
            continue
        try:
            texto, enc, bom = decodificar_xml(inter.read_name(caminho))
        except ValueError:
            rel["revisar"][caminho] = "codificação desconhecida"
            continue
        if "<DIALOG " not in texto:
            continue
        rel["examinados"] += 1
        janela = caminho.removeprefix("interfaces\\")[:-4]
        final = texto
        if janela in protegidas:
            rel["preservados"].append(caminho)
        else:
            novo, info = corrigir(janela, texto)
            if info.get("preservado"):
                rel["preservados"].append(caminho)
            elif "revisar" in info:
                rel["revisar"][caminho] = info["revisar"]
            elif novo != texto:
                final = novo
                rel["ajustados"][caminho] = info
        # Última passagem, inclusive nas janelas aprovadas: mesma cor e centro vertical em todos os títulos.
        final = ajustar_negociacao_e_barra(janela, final)
        final = ajustar_painel(janela, final)
        final, info = (ajustar_cabecalho if janela in CABECALHOS else padronizar)(janela, final, fontes)
        if "revisar" in info:
            rel["revisar"].setdefault(caminho, info["revisar"])
        elif info:
            rel["padronizados"][caminho] = info
        if final != texto:
            inter.definir(caminho, bom + final.encode(enc))
    return rel
