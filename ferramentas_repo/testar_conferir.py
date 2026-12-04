"""Testes do conferidor do repositório público, com arquivos pequenos em memória.

    python ferramentas_repo/testar_conferir.py
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import conferir as CF  # noqa: E402

falhas = []
GUARD1, GUARD2 = 0xFDFDFEEE, 0xF00DBEEF


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def pck_falso():
    """Rodapé de um .pck: GUARD1 em tamanho-280 e GUARD2 em tamanho-12."""
    d = bytearray(400)
    struct.pack_into("<I", d, len(d) - 280, GUARD1)
    struct.pack_into("<I", d, len(d) - 12, GUARD2)
    return bytes(d)


class Grande(bytes):
    """Finge o tamanho sem alocar: len() devolve o tamanho pedido."""

    def __new__(cls, n):
        o = super().__new__(cls, b"x")
        o.n = n
        return o

    def __len__(self):
        return self.n


def rodar(arquivos, marcas=(), pessoais=(), chave=()):
    return CF.conferir(list(arquivos), lambda r: arquivos[r], list(marcas), list(pessoais), list(chave))


def main():
    print("conferidor")
    marcas = [("recurso_secreto", "teste", False), ("98765", "teste", True)]
    ok(rodar({"a/codigo.py": b"print('oi')", "README.md": b"# projeto"}, marcas) == ([], []), "commit limpo é aceito")
    p, a = rodar({"tema/dados.bin": pck_falso(), "entradas/servidor/elementos/x.pck": pck_falso()})
    ok(p == [] and a == [], "pacote do jogo (também renomeado para .bin) é aceito")
    el = b"\x91\x00\x00\x30" + b"\0" * 1_100_000
    ok(rodar({"entradas/servidor/elementos/elements.data": el}) == ([], []), "elements.data é aceito")
    ok(rodar({"extras/a.py": b"x"})[0][0][1] == "arquivo da pasta extras", "caminho da pasta extras")
    p, _a = rodar({"g.bin": Grande(CF.LIMITE + 1)})
    ok(p and "acima de 95 MB" in p[0][1], "acima de 95 MB é recusado")
    p, a = rodar({"m.bin": Grande(60 * 10**6)})
    ok(p == [] and a and "acima de 50 MB" in a[0][1], "entre 50 e 95 MB só avisa")
    p, _a = rodar({"doc.md": b"isto cita o RECURSO_SECRETO aqui"}, marcas)
    ok(p and "recurso_secreto" in p[0][1] and p[0][0] == "doc.md", "marca proibida em texto (diz o arquivo e a marca)")
    ok(rodar({"img.png": "recurso_secreto".encode("utf-16-le")}, marcas)[0], "marca proibida em UTF-16 num binário")
    ok(rodar({"entradas/referencia/tiles/t.dds": b"\0\0recurso_secreto\0"}, marcas)[0],
       "nome de interface de base dentro de um binário de entradas")
    ok(rodar({"a/recurso_secreto.txt": b"x"}, marcas)[0], "marca proibida no nome do arquivo")
    ok(rodar({"n.json": b'{"id": 98765}'}, marcas)[0] and not rodar({"img.png": b"98765"}, marcas)[0],
       "marca curta só em arquivos de texto")
    ok(rodar({"k.txt": b"-----BEGIN " + b"PRIVATE KEY-----"})[0], "chave privada (PEM)")
    ok(rodar({"c.py": b"k = 'sk-" + b"abcdefghijklmnopqrstuvwxyz012345'"})[0], "chave de API")
    ok(rodar({"a/chave_extensoes" ".key": b"00"})[0] and not rodar({"doc.md": b"a chave fica em chave_extensoes" b".key"})[0],
       "o arquivo da chave é recusado; mencionar o nome dele, não")
    ok(rodar({"b/chave_atualizacoes" ".key": b"00"})[0], "o arquivo da chave das atualizações é recusado")
    semente = bytes(range(32))
    chave = [semente.hex().encode(), semente]
    ok(rodar({"backup/qualquer_nome.txt": semente.hex().upper().encode() + b"\n"}, chave=chave)[0],
       "a chave privada com outro nome é recusada (hexadecimal)")
    ok(rodar({"x.bin": b"..." + semente + b"..."}, chave=chave)[0], "a chave privada crua num binário é recusada")
    # revisão de segurança v1.2.0 (B7): a semente em base64 também é achada
    import base64
    with tempfile.TemporaryDirectory() as tk:
        kp = os.path.join(tk, "k.key")
        open(kp, "w").write(semente.hex())
        formas = CF.chave_privada(kp)
    ok(rodar({"nota.txt": b"chave: " + base64.b64encode(semente)}, chave=formas)[0], "a chave privada em base64 é recusada")
    ok(rodar({"c.md": b"C:\\Users\\fulano123\\pasta"}, pessoais=["fulano123"])[0], "dado pessoal da máquina")
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "marcas.json")
        json.dump({"recursos": {"r": {"arquivos": ["a.py"], "marcas": ["X"], "so_texto": ["1"]}}}, open(p, "w"))
        ok(sorted(CF.marcas_proibidas(p)) == [("1", "r", True), ("a.py", "r", False), ("x", "r", False)],
           "marcas lidas da pasta extras")
        ok(CF.marcas_proibidas(os.path.join(t, "nao.json")) == [], "sem a pasta extras: nenhuma marca proibida")
        json.dump({"recursos": {"r": {"marcas": ["item do jogo"], "ignorar_em": ["entradas\\servidor\\"]},
                                "nomes": {"marcas": ["nome_base"]}}}, open(p, "w"))
        mc, ig = CF.marcas_proibidas(p), CF.ignorar_em(p)
        arqs = {"entradas/servidor/elementos/elements.data": b"..item do jogo..",
                "tema_yakuza/doc.md": b"o item do jogo aqui", "entradas/servidor/x.bin": b"nome_base"}
        pr, _av = CF.conferir(list(arqs), lambda r: arqs[r], mc, [], [], ig)
        ok(sorted(r for r, _m in pr) == ["entradas/servidor/x.bin", "tema_yakuza/doc.md"],
           "ignorar_em: a marca do recurso não vale nos arquivos do servidor; as outras marcas, sim")
        k = os.path.join(t, "k.key")
        open(k, "w").write(semente.hex() + "\n")
        ok(CF.chave_privada(k)[:1] == chave[:1] and chave[1] in CF.chave_privada(k) and CF.chave_privada(os.path.join(t, "nao.key")) == [],
           "chave privada lida do arquivo (ou nenhuma, sem ele)")
    # mensagens de commit
    marcas_msg = [("planej_x", "planejamento", False), ("base_y", "interfaces_de_base", False)]
    msg = lambda t: CF.conferir_mensagem(t, marcas_msg, ["fulano123"])
    ok([m for m, _ in msg("Correção de segurança no aviso de versão")] == ["correção de segurança"],
       "mensagem com \"correção de segurança\" é recusada e diz o termo")
    ok(msg("CORRECAO DE SEGURANCA no aviso") and msg("fecha uma brecha") and msg("evita exploit") and msg("Security fix"),
       "sem diferenciar maiúsculas nem acentos; brecha, exploit e security fix também")
    ok([m for m, _ in msg("Ajuste pedido no planej_x")] == ["planej_x"], "mensagem que cita o planejamento é recusada")
    ok([m for m, _ in msg("Base vinda da Base_Y")] == ["base_y"], "marca privada na mensagem é recusada")
    ok(msg("Feito por fulano123") != [], "dado pessoal na mensagem é recusado")
    ok(msg("Skins com velocidade de ataque da besta") == [], "\"velocidade de ataque\" (vocabulário do jogo) é aceita")
    ok(msg("Aviso de versão conferido por assinatura\n\nCo-Authored-By: Claude <noreply@anthropic.com>") == [],
       "mensagem comum é aceita")
    ok(msg("Aviso de versão\n# correção de segurança (comentário do git, fica de fora)") == [],
       "linhas de comentário do git ficam de fora")
    with tempfile.TemporaryDirectory() as t:
        arq = os.path.join(t, "MSG")
        open(arq, "w", encoding="utf-8").write("Correção de segurança")
        r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", os.path.join(AQUI, "conferir.py"), "--mensagem", arq],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok(r.returncode == 1 and "correção de segurança" in r.stdout, "conferir.py --mensagem recusa com código 1 e diz o termo")
        open(arq, "w", encoding="utf-8").write("Página com os problemas recolhidos")
        r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", os.path.join(AQUI, "conferir.py"), "--mensagem", arq],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok(r.returncode == 0, "conferir.py --mensagem aceita a mensagem comum")
    hook = open(os.path.join(os.path.dirname(AQUI), ".githooks", "commit-msg"), encoding="utf-8").read()
    ok("conferir.py --mensagem" in hook and "-I -S" in hook, "hook commit-msg chama o conferidor isolado")
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
