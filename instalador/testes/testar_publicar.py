"""Testes da conferência de publicação e da busca de dados pessoais, em pasta temporária. Nada é enviado.

    python testar_publicar.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
sys.path.insert(0, INST)
import montar as MT  # noqa: E402
import publicar as P  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


class Cena:
    def __init__(self, raiz):
        self.n = 0
        self.raiz = raiz

    def nova(self, exe=b"programa", edicao="publica", pessoais=True, versao="v1.1.9"):
        self.n += 1
        self.saida = os.path.join(self.raiz, f"s{self.n}")
        os.makedirs(self.saida)
        self.montar(exe, edicao, pessoais, versao)
        return self

    def montar(self, exe, edicao="publica", pessoais=True, versao="v1.1.9"):
        p = os.path.join(self.saida, f"Instalador-Yakuza-{versao}.exe")
        with open(p, "wb") as f:
            f.write(exe)
        with open(p[:-4] + ".relatorio.json", "w", encoding="utf-8") as f:
            json.dump({"versao": versao, "edicao": edicao, "sha256": P._sha(p), "montado_em": "2026-12-01T10:00:00",
                       "arquivos": {"ConfiguradorYakuza.exe": "c" * 64},
                       "dados_pessoais": {"conferido": pessoais}}, f)

    def conferir(self, versao="v1.1.9"):
        return P.conferir(versao, self.saida)


def erro(f):
    try:
        f()
        return ""
    except P.ErroPublicacao as ex:
        return str(ex)


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_pub_")
    try:
        c = Cena(raiz)
        print("1) Conferência")
        d = P.conferir("v1.1.9", c.nova().saida)
        p = os.path.join(c.saida, "Instalador-Yakuza-v1.1.9.exe")
        ok(d == {"versao": "v1.1.9", "nome": os.path.basename(p), "tamanho": 8, "sha256": P._sha(p), "data": "2026-12-01"},
           "montagem certa: aprova e dá os dados da página")
        ok("edição pública" in erro(lambda: c.nova(edicao="completa").conferir()), "edição completa: recusada")
        ok("dados pessoais" in erro(lambda: c.nova(pessoais=False).conferir()), "sem conferência de dados pessoais: recusa")
        c.nova()
        with open(os.path.join(c.saida, "Instalador-Yakuza-v1.1.9.exe"), "ab") as f:
            f.write(b"!")
        ok("não confere" in erro(c.conferir), ".exe diferente do relatório: recusa")
        ok("não está montado" in erro(lambda: c.conferir("v9.9.9")), "versão não montada")
        ok("pacotes de atualização" in erro(lambda: c.nova(versao="v1.2.0").conferir("v1.2.0")),
           "a partir da v1.2.0: sem os pacotes de atualização, recusa")
        ok("inválida" in erro(lambda: c.conferir("../x")), "versão inválida")
        print("1b) Revisão de segurança")
        rev = os.path.join(raiz, "revisoes")
        c.nova(versao="v1.2.0")
        sha = P._sha(os.path.join(c.saida, "Instalador-Yakuza-v1.2.0.exe"))
        zeros = dict.fromkeys(P.SEVERIDADES, 0)
        ok("Falta a revisão" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "sem registro: recusa")

        def gravar_rev(**muda):
            os.makedirs(rev, exist_ok=True)
            r = {"versao": "v1.2.0", "sha256": sha, "data": "2026-12-02", "encontrados": zeros, "em_aberto": zeros,
                 "aprovado": True, **muda}
            with open(os.path.join(rev, "v1.2.0.json"), "w", encoding="utf-8") as f:
                json.dump(r, f)
        gravar_rev()
        ok(erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)) == "", "aprovada para este .exe: passa")
        gravar_rev(sha256="0" * 64)
        ok("outro .exe" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "remontou (SHA-256 novo): a aprovação antiga não vale")
        gravar_rev(em_aberto={**zeros, "alta": 1})
        ok("crítico ou alto" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "achado alto em aberto: recusa")
        gravar_rev(aprovado=False)
        ok("não foi aprovada" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "sem a aprovação do usuário: recusa")
        gravar_rev(em_aberto={"critica": 0})
        ok("inválido" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "registro incompleto: recusa")
        os.remove(os.path.join(rev, "v1.2.0.json"))
        P.conferir_atualizacao, antigo = (lambda *a, **k: None), P.conferir_atualizacao
        try:
            ok("Falta a revisão" in erro(lambda: P.conferir("v1.2.0", c.saida, rev)), "conferir: a v1.2.0 exige a revisão")
            ok(erro(lambda: P.conferir("v1.1.9", c.nova().saida, rev)) == "", "versões anteriores à v1.2.0 não exigem")
            c.nova(versao="v1.2.0")
            ok("crítico ou alto" in erro(lambda: P.registrar_revisao("v1.2.0", zeros, {**zeros, "critica": 1}, "2026-12-02",
                                                                     c.saida, rev)), "não grava aprovação com achado crítico")
            arq = P.registrar_revisao("v1.2.0", {**zeros, "media": 2}, zeros, "2026-12-02", c.saida, rev)
            ok(erro(lambda: P.conferir("v1.2.0", c.saida, rev)) == "" and json.load(open(arq, encoding="utf-8"))["aprovado"],
               "registrar-revisao grava o SHA-256 do .exe montado e a conferência passa")
        finally:
            P.conferir_atualizacao = antigo
        print("2) Dados pessoais")
        termos = MT.termos_pessoais()
        ok(os.environ["USERNAME"].lower() in termos and "pw interfaces" in termos, "termos do PC entram sozinhos")
        d = os.path.join(raiz, "pacote")
        os.makedirs(os.path.join(d, "motor"))
        os.makedirs(os.path.join(d, "python"))

        def gravar(rel, dados):
            with open(os.path.join(d, rel), "wb") as f:
                f.write(dados)
        gravar("motor/a.py", b"print('nada aqui')")
        gravar("python/x.dll", b"Fulano De Tal")  # oficial, conferido por SHA-256: fora da busca
        ok(MT.dados_pessoais(d, ["fulano de tal"]) == [], "pacote limpo; arquivos oficiais do Python ficam de fora")
        gravar("motor/a.py", b"autor = 'FULANO de Tal'")
        r = MT.dados_pessoais(d, ["fulano de tal"])
        ok(len(r) == 1 and "a.py" in r[0] and "fulano" not in r[0].lower(), "achado em ASCII; a mensagem diz o arquivo, sem repetir o dado")
        gravar("motor/a.py", "Fulano de Tal".encode("utf-16-le"))
        ok(len(MT.dados_pessoais(d, ["fulano de tal"])) == 1, "achado em UTF-16")
        gravar("motor/a.py", b"ok")
        os.makedirs(os.path.join(d, "motor", "fulano de tal"))
        gravar("motor/fulano de tal/b.txt", b"ok")
        ok(len(MT.dados_pessoais(d, ["fulano de tal"])) == 1, "achado no nome da pasta")
        shutil.rmtree(os.path.join(d, "motor", "fulano de tal"))
        ok(MT.dados_pessoais(MT.PACOTE, termos) == [] if os.path.isdir(MT.PACOTE) else True, "pacote real sem dados pessoais")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
