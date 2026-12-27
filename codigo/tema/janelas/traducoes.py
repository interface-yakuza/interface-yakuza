"""Registro das traduções das janelas: o texto do servidor (antes) e o do tema (depois), por controle.

conteudo\\traducoes\\janelas.json tem uma linha por texto que o tema mostra diferente do servidor:
    janela     arquivo dentro de interfaces\\, sem .xml (as mensagens usam o nome do arquivo .stf)
    controle   Name do controle (nas mensagens, o número)
    tipo       texto, dica ou mensagem
    servidor   texto do servidor quando a tradução foi feita ou decidida; null = o controle só existe no tema
    tema       texto em português
    origem     registro (aplicado daqui), receita (tema.json e módulos das janelas) ou desenho (conteudo\\desenho)
    decisao    ausente = vale o texto do tema; "servidor" = o usuário preferiu o do servidor; "retirada" = saiu
    ajuste     opcional: posição e tamanho do controle para o texto caber ({"x": 31, "Width": 62}); em "outros", os dos
               vizinhos ({"outros": {"Btn_Exit": {"x": 252}}})
    historico, observacao   opcionais
'imagens' tem os textos que ficam dentro de arquivos do surfaces.pck (etiquetas do chat, avisos de combate, letras do
minimapa) e as listas de nomes: arquivo, grupo, servidor e tema (o que se lê em cada um), sha256 do arquivo do servidor e servidor_em_portugues.
A leitura é manual; o que o programa percebe sozinho é o arquivo do servidor mudar.
'conhecidos' guarda os controles com texto das janelas traduzidas, para apontar o que o servidor acrescentar.

Quando o texto do servidor muda, nada é decidido sozinho: ver conferir() e decidir().
"""
import datetime
import hashlib
import html
import json
import os
import re

import projeto as PJ
import transplante as TP
from layouts_texto import ajustar_controle, decodificar_xml

ARQUIVO = os.path.join(PJ.CONTEUDO, "traducoes", "janelas.json")
DOCUMENTO = os.path.join(PJ.RAIZ, "docs", "TRADUCOES.md")
PASTA_PAGINA = os.path.join(PJ.SAIDA, "traducoes")
ESTADO = "traducoes.json"  # ao lado dos pacotes montados
ABERTAS = ("mudou", "sumiu")
SITUACOES = {"em dia": "em dia", "mudou": "mudou no servidor", "sumiu": "sumiu do servidor", "servidor": "usando o do servidor",
             "fora": "falta registrar", "faltando": "não está no pacote", "tema": "novo do tema",
             "traduzido": "traduzido", "oficial": "oficial do servidor", "refeita": "arte ou lista refeita"}
_STRING = re.compile(r'\sString="([^"]*)"')
_MENSAGEM = re.compile(r'^(\d+)\t"(.*)"\r?$', re.M)
_COR = re.compile(r"\^[0-9a-fA-F]{6}")
TIPOS = ("botão", "dica", "título", "texto", "mensagem", "imagem", "lista")
_PORTUGUES = set("""de do da dos das em na nos nas ao um uma os as para por com sem que não sim você seu sua todos todas nome
nível clã grupo amigo amigos jogador jogadores fechar cancelar confirmar aceitar recusar convidar deletar excluir promover
rebaixar renunciar expulsar buscar procurar filtro atualizar entrar sair voltar abrir criar comprar vender trocar moedas pedras
missões missão habilidades mascote mascotes classe tempo preço quantidade senha mensagem ajuda limpar salvar próxima
anterior página equipe líder membros loja lista configurações equipamento ataque defesa dano vida velocidade dica
territórios histórico mudar sexo mover remover adicionar enviar receber pegar usar marcar mostrar esconder novo nova
baixo alto muito insuficiente aliança batalha passar marechal atributos nv hab info""".split())
_INGLES = set("""the of to in is for and you your on all are at by can cancel close confirm day delete done edit exp fee friend
guild help item level list lock lv menu name new next open page pet player quit reset save search sell send set shop show
skill skills start status title trade type war with yes total stone defense attack speed class metal ticket sword""".split())
_FORMATO = re.compile(r"%[-+0-9.]*l*[sdufxc](?![a-zA-Z])")


class ErroTraducao(ValueError):
    pass


# ------------------------------------------------------------------ leitura das janelas

def arquivo_da_janela(janela):
    return "interfaces\\" + janela + ("" if janela.endswith(".stf") else ".xml")


def janela_do_arquivo(nome):
    if not nome.startswith("interfaces\\") or not nome.endswith((".xml", ".stf")):
        return None
    return nome[len("interfaces\\"):-4] if nome.endswith(".xml") else nome[len("interfaces\\"):]


def campos(texto, mensagens=False):
    """{(controle, tipo): (início, fim)} de cada texto. Tolera XML malformado, que o cliente também aceita."""
    achados = {}

    def guardar(controle, tipo, ini, fim):
        chave, n = (controle, tipo), 2
        while chave in achados:  # nome repetido na mesma janela
            chave, n = (f"{controle}#{n}", tipo), n + 1
        achados[chave] = (ini, fim)
    if mensagens:
        for m in _MENSAGEM.finditer(texto):
            guardar(m.group(1), "mensagem", *m.span(2))
        return achados
    pilha = []
    for m in TP._TAG.finditer(texto):
        fecha, nome, atributos, vazio = m.groups()
        if nome is None:
            continue
        if fecha:
            nomes = [n for n, _c in pilha]
            if nome in nomes:
                del pilha[len(nomes) - 1 - nomes[::-1].index(nome):]
            continue
        if nome in ("Text", "Hint"):
            s = _STRING.search(atributos)
            dono = next((c for _n, c in reversed(pilha) if c), None)
            if s and dono:
                guardar(dono, "texto" if nome == "Text" else "dica", m.start(3) + s.start(1), m.start(3) + s.end(1))
        if not vazio:
            pilha.append((nome, dict(TP._ATR.findall(atributos)).get("Name")))
    return achados


def abrir(pacote, janela):
    """(texto, codificação, bom, campos) da janela, ou None se o pacote não a tem."""
    nome = arquivo_da_janela(janela)
    if pacote.find(nome) is None:
        return None
    texto, enc, bom = decodificar_xml(pacote.read_name(nome))
    return texto, enc, bom, campos(texto, janela.endswith(".stf"))


def textos(pacote, janela):
    aberta = abrir(pacote, janela)
    return {} if aberta is None else {k: aberta[0][i:f] for k, (i, f) in aberta[3].items()}


def tipos_de_controle(pacote, janela):
    """{controle: tag} da janela, para dizer se o texto é de botão, título ou rótulo."""
    if pacote is None or janela.endswith(".stf") or pacote.find(arquivo_da_janela(janela)) is None:
        return {}
    achados = {}
    for m in TP._TAG.finditer(decodificar_xml(pacote.read_name(arquivo_da_janela(janela)))[0]):
        fecha, nome, atributos, _vazio = m.groups()
        if nome and not fecha:
            c = dict(TP._ATR.findall(atributos)).get("Name")
            if c:
                achados.setdefault(c, nome)
    return achados


def especie(controle, tipo, tags):
    """botão, dica, título, texto ou mensagem: como o inventário separa os textos."""
    if tipo != "texto":
        return tipo
    from titulos import TITULO
    nome = controle.split("#")[0]
    if "BUTTON" in tags.get(nome, "") or tags.get(nome) in ("RADIO", "CHECK"):
        return "botão"
    return "título" if TITULO.fullmatch(nome) else "texto"


def em_portugues(s):
    """Palpite: o texto está em português? Só destaca e sugere; nunca decide."""
    s = limpar(s)
    if not s or re.search("[\u0400-\u04ff\u3400-\u9fff]", s):
        return False
    palavras = [p.lower() for p in re.findall(r"[^\W\d_]{2,}", s)]
    certas = sum(p in _PORTUGUES or bool(re.search("[ãõáéíóúâêôçà]", p)) for p in palavras)
    return certas > sum(p in _INGLES for p in palavras)


def outro_idioma(s):
    """russo, chinês, inglês ou '' (português, número, nome ou curto demais para dizer). Palpite, só para o relatório."""
    s = limpar(s)
    if re.search("[\u0400-\u04ff]", s):
        return "russo"
    if re.search("[\u3400-\u9fff]", s):
        return "chinês"
    palavras = [p.lower() for p in re.findall(r"[^\W\d_]{2,}", s)]
    outras = sum(p in _PORTUGUES or bool(re.search("[ãõáéíóúâêôçà]", p)) for p in palavras)
    return "inglês" if sum(p in _INGLES for p in palavras) > outras else ""


def sem_traducao(pacote, programa):
    """[{janela, textos: [(idioma, controle, texto)]}] das janelas que o programa do jogo cita (bytes do ElementClient.exe) e que
    ainda têm texto em outro idioma. O pacote traz centenas de janelas de outras versões do jogo, que este programa não abre."""
    citadas = {n.decode("latin-1").replace("/", "\\").split("\\")[-1]
               for n in re.findall(rb"[a-z0-9_\\/.]+\.(?:xml|stf)", programa.lower())}
    achadas = []
    for nome in sorted(pacote.names()):
        j = janela_do_arquivo(nome)
        if not j or "\\" in j or nome.lower().split("\\")[-1] not in citadas:
            continue
        try:
            ts = [(i, c, limpar(x)) for (c, _t), x in sorted(textos(pacote, j).items()) if (i := outro_idioma(x))]
        except ValueError:
            continue
        # os .stf guardam também nomes de fonte, sempre em chinês e nunca vistos pelo jogador
        ts = [x for x in ts if not (j.endswith(".stf") and x[0] == "chinês")]
        if ts:
            achadas.append({"janela": j, "textos": ts})
    return sorted(achadas, key=lambda x: (-len(x["textos"]), x["janela"]))


def revisto(item):
    """O usuário já decidiu sobre este mesmo texto do servidor."""
    return any(h.get("escolha") and h.get("diante_de") == item["servidor"] for h in item.get("historico", []))


# ------------------------------------------------------------------ registro

def ler(arquivo=ARQUIVO):
    if not os.path.isfile(arquivo):
        return {"nomes": {}, "conhecidos": {}, "textos": []}
    with open(arquivo, encoding="utf-8") as f:
        return json.load(f)


def chave(item):
    return item["janela"], item["controle"], item["tipo"]


def serializar(registro):
    """Uma linha por texto, para o git mostrar só o que mudou."""
    um = lambda x: json.dumps(x, ensure_ascii=False)  # noqa: E731
    linhas = ['{', ' "nomes": {']
    linhas.append(",\n".join(f"  {um(k)}: {um(v)}" for k, v in sorted(registro["nomes"].items())))
    linhas += [' },', ' "textos": [']
    linhas.append(",\n".join("  " + um(i) for i in sorted(registro["textos"], key=chave)))
    linhas += [' ],', ' "imagens": [']
    linhas.append(",\n".join("  " + um(i) for i in sorted(registro.get("imagens", []), key=lambda i: i["arquivo"])))
    linhas += [' ],', ' "conhecidos": {']
    linhas.append(",\n".join(f"  {um(k)}: {um(sorted(v))}" for k, v in sorted(registro["conhecidos"].items())))
    return "\n".join(linhas + [' }', '}']) + "\n"


def _gravar_se_mudou(arquivo, texto):
    if os.path.isfile(arquivo):
        with open(arquivo, encoding="utf-8", newline="") as f:
            if f.read().replace("\r\n", "\n") == texto:
                return False
    os.makedirs(os.path.dirname(arquivo), exist_ok=True)
    with open(arquivo + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)
    os.replace(arquivo + ".tmp", arquivo)
    return True


def gravar(registro, arquivo=ARQUIVO):
    return _gravar_se_mudou(arquivo, serializar(registro))


def resumo(registro):
    return hashlib.sha256(serializar(registro).encode("utf-8")).hexdigest()


def esperado(item):
    """O que a janela montada deve mostrar."""
    return item["servidor"] if item.get("decisao") == "servidor" else item["tema"]


def validar(servidor, tema, tipo="texto"):
    """Problemas de uma tradução: marcadores e cores têm de ser os do original; quebra de linha só varia em dica."""
    erros = []
    if re.search(r'["<>\r\n]', tema):
        erros.append('não pode ter aspas duplas, "<", ">" nem quebra de linha (use \\r)')
    if servidor is not None:
        if _FORMATO.findall(servidor) != _FORMATO.findall(tema):
            erros.append(f"os marcadores {_FORMATO.findall(servidor)} têm de ser os mesmos")
        if [c.lower() for c in _COR.findall(servidor)] != [c.lower() for c in _COR.findall(tema)]:
            erros.append(f"as cores {_COR.findall(servidor)} têm de ser as mesmas")
        if tipo != "dica" and servidor.count("\\r") != tema.count("\\r"):
            erros.append("a quantidade de quebras de linha (\\r) tem de ser a mesma")
    return erros


# ------------------------------------------------------------------ montagem

def aplicar(mescla, servidor, registro):
    """Põe no pacote o que o registro manda. Roda depois dos títulos, que ainda procuram alguns textos do servidor.
    Texto que mudou no servidor e espera decisão fica como a montagem o deixou."""
    por_janela, quantos = {}, 0
    for item in registro["textos"]:
        if item.get("decisao") != "retirada" and (item["origem"] == "registro" or item.get("decisao") == "servidor"):
            por_janela.setdefault(item["janela"], []).append(item)
    for janela, itens in sorted(por_janela.items()):
        aberta, atuais = abrir(mescla, janela), textos(servidor, janela)
        if aberta is None:
            continue
        texto, enc, bom, onde = aberta
        trocas, ajustes = [], []
        for item in itens:
            k = (item["controle"], item["tipo"])
            if k in onde and atuais.get(k) == item["servidor"] and esperado(item) is not None:
                trocas.append((*onde[k], esperado(item)))
                if item.get("ajuste"):
                    ajustes.append(item)
        novo = texto
        for ini, fim, valor in sorted(trocas, reverse=True):
            novo = novo[:ini] + valor + novo[fim:]
        for item in ajustes:
            proprio = {k: v for k, v in item["ajuste"].items() if k != "outros"}
            for controle, medidas in (({item["controle"]: proprio} if proprio else {}) | item["ajuste"].get("outros", {})).items():
                novo, n = ajustar_controle(novo, controle, medidas)
                if n != 1:
                    raise ErroTraducao(f"{janela}: esperado um controle {controle}, encontrados {n}; nada foi gravado")
        if novo != texto:
            mescla.definir(arquivo_da_janela(janela), bom + novo.encode(enc))
        quantos += len(trocas)
    return quantos


def aplicar_imagens(mescla, servidor, registro):
    """Volta ao arquivo do servidor onde o usuário escolheu o dele."""
    quantas = 0
    for i in registro.get("imagens", []):
        if i.get("decisao") == "servidor" and _sha_entrada(servidor, i["arquivo"]) == i["sha256"]:
            mescla.definir(i["arquivo"], servidor.read_name(i["arquivo"]))
            quantas += 1
    return quantas


# ------------------------------------------------------------------ comparação

def _sha_entrada(pacote, arquivo):
    return None if pacote.find(arquivo) is None else hashlib.sha256(pacote.read_name(arquivo)).hexdigest()


def comparar_imagens(surf_servidor, registro):
    """Uma linha por imagem ou lista do registro. Sem o surfaces.pck do servidor, nenhuma."""
    linhas = []
    for i in registro.get("imagens", []) if surf_servidor is not None else []:
        if i.get("decisao") == "retirada":
            continue
        atual = _sha_entrada(surf_servidor, i["arquivo"])
        if atual != i["sha256"]:
            situacao = "sumiu" if atual is None else "mudou"
        else:
            situacao = "servidor" if i.get("decisao") == "servidor" else "tema" if atual is None else "em dia"
        tipo = "lista" if i["arquivo"].endswith(".txt") else "imagem"
        linhas.append({"janela": i["arquivo"], "controle": "arquivo", "tipo": tipo, "especie": tipo, "situacao": situacao,
                       "servidor": i["servidor"], "novo": "o arquivo mudou; veja a imagem" if situacao == "mudou" else i["servidor"],
                       "tema": i["tema"], "montado": i["tema"], "grupo": i["grupo"], "historico": i.get("historico", []),
                       "observacao": i.get("observacao", ""),
                       "oficial": situacao == "em dia" and bool(i.get("servidor_em_portugues")) and not revisto(i)})
    return linhas


def conferir_origem(servidor, registro):
    """Recusa uma pasta 'original' que já tem o tema, desta versão ou de outra: todo texto pareceria mudado. Uma
    atualização do servidor não traz justamente os textos do tema."""
    lidas, total, mudados, iguais = {}, 0, 0, 0
    for item in registro["textos"]:
        if item["servidor"] == item["tema"] or item.get("decisao"):
            continue
        atual = lidas.setdefault(item["janela"], textos(servidor, item["janela"])).get((item["controle"], item["tipo"]))
        total += 1
        mudados += atual != item["servidor"]
        iguais += atual == item["tema"]
    if total and iguais * 2 > mudados and iguais >= min(5, total):
        raise ErroTraducao("a pasta original do jogo está com o tema instalado (os textos já estão em português). Desfaça a "
                           "instalação nela pelo Configurador antes de conferir; nada foi mudado")


def comparar(servidor, registro, pacote=None, surf_servidor=None):
    """{"linhas": [...], "novos": [...]}: cada texto do registro e, com o pacote montado, o que ficou fora dele.
    'oficial' marca onde o servidor já tem um texto em português diferente do tema, ainda sem decisão do usuário."""
    conferir_origem(servidor, registro)
    itens = {chave(i): i for i in registro["textos"]}
    janelas = {i["janela"] for i in registro["textos"]}
    if pacote is not None:
        for nome in pacote.names():
            j = janela_do_arquivo(nome)
            if j and (servidor.find(nome) is None or pacote.read_name(nome) != servidor.read_name(nome)):
                janelas.add(j)
    linhas, novos = [], []
    for j in sorted(janelas):
        srv, tags = textos(servidor, j), {**tipos_de_controle(servidor, j), **tipos_de_controle(pacote, j)}
        pac = textos(pacote, j) if pacote is not None else {}
        for c, t in sorted({(i[1], i[2]) for i in itens if i[0] == j} | set(pac)):
            item, atual, montado = itens.get((j, c, t)), srv.get((c, t)), pac.get((c, t))
            if item is None:
                if montado == atual or (atual is None and not montado.strip()):
                    continue
                situacao = "fora"
            elif item.get("decisao") == "retirada":
                continue
            elif atual != item["servidor"] and (atual != item["tema"] or item.get("ajuste") or item.get("decisao")):
                situacao = "sumiu" if atual is None else "mudou"
            elif pacote is not None and montado != esperado(item):
                situacao = "faltando"
            else:
                situacao = "servidor" if item.get("decisao") == "servidor" else "tema" if atual is None else "em dia"
            oficial = bool(item) and situacao in ("em dia", "mudou") and atual != item["tema"] and em_portugues(atual) \
                and (situacao == "mudou" or not revisto(item))
            linhas.append({"janela": j, "controle": c, "tipo": t, "situacao": situacao, "especie": especie(c, t, tags), "oficial": oficial,
                           "servidor": item["servidor"] if item else atual, "novo": atual,
                           "tema": item["tema"] if item else montado, "montado": montado,
                           "historico": (item or {}).get("historico", []), "observacao": (item or {}).get("observacao", "")})
        conhecidos = registro["conhecidos"].get(j)
        if conhecidos is not None:
            novos += [{"janela": j, "controle": c, "tipo": t, "novo": s} for (c, t), s in sorted(srv.items())
                      if s.strip() and f"{c}|{t}" not in conhecidos and (j, c, t) not in itens]
    return {"linhas": linhas + comparar_imagens(surf_servidor, registro), "novos": novos}


def por_situacao(r, *quais):
    return [x for x in r["linhas"] if x["situacao"] in quais]


def descrever(x):
    s = f"{x['janela']} · {x['controle']} ({x['tipo']})"
    if x["situacao"] in ABERTAS:
        s += f"\n      antes no servidor: {x['servidor']!r}\n      agora no servidor: {x['novo']!r}\n      sua tradução:      {x['tema']!r}"
        if x.get("oficial"):
            s += "\n      >> o servidor traduziu este texto para o português; vale comparar com o seu"
    return s


def mostrar(r, limite=40):
    blocos = ((ABERTAS, "texto(s) que o servidor mudou, à espera da sua decisão"),
              (("fora",), "texto(s) diferentes do servidor fora do registro (rode: traducoes registrar)"),
              (("faltando",), "texto(s) do registro que não estão no pacote (rode o empacotar; se a receita mudou, traducoes registrar)"))
    traduzidos = [x for x in por_situacao(r, "mudou") if x.get("oficial")]
    if traduzidos:
        print(f"  ATENÇÃO: o servidor traduziu {len(traduzidos)} texto(s) que você também tem em português")
    for quais, titulo in blocos:
        achados = por_situacao(r, *quais)
        if achados:
            print(f"  {len(achados)} {titulo}:")
            for x in achados[:limite]:
                print(f"    {descrever(x)}")
            if len(achados) > limite:
                print(f"    (e mais {len(achados) - limite})")
    if r["novos"]:
        print(f"  {len(r['novos'])} texto(s) novo(s) do servidor em janelas já traduzidas, sem tradução:")
        for x in r["novos"][:limite]:
            print(f"    {x['janela']} · {x['controle']} ({x['tipo']}): {x['novo']!r}")


def conhecer(registro, servidor, janelas=None):
    for j in sorted({i["janela"] for i in registro["textos"]} if janelas is None else janelas):
        registro["conhecidos"][j] = sorted(f"{c}|{t}" for (c, t), s in textos(servidor, j).items() if s.strip())


def registrar(registro, servidor, pacote, desenho=None):
    """Leva ao registro o que a receita ou o desenho mudaram. Não toca no que espera decisão. Devolve quantos."""
    r, itens, n = comparar(servidor, registro, pacote), {chave(i): i for i in registro["textos"]}, 0
    lidos = {}
    for x in por_situacao(r, "fora", "faltando"):
        k = chave(x)
        if x["situacao"] == "faltando":
            item = itens[k]
            if item["origem"] == "registro" or item.get("decisao") or x["montado"] is None:
                continue
            _historico(item)
            item["tema"] = x["montado"]
        else:
            feito = {}
            if desenho is not None:
                feito = lidos.setdefault(x["janela"], textos(desenho, x["janela"]))
            origem = "desenho" if feito.get(k[1:]) == x["montado"] else "receita"
            registro["textos"].append({"janela": k[0], "controle": k[1], "tipo": k[2], "servidor": x["novo"],
                                       "tema": x["montado"], "origem": origem})
        n += 1
    conhecer(registro, servidor)
    return n


# ------------------------------------------------------------------ decisões

def _historico(item, escolha=None, atual=None):
    item.setdefault("historico", []).append(
        {"data": f"{datetime.date.today():%d/%m/%Y}", "servidor": item["servidor"], "tema": item["tema"],
         **({"decisao": item["decisao"]} if item.get("decisao") else {}),
         **({"escolha": escolha, "diante_de": atual} if escolha else {})})


def _decidir_imagem(registro, surf_servidor, arquivo, escolha):
    """(item, campos novos) ou uma frase de erro. O texto dentro da imagem não se troca por aqui."""
    item = next((i for i in registro.get("imagens", []) if i["arquivo"] == arquivo), None)
    if item is None:
        return "não está no registro"
    if escolha not in ("manter", "servidor", "retirar"):
        return "em imagem as escolhas são manter, servidor ou retirar; para outro texto, a arte tem de ser refeita"
    if surf_servidor is None:
        return "falta o surfaces.pck do servidor"
    sha = _sha_entrada(surf_servidor, arquivo)
    if escolha == "servidor" and sha is None:
        return "o servidor não tem esse arquivo; use manter ou retirar"
    return item, {"sha256": sha, "decisao": {"manter": None, "servidor": "servidor", "retirar": "retirada"}[escolha]}


def decidir(registro, servidor, escolhas, surf_servidor=None):
    """escolhas: [(janela, controle, tipo, escolha)], em que escolha é "manter", "servidor", "retirar" ou "texto: ...".
    Confere todas antes de mudar o registro. Devolve quantas foram gravadas."""
    itens, prontas, erros = {chave(i): i for i in registro["textos"]}, [], []
    for j, c, t, escolha in escolhas:
        item, onde = itens.get((j, c, t)), f"{j} · {c} ({t})"
        if t in ("imagem", "lista"):
            feito = _decidir_imagem(registro, surf_servidor, j, escolha)
            if isinstance(feito, str):
                erros.append(f"{onde}: {feito}")
            else:
                prontas.append((*feito, escolha, feito[0]["servidor"]))
            continue
        if item is None:
            erros.append(f"{onde}: não está no registro")
            continue
        atual = textos(servidor, j).get((c, t))
        novo = dict(servidor=atual, tema=item["tema"], origem=item["origem"], decisao=None)
        if escolha == "servidor":
            novo["decisao"] = "servidor" if atual is not None else "retirada"
        elif escolha == "retirar":
            novo["decisao"] = "retirada"
        elif escolha == "manter" or escolha.startswith("texto:"):
            if escolha != "manter":
                novo.update(tema=escolha[6:].strip(), origem="registro")
            if atual is None and novo["origem"] == "registro":
                erros.append(f"{onde}: o controle não existe mais no servidor; use retirar")
                continue
            problemas = validar(atual, novo["tema"], t)
            if problemas:
                erros.append(f"{onde}: {'; '.join(problemas)}. Escreva outro texto (texto: ...)")
                continue
        else:
            erros.append(f"{onde}: escolha desconhecida {escolha!r}")
            continue
        prontas.append((item, novo, escolha.split(":")[0], atual))
    if erros:
        raise ErroTraducao("nada foi gravado:\n  " + "\n  ".join(erros))
    for item, novo, escolha, atual in prontas:
        _historico(item, escolha, atual)
        item.update(novo)
        if escolha in ("servidor", "retirar"):
            item.pop("ajuste", None)  # era para o nosso texto
        if item["decisao"] is None:
            del item["decisao"]
    return len(prontas)


def ler_escolhas(texto):
    """Linhas "janela | controle | tipo | escolha", como a página copia. O resto do texto é ignorado."""
    achadas = []
    for linha in texto.splitlines():
        p = [x.strip() for x in linha.lstrip("- ").split("|", 3)]
        if len(p) == 4 and p[2] in ("texto", "dica", "mensagem", "imagem", "lista"):
            achadas.append(tuple(p))
    return achadas


# ------------------------------------------------------------------ relatório de fim de change

def mudancas(antes, agora, surf_antes, surf_agora, registro):
    """O que mudou entre uma versão publicada e a montagem, no formato das páginas: 'servidor' é o texto de antes. As imagens
    são as do registro; 'outros' são os arquivos que mudaram sem mudar texto conhecido."""
    linhas, outros = [], []
    itens = {chave(i): i for i in registro["textos"]}
    for nome in sorted(set(antes.names()) | set(agora.names())):
        velho, novo = (p.read_name(nome) if p.find(nome) is not None else None for p in (antes, agora))
        if velho == novo:
            continue
        j, achou = janela_do_arquivo(nome), False
        if j and velho is not None and novo is not None:
            a, b, tags = textos(antes, j), textos(agora, j), tipos_de_controle(agora, j)
            for c, t in sorted(set(a) | set(b)):
                x, y = a.get((c, t)), b.get((c, t))
                if x == y or not limpar(x) and not limpar(y):
                    continue
                i, achou = itens.get((j, c, t), {}), True
                linhas.append({"janela": j, "controle": c, "tipo": t, "especie": especie(c, t, tags), "servidor": x, "novo": y,
                               "tema": y or "", "situacao": "oficial" if i.get("decisao") == "servidor" else "traduzido",
                               "historico": [], "observacao": i.get("observacao", ""), "oficial": False})
        if not achou:
            outros.append(nome)
    imagens = {i["arquivo"]: i for i in registro.get("imagens", [])}
    for nome in sorted(set(surf_antes.names()) | set(surf_agora.names())):
        velho, novo = (p.read_name(nome) if p.find(nome) is not None else None for p in (surf_antes, surf_agora))
        if velho == novo:
            continue
        i = imagens.get(nome)
        if i is None:
            outros.append(nome)
            continue
        tipo = "lista" if nome.endswith(".txt") else "imagem"
        lido = next((h["tema"] for h in reversed(i.get("historico", []))), i["tema"])
        oficial = i.get("decisao") == "servidor"
        linhas.append({"janela": nome, "controle": "arquivo", "tipo": tipo, "especie": tipo, "servidor": lido, "novo": i["tema"],
                       "tema": (i["servidor"] if oficial else i["tema"]) or "", "situacao": "oficial" if oficial else "refeita",
                       "historico": [], "observacao": i.get("observacao", ""), "oficial": False, "grupo": i["grupo"]})
    return {"linhas": linhas, "novos": [], "outros": outros}


def relatorio(r, registro, desde, agora):
    """As mudanças em texto, para guardar com a change."""
    cel = lambda s: re.sub(r"\s*\n\s*", " ⏎ ", limpar(s)).replace("|", "\\|").replace("<", "&lt;") or "—"  # noqa: E731
    linhas = [f"# O que mudou desde a {desde}", "", f"Tirado dos arquivos: a {desde} publicada comparada com {agora}.", "",
              f"{len(r['linhas'])} mudanças: " + ", ".join(
                  f"{SITUACOES[s]} {n}" for s in ("traduzido", "oficial", "refeita") if (n := len(por_situacao(r, s)))) + ".", ""]
    linhas += ["## O que pode quebrar o layout", "",
               "Medido nos arquivos. Alto: o texto já não cabe na medida. Atenção: cabe justo e pode passar se a letra do jogo for mais",
               "larga. Não entra o que o próprio jogo escreve com a janela aberta.", ""]
    for nivel in ("alto", "atenção"):
        xs = [x for x in r["linhas"] if x.get("risco") == nivel]
        linhas += [f"### {nivel.capitalize()}: {len(xs)}", ""]
        if xs:
            linhas += ["| Janela | Controle | Texto | Motivo |", "|---|---|---|---|"]
            linhas += [f"| {registro['nomes'].get(x['janela'], x['janela'])} | `{x['controle']}` | {cel(x['tema'])} | {cel(x['motivo'])} |"
                       for x in xs] + [""]
    if r.get("faltam"):
        conta = lambda xs: ", ".join(f"{i} {n}" for i in ("russo", "inglês", "chinês") if (n := sum(x[0] == i for x in xs)))  # noqa: E731
        todos = [x for f in r["faltam"] for x in f["textos"]]
        linhas += ["## O que ainda não tem tradução", "",
                   f"{len(todos)} textos em {len(r['faltam'])} janelas que o programa do jogo cita: {conta(todos)}. O idioma é um palpite",
                   "automático. Nem toda janela citada aparece neste servidor, e o jogo troca alguns textos ao abrir a janela.", "",
                   "| Janela | Textos | Exemplos |", "|---|---|---|"]
        linhas += [f"| {registro['nomes'].get(f['janela'], '')} `{f['janela']}` | {conta(f['textos'])} | "
                   + " · ".join(cel(x[2])[:40] for x in f["textos"][:3]) + " |" for f in r["faltam"]] + [""]
    grupos = {}
    for x in r["linhas"]:
        grupos.setdefault(x.get("grupo") or x["janela"], []).append(x)
    for j, xs in sorted(grupos.items()):
        nome = registro["nomes"].get(j)
        linhas += [f"## {nome} (`{j}`)" if nome else f"## `{j}`", "", f"| Tipo | {desde} | Agora | O que é |", "|---|---|---|---|"]
        linhas += [f"| {x['especie']} | {cel(x['servidor'])} | {cel(x['tema'])} | {SITUACOES[x['situacao']]} |" for x in xs] + [""]
    if r["outros"]:
        linhas += ["## Arquivos que mudaram sem mudar texto", "", *(f"- `{n}`" for n in r["outros"]), ""]
    return "\n".join(linhas)


# ------------------------------------------------------------------ inventário

def limpar(s):
    return "" if s is None else html.unescape(_COR.sub("", s)).replace("\\r", "\n").strip()


def documento(r, registro):
    """O inventário em texto (docs\\TRADUCOES.md). Sem data, para só mudar quando uma tradução muda."""
    cel = lambda s: re.sub(r"\s*\n\s*", " ⏎ ", limpar(s)).replace("|", "\\|").replace("<", "&lt;") or "—"  # noqa: E731
    linhas = ["# Traduções das janelas", "",
              "Gerado pela montagem do tema a partir de `conteudo/traducoes/janelas.json`; não edite este arquivo.",
              "Textos das janelas (botões, dicas, títulos, rótulos e mensagens), imagens com texto e listas de nomes. Nomes de itens,",
              "habilidades e missões vêm do servidor e não entram.",
              "`⏎` é uma quebra de linha. As cores do jogo foram omitidas.", ""]
    grupos = {}
    for x in r["linhas"]:
        grupos.setdefault(x.get("grupo") or x["janela"], []).append(x)
    linhas += [f"{len(r['linhas'])} traduções: " + ", ".join(
        f"{t} {n}" for t in TIPOS if (n := sum(x["especie"] == t for x in r["linhas"]))) + ".", ""]
    oficiais = [x for x in r["linhas"] if x["oficial"]]
    if oficiais:
        linhas += [f"Em {len(oficiais)} o servidor já tem um texto em português, diferente do nosso: estão marcadas com "
                   "\"servidor já em português\".", ""]
    for j, xs in sorted(grupos.items()):
        nome = registro["nomes"].get(j)
        linhas += [f"## {nome} (`{j}`)" if nome else f"## `{j}`", "", "| Tipo | Controle | Servidor (antes) | Tema (depois) | Situação |",
                   "|---|---|---|---|---|"]
        for x in xs:
            nome = x["janela"] if x.get("grupo") else x["controle"]
            sit = SITUACOES[x["situacao"]] + (", servidor já em português" if x["oficial"] else "")
            obs = f". {cel(x['observacao'])}" if x["observacao"] else ""
            linhas.append(f"| {x['especie']} | `{nome}` | {cel(x['servidor'])} | {cel(x['tema'])} | {sit}{obs} |")
        linhas.append("")
    return "\n".join(linhas)


def _sha_arquivo(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def atualizar(servidor, registro, pacote, arte, pasta_montada, versao, origem="", documento_md=DOCUMENTO, pagina=PASTA_PAGINA,
              surf_servidor=None):
    """Refaz a página, o documento e o estado que a publicação confere. Devolve a comparação."""
    import previa_janela
    r = comparar(servidor, registro, pacote, surf_servidor)
    previa_janela.marcar_riscos(r["linhas"], pacote)
    previa_janela.gravar_pagina(r, registro, pacote, arte, os.path.join(pagina, "inventario"), versao, surf_servidor=surf_servidor)
    texto = documento(r, registro)
    _gravar_se_mudou(documento_md, texto)
    estado = {"registro": resumo(registro), "documento": hashlib.sha256(texto.encode("utf-8")).hexdigest(),
              "interfaces": _sha_arquivo(os.path.join(pasta_montada, "interfaces.pck")), "origem": origem,
              **{s: [descrever(x) for x in por_situacao(r, s)] for s in ("mudou", "sumiu", "fora", "faltando")}}
    with open(os.path.join(pasta_montada, ESTADO), "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)
    return r


def impedimentos(pasta_montada, registro=None, documento_md=DOCUMENTO):
    """Motivos para não preparar uma versão pública: decisão em aberto ou inventário desatualizado. [] = pode."""
    registro = ler() if registro is None else registro
    p = os.path.join(pasta_montada, ESTADO)
    if not os.path.isfile(p):
        return ["o inventário de traduções não foi gerado; rode o empacotar"]
    with open(p, encoding="utf-8") as f:
        e = json.load(f)
    motivos = []
    if e["registro"] != resumo(registro) or e["interfaces"] != _sha_arquivo(os.path.join(pasta_montada, "interfaces.pck")):
        motivos.append("o inventário de traduções está desatualizado; rode o empacotar")
    doc = ""
    if os.path.isfile(documento_md):
        with open(documento_md, encoding="utf-8") as f:
            doc = f.read()
    if hashlib.sha256(doc.encode("utf-8")).hexdigest() != e["documento"]:
        motivos.append("docs\\TRADUCOES.md não é o da montagem; rode: traducoes inventario")
    for s, titulo in (("mudou", "o servidor mudou, falta decidir"), ("sumiu", "sumiu do servidor, falta decidir"),
                      ("fora", "fora do registro"), ("faltando", "não está no pacote")):
        motivos += [f"{titulo}: {x}" for x in e[s]]
    return motivos
