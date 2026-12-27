"""Registro, aviso, decisão e inventário das traduções das janelas (codigo\\tema\\janelas\\traducoes.py).

    python -m testes.tema.testar_traducoes

Os casos usam pacotes simulados em memória e uma pasta temporária; os dois últimos leem o registro do repositório e, se
houver, a montagem de saida\\tema. Nada é gravado no repositório.
"""
import copy
import json
import os
import tempfile
import unittest

import codigo  # noqa: F401
import previa_janela as PV
import projeto as PJ
import textos_imagem as TI
import traducoes as TD


class Pacote:
    """O que as traduções usam de um Pck: names, find, read_name e definir."""

    def __init__(self, **janelas):
        self.d = {TD.arquivo_da_janela(k.replace("__", ".")): v.encode("utf-16") for k, v in janelas.items()}

    def names(self):
        return list(self.d)

    def find(self, nome):
        return self.d.get(nome)

    def read_name(self, nome):
        return self.d[nome]

    def definir(self, nome, dados):
        self.d[nome] = dados


def janela(titulo="Trade", botao="Confirm", dica="Lock it", extra=""):
    return ('<DIALOG Name="Win_X" Width="200" Height="100">\r\n<LABEL Name="Lbl" x="10" y="5" Width="100" Height="16">'
            f'<Text String="{titulo}" FontSize="10"/></LABEL>\r\n<STILLIMAGEBUTTON Name="Btn" x="10" y="40" Width="48" Height="20">'
            f'<Text String="{botao}" FontSize="10"/><Hint String="{dica}"/></STILLIMAGEBUTTON>{extra}\r\n</DIALOG>')


def item(controle, tipo, servidor, tema, origem="registro", **k):
    return {"janela": "x", "controle": controle, "tipo": tipo, "servidor": servidor, "tema": tema, "origem": origem, **k}


def registro():
    r = {"nomes": {"x": "Janela X"}, "conhecidos": {}, "textos": [
        item("Lbl", "texto", "Trade", "Troca"), item("Btn", "texto", "Confirm", "Confirmar", ajuste={"x": 8, "Width": 62}),
        item("Btn", "dica", "Lock it", "Trave a oferta")]}
    TD.conhecer(r, Pacote(x=janela()))
    return r


def montar(servidor, r):
    p = copy.deepcopy(servidor)
    TD.aplicar(p, servidor, r)
    return p


def ler_texto(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def situacoes(res):
    return {(x["controle"], x["tipo"]): x["situacao"] for x in res["linhas"]}


class Testes(unittest.TestCase):
    def test_leitura(self):
        t = '\ufeff<DIALOG Name="W"><EDIT Name="A"><Text FontSize="1" String="um"><B></EDIT><!-- <L Name="Z"><Text String="nao"/></L> -->' \
            '<LABEL Name="C"><Hint String="dica"/></LABEL></DIALOG>'
        self.assertEqual({k: t[i:f] for k, (i, f) in TD.campos(t).items()}, {("A", "texto"): "um", ("C", "dica"): "dica"})
        self.assertEqual(TD.campos("<HintFont FontName=\"x\"/>"), {})
        m = '6\t"Yes"\r\n7\t"No"'
        self.assertEqual([m[i:f] for i, f in TD.campos(m, True).values()], ["Yes", "No"])

    def test_aplica_e_confere(self):
        srv, r = Pacote(x=janela()), registro()
        p = montar(srv, r)
        t = p.read_name("interfaces\\x.xml").decode("utf-16")
        self.assertIn('x="8" y="40" Width="62"', t)
        self.assertEqual(TD.textos(p, "x"), {("Lbl", "texto"): "Troca", ("Btn", "texto"): "Confirmar", ("Btn", "dica"): "Trave a oferta"})
        self.assertEqual(set(situacoes(TD.comparar(srv, r, p)).values()), {"em dia"})
        antes = p.read_name("interfaces\\x.xml")
        TD.aplicar(p, srv, r)
        self.assertEqual(p.read_name("interfaces\\x.xml"), antes)

    def test_servidor_mudou(self):
        novo = Pacote(x=janela(botao="Accept", dica="New hint", extra='<LABEL Name="Mais"><Text String="Extra"/></LABEL>'))
        r = registro()
        p = montar(novo, r)
        self.assertEqual(TD.textos(p, "x")["Btn", "texto"], "Accept")  # sem decisão, vale o do servidor
        res = TD.comparar(novo, r, p)
        self.assertEqual(situacoes(res), {("Lbl", "texto"): "em dia", ("Btn", "texto"): "mudou", ("Btn", "dica"): "mudou"})
        self.assertEqual([x["novo"] for x in res["novos"]], ["Extra"])
        x = next(x for x in res["linhas"] if x["tipo"] == "dica")
        self.assertEqual((x["servidor"], x["novo"], x["tema"]), ("Lock it", "New hint", "Trave a oferta"))

    def test_mudanca_sem_efeito(self):
        res = TD.comparar(Pacote(x=janela().replace('Width="200"', 'Width="220"')), registro())
        self.assertEqual((TD.por_situacao(res, *TD.ABERTAS), res["novos"]), ([], []))

    def test_decisoes(self):
        novo, r = Pacote(x=janela("Deal", "Accept", "New hint")), registro()
        escolhas = TD.ler_escolhas("DECISÕES\nx | Lbl | texto | manter\n- x | Btn | texto | servidor\nx | Btn | dica | texto: Trave | já")
        self.assertEqual(TD.decidir(r, novo, escolhas), 3)
        p = montar(novo, r)
        self.assertEqual(TD.textos(p, "x"), {("Lbl", "texto"): "Troca", ("Btn", "texto"): "Accept", ("Btn", "dica"): "Trave | já"})
        self.assertIn('x="10" y="40" Width="48"', p.read_name("interfaces\\x.xml").decode("utf-16"))
        self.assertEqual(situacoes(TD.comparar(novo, r, p)), {("Lbl", "texto"): "em dia", ("Btn", "texto"): "servidor", ("Btn", "dica"): "em dia"})
        lbl = next(i for i in r["textos"] if i["controle"] == "Lbl")
        self.assertEqual((lbl["servidor"], lbl["historico"][0]["servidor"]), ("Deal", "Trade"))
        # o servidor muda outra vez: volta a perguntar, inclusive onde vale o texto dele
        outro = Pacote(x=janela("Deal", "OK", "New hint"))
        self.assertEqual(situacoes(TD.comparar(outro, r))["Btn", "texto"], "mudou")

    def test_sobre_receita(self):
        """Escolher o texto do servidor vale também para o que vem da receita ou do desenho, sem mexer neles."""
        novo = Pacote(x=janela(titulo="Deal"))
        r = {"nomes": {}, "conhecidos": {}, "textos": [item("Lbl", "texto", "Trade", "Troca", "receita")]}
        p = Pacote(x=janela(titulo="Troca"))
        TD.aplicar(p, novo, r)
        self.assertEqual(TD.textos(p, "x")["Lbl", "texto"], "Troca")
        TD.decidir(r, novo, [("x", "Lbl", "texto", "servidor")])
        TD.aplicar(p, novo, r)
        self.assertEqual(TD.textos(p, "x")["Lbl", "texto"], "Deal")

    def test_sumiu(self):
        novo, r = Pacote(x=janela().replace('Name="Lbl"', 'Name="Outro"')), registro()
        self.assertEqual(situacoes(TD.comparar(novo, r))["Lbl", "texto"], "sumiu")
        with self.assertRaises(TD.ErroTraducao):
            TD.decidir(r, novo, [("x", "Lbl", "texto", "manter")])
        TD.decidir(r, novo, [("x", "Lbl", "texto", "retirar")])
        self.assertNotIn(("Lbl", "texto"), situacoes(TD.comparar(novo, r)))

    def test_decisao_invalida_nao_grava(self):
        novo, r = Pacote(x=janela("Deal %d", "Accept")), registro()
        antes = TD.serializar(r)
        for escolha in ("texto: sem marcador", 'texto: "aspas" %d', "talvez"):
            with self.assertRaises(TD.ErroTraducao):
                TD.decidir(r, novo, [("x", "Btn", "texto", "manter"), ("x", "Lbl", "texto", escolha)])
        self.assertEqual(TD.serializar(r), antes)
        self.assertEqual(TD.validar("^ffcb4aA\\rB", "^ffcb4aC\\rD"), [])
        self.assertTrue(TD.validar("^ffcb4aA", "A"))

    def test_origem_com_o_tema(self):
        srv, r = Pacote(x=janela()), registro()
        with self.assertRaisesRegex(TD.ErroTraducao, "tema instalado"):
            TD.comparar(montar(srv, r), r)
        # tema de uma versão anterior: só parte dos textos de hoje, e os controles que só ele tem
        r["textos"] = [{**item(f"C{i}", "texto", None if i < 3 else f"en{i}", f"pt{i}"), "janela": "z"} for i in range(30)]
        controles = lambda f, de: Pacote(z="<DIALOG Name=\"Z\">" + "".join(  # noqa: E731
            f'<LABEL Name="C{i}"><Text String="{f(i)}"/></LABEL>' for i in range(de, 30)) + "</DIALOG>")
        with self.assertRaisesRegex(TD.ErroTraducao, "tema instalado"):
            TD.comparar(controles(lambda i: f"pt{i}" if i < 10 else f"en{i}", 0), r)
        res = TD.comparar(controles(lambda i: f"novo{i}", 3), r)  # atualização grande do servidor não é confundida
        self.assertEqual(len(TD.por_situacao(res, "mudou")), 27)

    def test_fora_do_registro_e_registrar(self):
        srv, r = Pacote(x=janela(), y=janela(), w=janela()), registro()
        p = montar(srv, r)
        p.definir("interfaces\\y.xml", janela(titulo="Outra").encode("utf-16"))
        res = TD.comparar(srv, r, p)
        self.assertEqual([(x["janela"], x["controle"]) for x in TD.por_situacao(res, "fora")], [("y", "Lbl")])
        self.assertEqual(TD.registrar(r, srv, p), 1)
        self.assertEqual(TD.por_situacao(TD.comparar(srv, r, p), "fora", "faltando"), [])
        p.definir("interfaces\\y.xml", janela(titulo="Terceira").encode("utf-16"))  # a receita mudou
        self.assertEqual(TD.registrar(r, srv, p), 1)
        y = next(i for i in r["textos"] if i["janela"] == "y")
        self.assertEqual((y["tema"], y["historico"][0]["tema"]), ("Terceira", "Outra"))
        p.definir("interfaces\\x.xml", janela().encode("utf-16"))  # texto do registro que não chegou ao pacote
        self.assertEqual(len(TD.por_situacao(TD.comparar(srv, r, p), "faltando")), 3)

    def test_inventario_e_publicacao(self):
        with tempfile.TemporaryDirectory() as tmp:
            srv, r = Pacote(x=janela()), registro()
            md, pag, arq = os.path.join(tmp, "T.md"), os.path.join(tmp, "pag"), os.path.join(tmp, "interfaces.pck")

            def fazer(servidor):
                p = montar(servidor, r)
                with open(arq, "wb") as f:
                    f.write(p.read_name("interfaces\\x.xml"))
                return TD.atualizar(servidor, r, p, Pacote(), tmp, "v0", documento_md=md, pagina=pag)
            self.assertTrue(TD.impedimentos(tmp, r, md))  # nunca gerado
            fazer(srv)
            self.assertEqual(TD.impedimentos(tmp, r, md), [])
            imagens = os.path.join(pag, "inventario", "imagens")
            antes = {n: os.stat(os.path.join(imagens, n)).st_mtime_ns for n in os.listdir(imagens)}
            texto = ler_texto(md)
            self.assertIn("| dica | `Btn` | Lock it | Trave a oferta | em dia |", texto)
            self.assertEqual(len(antes), 2)
            fazer(srv)  # de novo, sem mudança: nada é redesenhado nem reescrito
            self.assertEqual({n: os.stat(os.path.join(imagens, n)).st_mtime_ns for n in os.listdir(imagens)}, antes)
            self.assertEqual(ler_texto(md), texto)
            r["textos"][0]["tema"] = "Negociar"  # tradução mudada e tema não montado: desatualizado
            self.assertIn("desatualizado", TD.impedimentos(tmp, r, md)[0])
            fazer(srv)
            self.assertIn("Negociar", ler_texto(md))
            self.assertIn("Negociar", ler_texto(os.path.join(pag, "inventario", "index.html")))
            self.assertEqual(TD.impedimentos(tmp, r, md), [])
            with open(md, "a", encoding="utf-8") as f:
                f.write("mexido")
            self.assertIn("TRADUCOES.md", TD.impedimentos(tmp, r, md)[0])
            fazer(Pacote(x=janela(botao="Accept")))
            self.assertIn("falta decidir", TD.impedimentos(tmp, r, md)[0])
            TD.decidir(r, Pacote(x=janela(botao="Accept")), [("x", "Btn", "texto", "manter")])
            fazer(Pacote(x=janela(botao="Accept")))
            self.assertEqual(TD.impedimentos(tmp, r, md), [])

    def test_servidor_traduziu(self):
        r = registro()
        for s in ("Deletar", "Mudar Sexo", "Jogadores só pegam os itens", "MP muito baixo!", "Buscar Jogador", "Filtro:"):
            self.assertTrue(TD.em_portugues(s), s)
        for s in ("Confirm", "Metal Defense:", "Chienkun Stone", "Выйти из игры", "包裹", "No", "Lv", "Class", "999", ""):
            self.assertFalse(TD.em_portugues(s), s)
        novo = Pacote(x=janela("Negociação", "Accept", "Trave a oferta"))  # traduziu diferente, mudou em inglês, traduziu igual
        res = TD.comparar(novo, r)
        self.assertEqual({(x["controle"], x["tipo"]): (x["situacao"], x["oficial"]) for x in res["linhas"]},
                         {("Lbl", "texto"): ("mudou", True), ("Btn", "texto"): ("mudou", False), ("Btn", "dica"): ("em dia", False)})
        self.assertIn("o servidor traduziu", TD.descrever(next(x for x in res["linhas"] if x["oficial"])))
        # mantida a tradução, o oficial não é lembrado de novo; se o servidor mudar outra vez, é
        TD.decidir(r, novo, [("x", "Lbl", "texto", "manter"), ("x", "Btn", "texto", "manter")])
        self.assertFalse([x for x in TD.comparar(novo, r)["linhas"] if x["oficial"]])
        outra = TD.comparar(Pacote(x=janela("Trocar moedas", "Accept", "Trave a oferta")), r)
        self.assertEqual([x["controle"] for x in outra["linhas"] if x["oficial"]], ["Lbl"])

    def test_tipos(self):
        srv, r = Pacote(x=janela().replace('"Lbl"', '"Lbl_Title"')), registro()
        r["textos"][0]["controle"] = "Lbl_Title"
        self.assertEqual({(x["controle"], x["tipo"]): x["especie"] for x in TD.comparar(srv, r)["linhas"]},
                         {("Lbl_Title", "texto"): "título", ("Btn", "texto"): "botão", ("Btn", "dica"): "dica"})

    def test_imagens(self):
        a = "surfaces\\ingame\\y.tga"
        srv, novo, vazio = Pacote(), Pacote(), Pacote()
        srv.definir(a, b"um")
        novo.definir(a, b"dois")
        r = registro()
        r["imagens"] = [{"arquivo": a, "grupo": "Imagens: chat", "servidor": "World", "tema": "GLOBAL", "sha256": TD._sha_entrada(srv, a)}]
        um = lambda s: [x["situacao"] for x in TD.comparar(Pacote(x=janela()), r, surf_servidor=s)["linhas"] if x["tipo"] == "imagem"]  # noqa: E731
        self.assertEqual((um(srv), um(novo), um(vazio), um(None)), (["em dia"], ["mudou"], ["sumiu"], []))
        with self.assertRaises(TD.ErroTraducao):
            TD.decidir(r, srv, [(a, "arquivo", "imagem", "texto: Mundo")], novo)
        TD.decidir(r, srv, TD.ler_escolhas(f"{a} | arquivo | imagem | servidor"), novo)
        self.assertEqual(um(novo), ["servidor"])
        tema = Pacote()
        tema.definir(a, b"do tema")
        self.assertEqual((TD.aplicar_imagens(tema, novo, r), tema.read_name(a)), (1, b"dois"))
        self.assertEqual(json.loads(TD.serializar(r))["imagens"], r["imagens"])

    def test_textos_em_imagens(self):
        from PIL import Image
        fundo = [[100, 0, 0], [60, 0, 0]]
        original = Image.new("RGBA", (44, 19), (0, 255, 0, 255))
        im = TI.desenhar({"texto": "SISTEMA", "letra": 10, "cor": [255, 255, 255], "area": [4, 3, 41, 16], "fundo": fundo}, original)
        self.assertEqual((im.size, im.getpixel((3, 8)), im.getpixel((4, 3))), ((44, 19), (0, 255, 0, 255), (100, 0, 0, 255)))
        self.assertFalse([p for p in im.crop((4, 3, 41, 16)).getdata() if p[1] == 255 and p[0] == 0])  # nada do original
        with self.assertRaises(ValueError):
            TI.desenhar({"texto": "comprido demais para caber", "letra": 10, "cor": [255] * 3, "tela": [30, 16]})
        for i in TD.ler()["imagens"]:
            if i.get("escrita", {}).get("texto"):
                TI.desenhar(i["escrita"], Image.new("RGBA", (103, 24)))
                self.assertEqual(i["escrita"]["texto"], i["tema"])
        lista = lambda *x: b"\xff\xfe" + "\n".join(x).encode("utf-16-le")  # noqa: E731
        dados, sem = TI.lista_do_leilao(lista("2\t9\tSword", "1\t9\tAxe", "3\t9\tNew Hat"), lista("1\t9\tMachado", "2\t9\tEspada"))
        self.assertEqual((dados, sem), (lista("2\t9\tEspada", "1\t9\tMachado", "3\t9\tNew Hat"), 1))

    def test_ajuste_do_oficial_e_dos_vizinhos(self):
        srv, r = Pacote(x=janela("Negociar", "Confirmar")), registro()
        TD.decidir(r, srv, [("x", "Btn", "texto", "servidor"), ("x", "Lbl", "texto", "manter")])
        btn = next(i for i in r["textos"] if i["controle"] == "Btn" and i["tipo"] == "texto")
        self.assertNotIn("ajuste", btn)  # era para o nosso texto
        self.assertIn("mais largo que o botão", PV.conferir_encaixe(montar(srv, r), r)[0])
        btn["ajuste"] = {"x": 8, "Width": 70, "outros": {"Lbl": {"x": 20}}}
        p = montar(srv, r)
        t = p.read_name("interfaces\\x.xml").decode("utf-16")
        self.assertIn('Name="Lbl" x="20"', t)
        self.assertIn('x="8" y="40" Width="70"', t)
        self.assertEqual(PV.conferir_encaixe(p, r), [])

    def test_sem_traducao(self):
        for s, i in (("Аукцион", "russo"), ("宠物", "chinês"), ("Close", "inglês"), ("Fechar", ""), ("Cancelar", ""), ("123", ""), ("Kaguya", ""), ("Total de Trocas", "")):
            self.assertEqual(TD.outro_idioma(s), i, s)
        p = Pacote(x=janela("Аукцион", "Cancelar", "宠物"), naocitada=janela("Аукцион"), pronta=janela("Troca", "Cancelar", "Fechar"))
        faltam = TD.sem_traducao(p, b"\0Interfaces\\X.xml\0pronta.xml\0")
        self.assertEqual([(f["janela"], sorted(t[0] for t in f["textos"])) for f in faltam], [("x", ["chinês", "russo"])])
        texto = TD.relatorio({"linhas": [], "outros": [], "faltam": faltam}, registro(), "v1", "agora")
        self.assertIn("2 textos em 1 janelas", texto)
        self.assertIn("| Janela X `x` | russo 1, chinês 1 |", texto)

    def test_riscos(self):
        srv, r = Pacote(x=janela()), registro()
        linha = lambda c, tema, t="texto": {"janela": "x", "controle": c, "tipo": t, "tema": tema}  # noqa: E731
        def medir(pacote, antes=None):
            xs = [linha("Lbl", ""), linha("Btn", ""), linha("Btn", "x" * 100, "dica")]
            PV.marcar_riscos(xs, pacote, antes)
            return xs
        lbl, btn, dica = medir(montar(srv, r))
        self.assertEqual((lbl["risco"], lbl["motivo"], dica["risco"]), ("", "", "atenção"))
        self.assertEqual(btn["risco"], "atenção")  # Confirmar num botão de 62: cabe, mas justo
        r["textos"][1].pop("ajuste")
        p = montar(srv, r)
        self.assertEqual(medir(p)[1]["risco"], "alto")
        self.assertIn("mais largo que o botão", medir(p)[1]["motivo"])
        self.assertIn("já era assim antes", medir(p, p)[1]["motivo"])

    def test_relatorio(self):
        srv, r = Pacote(x=janela(), y=janela()), registro()
        antes, agora = Pacote(x=janela("Negociar"), y=janela()), montar(srv, r)
        agora.definir("interfaces\\y.xml", janela().replace('Width="200"', 'Width="210"').encode("utf-16"))
        a = "surfaces\\ingame\\y.tga"
        sa, sb = Pacote(), Pacote()
        sa.definir(a, b"1")
        sb.definir(a, b"2")
        r["imagens"] = [{"arquivo": a, "grupo": "Imagens", "servidor": "World", "tema": "MUNDO", "sha256": "0", "historico": [{"tema": "GLOBAL"}]}]
        res = TD.mudancas(antes, agora, sa, sb, r)
        self.assertEqual({(x["controle"], x["tipo"]): (x["servidor"], x["tema"], x["situacao"]) for x in res["linhas"]},
                         {("Lbl", "texto"): ("Negociar", "Troca", "traduzido"), ("Btn", "texto"): ("Confirm", "Confirmar", "traduzido"),
                          ("Btn", "dica"): ("Lock it", "Trave a oferta", "traduzido"), ("arquivo", "imagem"): ("GLOBAL", "MUNDO", "refeita")})
        self.assertEqual(res["outros"], ["interfaces\\y.xml"])
        PV.marcar_riscos(res["linhas"], agora, antes)
        self.assertIn("## O que pode quebrar o layout", TD.relatorio(res, r, "v1", "agora"))
        self.assertIn("| botão | Confirm | Confirmar | traduzido |", TD.relatorio(res, r, "v1", "agora"))

    def test_registro_do_repositorio(self):
        r = TD.ler()
        self.assertGreater(len(r["textos"]), 600)
        chaves = [TD.chave(i) for i in r["textos"]]
        self.assertEqual(len(chaves), len(set(chaves)))
        for i in r["textos"]:
            if i["origem"] == "registro":
                self.assertEqual(TD.validar(i["servidor"], i["tema"], i["tipo"]), [], TD.chave(i))
        with open(TD.ARQUIVO, encoding="utf-8") as f:
            self.assertEqual(f.read(), TD.serializar(json.loads(TD.serializar(r))))

    def test_montagem(self):
        if not os.path.isfile(os.path.join(PJ.SAIDA_TEMA, TD.ESTADO)):
            self.skipTest("sem montagem em saida\\tema")
        self.assertEqual(TD.impedimentos(PJ.SAIDA_TEMA), [])
        from pck import Pck
        with Pck(os.path.join(PJ.SAIDA_TEMA, "interfaces.pck")) as p:
            lidas = {}
            for i in TD.ler()["textos"]:
                if i.get("decisao") != "retirada":
                    t = lidas.setdefault(i["janela"], TD.textos(p, i["janela"]))
                    self.assertEqual(t.get((i["controle"], i["tipo"])), TD.esperado(i), TD.chave(i))
            # nenhuma tradução quebra a formatação: botão, altura, borda da janela e vizinhos
            self.assertEqual(PV.conferir_encaixe(p, TD.ler()), [])

    def test_encaixe(self):
        srv, r = Pacote(x=janela(extra='<LABEL Name="V" x="60" y="5" Width="40" Height="16"><Text String="99" FontSize="10"/></LABEL>')), registro()
        self.assertEqual(PV.conferir_encaixe(montar(srv, r), r), [])
        r["textos"][0]["tema"] = "Troca comprida"
        r["textos"][1].pop("ajuste")
        achados = PV.conferir_encaixe(montar(srv, r), r)
        self.assertEqual(len(achados), 2, achados)
        self.assertIn("encosta em V", achados[0])
        self.assertIn("mais largo que o botão", achados[1])


if __name__ == "__main__":
    unittest.main()
