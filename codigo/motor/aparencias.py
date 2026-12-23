"""Aparências salvas do personagem (Yokebones): listar, exportar e importar.

As aparências ficam em <jogo>\\userdata\\character\\customize\\<classe><sexo>\\<nome>.ini. O conteúdo não diz a classe:
ela vem só da pasta (1º dígito: classe; 2º: sexo, 0 masculino e 1 feminino). O arquivo exportado (.yokebone) é um
JSON {"formato": 1, "nome", "classe", "sexo", "ini"}, sem nenhum dado do jogador ou do PC.

A lista de seções e chaves vem das aparências reais do 1.2.6, 1.4.4 e 1.8.7 (decisão de projeto,
decisão 7). Só biblioteca padrão.
"""
from _base import nome_reservado
import datetime
import json
import os
import re

from _base import ErroMotor
import estado as E
import precondicoes as P

FORMATO = 1
EXTENSAO = ".yokebone"
MAX_BYTES = 4096
MAX_NOME = 60
SUBPASTA = os.path.join("userdata", "character", "customize")

# Pasta 1º dígito → classe (ordem de classes do PW). As classes 2 e 5 não existem na 1.2.6.
CLASSES = {0: "Guerreiro", 1: "Mago", 2: "Espiritualista", 3: "Feiticeira", 4: "Bárbaro", 5: "Assassino",
           6: "Arqueiro", 7: "Sacerdote"}
SEXOS = {0: "masculino", 1: "feminino"}
# Classe e sexo que existem na 1.2.6 (a Feiticeira é só feminina e o Bárbaro só masculino).
PASTAS_1_2_6 = ("00", "01", "10", "11", "31", "40", "60", "61", "70", "71")

# Grafia exata do jogo (inclusive offseteyeZ e offsetMOuthZ).
_OLHO = "scaleEyeH scaleEyeV rotateEye offsetEyeH offsetEyeV offseteyeZ scaleEyeBall".split()
_SOBRANCELHA = "scaleBrowH scaleBrowV rotateBrow offsetBrowH offsetBrowV offsetBrowZ".split()
CHAVES = (
    ("3Parts", "scaleUp scaleMiddle scaleDown".split()),
    ("BlendFace", "idFaceShape1 idFaceShape2 blendFaceShape".split()),
    ("Face", "scaleFaceH scaleFaceV idFaceTex".split()),
    ("Faling", "idFalingSkin idFalingTex".split()),
    ("Forehead", "offsetForeheadH offsetForeheadV offsetForeheadZ rotateForehead scaleForehead".split()),
    ("YokeBone", "offsetYokeBoneH offsetYokeBoneV offsetYokeBoneZ rotateYokeBone scaleYokeBone".split()),
    ("Cheek", "offsetCheekH offsetCheekV offsetCheekZ scaleCheek".split()),
    ("Chain", "offsetChainV offsetChainZ rotateChain scaleChainH".split()),
    ("Jaw", "offsetJawH offsetJawV offsetJawZ scaleJawSpecial scaleJawH scaleJawV".split()),
    ("Eye", "idThirdEye idEyeBaseTex idEyeHighTex idEyeBallTex idEyeShape".split() + _OLHO + [k + "2" for k in _OLHO]),
    ("Brow", "idBrowTex idBrowShape".split() + _SOBRANCELHA + [k + "2" for k in _SOBRANCELHA]),
    ("Nose", "idNoseTex idNoseTipShape scaleNoseTipH scaleNoseTipV scaleNoseTipZ offsetNoseTipV idNoseBridgeShape "
             "scaleBridgeTipH offsetBridgeTipZ".split()),
    ("Mouth", "idMouthUpLipLine idMouthMidLipLine idMouthDownLipLine thickUpLip thickDownLip scaleMouthH offsetMouthV "
              "offsetMOuthZ idMouthTex offsetCornerOfMouthSpecial scaleMouthH2 offsetCornerOfMouthSpecial2".split()),
    ("Ear", "idEarShape scaleEar offsetEarV".split()),
    ("Hair", "idHairModel idHairTex".split()),
    ("Moustache", "idMoustacheTex idMoustacheSkin idGoateeTex".split()),
    ("Color", "colorHair colorFace colorEye colorBrow colorMouth colorEyeBall colorMoustache".split()),
    ("Body", "bodyID colorBody headScale upScale waistScale armWidth legWidth breastScale".split()),
)
OPCIONAIS = {("Eye", "idThirdEye")}  # as aparências do 1.4.4 não têm
_INT32 = (-2**31, 2**31 - 1)
_PROIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVADOS = {"CON", "PRN", "AUX", "NUL"} | {f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)}


def _invalida(motivo):
    return ErroMotor("aparencia_invalida", "Este arquivo não é uma aparência válida: " + motivo + ".")


def descrever(pasta):
    """{pasta, classe, sexo, nome_classe, nome_sexo, existe_1_2_6} de uma pasta como '31'."""
    if not re.fullmatch(r"[0-7][01]", pasta or ""):
        raise ErroMotor("pasta_aparencia", f"Classe e sexo desconhecidos: {pasta!r}.")
    c, s = int(pasta[0]), int(pasta[1])
    return {"pasta": pasta, "classe": c, "sexo": s, "nome_classe": CLASSES[c], "nome_sexo": SEXOS[s],
            "existe_1_2_6": pasta in PASTAS_1_2_6}


def validar(dados):
    """Texto da aparência (CRLF) se os bytes forem uma aparência válida; senão, ErroMotor com o motivo."""
    if isinstance(dados, str):
        dados = dados.encode("utf-8")
    if not dados.strip():
        raise _invalida("está vazio")
    if len(dados) > MAX_BYTES:
        raise _invalida(f"é grande demais ({len(dados)} bytes; uma aparência tem cerca de 2,4 KB)")
    try:
        txt = dados.decode("ascii")
    except UnicodeDecodeError:
        raise _invalida("tem caracteres que uma aparência não tem") from None
    esperado = dict((s, set(ks)) for s, ks in CHAVES)
    vistos, cur = {}, None
    for n, linha in enumerate(txt.splitlines(), 1):
        s = linha.strip()
        if not s:
            continue
        m = re.fullmatch(r"\[([^\]]+)\]", s)
        if m:
            cur = m.group(1)
            if cur not in esperado:
                raise _invalida(f"a seção [{cur}] (linha {n}) não existe nas aparências do jogo")
            if cur in vistos:
                raise _invalida(f"a seção [{cur}] aparece duas vezes")
            vistos[cur] = set()
            continue
        m = re.fullmatch(r"([A-Za-z0-9]+)\s*=\s*(-?\d{1,11})", s)
        if not m:
            raise _invalida(f"a linha {n} não é do tipo chave = número")
        if cur is None:
            raise _invalida(f"a linha {n} vem antes de qualquer seção")
        k, v = m.group(1), int(m.group(2))
        if k not in esperado[cur]:
            raise _invalida(f"a chave {k} não existe na seção [{cur}]")
        if k in vistos[cur]:
            raise _invalida(f"a chave {k} aparece duas vezes na seção [{cur}]")
        if not _INT32[0] <= v <= _INT32[1]:
            raise _invalida(f"o valor de {k} está fora do intervalo")
        vistos[cur].add(k)
    faltam = [f"[{s}] {k}" for s, ks in CHAVES for k in ks
              if (s, k) not in OPCIONAIS and k not in vistos.get(s, ())]
    if faltam:
        raise _invalida("faltam " + (", ".join(faltam[:3]) + (f" e mais {len(faltam) - 3}" if len(faltam) > 3 else "")))
    return "\r\n".join(txt.splitlines()).rstrip("\r\n") + "\r\n"


def limpar_nome(nome):
    """Nome de arquivo seguro (sem .ini) ou ErroMotor."""
    n = _PROIBIDOS.sub("", (nome or "").strip())
    if n.lower().endswith(".ini"):
        n = n[:-4]
    n = n.strip(" .")[:MAX_NOME].strip(" .")
    if not n or n.upper().split(".")[0] in _RESERVADOS or nome_reservado(n) or n.lower() == "dir":
        raise ErroMotor("nome_invalido", "Escolha outro nome para a aparência.")
    return n


def _pasta_jogo(jogo, pasta=None):
    base = os.path.join(jogo, SUBPASTA)
    return base if pasta is None else os.path.join(base, pasta)


def listar(jogo):
    """Aparências da pasta do jogo: [{pasta, classe, sexo, nome_classe, nome_sexo, nome, data, valida}]."""
    base = _pasta_jogo(jogo)
    r = []
    if not os.path.isdir(base):
        return r
    for pasta in sorted(os.listdir(base)):
        if not re.fullmatch(r"[0-7][01]", pasta) or not os.path.isdir(os.path.join(base, pasta)):
            continue
        for arq in sorted(os.listdir(os.path.join(base, pasta)), key=str.lower):
            p = os.path.join(base, pasta, arq)
            if not arq.lower().endswith(".ini") or not os.path.isfile(p):
                continue
            try:
                with open(p, "rb") as f:
                    validar(f.read(MAX_BYTES + 1))
                valida = True
            except (ErroMotor, OSError):
                valida = False
            data = datetime.datetime.fromtimestamp(os.path.getmtime(p)).isoformat(timespec="seconds")
            r.append(dict(descrever(pasta), nome=arq[:-4], data=data, valida=valida))
    return r


def exportar(jogo, pasta, nome, destino):
    """Grava <destino> com a aparência; nunca altera a pasta do jogo.

    Destino terminado em .ini: o .ini puro, como os sites de Yokebones compartilham (serve em qualquer lugar, mas não
    leva a classe). Senão, .yokebone (leva a classe e o sexo; só o Configurador Yakuza abre). Uma pasta vira
    <pasta>\\<nome>.yokebone."""
    d = descrever(pasta)
    origem = os.path.join(_pasta_jogo(jogo, pasta), nome + ".ini")
    if not os.path.isfile(origem):
        raise ErroMotor("aparencia_ausente", f"Não encontrei a aparência {nome} ({d['nome_classe']} {d['nome_sexo']}).")
    with open(origem, "rb") as f:
        ini = validar(f.read(MAX_BYTES + 1))
    if os.path.isdir(destino):
        destino = os.path.join(destino, limpar_nome(nome) + EXTENSAO)
    if P._dentro(destino, jogo):
        raise ErroMotor("destino_invalido", "Escolha uma pasta fora da pasta do jogo para o arquivo exportado.")
    if destino.lower().endswith(".ini"):
        E.gravar_arquivo(os.path.abspath(destino), ini.encode("ascii"))
        return {"arquivo": os.path.abspath(destino), "formato": "ini"}
    dados = {"formato": FORMATO, "nome": nome, "classe": d["classe"], "sexo": d["sexo"], "ini": ini}
    E.gravar_arquivo(os.path.abspath(destino), (json.dumps(dados, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return {"arquivo": os.path.abspath(destino), "formato": "yokebone"}


def ler(caminho):
    """{nome, pasta (ou None num .ini solto), ini} de um .yokebone ou de um .ini."""
    try:
        with open(caminho, "rb") as f:
            bruto = f.read(MAX_BYTES * 4 + 1)
    except OSError as ex:
        raise ErroMotor("arquivo_ilegivel", f"Não consegui abrir o arquivo ({ex.strerror or ex}).") from None
    base = os.path.splitext(os.path.basename(caminho))[0]
    if not caminho.lower().endswith(EXTENSAO):
        return {"nome": base, "pasta": None, "ini": validar(bruto)}
    try:
        j = json.loads(bruto.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise _invalida("o arquivo exportado está danificado") from None
    if not isinstance(j, dict) or j.get("formato") != FORMATO:
        raise _invalida("o arquivo exportado é de um formato desconhecido")
    c, s = j.get("classe"), j.get("sexo")
    if type(c) is not int or type(s) is not int or c not in CLASSES or s not in SEXOS:
        raise _invalida("a classe ou o sexo do arquivo exportado não existem")
    if not isinstance(j.get("ini"), str):
        raise _invalida("o arquivo exportado não traz a aparência")
    nome = j.get("nome") if isinstance(j.get("nome"), str) else base
    return {"nome": nome, "pasta": f"{c}{s}", "ini": validar(j["ini"])}


def nome_livre(jogo, pasta, nome):
    """Primeiro 'nome', 'nome 2', 'nome 3'... que não existe na pasta."""
    alvo, n, i = _pasta_jogo(jogo, pasta), nome, 2
    while os.path.exists(os.path.join(alvo, n + ".ini")):
        n = f"{nome[:MAX_NOME - len(str(i)) - 1]} {i}"
        i += 1
    return n


def _guardar(jogo, pasta, nome, arquivo, raiz=None):
    """Copia <arquivo> para <raiz>\\jogos\\<id>\\aparencias_anteriores\\<pasta>\\<nome> <carimbo>.ini; devolve o caminho."""
    guarda = os.path.join(raiz or E.raiz_padrao(), "jogos", E.id_jogo(jogo), "aparencias_anteriores", pasta)
    os.makedirs(guarda, exist_ok=True)
    carimbo = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    with open(arquivo, "rb") as f:
        antes = f.read()
    copia = os.path.join(guarda, f"{nome} {carimbo}.ini")
    E.gravar_arquivo(copia, antes)
    with open(copia, "rb") as f:
        if f.read() != antes:
            raise ErroMotor("gravacao_falhou", "Não consegui guardar a cópia da aparência. Nada foi excluído.")
    return copia


def excluir(jogo, pasta, nome, raiz=None, lista=None):
    """Tira <nome>.ini da pasta do jogo, guardando antes uma cópia em aparencias_anteriores (nunca apaga de vez)."""
    if P.jogo_aberto(jogo, lista):
        raise ErroMotor("jogo_aberto", "Feche o jogo antes de excluir uma aparência.")
    d = descrever(pasta)
    final = os.path.join(_pasta_jogo(jogo, pasta), nome + ".ini")
    if not nome or nome.strip(" .") == "" or any(c in nome for c in ("\\", "/", ":")) or not os.path.isfile(final):
        raise ErroMotor("aparencia_ausente", f"Não encontrei a aparência {nome} ({d['nome_classe']} {d['nome_sexo']}).")
    copia = _guardar(jogo, pasta, nome, final, raiz)
    try:
        os.remove(final)
    except PermissionError:
        raise ErroMotor("sem_permissao", "Sem permissão para mexer na pasta de aparências do jogo. É preciso autorizar "
                                         "como administrador.") from None
    return dict(d, nome=nome, copia=copia)


def importar(jogo, caminho, pasta=None, nome=None, substituir=False, aceitar_outra=False, raiz=None, lista=None):
    """Importa um .yokebone ou .ini para <pasta> (padrão: a do arquivo exportado).

    Impede (ErroMotor) sem gravar nada: jogo aberto, arquivo inválido, pasta faltando num .ini solto, outra classe ou
    sexo sem aceitar_outra ('outra_classe'), nome existente sem substituir ('nome_existente', com sugestão). Ao
    substituir, guarda a anterior em <raiz>\\jogos\\<id>\\aparencias_anteriores\\<pasta>\\."""
    if P.jogo_aberto(jogo, lista):
        raise ErroMotor("jogo_aberto", "Feche o jogo antes de importar uma aparência.")
    a = ler(caminho)
    pasta = pasta or a["pasta"]
    if pasta is None:
        raise ErroMotor("falta_classe", "Escolha a classe e o sexo desta aparência.")
    d = descrever(pasta)
    if a["pasta"] and a["pasta"] != pasta and not aceitar_outra:
        o = descrever(a["pasta"])
        raise ErroMotor("outra_classe", f"Esta aparência foi feita para {o['nome_classe']} {o['nome_sexo']}. Em "
                        f"{d['nome_classe']} {d['nome_sexo']} o resultado pode ficar diferente.")
    nome = limpar_nome(nome or a["nome"])
    alvo = _pasta_jogo(jogo, pasta)
    if not os.path.isdir(_pasta_jogo(jogo)):
        raise ErroMotor("pasta_errada", "Não encontrei a pasta de aparências do jogo (userdata\\character\\customize).")
    final = os.path.join(alvo, nome + ".ini")
    dados = a["ini"].encode("ascii")
    anterior = None
    if os.path.exists(final):
        if not substituir:
            e = ErroMotor("nome_existente", f"Já existe uma aparência {nome} em {d['nome_classe']} {d['nome_sexo']}.")
            e.sugestao = nome_livre(jogo, pasta, nome)
            raise e
        anterior = _guardar(jogo, pasta, nome, final, raiz)
    try:
        E.gravar_arquivo(final, dados)
    except PermissionError:
        raise ErroMotor("sem_permissao", "Sem permissão para gravar na pasta de aparências do jogo. É preciso autorizar "
                                         "como administrador.") from None
    with open(final, "rb") as f:
        if f.read() != dados:
            raise ErroMotor("gravacao_falhou", "A aparência não foi gravada direito. Tente de novo.")
    return dict(d, nome=nome, arquivo=final, anterior=anterior)
