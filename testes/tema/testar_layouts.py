"""Teste dos ajustes de layout: remoção do Chk_Surround da janela de grupo.

    python testar_layouts.py

Lê o interfaces.pck base (tema.json -> caminhos.interfaces_pck) só para leitura e confere:
- só o Chk_Surround some do interfaces\\arrangeteamsip.xml; o resto do XML fica igual ao da base;
- só os arquivos das regras do layout_texto mudam (os outros não entram no resultado);
- um controle inexistente aborta, sem devolver nada;
- inserir_controles inclui o controle antes do </DIALOG> e recusa Name repetido, sobreposição e trecho incompleto;
- o cadeado (Chk_Lock) entra uma vez em cada XML da segunda barra de skills, no lugar escolhido.
Nenhum pacote é gravado.
"""
import contextlib
import io
import re
import sys
import os

sys.dont_write_bytecode = True
import tema_yakuza as TY  # noqa: E402
from pck import Pck  # noqa: E402

B = chr(92)
ALVO = "interfaces" + B + "arrangeteamsip.xml"
falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


class PckMemoria:
    """Mesma interface usada por montar_layouts (entries/name/read), com conteúdo em memória."""

    def __init__(self, itens):
        self.itens = list(itens.items())
        self.entries = list(range(len(self.itens)))

    def name(self, e):
        return self.itens[e][0]

    def read(self, e):
        return self.itens[e][1]


def aborta(*args):
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            TY.copiar_do_servidor(*args)
    except SystemExit as ex:
        return str(ex)
    return ""


def testar_do_servidor():
    print("0) Cópia de controles e atributos da janela do servidor")
    base = ('<DIALOG Name="W" Width="100" Height="50">\r\n\t<A Name="Bg1" x="0" y="0"/>\r\n'
            '\t<B Name="Item_1" x="1" y="1"/>\r\n\t<T Name="Arvore" y="10" Height="30">\r\n\t</T>\r\n</DIALOG>')
    srv = ('<DIALOG Name="W" Width="100" Height="90">\n\t<A Name="Bg1" x="0" y="0"/>\n\t<A Name="Bg2" x="5" y="0"/>\n'
           '\t<B Name="Item_1" x="1" y="1"/>\n\t<B Name="Item_2" x="6" y="1">\n\t\t<Hint String="h"/>\n\t</B>\n'
           '\t<T Name="Arvore" y="34" Height="6">\n\t</T>\n</DIALOG>')
    regra = {"controles": ["Bg*", "Item_2"], "atributos": {"Arvore": ["y", "Height"], "@janela": ["Height"]}}
    r, n = TY.copiar_do_servidor(base, "w.xml", regra, srv)
    nomes = re.findall(r'<\w+ Name="([^"]+)"', r)
    conferir(nomes == ["W", "Bg1", "Bg2", "Item_1", "Item_2", "Arvore"], "cada controle entra depois do irmão do servidor")
    conferir(n == 5 and 'Height="90">' in r and 'y="34" Height="6"' in r, "atributos da janela e do controle copiados")
    conferir('<Hint String="h"/>' in r and "\n" not in r.replace("\r\n", ""), "bloco inteiro, com a quebra de linha da base")
    conferir("não existe" in aborta(base, "w.xml", {"controles": ["Nao"]}, srv), "controle ausente no servidor para")
    conferir("já existe" in aborta(base, "w.xml", {"controles": ["Item_1"]}, srv), "controle já presente na base para")
    conferir("nenhum controle novo" in aborta(base, "w.xml", {"controles": ["Item_1*"]}, srv), "padrão sem novidade para")
    conferir("origem" in aborta(base, "w.xml", regra, None), "sem a janela do servidor para")


def main():
    testar_do_servidor()
    with Pck(TY.caminho("interfaces_pck")) as base, Pck(os.path.join(TY.caminho("elements_oficial"), "interfaces.pck")) as srv:
        novos, rel = TY.montar_layouts(base, srv)
        original = base.read_name(ALVO)

    print("1) Chk_Surround removido")
    conferir(ALVO.lower() in novos, f"{ALVO} foi ajustado")
    t_orig, enc, bom = TY.decodificar_xml(original)
    t_novo, enc2, bom2 = TY.decodificar_xml(novos[ALVO.lower()])
    conferir((enc, bom) == (enc2, bom2), "mesma codificação e BOM da base")
    conferir("Chk_Surround" not in t_novo, "o Chk_Surround não existe mais no XML")
    conferir("Esconder PT" not in t_novo, "a dica 'Esconder PT' sumiu")
    bloco = re.search(r'[ \t]*<CHECK Name="Chk_Surround".*?</CHECK>[ \t]*\r?\n?', t_orig, re.S).group(0)
    conferir(t_orig.replace(bloco, "", 1) == t_novo, "fora do bloco do Chk_Surround, o XML é igual ao da base")
    nomes_orig = re.findall(r'<\w+ Name="([^"]+)"', t_orig)
    nomes_novo = re.findall(r'<\w+ Name="([^"]+)"', t_novo)
    conferir([n for n in nomes_orig if n != "Chk_Surround"] == nomes_novo, "os outros controles continuam, na mesma ordem")

    print("2) Só os arquivos das regras mudam")
    import fnmatch
    regras = TY.TEMA["layout_texto"]
    fora = [n for n in novos if not any(fnmatch.fnmatch(n, r["arquivos"].lower()) for r in regras)]
    conferir(not fora, "nenhum arquivo fora das regras foi alterado" + (f" ({fora[:3]})" if fora else ""))

    print("3) Controle inexistente aborta")
    regra_ruim = [{"arquivos": ALVO, "remover_controles": ["Chk_NaoExiste"]}]
    antigo = TY.TEMA["layout_texto"]
    TY.TEMA["layout_texto"] = regra_ruim
    try:
        saida = io.StringIO()
        abortou = False
        try:
            with contextlib.redirect_stdout(saida):
                TY.montar_layouts(PckMemoria({ALVO.lower(): original}))
        except SystemExit as e:
            abortou = "Chk_NaoExiste" in str(e) and "não existe" in str(e)
        conferir(abortou, "aborta dizendo o arquivo e o controle que falta")
    finally:
        TY.TEMA["layout_texto"] = antigo

    print("4) ajustar_controles: inventário sem o Meridiano, brilho do tesouro e aviso de carta no minimapa")
    esperado = {
        "interfaces" + B + "inventory_m.xml": {"Btn_Meridians": {"x": "-999130"}, "Btn_FashionShop": {"x": "-12129"}},
        "interfaces" + B + "inventory_f.xml": {"Btn_Meridians": {"x": "-999130"}, "Btn_FashionShop": {"x": "-12129"}},
        # aviso de carta no ponto do executável, com o tamanho do grande e a imagem própria (a linha da imagem não tem Name:
        # a chave é o arquivo antigo)
        "interfaces" + B + "map.xml": {"Img_TreasureHint": {"x": "295", "y": "106", "Width": "40", "Height": "40"},
                                       "Chk_Mail": {"x": "403", "y": "164", "Width": "31", "Height": "192"},
                                       "0ZiG\\mapa\\email.tga": {"FileName": "0ZiG\\mapa\\email_aviso_grande.tga"}},
    }
    with Pck(TY.caminho("interfaces_pck")) as base:
        originais = {n: base.read_name(n) for n in esperado}
    for n, ctls in esperado.items():
        conferir(n.lower() in novos, f"{n} foi ajustado")
        a, enc_a, bom_a = TY.decodificar_xml(originais[n])
        b, enc_b, bom_b = TY.decodificar_xml(novos[n.lower()])
        conferir((enc_a, bom_a) == (enc_b, bom_b), f"{n}: mesma codificação e BOM")
        la, lb = a.split("\n"), b.split("\n")
        mudadas = [(x, y) for x, y in zip(la, lb) if x != y]
        conferir(len(la) == len(lb) and len(mudadas) == len(ctls), f"{n}: só {len(ctls)} linha(s) mudaram")
        for x, y in mudadas:
            ctl = re.search(r'Name="([^"]+)"', x).group(1)
            attrs_x = dict(re.findall(r'(\w+)="([^"]*)"', x))
            attrs_y = dict(re.findall(r'(\w+)="([^"]*)"', y))
            mudou = {k: v for k, v in attrs_y.items() if attrs_x.get(k) != v}
            # atributos que a base não tinha (ex.: x/y do Chk_Mail) entram no fim; os que já existiam mantêm a ordem
            conferir(ctl in ctls and mudou == ctls[ctl] and list(attrs_y)[:len(attrs_x)] == list(attrs_x),
                     f"{n}: {ctl} mudou só {sorted(mudou)}, na mesma ordem de atributos")

    print("5) ajustar_controles: erros abortam")
    xml = ("<DIALOG>\r\n\t<IMAGEPICTURE Name=\"Img_A\" x=\"1\" y=\"2\" Width=\"3\" Height=\"4\"/>\r\n"
           "\t<IMAGEPICTURE Name=\"Img_A\" x=\"1\" y=\"2\" Width=\"3\" Height=\"4\"/>\r\n"
           "\t<IMAGEPICTURE Name=\"Img_B\" x=\"1\" y=\"2\" Width=\"3\" Height=\"4\"/>\r\n</DIALOG>")
    casos = [
        ({"Img_Nada": {"x": 1}}, "não existe"),
        ({"Img_A": {"x": 1}}, "aparece 2 vezes"),
        ({"Img_B": {"Alpha": 1}}, "fora de"),
        ({"Img_B": {"x": "10"}}, "não é número inteiro"),
        ({"Img_B": {"x": 1.5}}, "não é número inteiro"),
        ({"Img_B": {"x": True}}, "não é número inteiro"),
        ({"Img_B": {}}, "vazio"),
    ]
    for ajustes, msg in casos:
        try:
            TY.aplicar_regra_layout(xml, {"arquivos": "t.xml", "ajustar_controles": ajustes}, "t.xml")
            ok = False
        except SystemExit as e:
            ok = msg in str(e) and "nada foi gravado" in str(e)
        conferir(ok, f"{ajustes} aborta ({msg})")
    novo, n = TY.aplicar_regra_layout(xml, {"arquivos": "t.xml", "ajustar_controles": {"Img_B": {"y": -7}}}, "t.xml")
    conferir(n == 1 and novo == xml.replace('Name="Img_B" x="1" y="2"', 'Name="Img_B" x="1" y="-7"'),
             "ajuste válido muda só o atributo pedido")

    print("6) inserir_controles: inclusão e recusas")
    base_xml = ("﻿<DIALOG Name=\"Win_T\" Width=\"100\" Height=\"40\">\r\n"
                "\t<IMAGEPICTURE Name=\"Back8\" x=\"-28\" y=\"5\" Width=\"200\" Height=\"40\"/>\r\n"
                "\t<STILLIMAGEBUTTON Name=\"Btn_S\" x=\"0\" y=\"15\" Width=\"11\" Height=\"11\"/>\r\n"
                "\t<LABEL Name=\"10\" x=\"-9999\" y=\"28\" Width=\"20\" Height=\"20\"/>\r\n"
                "</DIALOG>")
    ctl = ["<CHECK Name=\"Chk_Lock\" x=\"0\" y=\"28\" Width=\"12\" Height=\"11\">",
           "\t<Resource>", "\t\t<NormalImage FileName=\"a.tga\"/>", "\t</Resource>", "</CHECK>"]
    regra = {"arquivos": "t.xml", "inserir_controles": [ctl], "fundo": ["Back8"]}
    novo, n = TY.aplicar_regra_layout(base_xml, regra, "t.xml")
    esperado_ins = ("\t<CHECK Name=\"Chk_Lock\" x=\"0\" y=\"28\" Width=\"12\" Height=\"11\">\r\n\t\t<Resource>\r\n"
                    "\t\t\t<NormalImage FileName=\"a.tga\"/>\r\n\t\t</Resource>\r\n\t</CHECK>\r\n")
    conferir(n == 1 and novo == base_xml.replace("</DIALOG>", esperado_ins + "</DIALOG>"),
             "o controle entra antes do </DIALOG>, com recuo e \\r\\n do arquivo; o resto fica igual "
             "(o escondido em -9999 não conta)")
    dados = b"\xff\xfe" + base_xml.encode("utf-16-le")
    t, enc, bom = TY.decodificar_xml(dados)
    t2, _ = TY.aplicar_regra_layout(t, regra, "t.xml")
    t3, enc3, bom3 = TY.decodificar_xml(bom + t2.encode(enc))
    conferir((enc3, bom3) == (enc, bom) and t3.startswith("﻿<DIALOG"), "UTF-16LE e os dois BOM preservados")

    def recusa(r, msg, txt=base_xml):
        try:
            TY.aplicar_regra_layout(txt, dict({"arquivos": "t.xml"}, **r), "t.xml")
            return False
        except SystemExit as e:
            return msg in str(e) and "nada foi gravado" in str(e)
    conferir(recusa({"inserir_controles": [ctl], "fundo": ["Back8"]}, "já existe", novo), "Name repetido aborta")
    conferir(recusa({"inserir_controles": [ctl]}, "cobre o controle Back8"),
             "sobreposição com a arte aborta quando ela não está em fundo")
    sobre = [ctl[0].replace('y="28"', 'y="20"')] + ctl[1:]
    conferir(recusa({"inserir_controles": [sobre], "fundo": ["Back8"]}, "cobre o controle Btn_S"),
             "sobreposição com um botão aborta e diz qual")
    conferir(recusa({"inserir_controles": [["<CHECK Name=\"Chk_X\" x=\"0\" y=\"28\" Width=\"12\" Height=\"11\">"]],
                     "fundo": ["Back8"]}, "não é um controle completo"), "trecho incompleto aborta")
    conferir(recusa({"inserir_controles": [ctl], "fundo": ["Back8"]}, "exatamente um </DIALOG>",
                    base_xml.replace("</DIALOG>", "")), "XML sem </DIALOG> aborta")
    conferir(recusa({"inserir_controles": []}, "precisa de uma lista"), "lista vazia aborta")

    print("7) Cadeado (Chk_Lock) na segunda barra de skills")
    # o jogo move o cadeado junto com os botões da ponta (+111 px com 12 espaços): fica à direita das setas
    # (a janela horizontal cresce 385 -> 397) e, na vertical, embaixo do botão de virar
    lugares = {"interfaces" + B + "quickbar13ha.xml": ("383", "15"), "interfaces" + B + "quickbar13va.xml": ("14", "373")}
    larguras = {"interfaces" + B + "quickbar13ha.xml": ('Width="385" Height="51">', 'Width="397" Height="51">')}
    with Pck(TY.caminho("interfaces_pck")) as base:
        orig_barras = {n: base.read_name(n) for n in lugares}
        intactos = ["interfaces" + B + "version01" + B + "quickbar13ha.xml",
                    "interfaces" + B + "quickbar12ha.xml", "interfaces" + B + "quickbar12va.xml"]
        intactos = [n for n in intactos if base.find(n) is not None]
    for n, (x, y) in lugares.items():
        conferir(n.lower() in novos, f"{n} foi ajustado")
        a, enc_a, bom_a = TY.decodificar_xml(orig_barras[n])
        b, enc_b, bom_b = TY.decodificar_xml(novos[n.lower()])
        conferir((enc_a, bom_a) == (enc_b, bom_b), f"{n}: mesma codificação e BOM")
        blocos = re.findall(r'\t<CHECK Name="Chk_Lock".*?</CHECK>\r\n', b, re.S)
        sem = b.replace(blocos[0], "", 1) if len(blocos) == 1 else b
        if n in larguras:
            de, para = larguras[n]
            conferir(re.match(r'﻿?<DIALOG[^>]*' + re.escape(para), sem) is not None, f"{n}: janela com {para[:-1]}")
            sem = sem.replace(para, de, 1)
        conferir(len(blocos) == 1 and sem == a,
                 f"{n}: o Chk_Lock aparece uma vez e, sem ele (e com a largura da base), o XML é igual ao da base")
        if blocos:
            conferir(f'x="{x}" y="{y}" Width="12" Height="11"' in blocos[0]
                     and "迷你锁正常.tga" in blocos[0] and "迷你锁点亮.tga" in blocos[0],
                     f"{n}: em {x},{y}, 12x11, com as imagens aberto/travado do jogo")
    conferir(not any(n.lower() in novos for n in intactos),
             "a primeira barra e o version01\\quickbar13ha.xml não mudam")

    print()
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
