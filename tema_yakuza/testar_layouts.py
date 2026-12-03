"""Teste dos ajustes de layout: remoção do Chk_Surround da janela de grupo.

    python testar_layouts.py

Lê o interfaces.pck base (tema.json -> caminhos.interfaces_pck) só para leitura e confere:
- só o Chk_Surround some do interfaces\\arrangeteamsip.xml; o resto do XML fica igual ao da base;
- só os arquivos das regras do layout_texto mudam (os outros não entram no resultado);
- um controle inexistente aborta, sem devolver nada.
Nenhum pacote é gravado.
"""
import contextlib
import io
import re
import sys
import os

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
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


def main():
    with Pck(TY.caminho("interfaces_pck")) as base:
        novos, rel = TY.montar_layouts(base)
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
        # v1.2.1: aviso de carta em 291,23 com o tamanho do grande e a imagem própria (a linha da imagem não tem Name:
        # a chave é o arquivo antigo)
        "interfaces" + B + "map.xml": {"Img_TreasureHint": {"x": "295", "y": "106", "Width": "40", "Height": "40"},
                                       "Chk_Mail": {"x": "291", "y": "23", "Width": "148", "Height": "294"},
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

    print()
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
