"""Prova do instalador em uma cópia do cliente do servidor (tarefas 1.5, 1.6 e 2.4). Não toca nas outras instalações.

    python prova.py copiar      copia o cliente Default para a pasta de prova (17 GB; só com o aval do usuário)
    python prova.py             menu: aplicar cada tamanho, reparar, desfazer e conferir
"""
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402
ORIGEM = r"C:\The Classic Games - Default"
PROVA = r"C:\The Classic Games - Prova"
JOGO = os.path.join(PROVA, "The Classic PW 1.2.6")
sys.path.insert(0, os.path.join(AQUI, "motor"))
import conteudo as CT  # noqa: E402
import estado as E  # noqa: E402
import nucleo as N  # noqa: E402

CONTEUDO = os.path.join(PJ.SAIDA_INSTALADOR, "conteudo")
ESTADO = os.path.join(PJ.SAIDA_INSTALADOR, "estado_prova")


def copiar():
    if os.path.exists(PROVA):
        sys.exit(f"{PROVA} já existe. Apague-a antes, se quiser refazer.")
    if shutil.disk_usage("C:\\").free < 30 * 2**30:
        sys.exit("Menos de 30 GB livres. Nada foi copiado.")
    r = subprocess.run(["robocopy", ORIGEM, PROVA, "/E", "/MT:8", "/COPY:DAT", "/DCOPY:DAT", "/XD", "launcher",
                        "/NFL", "/NDL", "/NP", "/R:1", "/W:1"])
    if r.returncode >= 8:
        sys.exit(f"Falha na cópia (robocopy {r.returncode}).")
    for n in N.PACOTES:
        if E.sha_arquivo(os.path.join(ORIGEM, "The Classic PW 1.2.6", n)) != E.sha_arquivo(os.path.join(JOGO, n)):
            sys.exit(f"{n} da cópia não confere com a origem.")
    print(f"Pronto: {JOGO}")


def menu():
    ct = CT.Conteudo(CONTEUDO)
    while True:
        m = N.Motor(JOGO, ct, ESTADO, progresso=lambda **k: print(f"\r  {100 * k['feito'] // k['total']}%  ", end=""))
        s = m.situacao()
        print(f"\nPasta de prova: {JOGO}\nHoje: " + (f"{s['versao']}, {s['opcoes']}" if s["instalado"] else
                                                     "original do servidor"))
        e = input(" 1 original   2 compacto   3 grande   4 reparar   5 desfazer tudo   0 sair: ").strip()
        try:
            if e in "123" and e:
                opc = dict((s["opcoes"] or ct.opcoes_padrao()), minimapa=("original", "compacto", "grande")[int(e) - 1],
                           tela=s["tela_do_jogo"] or "")
                print("\n ", m.aplicar(opc))
            elif e == "4":
                print("\n ", m.aplicar())
            elif e == "5":
                print("\n ", m.desfazer())
            elif e == "0":
                return
        except N.ErroMotor as ex:
            print(f"\n  [{ex.codigo}] {ex.mensagem}")


if __name__ == "__main__":
    if sys.argv[1:] == ["copiar"]:
        copiar()
    else:
        menu()
