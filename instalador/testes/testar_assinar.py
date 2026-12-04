"""Testes da assinatura num processo isolado (instalador/assinar.py). Usam só chaves geradas na hora.

    python testar_assinar.py
"""
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
RAIZ = os.path.dirname(INST)
FERRAMENTAS = os.path.join(RAIZ, "ferramentas_repo")
for _p in (os.path.join(INST, "motor"), INST, FERRAMENTAS):
    sys.path.insert(0, _p)
import assinar as AS  # noqa: E402
import atualizacao as AT  # noqa: E402
import chaves as CH  # noqa: E402
import ed25519 as ED  # noqa: E402
import extensoes as X  # noqa: E402
import isolado  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def erro(f):
    try:
        f()
    except AS.ErroAssinatura as ex:
        return str(ex)
    return None


def main():
    print("assinatura isolada")
    semente = os.urandom(32)
    pub = ED.chave_publica(semente)
    with tempfile.TemporaryDirectory() as t:
        k = os.path.join(t, "teste.key")
        with open(k, "w", encoding="ascii") as f:
            f.write(semente.hex())
        kp = os.path.join(t, "teste.pub")
        with open(kp, "w", encoding="ascii") as f:
            f.write(pub.hex())
        dados = b'{"formato":1,"versao":"v9.9.9"}'

        sig_m = AS.assinar(dados, "manifesto", arquivo_chave=k)
        ok(len(sig_m) == 64 and ED.verificar(pub, dados, sig_m), "manifesto: assinatura do processo isolado confere com a pública")
        sig_a = AS.assinar(dados, "aviso", arquivo_chave=k)
        ok(ED.verificar(pub, AS.PREFIXO_AVISO + dados, sig_a) and not ED.verificar(pub, dados, sig_a),
           "aviso: assinado com o prefixo próprio, e não vale como manifesto")
        ok(AS.PREFIXO_AVISO == AT.PREFIXO_AVISO, "o prefixo do aviso é o mesmo no assinador e no motor")
        ok(AT.conferir_aviso(dados, sig_a, "v1.2.1", pub)["versao"] == "v9.9.9", "o motor aceita o aviso assinado")
        try:
            AT.conferir_aviso(dados, sig_m, "v1.2.1", pub)
            ok(False, "assinatura de manifesto não vale como aviso")
        except AT.ErroMotor as ex:
            ok(ex.codigo == "aviso_invalido", "assinatura de manifesto não vale como aviso")
        sig_x = AS.assinar(b"ext", "extensao", arquivo_chave=k)
        ok(ED.verificar(pub, b"ext", sig_x), "extensão: manifesto assinado sem prefixo, como antes")

        cifrada = os.path.join(t, "cifrada.key")
        CH.gravar_semente(cifrada, semente)
        ok(AS.assinar(dados, "manifesto", arquivo_chave=cifrada) == sig_m,
           "chave cifrada pelo Windows: o processo isolado decifra e assina igual")
        ok(erro(lambda: AS.conferir_chave("atualizacoes", arquivo_chave=cifrada, publica=kp)) is None,
           "conferir: chave que corresponde à pública")
        outra = os.path.join(t, "outra.pub")
        with open(outra, "w", encoding="ascii") as f:
            f.write(ED.chave_publica(os.urandom(32)).hex())
        ok("não corresponde" in (erro(lambda: AS.conferir_chave("atualizacoes", arquivo_chave=cifrada, publica=outra)) or ""),
           "conferir: chave que não corresponde à pública é apontada")
        falta = erro(lambda: AS.assinar(dados, "manifesto", arquivo_chave=os.path.join(t, "nao.key")))
        ok(falta is not None and "não está" in falta, "sem a chave, nada é assinado e o erro diz onde ela deveria estar")
        ok(semente.hex() not in (falta or "") and semente.hex() not in (erro(
            lambda: AS.conferir_chave("atualizacoes", arquivo_chave=cifrada, publica=outra)) or ""),
           "os erros não mostram a chave")

        # um módulo de fora carregado impede ler a chave
        os.makedirs(os.path.join(t, "fora"))
        with open(os.path.join(t, "fora", "plantado.py"), "w", encoding="ascii") as f:
            f.write("X = 1\n")
        codigo = ("import sys; sys.path[:0] = [%r, %r]; import plantado, isolado; isolado.exigir()"
                  % (os.path.join(t, "fora"), FERRAMENTAS))
        r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", "-c", codigo], capture_output=True, text=True,
                           encoding="utf-8")
        ok(r.returncode != 0 and "plantado" in r.stderr, "processo isolado com módulo de fora carregado não lê a chave")
        r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import isolado; isolado.exigir()"
                            % FERRAMENTAS], capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok(r.returncode != 0 and "isolado" in r.stderr, "processo sem -I -S não lê a chave")
        r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", "-c",
                            "import sys; sys.path[:0] = [%r, %r]; import chaves, ed25519, isolado; isolado.exigir(); "
                            "print('ok')" % (FERRAMENTAS, os.path.join(INST, "motor"))],
                           capture_output=True, text=True, encoding="utf-8")
        ok(r.returncode == 0 and r.stdout.strip() == "ok", "processo isolado com só a biblioteca padrão e o repositório segue")

        # extensão gerada com quem assina (sem a chave no processo)
        bruto = X.gerar_bytes({"formato": 2, "id": "teste", "nome": "Teste", "versao": "1.0.0", "interfaces": ["v1"],
                               "opcoes": {}, "operacoes": []}, {"a.txt": b"a"},
                              lambda b: AS.assinar(b, "extensao", arquivo_chave=k))
        ok(bruto == X.gerar_bytes({"formato": 2, "id": "teste", "nome": "Teste", "versao": "1.0.0", "interfaces": ["v1"],
                                   "opcoes": {}, "operacoes": []}, {"a.txt": b"a"}, semente),
           "extensão assinada pelo processo isolado é igual à assinada com a semente")

    # a montagem nunca decifra a chave
    def texto(rel):
        with open(os.path.join(RAIZ, rel), encoding="utf-8") as f:
            return f.read()
    for rel in ("instalador/montar.py", "pagina_download/montar.py", "instalador/motor/atualizacao.py",
                "instalador/motor/extensoes.py", "instalador/testes/extensao_exemplo.py"):
        s = texto(rel)
        ok("ler_semente" not in s and "import chaves" not in s, f"{rel} não lê a chave (só pede a assinatura)")
    ok(not hasattr(AT, "ler_semente"), "o motor que vai para o jogador não tem leitor de chave privada")
    ok("-I -S" in texto(".githooks/pre-commit"), "o conferidor do commit roda isolado")
    print("TUDO CERTO" if not falhas else f"{len(falhas)} FALHAS")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
