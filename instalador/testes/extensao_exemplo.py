"""Extensão de exemplo do formato 2, só para os testes. Nunca é publicada.

    python extensao_exemplo.py DESTINO.yakext [--chave-do-projeto]

Sem --chave-do-projeto, assina com a chave de teste (bytes 0..31). Com ela, usa a chave privada das extensões desta
máquina, para o teste de tela importar no Configurador de verdade (o arquivo fica só na pasta temporária do teste).
"""
import os
import struct
import sys
import zlib

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(AQUI), "motor"))
import extensoes as X  # noqa: E402

SEMENTE_TESTE = bytes(range(32))


def png(largura, altura, cor=(200, 30, 30)):
    """PNG de verdade, de uma cor só."""
    def bloco(tipo, dados):
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)
    linha = b"\x00" + bytes(cor) * largura
    return (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(linha * altura, 9)) + bloco(b"IEND", b""))


def manifesto(interfaces=("v1", "v1.2.0")):
    return {
        "formato": 2, "id": "exemplo", "nome": "Exemplo do formato 2", "versao": "1.0.0", "interfaces": list(interfaces),
        "abas": [{"id": "bau", "titulo": "Baú"}, {"id": "luzes", "titulo": "Luzes"}],
        "opcoes": {
            "destaque": {"valores": ["desligado", "5x", "7x", "10x"], "padrao": "desligado", "texto": "Destaque do baú",
                         "aba": "bau", "descricao": "Tamanho do saco no chão.",
                         "nomes": {"desligado": "Desligado", "5x": "Grande (5x)", "7x": "Maior (7x)", "10x": "Enorme (10x)"},
                         "previas": {"5x": "previa_5x.png", "7x": "previa_7x.png", "10x": "previa_10x.png"}},
            "cor": {"valores": ["vermelha", "azul"], "padrao": "vermelha", "texto": "Cor da luz", "aba": "luzes",
                    "nomes": {"vermelha": "Vermelha", "azul": "Azul"}},
            "aviso": {"valores": [False, True], "padrao": False, "texto": "Aviso na aba Interface", "aba": "interface"},
        },
        "operacoes": [
            {"op": "solto", "destino": "gfx\\exemplo_ext\\destaque.txt", "arquivo": "destaque.bin",
             "se": {"destaque": {"um_de": ["5x", "7x", "10x"]}}},
            {"op": "solto", "destino": "gfx\\exemplo_ext\\10x.txt", "arquivo": "enorme.bin", "se": {"destaque": "10x"}},
            {"op": "solto", "destino": "gfx\\exemplo_ext\\cor.txt", "arquivo": "cor.bin",
             "se": {"cor": {"diferente_de": "vermelha"}}},
        ],
    }


def dados():
    return {"destaque.bin": b"destaque", "enorme.bin": b"enorme", "cor.bin": b"azul",
            "previa_5x.png": png(160, 90, (180, 40, 40)), "previa_7x.png": png(320, 180, (40, 140, 40)),
            "previa_10x.png": png(640, 360, (40, 40, 180))}


def gerar(semente=SEMENTE_TESTE, **k):
    return X.gerar_bytes(manifesto(**k), dados(), semente)


if __name__ == "__main__":
    semente = SEMENTE_TESTE
    if "--chave-do-projeto" in sys.argv:  # assinada no processo isolado: a chave não entra neste processo
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        import assinar as AS
        semente = lambda b: AS.assinar(b, "extensao")  # noqa: E731
    # o teste de tela importa no Configurador do pacote montado: a extensão declara também a versão dele (senão fica
    # incompatível e sem abas a cada versão nova)
    interfaces = ["v1", "v1.2.0"]
    cj = os.path.join(AQUI, "..", "..", "saida", "instalador", "pacote", "conteudo", "conteudo.json")
    if os.path.isfile(cj):
        import json
        v = json.load(open(cj, encoding="utf-8"))["versao"]
        if v not in interfaces:
            interfaces.append(v)
    with open(sys.argv[1], "wb") as f:
        f.write(gerar(semente, interfaces=tuple(interfaces)))
