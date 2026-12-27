"""Testes do verificador do servidor com pacotes pequenos, em pasta temporária (cena do testar_motor do instalador).

    python testar_verificador.py

A camada do servidor (assinatura) vem de um tema falso: o que se testa aqui são os manifestos, o elements.data, o
interfaces.pck, os efeitos do servidor, os limites e a origem intocada.
"""
import hashlib
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
import testar_motor as TM  # noqa: E402
import verificador as VF  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


class MontagemFalsa:
    def __init__(self, ass, atlas):
        self.ass, self.rel = ass, {"atlas": atlas, "novos": 10}

    def camada_servidor(self):
        return self.ass

    def fechar(self):
        pass


class TemaFalso:
    def __init__(self, meta, ass="A", atlas=None):
        self.meta, self.ass, self.atlas = meta, ass, atlas or {}

    def versoes_publicadas(self):
        return ["v1"]

    def ler_versao(self, v):
        return self.meta

    def Montagem(self, origem):
        return MontagemFalsa(self.ass, self.atlas)


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_verif_")
    try:
        cena = TM.Cena(raiz)
        ct = os.path.join(raiz, "ct_v1")
        efeitos = [{"grupo": "servidor", "caminho": "gfx\\pasta\\arq005.dat"}]
        el = open(os.path.join(cena.srv, "data", "elements.data"), "rb").read()
        md5 = hashlib.md5(el).hexdigest()
        resumo = {"interfaces": VF.resumo_interfaces(cena.srv), "efeitos_servidor": VF.resumo_efeitos_servidor(cena.srv, efeitos)}
        meta = {"servidor": {"assinatura": "A", "atlas": {}, "novos": 10, "resumo": resumo}}
        ref = os.path.join(raiz, "referencia.json")

        def copia(nome):
            d = os.path.join(raiz, nome)
            shutil.copytree(cena.srv, d)
            return d

        def rodar(origem, tema=None, **k):
            k.setdefault("traducoes", {"nomes": {}, "conhecidos": {}, "textos": []})
            return VF.verificar(origem, tema or TemaFalso(meta), conteudo_dir=ct, base_md5=md5, efeitos=efeitos,
                                referencia=ref, **k)

        def trocar(origem, pacote, mudar, novos=(), remover=()):
            """Regrava o pacote com as entradas dadas trocadas (tamanho novo) e as novas acrescentadas."""
            itens = TM.entradas(os.path.join(origem, pacote))
            for n in mudar:
                itens[n] = itens[n] + b"atualizado pelo servidor"
            for n in novos:
                itens[n] = b"novo do servidor"
            for n in remover:
                del itens[n]
            TM.gravar_pck(os.path.join(origem, pacote), itens)

        o = copia("igual")
        carimbo = {n: os.stat(os.path.join(o, n)).st_mtime_ns for n in ("surfaces.pck", "interfaces.pck", "gfx.pck")}
        r = rodar(o)
        ok(r["veredito"] == "nada_mudou" and r["codigo"] == 0 and "Nada mudou" in r["mensagem"], "nada mudou")
        ok({n: os.stat(os.path.join(o, n)).st_mtime_ns for n in carimbo} == carimbo, "origem intocada (datas iguais)")

        o = copia("patch")
        trocar(o, "surfaces.pck", [f"surfaces\\pasta\\arq{i:03d}.dat" for i in (100, 101, 102)])
        r = rodar(o)
        ok(r["veredito"] == "reinstalar" and r["codigo"] == 10 and "arq100.dat" in r["motivos"][0]["texto"]
           and "Reparar" in r["mensagem"], "3 texturas onde a base vence: basta reinstalar, com a lista")

        r = rodar(copia("atlas"), TemaFalso(meta, ass="B", atlas={"guild": {"novos": 12, "modo": "fusao"}}))
        ok(r["veredito"] == "versao_nova" and r["codigo"] == 20 and "iconlist_guild" in r["motivos"][0]["texto"],
           "atlas de clãs novo: versão nova, citando o atlas")

        o = copia("janela")
        trocar(o, "interfaces.pck", ["interfaces\\pasta\\arq003.dat"], novos=["interfaces\\janela_nova.xml"],
               remover=["interfaces\\pasta\\arq002.dat"])
        r = rodar(o)
        ok(r["veredito"] == "revisao_manual" and r["codigo"] == 30
           and any("janela_nova.xml" in m["texto"] and "arq003.dat" in m["texto"] for m in r["motivos"]),
           "interfaces.pck com .xml novo e alterado: revisão manual, com os arquivos")
        ok(r["interfaces"] == {"novas": ["interfaces\\janela_nova.xml"], "removidas": ["interfaces\\pasta\\arq002.dat"],
                               "alteradas": ["interfaces\\pasta\\arq003.dat"]},
           "relatório separa inclusões, remoções e mudanças no interfaces.pck")

        def janela(texto, extra=""):
            return (f'<DIALOG Name="W" Width="9" Height="9"><LABEL Name="L"><Text String="{texto}"/></LABEL>{extra}'
                    "</DIALOG>").encode("utf-16")

        def com_janela(nome, dados):
            d = copia(nome)
            itens = TM.entradas(os.path.join(d, "interfaces.pck"))
            itens["interfaces\\troca.xml"] = dados
            TM.gravar_pck(os.path.join(d, "interfaces.pck"), itens)
            return d
        reg = {"nomes": {}, "conhecidos": {"troca": ["L|texto"]}, "textos": [
            {"janela": "troca", "controle": "L", "tipo": "texto", "servidor": "Trade", "tema": "Troca", "origem": "registro"}]}
        o = com_janela("texto_igual", janela("Trade"))
        base = {"servidor": {**meta["servidor"], "resumo": {**resumo, "interfaces": VF.resumo_interfaces(o)}}}
        r = rodar(com_janela("texto_novo", janela("Deal", '<LABEL Name="N"><Text String="New"/></LABEL>')), TemaFalso(base),
                  traducoes=reg)
        t = r["traducoes"]
        ok(r["codigo"] == 30 and any("1 tradução(ões) mudaram" in m["texto"] for m in r["motivos"])
           and [(x["servidor"], x["novo"], x["tema"]) for x in t["abertas"]] == [("Trade", "Deal", "Troca")]
           and [x["novo"] for x in t["novos"]] == ["New"], "texto traduzido mudou: antigo, novo e tradução no relatório")
        r = rodar(com_janela("texto_mesmo", janela("Trade", "<!-- outra coisa -->")), TemaFalso(base), traducoes=reg)
        ok(r["traducoes"] == {"abertas": [], "novos": []} and not any("tradução(ões)" in m["texto"] for m in r["motivos"]),
           "janela mudou sem tocar na tradução: nenhuma afetada")

        class TemaComJanelas(TemaFalso):
            TEMA = {"servidor": {"interfaces_do_servidor": ["interfaces\\tc126_*.xml"]}}

        o = copia("coberta")
        trocar(o, "interfaces.pck", [], novos=["interfaces\\tc126_janela.xml"])
        r = rodar(o, TemaComJanelas(meta))
        ok(not any("ficariam de fora" in m["texto"] for m in r["motivos"]), "janela nova coberta pela lista: não é apontada")
        o = copia("de_fora")
        trocar(o, "interfaces.pck", [], novos=["interfaces\\tc126_janela.xml", "interfaces\\outra_janela.xml"])
        r = rodar(o, TemaComJanelas(meta))
        fora = [m["texto"] for m in r["motivos"] if "ficariam de fora" in m["texto"]]
        ok(r["veredito"] == "revisao_manual" and fora and "outra_janela.xml" in fora[0] and "tc126" not in fora[0].split(": ", 1)[1],
           "janela nova fora da lista: revisão manual, citando só ela")

        for camada in (0, 1, 2):
            tema = TemaComJanelas(meta)
            tema.TEMA = dict(tema.TEMA, camada_janelas=camada)
            r = rodar(o, tema)
            ok(r["veredito"] == "revisao_manual" and
               any("outra_janela.xml" in m["texto"] for m in r["motivos"]) and
               not any("ficariam de fora" in m["texto"] for m in r["motivos"]),
               f"camada {camada}: revisar XML novo sem alegar que será excluído")

        o = copia("grande")
        trocar(o, "gfx.pck", [f"gfx\\pasta\\arq{i:03d}.dat" for i in range(100, 110)])  # 10 de ~180 fora do tema
        r = rodar(o)
        ok(r["veredito"] == "versao_nova" and any("gfx.pck" in m["texto"] and "bloquearia" in m["texto"] for m in r["motivos"]),
           "mais de 2% do gfx.pck: versão nova")

        o = copia("efeito")
        trocar(o, "gfx.pck", ["gfx\\pasta\\arq005.dat"])
        r = rodar(o)
        ok(r["veredito"] == "revisao_manual" and any("efeitos do grupo servidor" in m["texto"] for m in r["motivos"]),
           "efeito do grupo servidor mudou: revisão manual")

        o = copia("elements")
        with open(os.path.join(o, "data", "elements.data"), "wb") as f:
            f.write(bytes.fromhex("92000030") + b"z" * 100)
        r = rodar(o)
        ok(r["veredito"] == "versao_nova" and sum("elements.data" in m["texto"] for m in r["motivos"]) == 2,
           "elements.data novo (md5 e versão): versão nova")

        o = copia("varios")
        trocar(o, "surfaces.pck", ["surfaces\\pasta\\arq100.dat"])
        trocar(o, "interfaces.pck", ["interfaces\\pasta\\arq003.dat"])
        r = rodar(o, TemaFalso(meta, ass="B"))
        ok(r["veredito"] == "revisao_manual" and {m["veredito"] for m in r["motivos"]} == {"reinstalar", "versao_nova", "revisao_manual"},
           "vários casos: vale o mais grave, e o relatório lista todos")

        for nome, origem in (("pasta que não existe", os.path.join(raiz, "nao_existe")), ("sem interfaces.pck", copia("quebrada"))):
            if nome == "sem interfaces.pck":
                os.remove(os.path.join(origem, "interfaces.pck"))
            try:
                rodar(origem)
                ok(False, f"origem inválida ({nome}) para sem veredito")
            except VF.ErroVerificacao as ex:
                ok(str(ex) != "", f"origem inválida ({nome}): erro claro, sem veredito")

        sem = {"servidor": {"assinatura": "A", "atlas": {}, "novos": 10}}
        r = rodar(copia("sem_resumo"), TemaFalso(sem))
        ok(r["veredito"] == "nada_mudou" and r["avisos"] and os.path.isfile(ref), "versão sem resumo: avisa e guarda o servidor atual como referência")
        o = copia("sem_resumo2")
        trocar(o, "interfaces.pck", ["interfaces\\pasta\\arq003.dat"])
        r = rodar(o, TemaFalso(sem))
        ok(r["veredito"] == "revisao_manual", "versão sem resumo: a referência guardada vale nas verificações seguintes")
        destino = VF.gravar(r, os.path.join(raiz, "saida", "verificacao.json"))
        ok(os.path.isfile(destino), "relatório em JSON")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
