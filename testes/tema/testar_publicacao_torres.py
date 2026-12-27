"""Teste da publicação e da instalação com o anel das torres, tudo em pastas temporárias.

    python testar_publicacao_torres.py

Copia (por hardlink) as distribuições pública e com extras e os pacotes de saida para uma pasta temporária,
monta o elements.data com a receita das torres ativa, publica uma versão de teste e instala o conjunto
com extras numa pasta de jogo falsa. As pastas reais e o tema.json não são alterados.
"""
import contextlib
import copy
import io
import json
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
import argparse  # noqa: E402

import elementos as EL  # noqa: E402
import tema_yakuza as TY  # noqa: E402
import torres as TR  # noqa: E402

PROIBIDOS = ("torre", "alcance", "yakuza_alcance", "shaders", "soltos", "torres_alcance")


def espelhar(src, dst):
    """Copia a árvore por hardlink (cópia comum se o hardlink falhar)."""
    for raiz, _dirs, arqs in os.walk(src):
        destino = os.path.join(dst, os.path.relpath(raiz, src))
        os.makedirs(destino, exist_ok=True)
        for a in arqs:
            try:
                os.link(os.path.join(raiz, a), os.path.join(destino, a))
            except OSError:
                shutil.copyfile(os.path.join(raiz, a), os.path.join(destino, a))


def mesmo_conteudo(a, b):
    """Mesmas entradas, na mesma ordem e com o mesmo conteúdo (os bytes do arquivo podem diferir pela compressão)."""
    import hashlib
    from pck import Pck
    with Pck(a) as pa, Pck(b) as pb:
        if [pa.name(e) for e in pa.entries] != [pb.name(e) for e in pb.entries]:
            return False
        return all(hashlib.sha256(pa.read(x)).digest() == hashlib.sha256(pb.read(y)).digest()
                   for x, y in zip(pa.entries, pb.entries))


def main():
    reais = dict(TY.TEMA["caminhos"])
    pcks = EL.pasta_pacotes(reais)
    with tempfile.TemporaryDirectory(dir=os.path.dirname(reais["distribuicao"])) as tmp:
        dist, priv, saida, jogo = (os.path.join(tmp, n) for n in ("dist", "priv", "saida", "jogo"))
        print("espelhando distribuições e saida (hardlinks)...")
        espelhar(reais["distribuicao"], dist)
        espelhar(reais["distribuicao_extras"], priv)
        os.makedirs(saida)
        for n in TY.PACOTES_TEMA + ("gfx.json", "sincronizacao.json", "traducoes.json"):
            os.link(os.path.join(TY.SAIDA, n), os.path.join(saida, n))
        os.makedirs(jogo)
        r = TR.ler_receita()
        r["ativo"] = True
        if r.get("variantes"):  # o roteiro troca linha -> area; desde 22/11/2026 a ativa real é a tracejada_degrade
            r["variante_ativa"] = "linha"
        receita = os.path.join(tmp, "torres_alcance.json")
        json.dump(r, open(receita, "w", encoding="utf-8"), ensure_ascii=False)
        # receitas extras ficam de fora aqui, registradas ou não (extras=[])
        print("montando o elements.data com a receita ativa...")
        info = EL.montar(saida, pcks, mostrar=None, receita_torres=receita, extras=[])
        info_skins = EL.montar(os.path.join(saida, EL.PASTA_SO_SKINS), pcks, receita=EL.SA.RECEITA_PUBLICA,
                               mostrar=None, com_torres=False)

        TY.TEMA["caminhos"].update(distribuicao=dist, distribuicao_extras=priv, jogo=jogo)
        TY.SAIDA = saida
        TY.atualizar_versao_atual = lambda v: None
        TY.assinatura_elementos = lambda: info["assinatura"]
        TY._conferidas.clear()
        TY.jogo_aberto = lambda: False  # a pasta do jogo é falsa; o jogo real pode estar aberto
        try:
            versao = "v9.9.9-teste"
            TY.cmd_publicar(argparse.Namespace(versao=versao, sim=True, logo_cla=False, descricao="teste"))

            # 4.6: pasta pública sem nada das torres
            publica = sorted(os.listdir(os.path.join(dist, versao)))
            # depois da v1.2.0, sem o elements.data público
            esperada = sorted(list(TY.PACOTES) + ["versao.json"]
                              + (["minimapa_grande"] if TY.TEMA.get("minimapa_avulsos", "grande") != "grande" else []))
            assert publica == esperada, publica
            txt = open(os.path.join(dist, versao, "versao.json"), encoding="utf-8").read().lower()
            achados = [p for p in PROIBIDOS if p in txt]
            assert not achados, f"versao.json cita {achados}"
            print("ok   pasta pública e versao.json sem torres, alcance, yakuza_alcance, pacote de apoio ou soltos")

            # skins públicas: só da v1.0.0 até a v1.2.0; depois, só no instalador
            vj = json.load(open(os.path.join(dist, versao, "versao.json"), encoding="utf-8"))
            assert "skins_publicas" not in vj and EL.NOME not in vj["pacotes"], "depois da v1.2.0, sem skins_publicas"
            assert not os.path.exists(os.path.join(dist, versao, EL.NOME)), "depois da v1.2.0, sem elements.data público"
            regra = {v: TY.tem_skins_publicas(v) for v in ("v1.0.0-beta3", "v1.0.0", "v1.1.0", "v1.2.0", "v1.2.1",
                                                           "v9.9.9-teste")}
            assert regra == {"v1.0.0-beta3": False, "v1.0.0": True, "v1.1.0": True, "v1.2.0": True, "v1.2.1": False,
                             "v9.9.9-teste": False}, regra
            ref120 = json.load(open(os.path.join(dist, "v1.2.0", "versao.json"), encoding="utf-8"))
            assert ref120.get("skins_publicas"), "a v1.2.0 publicada continua com o registro dela"
            print("ok   versão depois da v1.2.0 sem o elements.data público nem skins_publicas; a v1.2.0 continua igual")
            # A montagem pode estar à frente da versão publicada. Só o minimapa
            # muda ao gerar os avulsos. Conferir cada entrada contra a saída atual.
            from pck import Pck
            destino = os.path.join(dist, versao)
            tamanho = TY.TEMA.get("minimapa_avulsos", "grande")
            with Pck(os.path.join(saida, "interfaces.pck")) as base, Pck(os.path.join(destino, "interfaces.pck")) as pacote:
                mapa = TY.TEMA["minimapa_tamanhos"]["arquivo"].lower()
                assert mapa in base.names() and pacote.names() == base.names()
                for chave in base.names():
                    esperado_xml = base.read_name(chave)
                    if chave == mapa and tamanho != "grande":
                        esperado_xml = TY.mapa_do_tamanho(esperado_xml, tamanho)
                    assert pacote.read_name(chave) == esperado_xml, chave
            assert mesmo_conteudo(os.path.join(destino, "gfx.pck"), os.path.join(saida, "gfx.pck"))
            assert mesmo_conteudo(os.path.join(destino, "trees.pck"), TY.pacote_base("trees.pck")[0])
            print("ok   interfaces, gfx e trees conferem com a montagem atual e o tamanho dos avulsos")

            # 4.1: pasta privada com o conjunto
            pv = os.path.join(priv, versao)
            esperado = sorted([EL.NOME, "elementos.json", "shaders.pck", "soltos"])
            assert sorted(os.listdir(pv)) == esperado, os.listdir(pv)
            ej = json.load(open(os.path.join(pv, "elementos.json"), encoding="utf-8"))
            assert ej["elementos"]["torres"]["pacote_apoio"]["sha256"] == info["torres"]["pacote_apoio"]["sha256"]
            print("ok   pasta privada: elements.data, shaders.pck, soltos\\ e elementos.json")

            # 4.2: ler_versao/arquivos_da_versao/conferir_versao reconhecem o conjunto
            meta = TY.ler_versao(versao)
            arqs = TY.arquivos_da_versao(meta)
            extras = list(EL.arquivos_extras(info))
            assert all(n in arqs for n in [EL.NOME] + extras), arqs
            TY.conferir_versao(versao, arqs)
            print("ok   ler_versao, arquivos_da_versao e conferir_versao com o pacote de apoio e os soltos")
            # o jogo continua recebendo o completo da privada, não o público
            assert meta["pacotes"][EL.NOME]["sha256"] == info["sha256"]
            assert os.path.dirname(TY.caminho_arquivo_versao(versao, EL.NOME)) == pv
            print("ok   instalar/restaurar usam o elements.data com extras (skins + anel)")

            # arquivo com extras corrompido aborta antes de mexer no jogo
            solto = os.path.join(pv, extras[-1])
            bkp = open(solto, "rb").read()
            os.remove(solto)  # quebra o hardlink antes de alterar
            open(solto, "wb").write(bkp + b"x")
            TY._conferidas.clear()
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    TY.instalar_versao(versao)
                raise AssertionError("arquivo corrompido não abortou")
            except SystemExit as ex:
                assert "foi alterado" in str(ex) or "falta" in str(ex), ex
            assert os.listdir(jogo) == [], "o jogo foi alterado"
            open(solto, "wb").write(bkp)
            TY._conferidas.clear()
            print("ok   arquivo com extras corrompido aborta sem alterar o jogo")

            # instalação transacional do conjunto com extras, criando as pastas dos soltos
            origens = {n: TY.caminho_arquivo_versao(versao, n) for n in [EL.NOME] + extras}
            with contextlib.redirect_stdout(io.StringIO()):
                TY.instalar_pacotes(origens, "teste")
            for n in [EL.NOME] + extras:
                p = os.path.join(jogo, EL.destino_no_jogo(n))
                assert os.path.isfile(p) and TY.sha256(p) == meta["pacotes"][n]["sha256"], n
            assert os.path.isfile(os.path.join(jogo, "gfx", "yakuza_alcance", "anel_vermelho.gfx"))
            assert os.path.isfile(os.path.join(jogo, "gfx", "textures", "yakuza_alcance", "anel_fino.tga"))
            assert not [a for a, _d, f in os.walk(jogo) for x in f if x.endswith((".novo", ".anterior"))]
            print("ok   instalação do conjunto: data\\elements.data, shaders.pck e soltos em gfx\\, conferidos")

            # 4.4: aviso ao voltar para uma versão sem o anel
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                TY.avisar_restos_torres()
            aviso = out.getvalue()
            assert "gfx\\yakuza_alcance" in aviso and "shaders.pck" in aviso, aviso
            print("ok   aviso dos .ecm extras e dos soltos numa versão sem o anel")

            # hardlink por hash numa segunda publicação igual
            TY._conferidas.clear()
            with contextlib.redirect_stdout(io.StringIO()):
                TY.cmd_publicar(argparse.Namespace(versao="v9.9.10-teste", sim=True, logo_cla=False, descricao="t"))
            ej2 = json.load(open(os.path.join(priv, "v9.9.10-teste", "elementos.json"), encoding="utf-8"))
            assert set(ej2.get("vinculados", {})) == set(extras), ej2.get("vinculados")
            # o hardlink vai para a versão mais antiga com o mesmo elements.data (pode ser uma real, ex.: beta3)
            alvo = json.load(open(os.path.join(priv, ej2["vinculado_a"], "elementos.json"), encoding="utf-8"))
            assert alvo["sha256"] == ej2["sha256"], ej2["vinculado_a"]
            print("ok   segunda publicação igual usa hardlink para o pacote de apoio e os soltos")
            vj2 = json.load(open(os.path.join(dist, "v9.9.10-teste", "versao.json"), encoding="utf-8"))
            assert "skins_publicas" not in vj2, "depois da v1.2.0, sem elements.data público"

            # anel-torres-legivel: trocar de variante (linha -> area) e instalar por cima
            assert ej["elementos"]["torres"]["variante"] == r.get("variante_ativa", "linha")
            ra = copy.deepcopy(r)
            ra["variante_ativa"] = "area"
            json.dump(ra, open(receita, "w", encoding="utf-8"), ensure_ascii=False)
            info_a = EL.montar(saida, pcks, mostrar=None, receita_torres=receita, extras=[])
            TY.assinatura_elementos = lambda: info_a["assinatura"]
            TY._conferidas.clear()
            va = "v9.9.11-teste"
            with contextlib.redirect_stdout(io.StringIO()):
                TY.cmd_publicar(argparse.Namespace(versao=va, sim=True, logo_cla=False, descricao="area"))
            eja = json.load(open(os.path.join(priv, va, "elementos.json"), encoding="utf-8"))
            assert eja["elementos"]["torres"]["variante"] == "area"
            vja = json.load(open(os.path.join(dist, va, "versao.json"), encoding="utf-8"))
            assert vja["pacotes"] == vj["pacotes"] and "skins_publicas" not in vja
            assert not [p for p in PROIBIDOS if p in json.dumps(vja, ensure_ascii=False).lower()]
            print("ok   variante area: elementos.json da distribuição com extras registra a variante; a pasta pública não muda")
            meta_a = TY.ler_versao(va)
            extras_a = list(EL.arquivos_extras(info_a))
            assert any(n.endswith("anel_vermelho_area_borda.gfx") for n in extras_a), extras_a
            assert not any(n.endswith("anel_vermelho.gfx") for n in extras_a), extras_a
            origens = {n: TY.caminho_arquivo_versao(va, n) for n in [EL.NOME] + extras_a}
            with contextlib.redirect_stdout(io.StringIO()):
                TY.instalar_pacotes(origens, "teste")
            for n in [EL.NOME] + extras_a:
                p = os.path.join(jogo, EL.destino_no_jogo(n))
                assert os.path.isfile(p) and TY.sha256(p) == meta_a["pacotes"][n]["sha256"], n
            # os soltos que só a variante linha usava ficam no jogo, sem efeito
            assert os.path.isfile(os.path.join(jogo, "gfx", "yakuza_alcance", "anel_vermelho.gfx"))
            assert os.path.isfile(os.path.join(jogo, "gfx", "textures", "yakuza_alcance", "anel_fino.tga"))
            from pck import abrir_leitura
            g = abrir_leitura(os.path.join(jogo, "shaders.pck"))
            try:
                ecm = g.read_name("shaders\\npcs\\alcance_yakuza\\箭塔一级\\箭塔红一级.ecm")
            finally:
                g.close()
            assert b"anel_vermelho_area_borda.gfx" in ecm and b"anel_vermelho_area_franja.gfx" in ecm
            assert b"yakuza_alcance\\anel_vermelho.gfx" not in ecm
            print("ok   instalar outra variante: soltos novos gravados, .ecm citam a area e os soltos antigos ficam")

        finally:
            TY.TEMA["caminhos"].update(reais)
    print("\ntodos os testes de publicação passaram")


if __name__ == "__main__":
    main()
