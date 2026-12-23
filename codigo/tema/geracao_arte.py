"""Geração da arte: provedores de imagem, prompts, prancha das versões e aprovação."""
import base64
import datetime
import json
import os
import re
import shutil
import sys
from pck import Pck, PckError, gravar_com_trocas, gravar_novo
import cores_cla as CC
import projeto as PJ
from PIL import Image, ImageDraw, ImageFilter
from tema_config import (
    APROVADA, ENV_KEYS, GERADA, PRANCHAS, SAIDA, SLOT, SLOTS, TEMA, abrir_imagem, aprovada, caminho, versoes,
)
from imagem import ajustar, conter_em, preparar_fonte, recortar_sujeito, reduzir_premultiplicado

# ================================================================ provedores de imagem

class ErroProvedor(Exception):
    pass


def chave(nome):
    return os.environ.get(ENV_KEYS[nome], "").strip()


def escolher_provedor():
    for nome in TEMA["provedor"]["prioridade"]:
        if chave(nome):
            return nome
    sys.exit("Nenhuma chave de API definida. No PowerShell (fora do Claude Code), rode:\n"
             '    setx OPENAI_API_KEY "sk-..."     (ou setx GEMINI_API_KEY "...")\n'
             "e abra o terminal de novo.")


def limpar_segredo(msg):
    for nome in ENV_KEYS:
        k = chave(nome)
        if k:
            msg = msg.replace(k, "***")
    return re.sub(r"(sk-[A-Za-z0-9_\-]{4})[A-Za-z0-9_\-]+", r"\1***", msg)


def gerar_openai(prompt, tamanho, referencia):
    try:
        from openai import OpenAI
    except ImportError:
        raise ErroProvedor("pacote 'openai' não instalado (python -m pip install openai)")
    cfg = TEMA["provedor"]["openai"]
    cliente = OpenAI(api_key=chave("openai"), timeout=600, max_retries=2)
    with open(referencia, "rb") as ref:
        r = cliente.images.edit(model=cfg["modelo"], image=[ref], prompt=prompt, size=tamanho,
                                quality=cfg.get("qualidade", "high"), n=1)
    return base64.b64decode(r.data[0].b64_json), cfg["modelo"]


def gerar_gemini(prompt, tamanho, referencia):
    import urllib.request
    cfg = TEMA["provedor"]["gemini"]
    w, h = (int(x) for x in tamanho.split("x"))
    proporcao = {(1536, 1024): "3:2", (1024, 1536): "2:3", (1024, 1024): "1:1"}.get((w, h), "1:1")
    with open(referencia, "rb") as f:
        ref_b64 = base64.b64encode(f.read()).decode()
    corpo = {
        "contents": [{"parts": [{"text": prompt},
                                {"inline_data": {"mime_type": "image/jpeg", "data": ref_b64}}]}],
        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": proporcao}},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['modelo']}:generateContent"
    req = urllib.request.Request(url, data=json.dumps(corpo).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": chave("gemini")})
    with urllib.request.urlopen(req, timeout=600) as resp:
        dados = json.load(resp)
    for cand in dados.get("candidates", []):
        for parte in cand.get("content", {}).get("parts", []):
            inline = parte.get("inline_data") or parte.get("inlineData")
            if inline:
                return base64.b64decode(inline["data"]), cfg["modelo"]
    raise ErroProvedor("resposta do Gemini sem imagem")


PROVEDORES = {"openai": gerar_openai, "gemini": gerar_gemini}


def montar_prompt(slot):
    base = TEMA["prompt_base_icone"] if slot.get("estilo") == "icone" else TEMA["prompt_base"]
    partes = [slot["prompt"]] if slot.get("fiel") else [base, slot["prompt"]]
    if slot["grupo"] == "carregamento":
        partes.append(TEMA["composicao_carregamento"])
    if slot.get("fundo") == "chroma":
        partes.append(TEMA["fundo_chroma"])
    if slot.get("titulo"):  # exceção pedida: só a palavra do título, grafia conferida na revisão
        partes.append(TEMA["restricoes_com_titulo"].format(titulo=slot["titulo"]))
    else:  # um slot pode ter restrições próprias (ex.: marcador_rainha, que precisa do dourado)
        partes.append(slot.get("restricoes") or TEMA["restricoes"])
    return "\n\n".join(partes)


def mesclar_regioes(caminho_origem, gerada, regioes, suavizar=24):
    """Mantém a arte de origem e usa a imagem gerada só dentro das regiões (elipses), com borda suave."""
    with open(caminho_origem, "rb") as f:
        origem = abrir_imagem(f.read()).convert("RGB")
    nova = gerada.convert("RGB").resize(origem.size, Image.LANCZOS)
    mascara = Image.new("L", origem.size, 0)
    d = ImageDraw.Draw(mascara)
    for caixa in regioes:
        d.ellipse(caixa, fill=255)
    return Image.composite(nova, origem, mascara.filter(ImageFilter.GaussianBlur(suavizar)))


def gerar_slot(slot, provedor, variante=None):
    """Gera uma versão do slot. variante = {"id", "prompt"} de slot["variantes"] (opções para escolha).
    Variante com "fiel" edita a imagem_ref; com "regioes", só essas áreas mudam."""
    prompt = montar_prompt({**slot, "prompt": variante["prompt"], "fiel": variante.get("fiel")} if variante else slot)
    v = (versoes(slot["id"]) or [0])[-1] + 1
    ref = os.path.join(PJ.CONTEUDO, variante["imagem_ref"]) if variante and variante.get("imagem_ref") else caminho("referencia")
    png, modelo = PROVEDORES[provedor](prompt, slot["tamanho_geracao"], ref)
    im = abrir_imagem(png)
    if variante and variante.get("regioes"):
        im = mesclar_regioes(ref, im, variante["regioes"])
    destino = os.path.join(GERADA, f"{slot['id']}_v{v}.png")
    im.save(destino)
    meta = {"slot": slot["id"], "versao": v, "variante": variante["id"] if variante else None,
            "provedor": provedor, "modelo": modelo,
            "tamanho": f"{im.width}x{im.height}", "prompt": prompt,
            "data": datetime.datetime.now().isoformat(timespec="seconds")}
    with open(destino[:-4] + ".json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return destino


def cmd_gerar_variantes(args):
    """Uma geração por variante de cada slot pedido (pranchas de opções)."""
    tarefas = []
    for x in args.slots:
        if x not in SLOT:
            sys.exit(f"Slot desconhecido: {x}")
        vs = SLOT[x].get("variantes") or []
        if not vs:
            sys.exit(f"O slot {x} não tem 'variantes' no slots.json")
        tarefas += [(SLOT[x], v) for v in vs if not args.so or v["id"] in args.so]
    if not tarefas:
        print("Nada a gerar.")
        return
    provedor = escolher_provedor()
    print(f"{len(tarefas)} gerações ({provedor}, modelo {TEMA['provedor'][provedor]['modelo']}): "
          + ", ".join(f"{s['id']}/{v['id']}" for s, v in tarefas))
    if len(tarefas) > TEMA["confirmar_acima_de"] and not args.sim:
        if input("Confirmar? [s/N] ").strip().lower() not in ("s", "sim", "y"):
            sys.exit("Cancelado.")
    ok, falhas = 0, []
    for s, v in tarefas:
        try:
            print(f"  gerando {s['id']} / {v['id']}...", flush=True)
            print(f"    -> {os.path.relpath(gerar_slot(s, provedor, v), PJ.RAIZ)}")
            ok += 1
        except Exception as ex:
            print(f"    FALHOU: {limpar_segredo(f'{type(ex).__name__}: {ex}')}")
            falhas.append(f"{s['id']}/{v['id']}")
    print(f"Geradas: {ok}. Falhas: {len(falhas)}" + (f" ({', '.join(falhas)})" if falhas else ""))


def cmd_gerar(args):
    if args.variantes:
        return cmd_gerar_variantes(args)
    if args.todos:
        alvo = [s for s in SLOTS if not aprovada(s["id"]) and "arte_de" not in s]
        if args.novos:
            alvo = [s for s in alvo if not versoes(s["id"])]
        if args.grupo:
            alvo = [s for s in alvo if s["grupo"] == args.grupo]
    else:
        faltam = [x for x in args.slots if x not in SLOT]
        if faltam:
            sys.exit(f"Slot(s) desconhecido(s): {', '.join(faltam)}")
        alvo = [SLOT[x] for x in args.slots]
    if not alvo:
        print("Nada a gerar.")
        return
    provedor = escolher_provedor()
    print(f"{len(alvo)} gerações ({provedor}, modelo {TEMA['provedor'][provedor]['modelo']}): "
          + ", ".join(s["id"] for s in alvo))
    if len(alvo) > TEMA["confirmar_acima_de"] and not args.sim:
        if input("Confirmar? [s/N] ").strip().lower() not in ("s", "sim", "y"):
            sys.exit("Cancelado.")
    ok, falhas = 0, []
    for s in alvo:
        try:
            print(f"  gerando {s['id']}...", flush=True)
            print(f"    -> {os.path.relpath(gerar_slot(s, provedor), PJ.RAIZ)}")
            ok += 1
        except Exception as ex:  # segue com os demais
            msg = limpar_segredo(f"{type(ex).__name__}: {ex}")
            print(f"    FALHOU: {msg}")
            falhas.append(s["id"])
    print(f"Geradas: {ok}. Falhas: {len(falhas)}" + (f" ({', '.join(falhas)})" if falhas else ""))


# ================================================================ prancha / aprovar

def rotulo(d, xy, texto, cor="white"):
    d.text(xy, texto, fill=cor, stroke_width=2, stroke_fill="black")


def render_real(slot, arte, base):
    """Imagem do slot no tamanho em que aparece no jogo (primeiro alvo; marcador_boss sobre o mapa M)."""
    if slot["id"] == "marcador_boss":
        px = TEMA["mapas"]["bosses"]["marcador_px"]
        suj = recortar_sujeito(preparar_fonte(arte, slot))
        mk = reduzir_premultiplicado(conter_em(suj, px * 4, px * 4), (px, px))
        fundo = abrir_imagem(base.read_name(r"surfaces\ingame\world.dds")).convert("RGBA").crop((380, 290, 460, 350))
        fundo.alpha_composite(mk, (40 - px // 2, 30 - px // 2))
        return fundo
    alvo = slot["alvos"][0]
    original = abrir_imagem(base.read_name(alvo["caminho"]))
    im = ajustar(arte, slot, alvo, original, base)
    if alvo.get("ajuste") == "quadros":
        im = im.crop((0, 0, alvo["largura"], alvo["largura"]))
    return im


def prancha_opcoes(slot_id):
    s = SLOT[slot_id]
    vs = versoes(slot_id)
    if not vs:
        sys.exit(f"Nenhuma versão gerada de {slot_id}.")
    ap_meta = os.path.join(APROVADA, slot_id + ".json")
    v_ap = json.load(open(ap_meta, encoding="utf-8"))["versao"] if os.path.isfile(ap_meta) else None
    with Pck(caminho("base_pck")) as base:
        cels = []
        for v in vs:
            arte = Image.open(os.path.join(GERADA, f"{slot_id}_v{v}.png"))
            arte.load()
            meta_p = os.path.join(GERADA, f"{slot_id}_v{v}.json")
            var = json.load(open(meta_p, encoding="utf-8")).get("variante") if os.path.isfile(meta_p) else None
            real = render_real(s, arte, base).convert("RGBA")
            z = max(1, min(6, 240 // max(real.width, real.height)))
            cels.append((v, var, real, real.resize((real.width * z, real.height * z), Image.NEAREST), arte))
    cw = max(c[3].width for c in cels) + max(c[2].width for c in cels) + 220
    ch = max(max(c[3].height for c in cels), 200) + 30
    folha = Image.new("RGBA", (cw, ch * len(cels)), (35, 35, 35, 255))
    d = ImageDraw.Draw(folha)
    for i, (v, var, real, amp, arte) in enumerate(cels):
        y = i * ch
        cor = "red" if v == v_ap else "white"
        rotulo(d, (6, y + 4), f"{slot_id} v{v}" + (f"  [{var}]" if var else "") + ("  [APROVADA]" if v == v_ap else ""), cor)
        mini = preparar_fonte(arte, s).convert("RGBA")
        mini.thumbnail((200, 200))
        folha.alpha_composite(mini, (6, y + 26))
        folha.alpha_composite(real, (214, y + 26))
        folha.alpha_composite(amp, (224 + real.width, y + 26))
    destino = os.path.join(PRANCHAS, f"prancha_{slot_id}.png")
    folha.convert("RGB").save(destino)
    print(f"Prancha de opções: {destino} (arte | tamanho real | ampliado)")


def cmd_prancha(args):
    if args.opcoes:
        return prancha_opcoes(args.opcoes)
    linhas = [(s, versoes(s["id"])) for s in SLOTS]
    linhas = [(s, vs) for s, vs in linhas if vs]
    if not linhas:
        sys.exit("Nenhuma arte gerada ainda.")
    tw, th, pad = 300, 200, 8
    cols = max(len(vs) for _, vs in linhas) + 1
    W = 180 + cols * (tw + pad)
    H = len(linhas) * (th + pad + 18) + pad
    folha = Image.new("RGB", (W, H), (22, 22, 22))
    d = ImageDraw.Draw(folha)
    xadrez = Image.new("RGB", (tw, th), (90, 90, 90))
    for i in range(0, tw, 16):
        for j in range(0, th, 16):
            if (i // 16 + j // 16) % 2:
                ImageDraw.Draw(xadrez).rectangle((i, j, i + 15, j + 15), fill=(140, 140, 140))
    for r, (s, vs) in enumerate(linhas):
        y = pad + r * (th + pad + 18)
        ap_meta = os.path.join(APROVADA, s["id"] + ".json")
        v_ap = json.load(open(ap_meta, encoding="utf-8"))["versao"] if os.path.isfile(ap_meta) else None
        rotulo(d, (8, y + th // 2), s["id"], "white")
        for c, v in enumerate(vs):
            x = 180 + c * (tw + pad)
            im = Image.open(os.path.join(GERADA, f"{s['id']}_v{v}.png"))
            im = preparar_fonte(im, s)
            im.thumbnail((tw, th))
            cel = xadrez.copy().convert("RGBA")
            cel.alpha_composite(im, ((tw - im.width) // 2, (th - im.height) // 2))
            folha.paste(cel.convert("RGB"), (x, y + 18))
            ok = v == v_ap
            rotulo(d, (x, y + 2), f"{s['id']}_v{v}" + ("  [APROVADA]" if ok else ""), "red" if ok else "white")
            if ok:
                d.rectangle((x - 3, y + 15, x + tw + 2, y + th + 20), outline=(230, 0, 0), width=3)
    os.makedirs(PRANCHAS, exist_ok=True)
    destino = os.path.join(PRANCHAS, "prancha.jpg")
    folha.save(destino, quality=88)
    print(f"Prancha: {destino}")


def cmd_aprovar(args):
    if args.slot not in SLOT:
        sys.exit(f"Slot desconhecido: {args.slot}")
    src = os.path.join(GERADA, f"{args.slot}_v{args.versao}.png")
    if not os.path.isfile(src):
        sys.exit(f"Versão não encontrada: {src}")
    shutil.copy2(src, os.path.join(APROVADA, args.slot + ".png"))
    meta_src = src[:-4] + ".json"
    meta = json.load(open(meta_src, encoding="utf-8")) if os.path.isfile(meta_src) else {}
    meta.update({"versao": args.versao, "aprovada_em": datetime.datetime.now().isoformat(timespec="seconds")})
    with open(os.path.join(APROVADA, args.slot + ".json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"Aprovado: {args.slot} v{args.versao}")


# ================================================================ cores do clã (v1.2.1)

PASTA_ORIGENS_CORES = os.path.join(SAIDA, "cores_cla_origens")


def cmd_cores_prancha(args):
    """Antes e depois das peças de cores_cla, a partir das origens guardadas pela última montagem e dos
    parâmetros atuais do tema.json (ajustar parâmetros não pede montagem nova). Telas de entrada à parte."""
    cfg = TEMA.get("cores_cla")
    if not cfg:
        sys.exit("tema.json não tem cores_cla.")
    try:
        origens = CC.Origens(PASTA_ORIGENS_CORES)
    except CC.CoresErro as ex:
        sys.exit(str(ex))
    faltam = [p["caminho"] for p in cfg["pecas"] if origens.find(p["caminho"]) is None]
    if faltam:
        print(f"  aviso: {len(faltam)} peça(s) sem origem na última montagem (rode o empacotar): {', '.join(faltam[:5])}")
    os.makedirs(SAIDA, exist_ok=True)
    grupos_jogo = [g for g in cfg["alvo"] if g != "entrada"]
    for nome, grupos, titulo in (("prancha_cores_cla.png", grupos_jogo, "Cores do clã — dentro do jogo (antes | depois)"),
                                 ("prancha_cores_cla_login.png", ["entrada"], "Cores do clã — login e seleção (antes | depois)")):
        destino = os.path.join(SAIDA, nome)
        n = CC.prancha(origens, cfg, destino, grupos, titulo)
        print(f"Prancha: {destino} ({n} peça(s); * = ainda não aprovada)")


def cmd_cores_aprovar(args):
    """Grava em tema.json -> cores_cla.aprovadas a impressão digital (origem da última montagem + parâmetros)."""
    p = os.path.join(PJ.RECEITAS, "tema.json")
    with open(p, encoding="utf-8") as f:
        bruto = json.load(f)
    cfg = bruto.get("cores_cla")
    if not cfg:
        sys.exit("tema.json não tem cores_cla.")
    try:
        origens = CC.Origens(PASTA_ORIGENS_CORES)
    except CC.CoresErro as ex:
        sys.exit(str(ex))
    caminhos = None
    if args.grupo:
        caminhos = [x["caminho"] for x in cfg["pecas"] if x.get("grupo", "detalhes") in args.grupo]
        if cfg.get("textos_alvo", "detalhes") in args.grupo:
            caminhos.append(CC.CHAVE_TEXTOS)
    elif args.caminho:
        caminhos = args.caminho
    elif not args.todas:
        sys.exit("Diga o que aprovar: --todas, --grupo <grupo> ou --caminho <caminho>.")
    faltam = [x["caminho"] for x in cfg["pecas"] if origens.find(x["caminho"]) is None
              and (caminhos is None or x["caminho"] in caminhos)]
    if faltam:
        sys.exit(f"{len(faltam)} peça(s) sem origem na última montagem; rode o empacotar antes: {', '.join(faltam[:5])}")
    try:
        n = CC.aprovar(origens, cfg, caminhos)
    except CC.CoresErro as ex:
        sys.exit(str(ex))
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(bruto, ensure_ascii=False, indent=2) + "\n")
    TEMA["cores_cla"]["aprovadas"] = cfg["aprovadas"]
    print(f"Aprovadas: {n} entrada(s) de cores_cla. Rode o empacotar para elas entrarem no pacote.")
