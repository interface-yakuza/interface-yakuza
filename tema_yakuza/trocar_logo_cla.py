"""Troca o logo de um clã no cliente local (surfaces.pck) do The Classic PW 1.2.6.

Fica em yakuza-pw\\tema_yakuza\\ (junto com o tema Yakuza). A pasta logo\\ ao lado tem só o
logo 24_oni. O tema NÃO roda este script por padrão: use --logo-cla em instalar/restaurar/sincronizar.

Uso:
    python trocar_logo_cla.py                 (aplica LOGO da configuração; se None, mostra o menu)
    python trocar_logo_cla.py 5               (logo 05_... da pasta logo\\)
    python trocar_logo_cla.py IMAGEM [--cla 513] [--servidor 1] [--manter-fundo] [--sem-realce] [--jogo PASTA]
    python trocar_logo_cla.py --listar
    python trocar_logo_cla.py --restaurar [--jogo PASTA]

Imagens de exatamente 16x16 são usadas como estão (pixel art pronta). Nas demais:
  1. Remove o fundo (transparência real ou fundo claro/xadrez "embutido" em JPEG).
  2. Recorta, centraliza e reduz para 16x16 sem misturar o fundo nas bordas.
  3. Salva <imagem>_16x16.png e <cla>.bmp (32 bits com alpha) ao lado da imagem.
  4. Faz backup do surfaces.pck original (surfaces.pck.bak) e grava o ícone em
     todas as listas iconlist_guild que contêm "<servidor>_<cla>.dds".

A alteração é apenas local: os outros jogadores continuam vendo o logo oficial.
Requer: pip install pillow numpy
"""
import argparse
import json
import os
import shutil
import struct
import sys
import zlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402

try:
    import numpy as np
    from PIL import Image, ImageEnhance, ImageFilter
except ImportError:
    sys.exit("Faltam dependências. Rode: python -m pip install pillow numpy")

# ================================================================ CONFIGURAÇÃO
# Número do logo da pasta logo\ a aplicar quando o script roda sem argumentos
# (ex.: LOGO = 7 usa 07_cabeca_sombra.png). LOGO = None mostra o menu.
LOGO = 24        # 24_oni (única imagem mantida em tema_yakuza\logo\)
CLA = 513        # ID do clã (513 = TRIBO)
SERVIDOR = 1     # ID do servidor no nome do ícone
GAME_DIR = r"C:\The Classic Games - Interface\The Classic PW 1.2.6"
# ==============================================================================

LOGO_DIR = PJ.LOGO
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
PCK = BAK = STATE = None  # definidos em set_game_dir()


def set_game_dir(game_dir):
    global PCK, BAK, STATE
    PCK = os.path.join(game_dir, "surfaces.pck")
    BAK = PCK + ".bak"
    STATE = PCK + ".logo.json"  # tamanho/data do pck que este script gravou
    if not os.path.isfile(PCK):
        sys.exit(f"surfaces.pck não encontrado em: {game_dir}")

K1, K2 = 0xA8937462, 0x59374231
GUARD1, GUARD2 = 0xFDFDFEEE, 0xF00DBEEF
ENTRY_SIZE = 0x114  # nome[260] + offset + tamanho + tamanho comprimido + reservado
SEP = "\\"


# ---------------------------------------------------------------- imagem

def remove_background(img, keep_bg):
    rgba = img.convert("RGBA")
    if keep_bg:
        return rgba
    px = np.asarray(rgba).astype(int)
    if (px[..., 3] < 250).any():  # já tem transparência de verdade
        return rgba
    rgb = px[..., :3]
    sat = rgb.max(2) - rgb.min(2)
    bg = (sat < 28) & (rgb.min(2) > 150)  # branco/cinza claro (inclui xadrez)
    mask = Image.fromarray(((~bg) * 255).astype("uint8")).filter(ImageFilter.MedianFilter(5))
    alpha = (np.asarray(mask) > 127) * 255
    return Image.fromarray(np.dstack([rgb, alpha]).astype("uint8"), "RGBA")


def make_icon(path, keep_bg=False, enhance=True, size=16):
    src = Image.open(path)
    if src.size == (size, size):  # já é um ícone pronto (pixel art): usa como está
        return src.convert("RGBA")
    img = remove_background(src, keep_bg)
    bbox = img.getchannel("A").point(lambda a: 255 if a > 127 else 0).getbbox()
    if not bbox:
        sys.exit("Não sobrou nada da imagem depois de remover o fundo. Tente --manter-fundo.")
    img = img.crop(bbox)
    side = max(img.size)
    square = Image.new("RGBA", (side, side))
    square.paste(img, ((side - img.width) // 2, (side - img.height) // 2))

    # redução com alpha pré-multiplicado: o fundo não "vaza" para as bordas
    p = np.asarray(square).astype(float)
    a = p[..., 3:] / 255
    pre = Image.fromarray(np.dstack([p[..., :3] * a, p[..., 3:]]).astype("uint8"), "RGBA")
    r = np.asarray(pre.resize((size, size), Image.BOX)).astype(float)
    A = r[..., 3:] / 255
    rgb = np.where(A > 0, r[..., :3] / np.maximum(A, 1e-6), 0)
    alpha = np.where(r[..., 3] >= 110, 255, 0)  # borda nítida, sem semitransparência

    small = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8"))
    if enhance:
        small = ImageEnhance.Contrast(small).enhance(1.25)
        small = ImageEnhance.Color(small).enhance(1.3)
        small = ImageEnhance.Brightness(small).enhance(1.15)
    out = np.dstack([np.asarray(small), alpha]).astype("uint8")
    out[alpha == 0, :3] = 0
    return Image.fromarray(out, "RGBA")


def save_bmp32(img, path):
    """BMP 32 bits (BITMAPV4HEADER) com canal alpha."""
    w, h = img.size
    px = b"".join(img.crop((0, y, w, y + 1)).tobytes("raw", "BGRA") for y in range(h - 1, -1, -1))
    info = struct.pack("<IiiHHIIiiII", 108, w, h, 1, 32, 3, len(px), 2835, 2835, 0, 0)
    info += struct.pack("<IIII", 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
    info += b"BGRs" + b"\0" * 48
    head = b"BM" + struct.pack("<IHHI", 14 + len(info) + len(px), 0, 0, 14 + len(info))
    with open(path, "wb") as f:
        f.write(head + info + px)


# ---------------------------------------------------------------- pck

class Pck:
    def __init__(self, path, mode="rb"):
        self.f = open(path, mode)
        f = self.f
        f.seek(0, 2)
        size = f.tell()
        f.seek(size - 8)
        self.count, self.version = struct.unpack("<II", f.read(8))
        self.footer_pos = size - 8 - 4 - 252 - 8 - 8
        f.seek(self.footer_pos)
        guard, _ver, off = struct.unpack("<III", f.read(12))
        if guard != GUARD1:
            sys.exit("Formato de surfaces.pck não reconhecido (assinatura diferente).")
        f.seek(self.footer_pos)
        self.footer = bytearray(f.read())
        if struct.unpack("<I", self.footer[-12:-8])[0] != GUARD2:
            sys.exit("Formato de surfaces.pck não reconhecido (rodapé diferente).")
        self.table_pos = off ^ K1
        f.seek(self.table_pos)
        self.entries = []
        for _ in range(self.count):
            n = struct.unpack("<II", f.read(8))[0] ^ K1
            raw = f.read(n)
            self.entries.append(bytearray(raw if n >= ENTRY_SIZE else zlib.decompress(raw)))
        if f.tell() != self.footer_pos:
            sys.exit("Tabela de arquivos do surfaces.pck inconsistente; nada foi alterado.")

    @staticmethod
    def name(entry):
        return entry[:260].split(b"\0")[0].decode("gbk", "replace").lower()

    def read(self, entry):
        off, length, clen = struct.unpack("<III", entry[260:272])
        self.f.seek(off)
        data = self.f.read(clen)
        return zlib.decompress(data) if clen < length else data

    def find(self, name):
        return next((e for e in self.entries if self.name(e) == name), None)

    def replace_files(self, new_files):
        """Grava os novos dados no lugar da tabela antiga e reescreve tabela + rodapé."""
        f = self.f
        f.seek(self.table_pos)
        pos = self.table_pos
        for entry in self.entries:
            data = new_files.get(self.name(entry))
            if data is None:
                continue
            comp = zlib.compress(data, 9)
            f.write(comp)
            entry[260:272] = struct.pack("<III", pos, len(data), len(comp))
            pos += len(comp)
        new_table = pos
        for entry in self.entries:
            comp = zlib.compress(bytes(entry))
            if len(comp) >= ENTRY_SIZE:
                comp = bytes(entry)
            n = len(comp)
            f.write(struct.pack("<II", n ^ K1, n ^ K1 ^ K2))
            f.write(comp)
        footer = bytearray(self.footer)
        struct.pack_into("<I", footer, 8, new_table ^ K1)
        f.write(footer)
        f.truncate()
        end = f.tell()
        f.seek(4)
        f.write(struct.pack("<I", end))  # cabeçalho guarda o tamanho do arquivo
        f.flush()

    def close(self):
        self.f.close()


def icon_targets(pck, icon_name):
    """[(dds, [índices], colunas, tamanho do ícone)] de cada iconlist_guild que contém o clã."""
    targets = []
    for entry in pck.entries:
        txt = pck.name(entry)
        if not (txt.endswith(".txt") and "iconlist_guild" in txt.split(SEP)[-1]):
            continue
        lines = pck.read(entry).decode("gbk", "replace").splitlines()
        iw, ih, _rows, cols = (int(x) for x in lines[:4])
        idx = [i - 4 for i, line in enumerate(lines) if line.strip().lower() == icon_name]
        dds = txt[:-4] + ".dds"
        if idx and pck.find(dds) is not None:
            targets.append((dds, idx, cols, (iw, ih)))
    return targets


def patch_dds(data, indices, cols, icon):
    h, w = struct.unpack("<II", data[12:20])
    if struct.unpack("<I", data[88:92])[0] != 32:
        return None  # só atlas A8R8G8B8 descomprimido
    atlas = Image.frombuffer("RGBA", (w, h), data[128:128 + w * h * 4], "raw", "BGRA", 0, 1).copy()
    for i in indices:
        atlas.paste(icon, ((i % cols) * icon.width, (i // cols) * icon.height))
    return data[:128] + atlas.tobytes("raw", "BGRA") + data[128 + w * h * 4:]


# ---------------------------------------------------------------- logos prontos

def logo_files():
    """Imagens da pasta logo\\ (as prévias geradas pelo script ficam de fora)."""
    if not os.path.isdir(LOGO_DIR):
        return []
    def is_logo(n):
        low = n.lower()
        stem = os.path.splitext(low)[0]
        return (low.endswith(IMAGE_EXTS) and low != "previa.png"
                and not low.endswith("_preview.png") and not stem.isdigit())  # 513.bmp etc.
    return sorted(n for n in os.listdir(LOGO_DIR) if is_logo(n))


def list_logos():
    files = logo_files()
    if not files:
        print(f"Nenhum logo em {LOGO_DIR}")
    for n in files:
        print("  " + os.path.splitext(n)[0])
    return files


def resolve_image(arg):
    """Aceita um caminho, um número ("5" -> 05_*.png) ou parte do nome de um logo da pasta logo\\."""
    if os.path.isfile(arg):
        return arg
    files = logo_files()
    if arg.isdigit():
        hits = [n for n in files if n.split("_")[0].isdigit() and int(n.split("_")[0]) == int(arg)]
    else:
        hits = [n for n in files if arg.lower() in n.lower()]
    if len(hits) > 1:  # mesmo logo em mais de um arquivo: prefere o ícone 16x16
        hits = ([n for n in hits if n.lower().endswith("_16x16.png")]
                or [n for n in hits if n.lower().endswith(".png")] or hits)
    if len(hits) != 1:
        list_logos()
        sys.exit(f"'{arg}' não corresponde a um único logo da lista acima.")
    return os.path.join(LOGO_DIR, hits[0])


def choose_from_menu():
    files = list_logos()
    if not files:
        sys.exit("Informe o caminho de uma imagem.")
    print(f"(prévia de todos: {os.path.join(LOGO_DIR, 'previa.png')})")
    return resolve_image(input("Número ou nome do logo: ").strip())


# ---------------------------------------------------------------- fluxo

def pck_stamp():
    st = os.stat(PCK)
    return {"size": st.st_size, "mtime": st.st_mtime}


def ensure_backup():
    """Mantém em .bak o surfaces.pck original. Se o jogo foi atualizado depois da
    última troca (o pck não é mais o que este script gravou), o backup é renovado."""
    written = None
    if os.path.exists(STATE):
        with open(STATE) as f:
            written = json.load(f)
    if not os.path.exists(BAK):
        print("Criando backup: surfaces.pck.bak")
        shutil.copy2(PCK, BAK)
    elif written is not None and written != pck_stamp():
        print("surfaces.pck mudou desde a última troca (atualização?). Renovando o backup.")
        shutil.copy2(PCK, BAK)


def gravar_logo_em_pck(pck_path, icon, icon_name):
    """Grava o ícone em todas as posições de icon_name das listas iconlist_guild do .pck indicado,
    sem backup, e confere o resultado. Usado pelo uso direto (apply_icon) e pelo tema Yakuza
    (publicar --logo-cla). Devolve a quantidade de listas alteradas."""
    pck = Pck(pck_path, "r+b")
    try:
        targets = icon_targets(pck, icon_name)
        if not targets:
            sys.exit(f"'{icon_name}' não está em nenhuma lista de ícones do surfaces.pck. Confira o ID.")
        new_files = {}
        for dds, idx, cols, size in targets:
            if size != icon.size:
                print(f"  ignorado {dds}: ícones de {size[0]}x{size[1]}")
                continue
            patched = patch_dds(pck.read(pck.find(dds)), idx, cols, icon)
            if patched is None:
                print(f"  ignorado {dds}: formato de textura não suportado")
                continue
            new_files[dds] = patched
            print(f"  {dds}: {len(idx)} posição(ões)")
        if not new_files:
            sys.exit("Nenhuma lista de ícones pôde ser alterada.")
        pck.replace_files(new_files)
    finally:
        pck.close()

    # conferência: o pacote abre e todas as posições têm exatamente o ícone novo
    check = Pck(pck_path)
    try:
        expected = icon.tobytes()
        for dds, idx, cols, _ in icon_targets(check, icon_name):
            if dds not in new_files:
                continue
            data = check.read(check.find(dds))
            h, w = struct.unpack("<II", data[12:20])
            atlas = Image.frombuffer("RGBA", (w, h), data[128:128 + w * h * 4], "raw", "BGRA", 0, 1)
            for i in idx:
                x, y = (i % cols) * icon.width, (i // cols) * icon.height
                if atlas.crop((x, y, x + icon.width, y + icon.height)).tobytes() != expected:
                    raise RuntimeError("Conferência do logo falhou.")
    finally:
        check.close()
    return len(new_files)


def apply_icon(icon, icon_name):
    ensure_backup()
    tmp = PCK + ".tmp"
    shutil.copy2(BAK, tmp)
    try:
        gravar_logo_em_pck(tmp, icon, icon_name)
    except (RuntimeError, SystemExit):
        os.remove(tmp)
        sys.exit("Conferência falhou; surfaces.pck não foi alterado.")

    try:
        os.replace(tmp, PCK)
    except PermissionError:  # pck aberto pelo jogo: sobrescreve o conteúdo
        shutil.copyfile(tmp, PCK)
        os.remove(tmp)
    with open(STATE, "w") as f:
        json.dump(pck_stamp(), f)


def main():
    ap = argparse.ArgumentParser(description="Troca o logo de um clã no surfaces.pck local.")
    ap.add_argument("imagem", nargs="?",
                    help="caminho da imagem, ou número/nome de um logo da pasta logo\\ (vazio = menu)")
    ap.add_argument("--listar", action="store_true", help="lista os logos da pasta logo\\")
    ap.add_argument("--cla", type=int, default=CLA, help=f"ID do clã (padrão: {CLA})")
    ap.add_argument("--servidor", type=int, default=SERVIDOR,
                    help=f"ID do servidor no nome do ícone (padrão: {SERVIDOR})")
    ap.add_argument("--manter-fundo", action="store_true", help="não remover o fundo da imagem")
    ap.add_argument("--sem-realce", action="store_true", help="não reforçar contraste/cor")
    ap.add_argument("--restaurar", action="store_true", help="volta o surfaces.pck original do backup")
    ap.add_argument("--jogo", default=GAME_DIR, help=f"pasta do PW (padrão: {GAME_DIR})")
    args = ap.parse_args()
    set_game_dir(args.jogo)

    if args.restaurar:
        if not os.path.exists(BAK):
            sys.exit("Não há surfaces.pck.bak para restaurar.")
        shutil.copy2(BAK, PCK)
        if os.path.exists(STATE):
            os.remove(STATE)
        print("surfaces.pck original restaurado.")
        return

    if args.listar:
        list_logos()
        return

    if args.imagem:
        image = resolve_image(args.imagem)
    elif LOGO is not None:
        image = resolve_image(str(LOGO))
    else:
        image = choose_from_menu()
    print(f"Logo: {image}")
    with Image.open(image) as src:
        ready = src.size == (16, 16)
    icon = make_icon(image, args.manter_fundo, not args.sem_realce)
    if not ready:  # imagem tratada: salva o resultado ao lado dela
        base = os.path.splitext(os.path.abspath(image))[0]
        folder = os.path.dirname(base)
        icon.save(base + "_16x16.png")
        save_bmp32(icon, os.path.join(folder, f"{args.cla}.bmp"))
        icon.resize((128, 128), Image.NEAREST).save(base + "_preview.png")
        print(f"Ícone salvo: {base}_16x16.png, {args.cla}.bmp e {os.path.basename(base)}_preview.png")

    icon_name = f"{args.servidor}_{args.cla}.dds"
    print(f"Gravando {icon_name} no surfaces.pck...")
    apply_icon(icon, icon_name)
    print("Pronto! Abra o jogo para ver o logo novo.")


if __name__ == "__main__":
    main()
