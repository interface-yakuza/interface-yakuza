"""Transplante do desenho do tema sobre a janela do servidor. Nada é gravado.

    python testar_transplante.py
"""
import os
import sys

sys.dont_write_bytecode = True
import transplante as TP  # noqa: E402

falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


SRV = """<DIALOG Name="W" Width="100" Height="50" CanMove="false">
\t<STILLIMAGEBUTTON Name="Btn" x="1" y="2" Width="3" Height="4" Command="abrir">
\t\t<Hint String="dica > do servidor"/>
\t\t<Text String="Abrir" FontSize="12"/>
\t\t<Resource>
\t\t\t<FrameUpImage FileName="srv.tga"/>
\t\t</Resource>
\t</STILLIMAGEBUTTON>
\t<STILLIMAGEBUTTON Name="Some" x="-9999" y="2" Command="velho">
\t</STILLIMAGEBUTTON>
\t<STILLIMAGEBUTTON Name="Novo" x="5" y="6" Command="novo">
\t</STILLIMAGEBUTTON>
\t<IMAGEPICTURE Name="Pic" x="7" y="8"/>
</DIALOG>
"""
TEMA = """<DIALOG Name="W" Width="300" Height="200">
\t<IMAGEPICTURE Name="Fundo" x="0" y="0">
\t\t<Resource>
\t\t\t<FrameImage FileName="0ZiG\\fundo.tga"/>
\t\t</Resource>
\t</IMAGEPICTURE>
\t<STILLIMAGEBUTTON Name="Btn" x="50" y="60" Width="22" Height="22">
\t\t<Text String="outro" FontSize="8"/>
\t</STILLIMAGEBUTTON>
\t<STILLIMAGEBUTTON Name="Some" x="10" y="10">
\t</STILLIMAGEBUTTON>
\t<STILLIMAGEBUTTON Name="SoTema" x="1" y="1" Command="x">
\t</STILLIMAGEBUTTON>
\t<IMAGEPICTURE Name="Pic" x="10000" y="10000"/>
	<STILLIMAGEBUTTON Name="SemComando" x="2" y="2">
	</STILLIMAGEBUTTON>
</DIALOG>
"""


def ordem_do_tema():
    base = '<DIALOG Name="W">\n%s</DIALOG>\n'
    ctl = lambda n: '\t<LABEL Name="%s">\n\t</LABEL>\n' % n
    r = TP.reordenar(base % "".join(map(ctl, ("Fundo", "Novo", "Rosto"))), base % "".join(map(ctl, ("Rosto", "Fundo"))))
    return r == base % "".join(map(ctl, ("Rosto", "Fundo", "Novo")))


def fontes():
    nome = "方正细黑一简体"
    torto = nome.encode("gbk").decode("latin-1")
    mapa = TP.nomes_de_fonte_do_cliente(b"xx" + torto.encode("utf-16le"))
    xml = '<Text FontName="%s"/>' % nome
    return (mapa == {nome: torto} and TP.trocar_fontes(xml, mapa) == '<Text FontName="%s"/>' % torto
            and TP.nomes_de_fonte_do_cliente(nome.encode("utf-16le")) == {})


def letras():
    base = '<DIALOG Name="W">\n\t<LABEL Name="A">\n\t\t<Text String="x" FontName="F" FontSize="10" Bold="true"/>\n\t</LABEL>\n</DIALOG>\n'
    tema = base.replace('String="x" FontName="F" FontSize="10" Bold="true"', 'String="y" FontName="G" FontSize="12"')
    r = TP.fontes_do_desenho(base, tema)
    return 'String="x"' in r and 'FontName="G"' in r and 'FontSize="12"' in r and "Bold" not in r


def so_muda_a_maiuscula():
    base = '<DIALOG Name="W">\n\t<STILLIMAGEBUTTON Name="%s" x="%d" y="1" %s>\n\t</STILLIMAGEBUTTON>\n</DIALOG>\n'
    r, rel = TP.transplantar(base % ("Btn_Close", 1, 'Command="IDCANCEL"'), base % ("Btn_close", 9, ""))
    return r == base % ("Btn_Close", 9, 'Command="IDCANCEL"') and not rel["novos_do_servidor"]


def desenho_completo():
    janela = '<DIALOG Name="W">\n\t<Resource>\n\t\t<FrameImage FileName="%s"/>\n\t</Resource>\n%s</DIALOG>\n'
    botao = '\t<STILLIMAGEBUTTON Name="B" x="1" y="1" Width="%d" Command="c">\n\t\t<Text %sFontSize="8"/>\n\t</STILLIMAGEBUTTON>\n'
    titulo = '\t<%s Name="T" x="2">\n\t\t<Resource>\n\t\t\t<FrameImage FileName="%s"/>\n\t\t</Resource>\n\t</%s>\n'
    enfeite = '\t<IMAGEPICTURE Name="D" x="3">\n\t</IMAGEPICTURE>\n'
    srv = janela % ("srv", botao % (20, 'String="Rotulo comprido" ') + titulo % ("EDIT", "a", "EDIT") + enfeite)
    tema = janela % ("tema", botao % (20, 'String="Rot." ') + titulo % ("IMAGEPICTURE", "b", "IMAGEPICTURE"))
    r, rel = TP.transplantar(srv, tema, completo=True)
    rot = '\t<LABEL Name="%s" x="%d">\n\t\t<Text String="Loja"/>\n\t</LABEL>\n'
    dup = TP.transplantar(janela % ("s", rot % ("A", 1) + rot % ("B", 2)), janela % ("t", rot % ("A", 7)), completo=True)[0]
    if 'Name="B" x="7"' not in dup:
        return False
    aba = TP.transplantar(srv.replace('String="Rotulo comprido" ', ""), tema, completo=True)[0]
    return ('FileName="tema"' in r and 'FileName="srv"' not in r and 'String="Rot."' in r and 'String="Rot."' in aba
            and '<IMAGEPICTURE Name="T"' in r and 'Name="D" x="-9999"' in r and rel["enfeites_retirados"] == ["D"]
            and 'FileName="srv"' in TP.transplantar(srv, tema)[0])


def moldura_trocada():
    base = '<DIALOG Name="W">\n\t<Resource>\n\t\t<FrameImage FileName="%s"/>\n\t</Resource>%s\n</DIALOG>\n'
    rot, faixa = '\n\t<LABEL Name="T">\n\t</LABEL>', '\n\t<IMAGEPICTURE Name="Img_Title"/>'
    r = TP.para_o_fundo(TP.imagem_da_moldura(base % ("a", rot + faixa), "0ZiG\\b"), "Img_Title")
    return 'FileName="0ZiG\\b"' in r and r.index("Resource") < r.index("Img_Title") < r.index('Name="T"')


def imagens_do_estilo():
    x = '<FrameImage FileName="Window\\Velha.dds"/><FrameImage FileName="outra.dds"/>'
    r, n = TP.trocar_imagens(x, [("window\\\\velha\\.dds", "0ZiG\\nova.tga")])
    botao = '\t<STILLIMAGEBUTTON Name="%s" x="%d" y="0" Width="20" Height="20" Command="c">\n\t</STILLIMAGEBUTTON>\n'
    j = '<DIALOG Name="W">\n%s</DIALOG>\n'
    return (n == 1 and 'FileName="0ZiG\\nova.tga"' in r and 'FileName="outra.dds"' in r
            and TP.sobrepostos(j % (botao % ("A", 0) + botao % ("B", 5))) == {("A", "B")}
            and not TP.sobrepostos(j % (botao % ("A", 0) + botao % ("B", 30))))


def botoes_padrao():
    comum = r'version02\按钮\通用按钮\通用中按钮普通.tga'
    campos = (f'<FrameUpImage FileName="{comum}"/>'
              r'<FrameDownImage FileName="Button\按钮_文本2.dds"/>')
    intactos = (f'<FrameDisabledImage FileName="{comum}"/><CheckedImage FileName="{comum}"/>'
                r'<FrameUpImage FileName="version02\按钮\分页按钮\普通.tga"/>'
                r'<FrameUpImage FileName="version02\按钮\图形按钮\关闭_普通.tga"/>')
    return TP.botoes_padrao(campos + intactos, "b.tga") == (
        '<FrameUpImage FileName="b.tga"/><FrameDownImage FileName="b.tga"/>' + intactos)


def traducao():
    r, n = TP.traduzir('<Text String="Edit"/><Text String="Edit x"/><Hint String="Edit"/>', {"Edit": "Editar"})
    return n == 1 and r == '<Text String="Editar"/><Text String="Edit x"/><Hint String="Edit"/>'


def main():
    r, rel = TP.transplantar(SRV, TEMA)
    conferir(desenho_completo(), "completo: moldura, título e rótulos que faltam ou não cabem vêm do tema; enfeite do servidor sai")
    conferir(imagens_do_estilo(), "imagens do servidor trocadas pelo nome; sobreposição de botões detectada")
    conferir(botoes_padrao(), "botões comuns vermelhos sem alterar abas, ícones, seleção ou estado desabilitado")
    conferir(traducao(), "tradução só do texto inteiro, sem mexer em dica")
    conferir(moldura_trocada(), "moldura de outra imagem e faixa de título por baixo dos textos")
    conferir(so_muda_a_maiuscula(), "nome que só difere por maiúscula é o mesmo controle, com a grafia do servidor")
    conferir(fontes(), "nome de fonte na forma que o executável reconhece; cliente correto fica como está")
    conferir(letras(), "fonte, tamanho e negrito do tema; o texto em si não muda")
    conferir(ordem_do_tema(), "ordem de desenho do tema, o que é só do servidor continua no lugar")
    conferir('Name="Btn" x="50" y="60" Width="22" Height="22"' in r and 'Command="abrir"' in r,
             "posição e tamanho do tema, comando do servidor")
    conferir('dica > do servidor' in r and 'String="Abrir"' in r and 'FontSize="8"' in r and "outro" not in r,
             "dica e texto do servidor, letra do tema")
    conferir("srv.tga" not in r, "tema sem imagem no botão: a do servidor sai")
    conferir('Name="Some" x="-9999"' in r, "o que o servidor esconde continua escondido")
    conferir('Name="Novo" x="5"' in r and rel["novos_do_servidor"] == ["Novo"], "controle novo mantido e relatado")
    conferir(rel["escondidos_pelo_tema"] == ["Pic"], "escondido pelo tema é relatado")
    conferir(r.index("Fundo") < r.index('Name="Btn"') and rel["do_tema_dentro"][0] == "Fundo", "enfeite do tema entra")
    conferir('Name="SoTema"' in r and "SoTema" in rel["do_tema_dentro"], "botão do tema com comando entra")
    conferir("SemComando" not in r and rel["do_tema_fora"] == ["SemComando"], "sem comando, fica de fora e é relatado")
    conferir('Width="300" Height="200" CanMove="false"' in r, "tamanho da janela do tema, resto do servidor")
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
