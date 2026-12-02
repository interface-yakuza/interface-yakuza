"""Atualizar versão: roda o verificador do servidor e, se for preciso, monta a próxima versão inteira. Nunca envia nada.

    python ferramentas_repo/atualizar_versao.py [--origem PASTA] [--sem-testes]
    (atalho: atualizar_versao.bat na raiz)

- "nada mudou" ou "basta reinstalar": não monta nada e repete a recomendação;
- "precisa de revisão manual": não monta nada e lista o que revisar;
- "precisa de versão nova":
    1. empacotar --origem <origem> (com a pasta extras\\tema.py, se a pasta extras existir, para a distribuição com extras levar o
       recurso extra);
    2. publicar a próxima versão localmente (distribuicao e distribuicao_extras);
    3. montar o instalador (instalador\\montar.py --edicao publica);
    4. se extras\\ existir: gerar a extensão compatível com a versão nova;
    5. rodar as suítes de teste; se alguma falhar, para e diz que a versão não deve ser publicada;
    6. resumo com a versão, os SHA-256 e os arquivos a enviar.
Nada vai para o Cloudflare, o site, o GitHub ou outro serviço, e o conteudo.json publicado não muda.
"""
import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMA = os.path.join(RAIZ, "tema_yakuza")
INST = os.path.join(RAIZ, "instalador")
EXTRAS = os.path.join(RAIZ, "extras")
sys.path.insert(0, RAIZ)
import projeto as PJ  # noqa: E402
PY = sys.executable
SUITES = [
    (TEMA, "testar_receitas_extras.py"), (TEMA, "testar_verificador.py"), (TEMA, "testar_layouts.py"),
    (TEMA, "testar_mapas.py"), (TEMA, "testar_minimapas.py"), (TEMA, "testar_skins_publicas.py"), (TEMA, "testar_torres.py"),
    (os.path.join(INST, "testes"), "testar_ed25519.py"), (os.path.join(INST, "testes"), "testar_extensoes.py"),
    (os.path.join(INST, "testes"), "testar_motor.py"), (os.path.join(INST, "testes"), "testar_opcoes.py"),
    (os.path.join(INST, "testes"), "testar_extras.py"), (os.path.join(INST, "testes"), "testar_instalador.py"),
    (os.path.join(INST, "testes"), "testar_pacotes_reais.py"), (os.path.join(RAIZ, "ferramentas_repo"), "testar_conferir.py"),
]
SUITES_EXTRAS = [(EXTRAS, "testar_tudo.py")]  # a pasta extras diz quais são os testes dele
ENVIAR = ("surfaces.pck", "interfaces.pck", "gfx.pck")


def rodar(pasta, *args, mostrar=True):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    r = subprocess.run([PY, *args], cwd=pasta, env=env, capture_output=not mostrar, text=True, encoding="utf-8",
                       errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def parar(msg):
    print(f"\n{msg}")
    sys.exit(1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--origem", default=None, help="instalação original do servidor (padrão: caminhos.elements_oficial)")
    ap.add_argument("--sem-testes", action="store_true", help="não roda as suítes (não use para publicar)")
    a = ap.parse_args(argv)
    sys.path.insert(0, TEMA)
    import tema_yakuza as TY
    origem = a.origem or TY.caminho("elements_oficial")
    print(f"1) Verificador do servidor ({origem})")
    rc, _ = rodar(TEMA, "tema_yakuza.py", "verificar-servidor", "--origem", origem)
    if rc == 1:
        parar("O verificador não deu veredito (veja a mensagem acima). Nada foi montado.")
    if rc in (0, 10):
        parar("Não é preciso versão nova. Nada foi montado." if rc == 0 else
              "Não é preciso versão nova: os jogadores só precisam reinstalar ou usar o Reparar. Nada foi montado.")
    if rc == 30:
        parar("O servidor mudou algo que precisa de revisão manual (lista acima). Nada foi montado.")
    if rc != 20:
        parar(f"Código inesperado do verificador: {rc}. Nada foi montado.")
    nova = TY.proxima_versao(TY.versoes_publicadas()[-1])
    com_extras = os.path.isfile(os.path.join(EXTRAS, "tema.py"))
    tema_cmd = [os.path.join(EXTRAS, "tema.py")] if com_extras else ["tema_yakuza.py"]
    print(f"\n2) Empacotar e publicar {nova} localmente" + (" (com a pasta extras)" if com_extras else ""))
    rc, _ = rodar(TEMA, *tema_cmd, "empacotar", "--origem", origem)
    if rc:
        parar("O empacotamento falhou. Nada foi publicado.")
    rc, _ = rodar(TEMA, *tema_cmd, "publicar", nova, "--sim", "--descricao", "Atualização do servidor.")
    if rc:
        parar("A publicação local falhou.")
    print(f"\n3) Instalador {nova}")
    rc, _ = rodar(INST, "montar.py", "--edicao", "publica", "--versao", nova)
    if rc:
        parar("A montagem do instalador falhou. Não publique esta versão.")
    ext = None
    if com_extras:
        print(f"\n4) Extensão da pasta extras compatível com a {nova}")
        rc, _ = rodar(EXTRAS, "gerar_extensao.py", "--interfaces", nova)
        if rc:
            parar("A geração da extensão falhou. Não publique esta versão.")
        ext = sorted(glob.glob(os.path.join(PJ.SAIDA_EXTENSOES, "*.yakext")), key=os.path.getmtime)[-1]
    else:
        print("\n4) Sem a pasta extras: a extensão não foi gerada.")
    if not a.sem_testes:
        print("\n5) Suítes de teste")
        for pasta, s in SUITES + (SUITES_EXTRAS if com_extras else []):
            rc, saida = rodar(pasta, s, mostrar=False)
            print(f"   {'ok   ' if rc == 0 else 'FALHA'} {os.path.relpath(os.path.join(pasta, s), RAIZ)}")
            if rc:
                print(saida[-3000:])
                parar(f"A suíte {s} falhou. A versão {nova} está montada localmente, mas NÃO deve ser publicada.")
    exe = os.path.join(PJ.SAIDA_INSTALADOR, f"Instalador-Yakuza-{nova}.exe")
    dist = os.path.join(TY.caminho("distribuicao"), nova)
    print(f"\n=== {nova} montada localmente; nada foi enviado ===")
    print("Arquivos a enviar (Pixeldrain e MEGA), conferindo o SHA-256 depois do download:")
    for p in [exe] + [os.path.join(dist, n) for n in ENVIAR]:
        print(f"  {p}\n    sha256 {sha(p)}")
    if ext:
        print(f"Extensão (só para quem deve recebê-la, nunca em serviço público):\n  {ext}\n    sha256 {sha(ext)}")
    print("Depois do envio: links e bloco no pagina_download\\conteudo.json, montar o site e revisar (fluxo da página).")
    resumo = {"versao": nova, "instalador": {"arquivo": exe, "sha256": sha(exe)},
              "pacotes": {n: sha(os.path.join(dist, n)) for n in ENVIAR}, "extensao": ext and {"arquivo": ext, "sha256": sha(ext)}}
    with open(os.path.join(PJ.SAIDA_TEMA, "atualizar_versao.json"), "w", encoding="utf-8") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
