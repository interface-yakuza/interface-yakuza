"""Teste da instalação do trees.pck, em pastas temporárias.

    python testar_instalacao_trees.py

Monta uma pasta de jogo falsa com hardlinks dos arquivos da versão atual e um trees.pck diferente (como o do
servidor, devolvido pelo launcher), e confere o restaurar, o instalar e o aborto com o trees.pck da versão
corrompido. As distribuições reais, o saida\\ e o jogo real não são alterados (só lidos).
"""
import argparse
import contextlib
import io
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import elementos as EL  # noqa: E402
import tema_yakuza as TY  # noqa: E402

LIXO = b"PCK falso do servidor" * 64


def ligar(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def retrato(jogo):
    """{caminho relativo: (tamanho, mtime)} de todos os arquivos da pasta do jogo."""
    res = {}
    for raiz, _d, arqs in os.walk(jogo):
        for a in arqs:
            p = os.path.join(raiz, a)
            st = os.stat(p)
            res[os.path.relpath(p, jogo)] = (st.st_size, st.st_mtime_ns)
    return res


def rodar(f, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        f(*a)
    return out.getvalue()


def main():
    reais = dict(TY.TEMA["caminhos"])
    atual = TY.TEMA["versao_atual"]
    meta_atual = TY.ler_versao(atual)
    base_trees = TY.pacote_base("trees.pck")[1]["sha256"]  # base recriada (ou a versão de partida, sem o pacote de dados)
    versoes = {atual} | (set() if TY.usa_base_recriada() else {TY.TEMA["versao_base"]})
    arqs = TY.arquivos_da_versao(meta_atual)
    assert "trees.pck" in arqs, arqs
    print(f"ok   arquivos_da_versao({atual}) inclui o trees.pck")

    with tempfile.TemporaryDirectory(dir=os.path.dirname(reais["distribuicao"])) as tmp:
        dist, priv, jogo = (os.path.join(tmp, n) for n in ("dist", "priv", "jogo"))
        for v in versoes:
            src_v = os.path.join(reais["distribuicao"], v)
            for raiz_v, _d, fs_v in os.walk(src_v):  # inclui subpastas da versão (ex.: minimapa_grande)
                for n in fs_v:
                    rel = os.path.relpath(os.path.join(raiz_v, n), src_v)
                    ligar(os.path.join(src_v, rel), os.path.join(dist, v, rel))
        pv = os.path.join(reais["distribuicao_extras"], atual)
        for raiz, _d, fs in os.walk(pv):
            for a in fs:
                p = os.path.join(raiz, a)
                ligar(p, os.path.join(priv, atual, os.path.relpath(p, pv)))
        # jogo falso = versão atual, mas com o trees.pck "do servidor"
        for n in arqs:
            ligar(TY.caminho_arquivo_versao(atual, n), os.path.join(jogo, EL.destino_no_jogo(n)))
        TY.TEMA["caminhos"].update(distribuicao=dist, distribuicao_extras=priv, jogo=jogo)
        trees_jogo = os.path.join(jogo, "trees.pck")

        def trees_falso():
            os.remove(trees_jogo)
            open(trees_jogo, "wb").write(LIXO)

        trees_falso()
        TY.jogo_aberto = lambda: False  # a pasta é falsa; o jogo real pode estar aberto
        TY._conferidas.clear()
        try:
            # 2.1 restaurar devolve o trees.pck da versão
            out = rodar(TY.cmd_restaurar, argparse.Namespace(versao=atual, logo_cla=False))
            assert TY.sha256(trees_jogo) == meta_atual["pacotes"]["trees.pck"]["sha256"], out
            assert "conferido: trees.pck" in out, out
            for n in ("surfaces.pck", "gfx.pck", EL.NOME):
                assert f"{n} já atualizado" in out, (n, out)
            print("ok   restaurar troca o trees.pck do servidor pelo da versão e não recopia o resto")

            # 2.2 instalar (saida\) usa o trees.pck da base
            trees_falso()
            TY._conferidas.clear()
            out = rodar(TY.cmd_instalar, argparse.Namespace(pacote=None, logo_cla=False))
            assert TY.sha256(trees_jogo) == base_trees, out
            assert "conferido: trees.pck" in out, out
            out = rodar(TY.cmd_instalar, argparse.Namespace(pacote=None, logo_cla=False))
            assert "trees.pck já atualizado" in out, out
            print("ok   instalar põe o trees.pck da base; com o mesmo hash, informa 'já atualizado' e não copia")

            # 1.3 instalar --pacote só mexe no pacote indicado
            antes = retrato(jogo)
            out = rodar(TY.cmd_instalar, argparse.Namespace(
                pacote=os.path.join(TY.SAIDA, "surfaces.pck"), logo_cla=False))
            assert "trees.pck" not in out, out
            depois = retrato(jogo)
            assert depois == antes, {k: (antes.get(k), depois.get(k)) for k in set(antes) | set(depois) if antes.get(k) != depois.get(k)}
            print("ok   instalar --pacote não toca no trees.pck")

            # 2.3 trees.pck da versão corrompido aborta sem alterar o jogo
            trees_falso()
            antes = retrato(jogo)
            tv = os.path.join(dist, atual, "trees.pck")
            os.remove(tv)  # só o hardlink temporário; o real fica intacto
            open(tv, "wb").write(LIXO + b"x")
            TY._conferidas.clear()
            try:
                rodar(TY.cmd_restaurar, argparse.Namespace(versao=atual, logo_cla=False))
                raise AssertionError("trees.pck corrompido não abortou")
            except SystemExit as ex:
                assert "trees.pck" in str(ex) and "foi alterado" in str(ex), ex
            assert retrato(jogo) == antes, "o jogo foi alterado"
            print("ok   trees.pck da versão corrompido aborta sem alterar o jogo")
        finally:
            TY.TEMA["caminhos"].update(reais)
    print("\ntodos os testes do trees.pck passaram")


if __name__ == "__main__":
    main()
