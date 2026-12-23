"""Desenho do tema sobre a janela do servidor.

O XML do servidor é o esqueleto: controles, comandos, dicas, textos e a ordem. De cada controle de mesmo nome e tipo
vêm do tema a posição, o tamanho, o alinhamento, as imagens (<Resource>) e a letra (<Text>, sem o String). O que o
servidor esconde fora da tela fica como está. Controle só do tema entra se for enfeite (imagem ou rótulo) ou um botão com Command (os botões visíveis que o tema põe
no lugar dos originais, com o mesmo comando); sem comando próprio, fica de fora e é relatado.
"""
import re

_TAG = re.compile(r'<!--.*?-->|<(/?)([^\s/>!?"\']+)((?:[^>"\']|"[^"]*"|\'[^\']*\')*?)(/?)>', re.S)
_ATR = re.compile(r'([^\s=]+)="([^"]*)"')
GEOMETRIA = ("x", "y", "Width", "Height", "Align")
ENFEITES = ("IMAGEPICTURE", "STILLIMAGE", "LABEL")


def filhos(texto):
    """(tag de abertura do DIALOG, [(início, fim)] dos filhos diretos dele, início do </DIALOG>)."""
    pilha, achados, raiz, ini = [], [], None, 0
    for m in _TAG.finditer(texto):
        fecha, nome, _atr, vazio = m.groups()
        if nome is None:  # comentário
            continue
        if fecha:
            if not pilha or pilha[-1] != nome:
                raise ValueError(f"XML desbalanceado em </{nome}>")
            pilha.pop()
            if len(pilha) == 1:
                achados.append((ini, m.end()))
            elif not pilha:
                return raiz, achados, m.start()
            continue
        if len(pilha) == 1:
            ini = m.start()
            if vazio:
                achados.append((ini, m.end()))
        if not vazio:
            if not pilha:
                raiz = m
            pilha.append(nome)
    raise ValueError("XML sem </DIALOG>")


def _abertura(bloco):
    m = _TAG.match(bloco)
    return m.group(2), dict(_ATR.findall(m.group(3))), m.end()


def escondido(atributos):
    for a in ("x", "y"):
        try:
            v = int(atributos.get(a, 0))
        except ValueError:
            continue
        if v <= -900 or v >= 2000:
            return True
    return False


def _atributos(tag, novos, nomes):
    """A tag com os atributos 'nomes' iguais aos de 'novos' (os que faltam em 'novos' saem)."""
    for a in nomes:
        pad = re.compile(r'\s+' + re.escape(a) + r'="[^"]*"')
        if a not in novos:
            tag = pad.sub("", tag, count=1)
        elif pad.search(tag):
            tag = pad.sub(lambda _m, a=a: f' {a}="{novos[a]}"', tag, count=1)
        else:
            fim = "/>" if tag.endswith("/>") else ">"
            tag = tag[:-len(fim)].rstrip() + f' {a}="{novos[a]}"' + fim
    return tag


def _sub_blocos(bloco):
    """{nome: (início, fim)} dos filhos diretos do controle (Hint, Text, Resource...)."""
    if _TAG.match(bloco).group(4):
        return {}
    _r, spans, _f = filhos(bloco)
    return {_TAG.match(bloco[a:b]).group(2): (a, b) for a, b in spans}


def _controle(srv, tema, completo=False):
    """Bloco do servidor com o desenho do bloco do tema. completo: onde o servidor não tem rótulo, ou o dele não cabe
    no botão, vale o rótulo do tema."""
    _n, at, _ = _abertura(tema)
    fim_tag = _TAG.match(srv).end()
    r = srv
    spans = _sub_blocos(srv)
    doados = _sub_blocos(tema)
    trocas = []  # (início, fim, novo)
    if "Resource" in doados or "Resource" in spans:
        novo = tema[slice(*doados["Resource"])] if "Resource" in doados else ""
        if "Resource" in spans:
            trocas.append((*spans["Resource"], novo))
        else:
            fecha = r.rindex("</")
            trocas.append((fecha, fecha, "\t" + novo + "\r\n\t"))
    if "Text" in doados and "Text" in spans:
        velho = srv[slice(*spans["Text"])]
        letra = tema[slice(*doados["Text"])]
        texto = dict(_ATR.findall(velho)).get("String")
        # botão minúsculo desenhado só com imagem pelo tema: o rótulo do servidor cobriria o ícone
        icone = 0 < int(at.get("Width") or 0) <= 16 and "Resource" in doados and "String=" not in tema[slice(*doados["Text"])]
        antigo = dict(_ATR.findall(letra)).get("String")
        if completo and antigo and "BUTTON" in _abertura(srv)[0].upper():
            largura = int(at.get("Width") or 0)
            if not texto or (len(texto) * LARGURA_LETRA > largura and len(antigo) < len(texto)):
                texto = antigo
        if texto is not None and not icone:
            letra = _atributos(letra, {"String": texto}, ("String",))
        else:
            letra = _atributos(letra, {}, ("String",))
        trocas.append((*spans["Text"], letra))
    for a, b, novo in sorted(trocas, reverse=True):
        r = r[:a] + novo + r[b:]
    return _atributos(r[:fim_tag], at, GEOMETRIA) + r[fim_tag:]


FONTES = ("方正细黑一简体", "方正隶二简体", "方正隶变简体", "宋体")


def nomes_de_fonte_do_cliente(exe):
    """{nome: forma que o executável reconhece} para as fontes das janelas. O cliente de 19/12/2026 foi compilado com os
    nomes chineses lidos como Latin-1; um nome que ele não reconhece cai na letra padrão, sem tamanho nem negrito.
    exe = bytes do ElementClient.exe."""
    mapa = {}
    for nome in FONTES:
        torto = nome.encode("gbk").decode("latin-1")
        if torto.encode("utf-16le") in exe:
            mapa[nome] = torto
    return mapa


def trocar_fontes(texto, mapa):
    for nome, forma in mapa.items():
        texto = texto.replace('FontName="%s"' % nome, 'FontName="%s"' % forma)
    return texto


LETRA = ("FontName", "FontSize", "Bold")
LARGURA_LETRA = 6  # largura média, em pontos, de uma letra nos botões


def fontes_do_desenho(texto, texto_tema):
    """Fonte, tamanho e negrito do <Text> de cada controle passam a ser os do tema; o resto do texto fica."""
    spans = filhos(texto)[1]
    doador = {}
    for a, b in filhos(texto_tema)[1]:
        bloco = texto_tema[a:b]
        sub = _sub_blocos(bloco)
        if "Text" in sub:
            doador[_abertura(bloco)[1].get("Name")] = dict(_ATR.findall(bloco[slice(*sub["Text"])]))
    for a, b in reversed(spans):
        bloco = texto[a:b]
        nome, sub = _abertura(bloco)[1].get("Name"), _sub_blocos(bloco)
        if nome in doador and "Text" in sub:
            i, f = sub["Text"]
            letra = _atributos(bloco[i:f], doador[nome], LETRA)
            texto = texto[:a + i] + letra + texto[a + f:]
    return texto


def fundo_do_tema(texto, texto_tema):
    """Sem moldura no desenho do tema, a janela do servidor também fica sem a dela (o <Resource> do próprio diálogo)."""
    def moldura(t):
        return [(a, b) for a, b in filhos(t)[1] if _TAG.match(t[a:b]).group(2) == "Resource"]
    if moldura(texto_tema):
        return texto
    for a, b in reversed(moldura(texto)):
        texto = texto[:a] + texto[b:]
    return texto


def igualar_nomes(texto_srv, texto_tema):
    """O desenho do tema com a grafia de nome do servidor nos controles que só diferem por maiúscula (Btn_close e
    Btn_Close são o mesmo controle: sem isso a janela ficaria com os dois)."""
    def nomes(t):
        return [(a, b, _abertura(t[a:b])[1].get("Name")) for a, b in filhos(t)[1]]
    do_srv = {n for _a, _b, n in nomes(texto_srv) if n}
    do_tema = {n for _a, _b, n in nomes(texto_tema) if n}
    grafia = {n.lower(): n for n in do_srv - do_tema}
    for a, b, n in reversed(nomes(texto_tema)):
        if n and n not in do_srv and n.lower() in grafia:
            bloco = texto_tema[a:b].replace(f'Name="{n}"', f'Name="{grafia[n.lower()]}"', 1)
            texto_tema = texto_tema[:a] + bloco + texto_tema[b:]
    return texto_tema


def reordenar(texto, texto_tema):
    """Ordem de desenho do tema: controles que o tema tem seguem a sequência dele (o que vem depois fica por cima);
    os que só o servidor tem continuam logo após o vizinho anterior."""
    texto_tema = igualar_nomes(texto, texto_tema)
    spans = filhos(texto)[1]
    if not spans:
        return texto
    nome = lambda t, a, b: _abertura(t[a:b])[1].get("Name")
    ordem = {nome(texto_tema, a, b): i for i, (a, b) in enumerate(filhos(texto_tema)[1])}
    chaves, ultimo = [], -1
    for i, (a, b) in enumerate(spans):
        n = nome(texto, a, b)
        ultimo = ordem.get(n, ultimo)
        chaves.append((ultimo, 0 if n in ordem else 1, i))
    partes = [texto[a:b] for a, b in spans]
    saida, fim = [], 0
    for (a, b), (_k, _s, i) in zip(spans, sorted(chaves)):
        saida += [texto[fim:a], partes[i]]
        fim = b
    return "".join(saida) + texto[fim:]


def _enfeite_do_servidor(tag, bloco):
    """Imagem ou fundo sem comando nem dica: só desenho, que o do tema substitui."""
    fundo = tag.upper() == "EDIT" and ("<FrameImage" in bloco) and "String=" not in bloco
    return (tag.upper() in ("IMAGEPICTURE", "STILLIMAGE") or fundo) and "Command=" not in bloco and "<Hint" not in bloco


def juntar_repetidos(texto, so_do_servidor):
    """Rótulo que só o servidor tem com o mesmo texto de outro da janela (título repetido) vai para o lugar do outro:
    não se sabe qual dos dois o cliente mostra, e juntos eles se confundem num só."""
    def rotulos():
        for a, b in filhos(texto)[1]:
            bloco = texto[a:b]
            tag, at, _ = _abertura(bloco)
            m = re.search(r'<Text [^>]*String="([^"]+)"', bloco)
            if tag.upper() == "LABEL" and m and not escondido(at):
                yield a, b, at, m.group(1)
    lugar = {t: at for _a, _b, at, t in rotulos() if at.get("Name") not in so_do_servidor}
    for a, b, at, t in reversed(list(rotulos())):
        if at.get("Name") in so_do_servidor and t in lugar:
            bloco = texto[a:b]
            fim = _TAG.match(bloco).end()
            texto = texto[:a] + _atributos(bloco[:fim], lugar[t], GEOMETRIA) + bloco[fim:] + texto[b:]
    return texto


def trocar_moldura(texto, texto_tema):
    """A moldura da janela (o <Resource> do próprio diálogo) passa a ser a do tema."""
    def moldura(t):
        return [(a, b) for a, b in filhos(t)[1] if _TAG.match(t[a:b]).group(2) == "Resource"]
    nova, velha = moldura(texto_tema), moldura(texto)
    bloco = texto_tema[slice(*nova[0])] if nova else ""
    if velha:
        a, b = velha[0]
        return texto[:a] + bloco + texto[b:]
    fim = filhos(texto)[0].end()
    return texto[:fim] + ("\n\t" + bloco if bloco else "") + texto[fim:]


def imagem_da_moldura(texto, imagem):
    """Troca a imagem da moldura da janela (o <Resource> do próprio diálogo)."""
    for a, b in filhos(texto)[1]:
        bloco = texto[a:b]
        if _TAG.match(bloco).group(2) == "Resource":
            novo, n = re.subn(r'(<FrameImage FileName=")[^"]*', lambda m: m.group(1) + imagem, bloco)
            if n == 1:
                return texto[:a] + novo + texto[b:]
    raise ValueError("janela sem moldura para trocar")


def para_o_fundo(texto, nome):
    """O controle passa a ser o primeiro desenhado (logo depois da moldura): assim não cobre os textos."""
    spans = filhos(texto)[1]
    alvo = [(a, b) for a, b in spans if _abertura(texto[a:b])[1].get("Name") == nome]
    if not alvo:
        return texto
    a, b = alvo[0]
    bloco, resto = texto[a:b], texto[:a] + texto[b:]
    molduras = [f for i, f in filhos(resto)[1] if _TAG.match(resto[i:f]).group(2) == "Resource"]
    pos = molduras[0] if molduras else filhos(resto)[0].end()
    return resto[:pos] + "\n\t" + bloco + resto[pos:]


def trocar_imagens(texto, trocas):
    """(texto, quantas): imagens do visual do servidor pelas do tema. trocas = [(expressão do FileName inteiro, novo)];
    só o nome do arquivo muda, então nada sai do lugar."""
    total = 0
    for padrao, novo in trocas:
        texto, n = re.subn(r'(FileName=")(?:%s)(")' % padrao, lambda m: m.group(1) + novo + m.group(2), texto, flags=re.I)
        total += n
    return texto, total


_BOTAO_COMUM = re.compile(
    r'(<Frame(?:Up|Down|OnHover)Image\s+FileName=")(?:'
    r'version02\\按钮\\通用按钮\\(?:通用[中大]?按钮长?|长款)(?:普通|按下|高亮)\.tga'
    r'|button\\按钮_文本(?:[123]\.dds|a[123]\.bmp))"', re.I)


def botoes_padrao(texto, imagem):
    """Apenas os estados ativos dos botões comuns. Preserva abas, ícones e marcações de seleção."""
    return _BOTAO_COMUM.sub(lambda m: m[1] + imagem + '"', texto)


def traduzir(texto, textos):
    """(texto, quantos): <Text String="..."> cujo conteúdo inteiro está no dicionário."""
    total = 0

    def troca(m):
        nonlocal total
        if m.group(2) not in textos:
            return m.group(0)
        total += 1
        return m.group(1) + textos[m.group(2)] + '"'
    return re.sub(r'(<Text\b[^>]*?\sString=")([^"]*)"', troca, texto), total


def sobrepostos(texto):
    """Pares de controles com texto ou comando que se cobrem (mais de 40% do menor)."""
    caixas = []
    for a, b in filhos(texto)[1]:
        bloco = texto[a:b]
        tag, at, _ = _abertura(bloco)
        if escondido(at) or not ("Command=" in bloco or "BUTTON" in tag.upper() or tag.upper() in ("CHECK", "RADIO")):
            continue
        try:
            x, y, w, h = (int(at.get(k) or 0) for k in ("x", "y", "Width", "Height"))
        except ValueError:
            continue
        if w > 0 and h > 0:
            caixas.append((at.get("Name"), x, y, w, h))
    pares = set()
    for i, (n, x, y, w, h) in enumerate(caixas):
        for m, x2, y2, w2, h2 in caixas[i + 1:]:
            area = max(0, min(x + w, x2 + w2) - max(x, x2)) * max(0, min(y + h, y2 + h2) - max(y, y2))
            if area > 0.4 * min(w * h, w2 * h2):
                pares.add((n, m))
    return pares


def transplantar(texto_srv, texto_tema, completo=False):
    """(texto do servidor com o desenho do tema, relato). completo: também a moldura da janela é a do tema, e os
    enfeites que só o servidor tem saem da tela, para não ficarem por cima do desenho."""
    quebra = "\r\n" if "\r\n" in texto_srv else "\n"
    texto_tema = igualar_nomes(texto_srv, texto_tema)
    raiz_s, spans_s, _ = filhos(texto_srv)
    raiz_t, spans_t, _ = filhos(texto_tema)

    def mapa(texto, spans):
        r, repetidos = {}, set()
        for a, b in spans:
            bloco = texto[a:b]
            tag, at, _ = _abertura(bloco)
            nome = at.get("Name")
            if nome is None:
                continue
            if nome in r:
                repetidos.add(nome)
            r[nome] = (tag, at, bloco)
        for n in repetidos:
            del r[n]
        return r

    s, t = mapa(texto_srv, spans_s), mapa(texto_tema, spans_t)
    rel = {"novos_do_servidor": sorted(n for n in s if n not in t and not escondido(s[n][1])),
           "escondidos_pelo_tema": sorted(n for n in s if n in t and escondido(t[n][1]) and not escondido(s[n][1])),
           "do_tema_fora": [], "do_tema_dentro": [], "enfeites_retirados": []}
    saida = texto_srv
    for a, b in reversed(spans_s):
        bloco = texto_srv[a:b]
        tag, at, _ = _abertura(bloco)
        nome = at.get("Name")
        if nome in s and nome in t and t[nome][0] == tag and not escondido(at):
            saida = saida[:a] + _controle(bloco, t[nome][2], completo) + saida[b:]
        elif (completo and nome in s and nome in t and not escondido(at) and _enfeite_do_servidor(tag, bloco)
              and _enfeite_do_servidor(t[nome][0], t[nome][2])):  # mesmo enfeite feito de outro tipo: vale o do tema
            saida = saida[:a] + t[nome][2] + saida[b:]
        elif completo and nome in s and nome not in t and not escondido(at) and _enfeite_do_servidor(tag, bloco):
            fim = _TAG.match(bloco).end()
            saida = saida[:a] + _atributos(bloco[:fim], {"x": "-9999"}, ("x",)) + bloco[fim:] + saida[b:]
            rel["enfeites_retirados"].append(nome)

    # controles só do tema: enfeites entram depois do irmão anterior do tema que existe na janela
    ordem = [_abertura(texto_tema[a:b])[1].get("Name") for a, b in spans_t]
    for i, nome in enumerate(ordem):
        if nome is None or nome in s or nome not in t:
            continue
        tag, _at, bloco = t[nome]
        moldura = tag.upper() == "EDIT" and "<FrameImage" in bloco and 'ReadOnly="true"' in bloco  # fundo feito com EDIT
        # vaga de habilidade que o servidor tirou da árvore: não volta como caixa vazia
        if (completo and nome.startswith("skill_")) or (tag.upper() not in ENFEITES and "Command=" not in bloco and not moldura):
            rel["do_tema_fora"].append(nome)
            continue
        raiz, spans, _ = filhos(saida)
        presentes = {_abertura(saida[a:b])[1].get("Name"): b for a, b in spans}
        pos = next((presentes[n] for n in reversed(ordem[:i]) if n in presentes), raiz.end())
        saida = saida[:pos] + quebra + "\t" + bloco + saida[pos:]
        rel["do_tema_dentro"].append(nome)

    # tamanho da janela do tema (o resto da tag do DIALOG fica o do servidor)
    raiz = filhos(saida)[0]
    tamanho = dict(_ATR.findall(raiz_t.group(3)))
    nova = _atributos(raiz.group(0), tamanho, [a for a in ("Width", "Height") if a in tamanho])
    saida = saida[:raiz.start()] + nova + saida[raiz.end():]
    if completo:
        saida = juntar_repetidos(trocar_moldura(saida, texto_tema), set(s) - set(t))
    filhos(saida)  # continua bem formado
    return saida, rel
