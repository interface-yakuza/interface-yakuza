"""Os arquivos avulsos da versão, publicados pelo tema, os mesmos de que o instalador parte: o interfaces.pck e o
surfaces.pck e, opcionais, o gfx.pck (todos os efeitos) e o trees.pck (árvores simplificadas).

O montar.py chama daqui duas conferências antes de entregá-los:
- o motor empacotado, aplicado numa cópia do jogo com as opções padrão, o minimapa que vem nos pacotes (o compacto; o
  padrão do Configurador é o original), todos os efeitos e as árvores ligados, tem de deixar os quatro pacotes iguais
  aos avulsos, entrada por entrada (mudança feita só de um lado para a montagem);
- nenhuma entrada pode trazer dado pessoal ou marca de recurso extra.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile

import camadas as C
import estado as E
import precondicoes as P

NOMES = ("interfaces.pck", "surfaces.pck", "gfx.pck", "trees.pck")


def entradas(caminho):
    """(nome, conteúdo descomprimido) de cada entrada do pacote."""
    with open(caminho, "rb") as f:
        t = C.Tabela(f)
        for n in t.indice:
            yield n, C.ler_entrada(f, t, n)


def resumo(caminho):
    return {n: hashlib.sha1(d).hexdigest() for n, d in entradas(caminho)}


def diferencas(a, b):
    """Nomes que faltam num dos pacotes ou têm conteúdo diferente."""
    x, y = resumo(a), resumo(b)
    return sorted(n for n in set(x) | set(y) if x.get(n) != y.get(n))


def conferir_instalado(pacote, dist, servidor):
    """Aplica o pacote montado numa cópia do jogo (opções padrão, minimapa dos pacotes, efeitos e árvores dos avulsos) e
    devolve as diferenças para os avulsos."""
    info = E.ler_json(os.path.join(pacote, "conteudo", "conteudo.json"))
    efeitos = E.ler_json(os.path.join(pacote, "conteudo", "gfx", "efeitos.json"))["efeitos"]
    opcoes = {"minimapa": info.get("minimapa_base", "grande"), "gfx": [e["id"] for e in efeitos], "trees": True}
    with tempfile.TemporaryDirectory(prefix="yakuza_avulsos_") as raiz:
        jogo = os.path.join(raiz, os.path.basename(servidor))
        os.makedirs(os.path.join(jogo, "data"))
        for n in P.PACOTES + ("ElementClient.exe", os.path.join("data", "elements.data")):
            shutil.copy2(os.path.join(servidor, n), os.path.join(jogo, n))
        shutil.copy2(os.path.join(os.path.dirname(servidor), "config.ini"), os.path.join(raiz, "config.ini"))
        r = subprocess.run([os.path.join(pacote, "python", "python.exe"), os.path.join(pacote, "motor", "motor.py"),
                            "aplicar", "--jogo", jogo, "--conteudo", os.path.join(pacote, "conteudo"),
                            "--estado", os.path.join(raiz, "estado"), "--opcoes", json.dumps(opcoes)],
                           capture_output=True, env={"SYSTEMROOT": os.environ["SYSTEMROOT"]}, cwd=pacote)
        linhas = r.stdout.decode("utf-8", "replace").splitlines()
        resposta = json.loads(linhas[-1]) if linhas else {}
        if not resposta.get("ok"):
            raise RuntimeError(resposta.get("mensagem") or r.stderr.decode("utf-8", "replace")[-2000:])
        return [f"{n}: {e}" for n in NOMES for e in diferencas(os.path.join(jogo, n), os.path.join(dist, n))]


def achados_no_conteudo(dist, termos, proibidos, servidor):
    """Dados pessoais e marcas de recurso extra dentro das entradas (que no pacote estão comprimidas).

    Uma marca que a entrada original do servidor já traz não conta: há marcas que são palavras comuns, presentes nos
    arquivos do próprio jogo. Termo pessoal conta sempre."""
    def padroes(rotulo, texto):
        t = texto.lower()
        return rotulo, t, (t.encode("utf-8"), t.encode("utf-16-le"))

    def tem(padrao, nome, baixo):
        _rotulo, t, formas = padrao
        return t in nome or any(f in baixo for f in formas)

    pessoais = [padroes(f"termo pessoal nº {i}", t) for i, t in enumerate(termos, 1)]
    marcas = [padroes(f"marca do recurso extra '{mod}'", m) for mod, ms in proibidos.items() for m in ms]
    achados = []
    for n in NOMES:
        with open(os.path.join(servidor, n), "rb") as f:
            originais = C.Tabela(f)
            for entrada, dados in entradas(os.path.join(dist, n)):
                baixo, nome = dados.lower(), entrada.lower()
                quais = {p[0] for p in pessoais if tem(p, nome, baixo)}
                suspeitas = [p for p in marcas if tem(p, nome, baixo)]
                if suspeitas and entrada in originais.indice:
                    original = C.ler_entrada(f, originais, entrada).lower()
                    suspeitas = [p for p in suspeitas if not tem(p, nome, original)]
                quais |= {p[0] for p in suspeitas}
                achados += [f"{n}: {entrada}: {q}" for q in sorted(quais)]
    return achados


def entregar(dist, release):
    """Copia os avulsos da versão para a pasta da release, conferidos com o registro dela. Devolve o que o relatório
    da montagem guarda: {nome: {tamanho, sha256}}."""
    with open(os.path.join(dist, "versao.json"), encoding="utf-8") as f:
        registrados = json.load(f)["pacotes"]
    r = {}
    for n in NOMES:
        destino = os.path.join(release, n)
        shutil.copyfile(os.path.join(dist, n), destino)
        sha = E.sha_arquivo(destino)
        if sha != registrados[n]["sha256"]:
            raise RuntimeError(f"{n} não confere com o registro da versão ({dist}).")
        r[n] = {"tamanho": os.path.getsize(destino), "sha256": sha}
    return r
