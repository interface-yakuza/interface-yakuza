"""Inventário reverso do tema instalado na saída. Não modifica pacotes."""
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

from pck import Pck
import tema_yakuza as tema


def inventariar(montado, origem, pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    usos = defaultdict(set)
    contagens = Counter()
    estados = defaultdict(set)
    alteradas = {}
    with Pck(montado / "interfaces.pck") as ui, Pck(origem / "interfaces.pck") as base, \
            Pck(montado / "surfaces.pck") as imagens, Pck(origem / "surfaces.pck") as arte:
        def estado(chave):
            if chave not in alteradas:
                if not imagens.find(chave):
                    valor = "ausente"
                elif not arte.find(chave):
                    valor = "nova"
                elif imagens.read_name(chave) != arte.read_name(chave):
                    valor = "modificada"
                else:
                    valor = "original"
                alteradas[chave] = valor
            return alteradas[chave]

        with (pasta / "janelas.csv").open("w", encoding="utf-8-sig", newline="") as arquivo:
            tabela = csv.writer(arquivo, delimiter=";")
            tabela.writerow(["XML", "Layout", "Imagens distintas", "Novas ou alteradas", "Não localizadas"])
            for nome in sorted(ui.names()):
                if not nome.endswith(".xml"):
                    continue
                dados = ui.read_name(nome)
                texto = tema.decodificar_xml(dados)[0]
                if not re.search(r"<DIALOG\b", texto, re.I):
                    continue
                layout = "novo" if not base.find(nome) else (
                    "alterado" if base.read_name(nome) != dados else "original")
                recursos = set()
                for tag, caminho in re.findall(
                        r'<(\w+)\b[^<>]*?\bFileName="([^"]+\.(?:tga|dds|png|bmp|jpg))"', texto, re.I):
                    chave = re.sub(r"[\\/]+", r"\\", caminho.lower()).lstrip("\\")
                    if not chave.startswith("surfaces\\"):
                        chave = "surfaces\\" + chave
                    usos[chave].add(nome)
                    estados[chave].add(tag)
                    contagens[chave] += 1
                    recursos.add(chave)
                mudancas = Counter(estado(c) for c in recursos)
                tabela.writerow([nome, layout, len(recursos), mudancas["nova"] + mudancas["modificada"],
                                 mudancas["ausente"]])
        with (pasta / "texturas.csv").open("w", encoding="utf-8-sig", newline="") as arquivo:
            tabela = csv.writer(arquivo, delimiter=";")
            tabela.writerow(["Textura", "Origem", "Janelas", "Usos", "Estados", "Arquivos"])
            for chave in sorted(usos, key=lambda c: (-len(usos[c]), c)):
                tabela.writerow([chave, estado(chave), len(usos[chave]), contagens[chave],
                                 ", ".join(sorted(estados[chave])), ", ".join(sorted(usos[chave]))])


if __name__ == "__main__":
    destino = Path(tema.SAIDA)
    inventariar(destino, Path(tema.caminho("elements_oficial")), destino / "mapa_visual")
    print("Inventário em", destino / "mapa_visual")
