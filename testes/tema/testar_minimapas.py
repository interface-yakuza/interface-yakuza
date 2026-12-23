"""Testes dos tamanhos do minimapa do instalador.

    python testar_minimapas.py [--de-saida]

Lê a versão publicada só para leitura (ou, com --de-saida, o grande recém-montado em saida\\tema, antes de publicar).
Nenhum pacote é gravado.
"""
import copy
import hashlib
import os
import re
import sys

sys.dont_write_bytecode = True
import tema_yakuza as TY  # noqa: E402
from pck import Pck  # noqa: E402

falhas = []
CFG = TY.TEMA["minimapa_tamanhos"]


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def controles(dados):
    """{nome: tag de abertura}, na ordem."""
    t, _e, _b = TY.decodificar_xml(dados)
    return {m.group(1): m.group(0) for m in re.finditer(r'<\w+\s+Name="([^"]+)"[^>]*>', t)}


def sem_geometria(dados):
    """XML sem posição e tamanho e sem a imagem do aviso de carta (que muda por tamanho)."""
    t, e, b = TY.decodificar_xml(dados)
    t = re.sub(r'(<CheckedImage FileName=")0ZiG\\mapa\\email_aviso_\w+\.tga(")', r"\1\2", t)
    return re.sub(r'\s(?:x|y|Width|Height)="-?\d+"', "", t), e, b


def aborta(dados, cfg, nome, trecho):
    try:
        TY.mapa_do_tamanho(dados, nome, cfg)
        return False
    except TY.ErroDirecoes as ex:
        return trecho in str(ex) and nome in str(ex)


def main():
    de_saida = "--de-saida" in sys.argv
    pasta = TY.SAIDA if de_saida else TY.pasta_versao(TY.TEMA["versao_atual"])
    antes = {n: TY.carimbo(os.path.join(pasta, n)) for n in ("interfaces.pck", "surfaces.pck")}
    mini = None if de_saida else (TY.ler_versao(TY.TEMA["versao_atual"]) or {}).get("minimapa")  # avulsos
    with Pck(os.path.join(pasta, "interfaces.pck")) as i, Pck(os.path.join(pasta, "surfaces.pck")) as s:
        nos_pacotes = {"map.xml": i.read_name(CFG["arquivo"]), "minimapdir.tga": s.read_name(TY.TEMA["direcoes_minimapa"]["arquivo"])}
        if mini:  # o grande do tema fica guardado na versão; os tamanhos saem dele
            g = {n: open(os.path.join(pasta, "minimapa_grande", n), "rb").read() for n in ("map.xml", "minimapdir.tga")}
            base, tga_tema = g["map.xml"], g["minimapdir.tga"]
        else:
            base, tga_tema = nos_pacotes["map.xml"], nos_pacotes["minimapdir.tga"]
        tams = TY.tamanhos_do_minimapa(base, tga_tema)
        outra = TY.tamanhos_do_minimapa(base, tga_tema)
        print("1) Geração")
        if mini:
            conferir(tams[mini["avulsos"]] == nos_pacotes, f"avulsos com o {mini['avulsos']}: é o derivado do grande guardado, byte a byte")
        conferir(sorted(tams) == ["compacto", "original"], "o instalador recebe só compacto e original (grande = tema)")
        conferir(tams == outra, "duas gerações iguais byte a byte")
        im = TY.desenhar_direcoes(TY.TEMA["direcoes_minimapa"])
        conferir(TY.TEMA["direcoes_minimapa"]["variante_ativa"] == "B" and TY.gravar_tga(im, tga_tema) == tga_tema,
                 "letras do grande continuam as publicadas, byte a byte")
        TY.conferir_letras_no_circulo(im, TY.TEMA["direcoes_minimapa"]["letras"], "grande")
        conferir(True, "letras do grande dentro do círculo")
        lados = {"compacto": (180, 194), "original": (128, 138)}
        for nome, arqs in tams.items():
            lado, moldura = lados[nome]
            print(f"2) {nome}")
            t, _e, _b = TY.decodificar_xml(arqs["map.xml"])
            centros = {c: TY._centro(t, c, "teste") for c in [CFG["radar"]] + CFG["centrados"]}
            conferir(len({c[:2] for c in centros.values()}) == 1, "radar, molduras e brilho do tesouro com o mesmo centro")
            conferir(centros["Hide_2"][2:] == (lado, lado) and centros["cover"][2:] == centros["cover1"][2:]
                     == (moldura, moldura) and centros["Img_TreasureHint"][2:] == (40, 40), "tamanhos do design")
            conferir(sem_geometria(arqs["map.xml"]) == sem_geometria(base), "só posição e tamanho mudam no XML")
            a, b = controles(base), controles(arqs["map.xml"])
            mudou = {k for k in a if a[k] != b[k]}
            previstos = set(CFG["tamanhos"][nome].get("ajustar_controles", {}))
            for d in CFG["tamanhos"][nome].get("deslocar_controles", []):
                previstos |= set(d["controles"])
            conferir(list(a) == list(b) and mudou == previstos, "só os controles configurados mudam")
            for c in ("Shop", "Btn_BigMap1", "Btn_+1", "Btn_-1", "Chk_FakeRotate", "Check_Mark1", "Chk_MapMonster1",
                      "Btn_Calendar1"):
                x, y, w, h = (TY._atributo(b[c], k) for k in ("x", "y", "Width", "Height"))
                if not (0 <= x and x + w <= 440 and y >= centros["Hide_2"][1] + lado / 2):
                    conferir(False, f"{c} fora da janela ou por cima do radar")
            tga = TY.abrir_imagem(arqs["minimapdir.tga"]).convert("RGBA")
            conferir(tga.size == (lado, lado), "textura das letras do tamanho do radar")
            cores = {p[:3] for _n, p in (tga.getcolors(1 << 20)) if p[3] == 255}
            conferir(tuple(TY.TEMA["direcoes_minimapa"]["cor"]) in cores
                     and tuple(TY.TEMA["direcoes_minimapa"]["contorno"]) in cores, "mesma cor e mesmo contorno")
        print("3) Derivação e erros")
        txt, enc, bom = TY.decodificar_xml(base)
        novo, _n = TY.ajustar_controle(txt, "Txt_RestMonster", {"y": 777})
        d = TY.mapa_do_tamanho(bom + novo.encode(enc), "compacto")
        conferir('y="777"' in controles(d)["Txt_RestMonster"], "mudança fora da geometria é herdada")
        novo, _n = TY.ajustar_controle(txt, "Shop", {"x": 380})
        d = TY.mapa_do_tamanho(bom + novo.encode(enc), "compacto")
        conferir(TY._atributo(controles(d)["Shop"], "x") == 380, "controle deslocado herda a posição nova do tema")
        sem = txt.replace('Name="Shop"', 'Name="Loja"')
        conferir(aborta(bom + sem.encode(enc), CFG, "compacto", "Shop não existe"), "controle ausente aborta")
        dup = txt.replace('Name="Img_New"', 'Name="Shop"')
        conferir(aborta(bom + dup.encode(enc), CFG, "compacto", "Shop aparece 2 vezes"), "controle repetido aborta")
        ruim = copy.deepcopy(CFG)
        ruim["tamanhos"]["compacto"]["ajustar_controles"]["cover"]["x"] += 1
        conferir(aborta(base, ruim, "compacto", "centro"), "moldura fora do centro aborta")
        ruim = copy.deepcopy(CFG)
        ruim["tamanhos"]["compacto"]["letras"] = "original"
        conferir(aborta(base, ruim, "compacto", "letras"), "letras de outro tamanho abortam")
        d = copy.deepcopy(TY.TEMA["direcoes_minimapa"])
        d["letras"]["N"] = [0.9, -0.9]  # na diagonal: cabe na textura, mas fora do círculo
        im = TY.desenhar_direcoes(d, "compacto")
        try:
            TY.conferir_letras_no_circulo(im, d["letras"], "minimapa compacto")
            conferir(False, "letra fora do círculo aborta")
        except TY.ErroDirecoes as ex:
            conferir("compacto" in str(ex) and "letra" in str(ex), f"letra fora do círculo aborta ({ex})")
        print("4) Aviso de carta")
        ac = CFG["aviso_carta"]
        t_base = TY.decodificar_xml(base)[0]
        TY.conferir_aviso_carta(t_base, CFG, "minimapa grande")
        conferir(True, "grande: aviso de carta livre")
        if "email_aviso_pequeno.tga" in t_base:
            for invalido in (t_base.replace("email_aviso_pequeno.tga", "email_aviso_grande.tga"),
                             TY.ajustar_controle(t_base, "Chk_Mail", {"Height": 191})[0]):
                try:
                    TY.conferir_aviso_carta(invalido, CFG, "minimapa grande")
                except TY.ErroDirecoes:
                    conferir(True, "grande: perfil incompatível recusado")
                else:
                    conferir(False, "grande: perfil incompatível aceito")
        todos = {"grande": base, **{n: a["map.xml"] for n, a in tams.items()}}
        for nome, dados in todos.items():
            t = TY.decodificar_xml(dados)[0]
            tag = controles(dados)["Chk_Mail"]
            atual = nome == "grande" and "email_aviso_pequeno.tga" in t
            origem = (403, 164) if atual else tuple(ac["origem_jogo"])
            conferir((TY._atributo(tag, "x"), TY._atributo(tag, "y")) == origem,
                     f"{nome}: controle na posição prevista {origem}")
            env = TY.retangulo_envelope(t, CFG, nome)
            xyz, hora = controles(dados)["Txt_xyz"], controles(dados)["Img_SystemTime"]
            conferir(env[0] > TY._atributo(xyz, "x") and env[1] >= TY._atributo(hora, "y") + TY._atributo(hora, "Height"),
                     f"{nome}: envelope {env[:2]} abaixo do ícone de horário e à direita das coordenadas")
            imagem = ac["grande_atual"]["imagem"] if atual else ac["imagens"][nome]
            conferir(imagem in re.search(r'Name="Chk_Mail".*?</CHECK>', t, re.S).group(0),
                     f"{nome}: imagem do próprio tamanho")
            if de_saida or mini:
                try:
                    TY.conferir_imagem_aviso(dados, s, CFG, nome)
                    conferir(True, f"{nome}: imagem no pacote, do tamanho do controle, envelope no canto")
                except TY.ErroDirecoes as ex:
                    conferir(False, f"{nome}: {ex}")

        def aviso_aborta(attrs, trecho, nome="compacto"):
            novo, _n = TY.ajustar_controle(t_base, "Chk_Mail", attrs)
            return aborta(bom + novo.encode(enc), CFG, nome, trecho)
        # nos tamanhos derivados, Width/Height vêm da configuração; para testar a conferência, troca a configuração
        def cfg_com(nome, w, h):
            c = copy.deepcopy(CFG)
            c["tamanhos"][nome]["ajustar_controles"]["Chk_Mail"] = {"Width": w, "Height": h}
            return c
        conferir(aborta(base, cfg_com("compacto", 80, 211), "compacto", "Txt_Address"),
                 "envelope na área do nome do lugar aborta")
        conferir(aborta(base, cfg_com("compacto", 32, 54), "compacto", "círculo do radar"),
                 "envelope sobre o radar aborta")
        conferir(aborta(base, cfg_com("compacto", 160, 238), "compacto", "sai do minimapa"),
                 "envelope fora do minimapa aborta")
        conferir(aborta(base, cfg_com("compacto", 130, 186), "compacto", "Shop"),
                 "envelope por cima de um botão aborta")
        conferir(aviso_aborta({"x": 178, "y": 194}, "ignora o x/y"), "controle fora do ponto do jogo aborta")
        sem_xy = re.sub(r'(<CHECK Name="Chk_Mail")[^>]*>', r'\1 Width="152" Height="270">', t_base)
        try:
            TY.conferir_aviso_carta(sem_xy, CFG, "minimapa grande")
            conferir(False, "aviso sem posição (como na v1.2.0) aborta")
        except TY.ErroDirecoes as ex:
            conferir("x, y" in str(ex), "aviso sem posição (como na v1.2.0) aborta")
    conferir(antes == {n: TY.carimbo(os.path.join(pasta, n)) for n in antes}, "os pacotes lidos não mudaram")
    print("\nTodos os testes passaram." if not falhas else f"\n{len(falhas)} FALHAS")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
