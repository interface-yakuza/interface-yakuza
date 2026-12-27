"""Tema YAKUZA para o The Classic PW 1.2.6 (surfaces.pck + interfaces.pck + gfx.pck).

Aqui ficam a montagem em camadas, as versões, a instalação e os comandos; por assunto: tema_config.py (configuração e
pastas), imagem.py, janelas\\layouts_texto.py, mapa\\minimapa.py e geracao_arte.py.

Uso (da raiz do repositório):
    python -m codigo.tema.tema_yakuza versionar                     (uma vez) distribuicao\\*.pck -> distribuicao\\v0.1.0\\
    python -m codigo.tema.tema_yakuza verificar
    python -m codigo.tema.tema_yakuza gerar <slot> [<slot> ...]     gera uma versão nova de cada slot
    python -m codigo.tema.tema_yakuza gerar --todos [--novos] [--sim]
    python -m codigo.tema.tema_yakuza prancha                       miniaturas de todas as versões
    python -m codigo.tema.tema_yakuza aprovar <slot> <versão>       ex.: aprovar carregamento_07 2
    python -m codigo.tema.tema_yakuza empacotar                     monta saida\\tema\\surfaces.pck, interfaces.pck, gfx.pck + prévias
    python -m codigo.tema.tema_yakuza calibrar                      monta saida\\tema\\surfaces_calibracao.pck
    python -m codigo.tema.tema_yakuza instalar [--pacote ARQ]       copia os pacotes de saida\\tema\\ para o jogo
    python -m codigo.tema.tema_yakuza publicar <versão> [--logo-cla]  ex.: publicar v0.1.1 -> distribuicao\\v0.1.1\\
    python -m codigo.tema.tema_yakuza restaurar [--versao vX.Y.Z]   volta o jogo para uma versão publicada (padrão: a base)
    python -m codigo.tema.tema_yakuza sincronizar [--origem PASTA]  puxa do servidor o que o tema não personaliza;
                                                        publica nova versão só se o servidor mudou

Logo do clã (tema.json -> logo_cla, hoje o 24_oni): por padrão NÃO é aplicado. Use --logo-cla em
instalar/restaurar/sincronizar para aplicá-lo no jogo, ou publicar --logo-cla para embuti-lo na versão.
    python -m codigo.tema.tema_yakuza empacotar --origem PASTA      empacota incluindo a camada do servidor

Efeitos do gfx.pck (manifesto conteudo\\receitas\\efeitos.json, sempre aplicados no empacotar):
    python -m codigo.tema.tema_yakuza efeitos listar
    python -m codigo.tema.tema_yakuza efeitos importar --de PCK --grupo G --feature F CAMINHO [CAMINHO ...]

elements.data da interface (base oficial em entradas\\servidor\\elementos\\ + skins_armas.json, montado no empacotar,
instalado em data\\ com os pacotes e incluído nas versões publicadas):
    python -m codigo.tema.tema_yakuza elementos importar [--de PASTA]   (padrão: caminhos.elements_oficial)

A base de empacotamento é a versão `versao_base` do tema.json (distribuicao\\<versão>\\).
A chave da API é lida só das variáveis de ambiente OPENAI_API_KEY / GEMINI_API_KEY.
"""
import argparse
import base64
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
except ImportError:
    sys.exit("Faltam dependências. Rode: python -m pip install pillow numpy")

from pck import Pck, PckError, gravar_com_trocas, gravar_novo
import efeitos as EF
import mapas as MP
import servidor as SV
import elementos as EL
import cores_cla as CC
import traducoes as TD
import transplante as TP
import placa
import projeto as PJ  # noqa: E402

# por assunto (os nomes continuam acessíveis como tema_yakuza.<nome>)
from tema_config import (
    APROVADA, SAIDA, ENV_KEYS, carregar_json, TEMA, LOCAL, _absoluto, MATERIAL, GERADA, PRANCHAS, SLOTS, SLOTS_VISUAL,
    SLOT, PACOTES, PACOTES_TEMA, ARQUIVOS_TEMA, RE_VERSAO, pasta_versao, pasta_extras, caminho_arquivo_versao,
    usa_base_recriada, _BASE_PRONTA, _BASE_FORCADA, pasta_base, descricao_base, identidade_base, pacote_base, caminho,
    sha256, carimbo, abrir_imagem, tem_transparencia, info_tga, versoes, aprovada, agora, ler_versao, _conferidas,
    conferir_versao, conferir_base, descrever_pacote,
)
from imagem import (
    FUNDO_BUILDS, fundo_preto_builds, cobrir, remover_chroma, remover_fundo_claro, recortar_sujeito,
    reduzir_premultiplicado, conter_em, cinza, brilho, mascara_janela, preparar_fonte, ajustar, aplicar_cupom,
    _fonte_ttf, desenhar_selo, cobrir_area, PASTA_COBERTURAS, _sha_recorte, fonte_cobertura_ia, coberturas_ia,
    extrair_recorte_cobertura, editar_original, gravar_tga, gravar, montar_alvos, arte_do_slot,
)
from layouts_texto import (
    decodificar_xml, _RE_TEXT, _definir_attr, aplicar_regra_texto, remover_controle, ATRIBUTOS_AJUSTAVEIS,
    _abertura_controle, remendar_colunas, ajustar_controle, _conferir_ajustes, _bloco_controle, ajustar_texto_controle,
    trocar_imagens_controle, _RE_ABERTURA_QUALQUER, _retangulos_controles, inserir_controles, _atributo_abertura,
    copiar_do_servidor, aplicar_regra_layout, _REGRAS_DE_DESENHO, montar_layouts, conferir_xml,
)
from minimapa import (
    ErroDirecoes, _fonte_direcoes, _cor_valida, desenhar_direcoes, montar_direcoes, _atributo, _tag_controle, _centro,
    conferir_letras_no_circulo, mapa_do_tamanho, _imagem_aviso_carta, retangulos_envelope, pontos_do_aviso_no_exe,
    _retangulos_visiveis, conferir_aviso_carta, gerar_tamanhos_minimapa, conferir_imagem_aviso, tamanhos_do_minimapa,
    _compor_minimapa, cmd_minimapas,
)
from geracao_arte import (
    ErroProvedor, chave, escolher_provedor, limpar_segredo, gerar_openai, gerar_gemini, PROVEDORES, montar_prompt,
    mesclar_regioes, gerar_slot, cmd_gerar_variantes, cmd_gerar, rotulo, render_real, prancha_opcoes, cmd_prancha,
    cmd_aprovar, PASTA_ORIGENS_CORES, cmd_cores_prancha, cmd_cores_aprovar,
)


def entradas_locais():
    """[(o que é, caminho esperado, como obter)] das entradas locais que a montagem usa e que não estão no repositório
    (arquivos do jogo, do servidor ou de outras interfaces)."""
    if usa_base_recriada() or not TEMA.get("versao_base"):
        primeira = ("pacote de dados da base", os.path.join(PJ.BASE_DADOS, "base.json"),
                    "ele vem no repositório (entradas\\base\\dados); confira o clone")
    else:
        primeira = ("versão base da interface", os.path.join(pasta_versao(TEMA["versao_base"]), "versao.json"),
                    f"a pasta distribuicao\\{TEMA['versao_base']} (pacotes base Yakuza de partida) neste caminho")
    r = [primeira, ("base do elements.data", EL.BASE, "rode: python -m codigo.tema.tema_yakuza elementos importar")]
    ev = TEMA.get("mapas", {}).get("eventos")
    r = r[:2] + [("mapa de instância", os.path.join(PJ.INSTANCIAS, n), "rode: python -m codigo.tema.mapa.mapas_eventos --aplicar")
                 for n in (ev or {}).get("arquivos", [])]
    for e in carregar_json("efeitos.json")["arquivos"]:
        r.append((f"efeito {e['caminho']} ({e['grupo']})", os.path.join(PJ.pasta_efeitos(e["grupo"]), e["caminho"]),
                  "rode: python -m codigo.tema.tema_yakuza efeitos importar"))
    try:
        rt = EL.ler_receita_torres()
        if rt is not None:
            r.append(("pacote de apoio das torres", EL.caminho_apoio(rt["pacote_apoio"]),
                      "rode: python -m codigo.tema.tema_yakuza elementos importar"))
    except (EL.ErroElementos, KeyError, ValueError):
        pass
    for slot in coberturas_ia():
        r.append((f"recorte da cobertura {slot}", os.path.join(PJ.COBERTURAS, f"{slot}_origem.png"),
                  f"rode: python -m codigo.tema.tema_yakuza mapas recorte-cobertura {slot}"))
    return r


def conferir_entradas_locais():
    """Para dizendo qual entrada local falta e onde colocá-la."""
    faltam = [(o, c, como) for o, c, como in entradas_locais() if c and not os.path.exists(c)]
    if faltam:
        sys.exit("Faltam entradas locais (arquivos que não estão no repositório); nada foi montado:\n"
                 + "\n".join(f"  - {o}: esperado em {c}\n    {como}" for o, c, como in faltam))


def cmd_versionar(args):
    dist = caminho("distribuicao")
    versao = TEMA.get("versao_base") or "v0.1.0"  # comando histórico (uma vez, em 02/11/2026)
    pasta = pasta_versao(versao)
    if os.path.exists(pasta):
        sys.exit(f"{pasta} já existe; nada foi movido.")
    soltos = {n: os.path.join(dist, n) for n in PACOTES}
    faltam = [n for n, p in soltos.items() if not os.path.isfile(p)]
    if faltam:
        sys.exit(f"Faltam em {dist}: {', '.join(faltam)}. Nada foi movido.")
    meta = {"versao": versao, "data": agora(), "origem": None,
            "descricao": "Tema Yakuza inicial (sem logo do clã). Backup e base de empacotamento.",
            "pacotes": {}}
    for n, p in soltos.items():
        print(f"  calculando hash de {n}...", flush=True)
        meta["pacotes"][n] = descrever_pacote(p)
    os.makedirs(pasta)
    for n, p in soltos.items():
        os.replace(p, os.path.join(pasta, n))  # mesmo disco: só renomeia
    with open(os.path.join(pasta, "versao.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"Versão {versao} criada em {pasta} ({len(PACOTES)} pacotes).")


def pacote_publicado_igual(nome, esperado):
    """Versão publicada mais antiga cujo <nome> tem o mesmo sha256/tamanho (pelo versao.json), ou None."""
    for v in versoes_publicadas():
        meta = ler_versao(v)
        p = caminho_arquivo_versao(v, nome)
        d = meta.get("pacotes", {}).get(nome)
        if d and d["sha256"] == esperado["sha256"] and d["tamanho"] == esperado["tamanho"] \
                and os.path.isfile(p) and os.path.getsize(p) == esperado["tamanho"]:
            return v
    return None


def tipos_originais(alvos):
    """{id da arma: subtipo na base oficial} (ex.: 14891 -> 'Besta'), para o texto da seção de skins do site."""
    el = EL.SA.Elementos(dados=open(EL.BASE, "rb").read())
    return {a: el.subtipos[el.arma_por_id[a].sub] for a in alvos if a in el.arma_por_id}


def descrever_skins_publicas(path, info):
    """Registro 'skins_publicas' do versao.json: o elements.data público (skins_armas_public.json), desde a v1.0.0.
    'detalhes' alimenta a seção de skins do site: nomes lidos do próprio elements.data e o subtipo da receita
    (nunca a 'nota' nem o modelo)."""
    try:
        receita = {s["alvo"]: s for s in EL.SA.ler_receita(EL.SA.RECEITA_PUBLICA)}
    except ValueError:
        receita = {}
    tipos = tipos_originais([s["alvo"] for s in info["skins"]])
    detalhes = []
    for s in info["skins"]:
        d = {"alvo": s["alvo"], "nome": s["nome"], "tipo": tipos.get(s["alvo"]), "origem": s["origem"],
             "origem_nome": s["origem_nome"]}
        if receita.get(s["alvo"], {}).get("subtipo"):
            d["subtipo"] = receita[s["alvo"]]["subtipo"]
        detalhes.append(d)
    return {"arquivo": EL.NOME, "tamanho": os.path.getsize(path), "sha256": sha256(path),
            "base_md5": info["base"]["md5"], "assinatura": info["assinatura"],
            "skins": [s["alvo"] for s in info["skins"]], "detalhes": detalhes}


def skins_publicas_igual(esperado):
    """Versão publicada cujo elements.data público (skins_publicas) tem o mesmo sha256/tamanho, ou None."""
    for v in versoes_publicadas():
        with open(os.path.join(pasta_versao(v), "versao.json"), encoding="utf-8") as f:
            d = json.load(f).get("skins_publicas")
        p = os.path.join(pasta_versao(v), EL.NOME)
        if d and d["sha256"] == esperado["sha256"] and d["tamanho"] == esperado["tamanho"] \
                and os.path.isfile(p) and os.path.getsize(p) == esperado["tamanho"]:
            return v
    return None


def gravar_skins_publicas(src, dst, info):
    """Copia (ou faz hardlink, se igual a um já publicado) o elements.data só com as skins e devolve o registro."""
    desc = descrever_skins_publicas(src, info)
    igual = skins_publicas_igual(desc)
    if igual:
        try:
            os.link(os.path.join(pasta_versao(igual), EL.NOME), dst)
            print(f"  {EL.NOME} só com as skins (público): hardlink para {igual} (mesmo hash)")
        except OSError:
            igual = None
    if not igual:
        print(f"  copiando {EL.NOME} só com as skins (público)...", flush=True)
        shutil.copyfile(src, dst)
    if os.path.getsize(dst) != desc["tamanho"] or sha256(dst) != desc["sha256"]:
        raise OSError(f"cópia do {EL.NOME} público corrompida")
    return {**desc, **({"vinculado_a": igual} if igual else {})}


def _retrato(pasta):
    """{caminho relativo: (tamanho, mtime)} dos arquivos da pasta (para provar que nada mudou)."""
    out = {}
    for raiz, _d, arqs in os.walk(pasta):
        for a in arqs:
            p = os.path.join(raiz, a)
            st = os.stat(p)
            out[os.path.relpath(p, pasta)] = (st.st_size, st.st_mtime_ns)
    return out


def cmd_skins_publicas(args):
    """Acrescenta, uma única vez, o elements.data público (skins_armas_public.json, sem o anel) a uma versão já
    publicada (a v1.0.0), conferindo a base e as skins contra o elementos.json da distribuição com extras da versão."""
    versao = args.versao
    pasta, extras_dir = pasta_versao(versao), pasta_extras(versao)
    vj_path = os.path.join(pasta, "versao.json")
    ej_path = os.path.join(extras_dir, "elementos.json")
    if not os.path.isfile(vj_path) or not os.path.isfile(ej_path):
        sys.exit(f"A versão {versao} precisa estar publicada, com a distribuição com extras. Nada foi alterado.")
    with open(vj_path, encoding="utf-8") as f:
        vj = json.load(f)
    if vj.get("skins_publicas") or os.path.exists(os.path.join(pasta, EL.NOME)):
        sys.exit(f"A {versao} já tem o {EL.NOME} público. Nada foi alterado.")
    with open(ej_path, encoding="utf-8") as f:
        el_versao = json.load(f)["elementos"]
    base = EL.conferir_base()
    if base["md5"] != el_versao["base"]["md5"]:
        sys.exit(f"A base oficial atual (md5 {base['md5'][:12]}…) não é a da {versao} "
                 f"({el_versao['base']['md5'][:12]}…). Nada foi alterado.")
    try:
        receita = EL.SA.ler_receita(EL.SA.RECEITA_PUBLICA)
    except ValueError as ex:
        sys.exit(f"ERRO: {ex} Nada foi alterado.")
    da_versao = {s["alvo"]: s for s in el_versao["skins"]}
    erros = [f"{s['alvo']} não está na {versao}" if s["alvo"] not in da_versao
             else f"{s['alvo']}: origem {s.get('origem')} na receita pública, {da_versao[s['alvo']]['origem']} na versão"
             for s in receita
             if s["alvo"] not in da_versao or s.get("origem") != da_versao[s["alvo"]]["origem"]]
    if erros:
        sys.exit("A receita pública não bate com as skins da versão: " + "; ".join(erros) + ". Nada foi alterado.")
    antes_pub, antes_priv = _retrato(pasta), _retrato(extras_dir)
    tmp = tempfile.mkdtemp(prefix="skins_publicas_", dir=SAIDA)
    try:
        info = EL.montar(tmp, EL.pasta_pacotes(TEMA["caminhos"]), receita=EL.SA.RECEITA_PUBLICA, mostrar=None,
                         com_torres=False)
        src = os.path.join(tmp, EL.NOME)
        validar_arquivo(src, EL.NOME)
        destino = os.path.join(pasta, EL.NOME)
        registro = gravar_skins_publicas(src, destino + ".novo", info)
        os.replace(destino + ".novo", destino)
        shutil.copyfile(vj_path, vj_path + ".bak")
        vj["skins_publicas"] = registro
        with open(vj_path + ".novo", "w", encoding="utf-8") as f:
            json.dump(vj, f, ensure_ascii=False, indent=2)
        os.replace(vj_path + ".novo", vj_path)
    except EL.ErroElementos as ex:
        for p in (os.path.join(pasta, EL.NOME + ".novo"),):
            if os.path.exists(p):
                os.remove(p)
        sys.exit(f"ERRO: {ex} Nada foi alterado.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    depois_pub = _retrato(pasta)
    mudou = [k for k in antes_pub if k != "versao.json" and depois_pub.get(k) != antes_pub[k]]
    if mudou or _retrato(extras_dir) != antes_priv:
        sys.exit(f"ATENÇÃO: arquivos da {versao} mudaram sem querer: {mudou or 'distribuição com extras'}")
    print(f"{EL.NOME} público acrescentado à {versao}: skins {', '.join(map(str, registro['skins']))}, "
          f"sha256 {registro['sha256'][:12]}… (versao.json anterior em versao.json.bak)")


def preparar_avulsos(novos, tamanho):
    """Pacotes dos arquivos avulsos com o minimapa `tamanho`.

    O tema continua montando o grande em saida\\; aqui saem cópias em saida\\avulsos\\ com o map.xml e as letras do
    tamanho escolhido, relidas e conferidas. Devolve (novos com os pacotes trocados, grande) — grande = {nome: bytes}
    do map.xml e das letras do tema, que a versão guarda para o instalador derivar os outros tamanhos."""
    cfg, dcfg = TEMA["minimapa_tamanhos"], TEMA["direcoes_minimapa"]
    pasta = os.path.join(SAIDA, "avulsos")
    os.makedirs(pasta, exist_ok=True)
    with Pck(novos["interfaces.pck"]) as i, Pck(novos["surfaces.pck"]) as s:
        grande = {"map.xml": i.read_name(cfg["arquivo"]), "minimapdir.tga": s.read_name(dcfg["arquivo"])}
        tam = gerar_tamanhos_minimapa(i, s)[tamanho]
        trocas = {"interfaces.pck": (i, cfg["arquivo"].lower(), tam["map.xml"]),
                  "surfaces.pck": (s, dcfg["arquivo"].lower(), tam["minimapdir.tga"])}
        r = dict(novos)
        for n, (base, nome, dados) in trocas.items():
            dst = os.path.join(pasta, n)
            gravar_com_trocas(dst, base, {nome: dados})
            with Pck(dst) as novo:
                if novo.read_name(nome) != dados or len(novo.entries) != len(base.entries):
                    raise OSError(f"{dst}: o minimapa {tamanho} não relê igual")
            r[n] = dst
    return r, grande


# depois da v1.2.0, as skins ficam só no instalador (sem elements.data público)
ULTIMA_COM_SKINS_PUBLICAS = (1, 2, 0)


def tem_skins_publicas(versao):
    """A versão leva o elements.data público (skins_publicas)? Só da v1.0.0 até a v1.2.0."""
    m = re.match(r"v(\d+)\.(\d+)\.(\d+)(-.+)?$", versao)
    if not m:
        return False
    chave = (tuple(int(x) for x in m.groups()[:3]), 0 if m.group(4) else 1)  # rótulo (beta) vem antes da versão
    return ((1, 0, 0), 1) <= chave <= (ULTIMA_COM_SKINS_PUBLICAS, 1)


def cmd_publicar(args):
    versao = args.versao
    if not RE_VERSAO.fullmatch(versao):
        sys.exit("Versão inválida. Use o formato vX.Y.Z ou vX.Y.Z-rotulo (ex.: v1.0.1 ou v1.1.0-beta).")
    pasta, extras_dir = pasta_versao(versao), pasta_extras(versao)
    for p in (pasta, extras_dir):
        if os.path.exists(p):
            sys.exit(f"A versão {versao} já existe ({p}); nada foi sobrescrito. Escolha outro número.")
    base_v = descricao_base()
    print(f"Conferindo a {base_v}...")
    conferir_base()
    novos = {n: os.path.join(SAIDA, n) for n in PACOTES_TEMA}
    for n, p in novos.items():
        if not os.path.isfile(p):
            sys.exit(f"Falta {p}. Rode 'empacotar' antes. Nada foi publicado.")
        validar_pck(p)
    impedimentos = TD.impedimentos(SAIDA)
    if impedimentos:
        sys.exit("Traduções das janelas:\n  " + "\n  ".join(impedimentos[:40]) + "\nNada foi publicado.")
    try:
        el_info = EL.ler_info_saida(SAIDA)
        if el_info["assinatura"] != assinatura_elementos():
            raise EL.ErroElementos("saida\\elements.data foi montado com outra base ou outra receita "
                                   "(skins ou torres). Rode 'empacotar' de novo.")
        so_skins_dir = os.path.join(SAIDA, EL.PASTA_SO_SKINS)
        skins_info = None
        if tem_skins_publicas(versao):
            skins_info = EL.ler_info_saida(so_skins_dir)
            try:
                receita_publica = EL.SA.ler_receita(EL.SA.RECEITA_PUBLICA)
            except ValueError as ex:
                raise EL.ErroElementos(str(ex))
            if skins_info["base"]["md5"] != el_info["base"]["md5"] or skins_info.get("torres") \
                    or skins_info["assinatura"] != EL.assinatura(el_info["base"]["md5"], receita_publica):
                raise EL.ErroElementos(f"saida\\{EL.PASTA_SO_SKINS}\\{EL.NOME} não corresponde à base atual e ao "
                                       "skins_armas_public.json. Rode 'empacotar' de novo.")
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi publicado.")
    validar_arquivo(os.path.join(SAIDA, EL.NOME), EL.NOME)
    if skins_info is not None:
        validar_arquivo(os.path.join(so_skins_dir, EL.NOME), EL.NOME)
    if not args.sim:
        print(f"Publicar {versao} com os pacotes de {SAIDA}?")
        if input("O pacote foi testado e aprovado no jogo? [s/N] ").strip().lower() not in ("s", "sim", "y"):
            sys.exit("Cancelado.")
    tmp, tmp_extras = pasta + ".tmp", extras_dir + ".tmp"
    for p in (tmp, tmp_extras):
        if os.path.exists(p):
            shutil.rmtree(p)
    os.makedirs(tmp)
    os.makedirs(tmp_extras)
    meta = {"versao": versao, "data": agora(), "origem": base_v, "descricao": args.descricao or "",
            "pacotes": {}, "vinculados_a_origem": {}, "logo_cla": None, "efeitos": None}
    logo = logo_cla_configurado() if getattr(args, "logo_cla", False) else None
    sinc = os.path.join(SAIDA, "sincronizacao.json")
    if os.path.isfile(sinc):  # pacote montado com a camada do servidor
        with open(sinc, encoding="utf-8") as f:
            s = json.load(f)
        meta["servidor"] = {"origem": s["origem"], "assinatura": s["assinatura"], "novos": s["novos"],
                            "atlas": {k: v["novos"] for k, v in s["atlas"].items()},
                            "sobras_removidas": len(s["sobras_surfaces"]) + len(s["sobras_interfaces"]),
                            "sincronizado_em": s["data"]}
        if s.get("resumo"):
            meta["servidor"]["resumo"] = s["resumo"]
    gfx_json = os.path.join(SAIDA, "gfx.json")
    if not os.path.isfile(gfx_json):
        sys.exit(f"Falta {gfx_json}. Rode 'empacotar' antes. Nada foi publicado.")
    with open(gfx_json, encoding="utf-8") as f:
        gfx_info = json.load(f)
    if gfx_info.get("sha256") != sha256(novos["gfx.pck"]):
        sys.exit("saida\\gfx.pck não confere com saida\\gfx.json. Rode 'empacotar' de novo. Nada foi publicado.")
    meta["efeitos"] = gfx_info["efeitos"] if gfx_info["efeitos"].get("assinatura") else None
    avulsos = TEMA.get("minimapa_avulsos", "grande")
    if avulsos != "grande":  # avulsos com outro tamanho; o grande do tema fica guardado para o instalador
        print(f"Montando os avulsos com o minimapa {avulsos}...")
        novos, grande = preparar_avulsos(novos, avulsos)
        os.makedirs(os.path.join(tmp, "minimapa_grande"))
        meta["minimapa"] = {"avulsos": avulsos, "grande": {}}
        for nome, dados in grande.items():
            with open(os.path.join(tmp, "minimapa_grande", nome), "wb") as f:
                f.write(dados)
            meta["minimapa"]["grande"][nome] = {"tamanho": len(dados), "sha256": hashlib.sha256(dados).hexdigest()}
    try:
        import camada_padrao
        base_visual = os.path.join(SAIDA, camada_padrao.PASTA_BASE)
        if os.path.isdir(base_visual):  # o visual.py precisa dela para as outras opções
            shutil.copytree(base_visual, os.path.join(tmp, camada_padrao.PASTA_BASE))
        for n in PACOTES:
            dst = os.path.join(tmp, n)
            if n in novos:
                src, esperado = novos[n], descrever_pacote(novos[n])
            else:
                src, esperado = pacote_base(n)
            if logo and n == "surfaces.pck":  # embute o logo só na cópia publicada (saida fica sem logo)
                import trocar_logo_cla as L
                print(f"  copiando {n}...", flush=True)
                shutil.copyfile(src, dst)
                if sha256(dst) != esperado["sha256"]:
                    raise OSError(f"cópia de {n} corrompida")
                icone, nome_icone, info = logo
                print(f"  embutindo o logo {info['imagem']} no clã {info['cla']}...")
                L.gravar_logo_em_pck(dst, icone, nome_icone)
                meta["logo_cla"] = info
                meta["pacotes"][n] = descrever_pacote(dst)
                continue
            igual = pacote_publicado_igual(n, esperado)
            if igual:
                try:
                    os.link(os.path.join(pasta_versao(igual), n), dst)  # mesmo conteúdo, sem ocupar espaço
                    meta["vinculados_a_origem"][n] = igual
                    print(f"  {n}: hardlink para {igual} (mesmo hash)")
                except OSError:
                    igual = None
            if not igual:
                print(f"  copiando {n}...", flush=True)
                shutil.copyfile(src, dst)
                if sha256(dst) != esperado["sha256"]:
                    raise OSError(f"cópia de {n} corrompida")
            meta["pacotes"][n] = esperado
            if os.path.getsize(dst) != esperado["tamanho"]:
                raise OSError(f"{n} com tamanho divergente")
        # elements.data só com as skins: público da v1.0.0 até a v1.2.0, registrado à parte dos pacotes;
        # depois, as skins ficam só no instalador
        if skins_info is not None:
            meta["skins_publicas"] = gravar_skins_publicas(os.path.join(so_skins_dir, EL.NOME),
                                                           os.path.join(tmp, EL.NOME), skins_info)
        # elements.data (base oficial + skins + anel), só na distribuição com extras:
        # hardlink se igual a uma versão já publicada
        n, dst = EL.NOME, os.path.join(tmp_extras, EL.NOME)
        esperado = {"tamanho": el_info["tamanho"], "sha256": el_info["sha256"]}
        igual = pacote_publicado_igual(n, esperado)
        if igual:
            try:
                os.link(caminho_arquivo_versao(igual, n), dst)
                print(f"  {n} (extras): hardlink para {igual} (mesmo hash)")
            except OSError:
                igual = None
        if not igual:
            print(f"  copiando {n}...", flush=True)
            shutil.copyfile(os.path.join(SAIDA, n), dst)
        if os.path.getsize(dst) != esperado["tamanho"] or sha256(dst) != esperado["sha256"]:
            raise OSError(f"cópia de {n} corrompida")
        el_esperado, el_igual = esperado, igual
        # pacote de apoio e soltos das torres (só com o anel), também só na distribuição com extras
        vinculados = {}
        for n, esperado in EL.arquivos_extras(el_info).items():
            dst = os.path.join(tmp_extras, n)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            igual = pacote_publicado_igual(n, esperado)
            if igual:
                try:
                    os.link(caminho_arquivo_versao(igual, n), dst)
                    vinculados[n] = igual
                    print(f"  {n} (extras): hardlink para {igual} (mesmo hash)")
                except OSError:
                    igual = None
            if not igual:
                print(f"  copiando {n} (extras)...", flush=True)
                shutil.copyfile(os.path.join(SAIDA, n), dst)
            if os.path.getsize(dst) != esperado["tamanho"] or sha256(dst) != esperado["sha256"]:
                raise OSError(f"cópia de {n} corrompida")
        with open(os.path.join(tmp_extras, "elementos.json"), "w", encoding="utf-8") as f:
            json.dump({"versao": versao, "data": meta["data"], **el_esperado, "vinculado_a": el_igual,
                       **({"vinculados": vinculados} if vinculados else {}),
                       "elementos": el_info}, f, ensure_ascii=False, indent=2)
        with open(os.path.join(tmp, "versao.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        os.replace(tmp_extras, extras_dir)
        try:
            os.replace(tmp, pasta)
        except OSError:
            shutil.rmtree(extras_dir, ignore_errors=True)
            raise
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(tmp_extras, ignore_errors=True)
        raise
    atualizar_versao_atual(versao)
    print(f"Versão {versao} publicada em {pasta}.")
    print(f"elements.data com extras em {extras_dir}." + (" Com o anel das torres (pacote de apoio e soltos)."
                                                     if el_info.get("torres") else ""))


def versoes_publicadas():
    dist = caminho("distribuicao")
    vs = []
    for n in os.listdir(dist) if os.path.isdir(dist) else []:
        m = RE_VERSAO.fullmatch(n)
        if m and os.path.isfile(os.path.join(dist, n, "versao.json")):
            # pré-lançamento antes da versão final de mesmo número
            a, b, c, rotulo = m.groups()
            vs.append(((int(a), int(b), int(c), 0 if rotulo else 1, rotulo or ""), n))
    return [n for _, n in sorted(vs)]


def proxima_versao(versao):
    a, b, c, rotulo = RE_VERSAO.fullmatch(versao).groups()
    return f"v{a}.{b}.{c}" if rotulo else f"v{a}.{b}.{int(c) + 1}"


def atualizar_versao_atual(versao):
    """Atualiza 'versao_atual' no tema.json sem reformatar o arquivo."""
    p = os.path.join(PJ.RECEITAS, "tema.json")
    with open(p, encoding="utf-8") as f:
        t = f.read()
    t2 = re.sub(r'("versao_atual"\s*:\s*")[^"]*(")', lambda m: m.group(1) + versao + m.group(2), t, count=1)
    if t2 != t:
        with open(p, "w", encoding="utf-8") as f:
            f.write(t2)
        TEMA["versao_atual"] = versao


def logo_da_versao(meta):
    return (meta.get("logo_cla") or {}).get("sha256_icone")


def cmd_verificar_servidor(args):
    """Veredito sobre uma atualização do servidor (verificador.py). Só lê a origem; código de saída 0/10/20/30/1."""
    import verificador as VF
    origem = args.origem or caminho("elements_oficial")
    try:
        r = VF.verificar(origem, sys.modules[__name__])
    except VF.ErroVerificacao as ex:
        print(f"ERRO: {ex}. Sem veredito; nada foi alterado.")
        sys.exit(1)
    VF.mostrar(r)
    print(f"\nRelatório: {VF.gravar(r)}")
    sys.exit(r["codigo"])


def cmd_sincronizar(args):
    """Puxa do servidor o que o tema não personaliza; publica só se não houver versão com a mesma
    assinatura do servidor e a mesma escolha de logo do clã."""
    origem = args.origem or caminho("origem_servidor")
    if jogo_aberto():
        sys.exit("O jogo (ElementClient.exe) está aberto. Feche o jogo e rode de novo. Nada foi feito.")
    publicadas = versoes_publicadas()
    if not publicadas:
        sys.exit("Nenhuma versão publicada em distribuicao. Rode 'versionar' antes.")
    logo_pedido = logo_cla_configurado()[2]["sha256_icone"] if args.logo_cla else None
    print(f"Origem do servidor: {origem}")
    print("Logo do clã: " + (f"com {nome_logo()}" if args.logo_cla else "emblema do servidor (sem --logo-cla)"))
    conferir_base()
    ef_ass = carregar_efeitos()[0].assinatura()
    print(f"Efeitos do gfx.pck: assinatura {(ef_ass or '-')[:16]}")
    el_rel = atualizar_base_elementos(origem)
    apoio_rel = atualizar_base_apoio(origem)
    try:
        el_ass = assinatura_elementos()
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    print(f"elements.data: assinatura {el_ass[:16]}")
    m = Montagem(origem)
    try:
        ass = m.camada_servidor()
    except BaseException:
        m.fechar()
        raise
    achada = None
    for v in reversed(publicadas):
        meta = ler_versao(v)
        if ((meta.get("servidor") or {}).get("assinatura") == ass and logo_da_versao(meta) == logo_pedido
                and (meta.get("efeitos") or {}).get("assinatura") == ef_ass
                and (meta.get("elementos") or {}).get("assinatura") == el_ass):
            achada = v
            break
    if achada:
        m.fechar()
        conferir_origem_intacta(m.carimbos)
        print(f"\nNada mudou: {achada} já tem este conteúdo do servidor, esta escolha de logo, estes efeitos "
              f"e este elements.data. Instalando {achada}...")
        instalar_versao(achada)
        reaplicar_logo(args.logo_cla)
        print(f"\n=== Sincronização: sem mudanças. Instalada {achada}. ===")
        print(f"  elements.data: {el_rel}")
        if apoio_rel:
            print(f"  torres: {apoio_rel}")
        return
    nova = proxima_versao(publicadas[-1])
    print(f"\nNenhuma versão com este conteúdo do servidor, esta escolha de logo, estes efeitos e este "
          f"elements.data: montando {nova}...")
    rel = empacotar(montagem=m)
    atlas_txt = ", ".join(f"{k} +{v['novos']}" for k, v in rel["atlas"].items())
    pa = argparse.Namespace(versao=nova, sim=True, logo_cla=args.logo_cla,
                            descricao=f"Sincronização com o servidor ({origem}): {rel['novos']} arquivos novos; "
                                      f"ícones: {atlas_txt or 'nenhum'}; sobras removidas: "
                                      f"{len(rel['sobras_surfaces']) + len(rel['sobras_interfaces'])}"
                                      + ("; logo do clã embutido." if args.logo_cla else "."))
    cmd_publicar(pa)
    meta_nova = instalar_versao(nova)
    reaplicar_logo(args.logo_cla)
    print("\n=== Sincronização concluída ===")
    print(f"  origem: {origem}")
    print(f"  arquivos novos do servidor: {rel['novos']}")
    for k, v in rel["atlas"].items():
        print(f"  iconlist_{k}: +{v['novos']} ({v['modo']})")
    print(f"  sobras removidas: surfaces {len(rel['sobras_surfaces'])}, interfaces {len(rel['sobras_interfaces'])}")
    g = rel.get("gfx") or {}
    print(f"  gfx.pck: {g.get('efeitos', {}).get('arquivos', 0)} efeitos "
          f"({'reaproveitado' if g.get('reaproveitado') else 'montado'})"
          + (f"; avisos: {len(g['avisos'])}" if g.get("avisos") else ""))
    print(f"  elements.data: {el_rel}")
    eli = meta_nova.get("elementos") or {}
    skins = ", ".join(f"{s['alvo']}→{s['origem']}" for s in eli.get("skins", [])) or "nenhuma"
    vinc = (meta_nova.get("vinculados_a_origem") or {}).get(EL.NOME)
    print(f"  elements.data publicado: skins {skins}; " + (f"reaproveitado da {vinc}" if vinc else "arquivo novo"))
    if eli.get("torres"):
        t = eli["torres"]
        print(f"  torres: {len(t['torres'])} com anel (variante {t.get('variante', 'linha')}); {apoio_rel}; "
              f"pacote de apoio e {len(t['soltos'])} soltos na distribuição com extras")
    for x in EL.extras_registrados():
        if eli.get(x.chave):
            print(f"  {x.descrever(eli[x.chave])} (no pacote de apoio da distribuição com extras)")
    print(f"  publicada e instalada: {nova}" + (" (com logo do clã)" if args.logo_cla else ""))
    print(f"  prévias: {SAIDA}\\previa_mapas.jpg, previa_icones_novos.png")


def atualizar_base_elementos(origem):
    """Sincronizar: se o data\\elements.data da origem for diferente da base do tema, reimporta. Devolve o resumo."""
    src = os.path.join(origem, EL.DESTINO_JOGO)
    try:
        base = EL.conferir_base()
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    if not os.path.isfile(src):
        msg = f"a origem não tem {EL.DESTINO_JOGO}; base mantida (md5 {base['md5'][:12]}…)"
        print(f"Aviso: {msg}")
        return msg
    if os.path.getsize(src) == base["tamanho"] and EL.hashes(src)[2] == base["sha256"]:
        msg = f"base oficial igual à do servidor (md5 {base['md5'][:12]}…)"
        print(f"elements.data: {msg}")
        return msg
    print("elements.data do servidor mudou: atualizando a base do tema...")
    try:
        novo, _ = EL.importar(origem)
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    msg = f"base oficial atualizada: md5 {base['md5'][:12]}… → {novo['md5'][:12]}…"
    print(f"  {msg}")
    return msg


def atualizar_base_apoio(origem):
    """Sincronizar, com a receita das torres ativa: atualiza a cópia oficial do pacote de apoio se a da origem
    for diferente. Aborta se a origem não tiver o pacote. Devolve o resumo, ou None com a receita inativa."""
    try:
        r = EL.ler_receita_torres()
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    if r is None:
        return None
    nome = r["pacote_apoio"]
    src = os.path.join(origem, nome)
    if not os.path.isfile(src):
        sys.exit(f"ERRO: a receita das torres está ativa e a origem não tem o pacote de apoio {src}. Nada foi feito.")
    antes = EL.ler_apoio_json()
    try:
        meta, mudou = EL.importar_apoio(origem, nome)
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    if mudou:
        msg = (f"pacote de apoio {nome} atualizado: sha256 {((antes or {}).get('sha256') or '-')[:12]}… → "
               f"{meta['sha256'][:12]}…")
    else:
        msg = f"pacote de apoio {nome} igual ao do servidor (sha256 {meta['sha256'][:12]}…)"
    print(f"Torres: {msg}")
    return msg


# ================================================================ referências no layout

def referencias_layout():
    """Conjunto de caminhos de textura citados nos XML/DTF do interfaces.pck (minúsculo, sem 'surfaces\\')."""
    refs = set()
    with Pck(caminho("interfaces_pck")) as p:
        for e in p.entries:
            n = p.name(e)
            if not n.endswith((".xml", ".dtf")):
                continue
            d = p.read(e)
            texto = None
            for enc in ("utf-16", "gbk"):
                try:
                    texto = d.decode(enc)
                    if "<" in texto or '"' in texto:
                        break
                except UnicodeDecodeError:
                    texto = None
            if not texto:
                continue
            for m in re.findall(r'"([^"<>]+\.(?:tga|png|dds|jpg|bmp))"', texto, re.I):
                refs.add(m.lower().lstrip("\\"))
    return refs


# ================================================================ verificar

def verificar_manifesto(base, verbose=True):
    """Lista de divergências (vazia = ok). Avisos não bloqueiam."""
    divergencias, avisos = [], []
    refs = referencias_layout()
    vistos = set()
    for s in SLOTS:
        if "arte_de" in s and s["arte_de"] not in SLOT:
            divergencias.append(f"{s['id']}: arte_de aponta para slot inexistente '{s['arte_de']}'")
        for a in s["alvos"]:
            for c in a.get("cobrir", []):
                if "ia" in c:
                    if c["ia"]["slot"] not in SLOT:
                        divergencias.append(f"{s['id']}: cobertura por IA aponta para slot inexistente '{c['ia']['slot']}'")
                    rx0, ry0, rx1, ry1 = c["ia"]["recorte"]
                    x0, y0, x1, y1 = c["ret"]
                    if not (rx0 <= x0 and ry0 <= y0 and x1 <= rx1 and y1 <= ry1):
                        divergencias.append(f"{s['id']}: {a['caminho']}: ret {c['ret']} fora do recorte {c['ia']['recorte']}")
                    continue
                pk = base.base if c.get("fonte_pacote") == "base" and hasattr(base, "base") else base
                if pk.find(c["fonte"].lower()) is None:
                    divergencias.append(f"{s['id']}: fonte de cobertura {c['fonte']} não existe no pacote base")
            nome = a["caminho"].lower()
            if nome in vistos:
                divergencias.append(f"{s['id']}: alvo repetido {a['caminho']}")
            vistos.add(nome)
            e = base.find(nome)
            if e is None:
                divergencias.append(f"{s['id']}: {a['caminho']} não existe no pacote base")
                continue
            data = base.read(e)
            try:
                im = abrir_imagem(data)
            except Exception as ex:
                divergencias.append(f"{s['id']}: {a['caminho']} não decodifica ({ex})")
                continue
            if im.size != (a["largura"], a["altura"]):
                divergencias.append(f"{s['id']}: {a['caminho']} tamanho real {im.size[0]}x{im.size[1]}, "
                                    f"manifesto {a['largura']}x{a['altura']}")
            fmt = {"JPEG": "jpg", "TGA": "tga", "PNG": "png", "DDS": "dds"}.get(im.format, im.format)
            if fmt != a["formato"]:
                divergencias.append(f"{s['id']}: {a['caminho']} formato real {fmt}, manifesto {a['formato']}")
            alpha_real = tem_transparencia(im)
            if alpha_real != a["alpha"]:
                divergencias.append(f"{s['id']}: {a['caminho']} alpha real {alpha_real}, manifesto {a['alpha']}")
            if fmt == "tga":
                tipo, bpp, _ = info_tga(data)
                if tipo not in (2, 10):
                    divergencias.append(f"{s['id']}: {a['caminho']} TGA tipo {tipo} não suportado")
            ref = a.get("referencia", s.get("referencia", "layout"))
            if ref == "layout" and nome.split("\\", 1)[1] not in refs:
                avisos.append(f"{s['id']}: {a['caminho']} não é citado por nenhum XML do layout")
    if verbose:
        for d in divergencias:
            print("  DIVERGÊNCIA:", d)
        for w in avisos:
            print("  aviso:", w)
    return divergencias


def cmd_verificar(args):
    conferir_base()
    n = sum(len(s["alvos"]) for s in SLOTS)
    if args.origem:
        m = Montagem(args.origem)
        try:
            m.camada_servidor()
            print(f"Manifesto: {len(SLOTS)} slots, {n} alvos. Base: {caminho('base_pck')} + servidor")
            div = verificar_manifesto(m.surf)
        finally:
            m.fechar()
        if div:
            sys.exit(f"{len(div)} divergência(s).")
        print("Manifesto OK contra a base combinada com o servidor.")
        return
    with Pck(caminho("base_pck")) as base:
        print(f"Manifesto: {len(SLOTS)} slots, {n} alvos. Base: {caminho('base_pck')}")
        div = verificar_manifesto(base)
    if div:
        sys.exit(f"{len(div)} divergência(s).")
    print("Manifesto OK: todos os alvos existem e batem em tamanho, formato e alpha.")


# ================================================================ empacotar

def montar_pacote(destino, novos, base_path=None, conferir=abrir_imagem):
    """Copia o pacote da versão base para destino e aplica 'novos'. Verifica o resultado.
    A versão base nunca é escrita."""
    base_path = base_path or caminho("base_pck")
    antes = carimbo(base_path)
    hash_antes = sha256(base_path)
    tmp = destino + ".tmp"
    shutil.copyfile(base_path, tmp)
    with Pck(tmp, "r+b") as p:
        contagem = p.count
        p.replace_files(novos)
    with Pck(tmp) as p:
        if p.count != contagem:
            raise PckError(f"contagem de entradas mudou ({contagem} -> {p.count})")
        for nome, dados in novos.items():
            lido = p.read_name(nome)
            if lido != dados:
                raise PckError(f"conteúdo divergente em {nome}")
            if conferir:
                conferir(lido)
    if carimbo(base_path) != antes or sha256(base_path) != hash_antes:
        raise PckError(f"a versão base foi alterada! ({base_path})")
    os.replace(tmp, destino)
    print(f"  conferido: {len(novos)} arquivos, {contagem} entradas, base intacta (sha256 {hash_antes[:12]}…)")


# ================================================================ origem do servidor

def validar_origem(pasta):
    """Confere a instalação original do servidor (somente leitura). Devolve {arquivo: carimbo}."""
    pasta = os.path.abspath(pasta)
    if not os.path.isdir(pasta):
        sys.exit(f"Origem do servidor não encontrada: {pasta}. Nada foi feito.")
    surf = os.path.join(pasta, "surfaces.pck")
    if not os.path.isfile(surf):
        sys.exit(f"A origem não tem surfaces.pck: {pasta}. Nada foi feito.")
    try:
        with Pck(surf) as p:
            if p.count < 1000:
                raise PckError(f"só {p.count} entradas")
    except (PckError, struct.error, OSError) as ex:
        sys.exit(f"surfaces.pck da origem ilegível ({ex}). Nada foi feito.")
    if os.path.abspath(caminho("jogo")).lower() == pasta.lower():
        sys.exit("A origem não pode ser a própria instalação com a interface. Nada foi feito.")
    exe_o, exe_j = os.path.join(pasta, "ElementClient.exe"), os.path.join(caminho("jogo"), "ElementClient.exe")
    if os.path.isfile(exe_o) and os.path.isfile(exe_j) and os.path.getsize(exe_o) != os.path.getsize(exe_j):
        print("Aviso: o ElementClient.exe da origem é diferente do da instalação com a interface "
              "(versões diferentes do cliente?).")
    arquivos = [surf, os.path.join(pasta, "interfaces.pck"), exe_o]
    return {a: carimbo(a) for a in arquivos if os.path.isfile(a)}


def conferir_origem_intacta(carimbos):
    for a, c in carimbos.items():
        if carimbo(a) != c:
            sys.exit(f"ATENÇÃO: {a} mudou durante a execução (o launcher estava atualizando?).")


# ================================================================ montagem em camadas

class Desenho:
    """Janelas do desenho do tema (entradas\\desenho\\), lidas pelo mesmo nome que têm no interfaces.pck."""

    def __init__(self, pasta):
        self.pasta = pasta
        if not os.path.isdir(os.path.join(pasta, "interfaces")):
            sys.exit(f"Falta o desenho do tema em {pasta} (interfaces\\*.xml). "
                     "Ele vem no repositório, em entradas\\desenho\\; nada foi gravado.")

    def _caminho(self, nome):
        return os.path.join(self.pasta, *nome.split("\\"))

    def find(self, nome):
        caminho_ = self._caminho(nome)
        return caminho_ if os.path.isfile(caminho_) else None

    def read_name(self, nome):
        if not self.find(nome):
            sys.exit(f"Falta a janela do desenho do tema: {self._caminho(nome)}; nada foi gravado.")
        with open(self._caminho(nome), "rb") as f:
            return f.read()


class Montagem:
    """pacote = base Yakuza ⊕ servidor ⊕ tema ⊖ sobras (ver DOCUMENTACAO.md)."""

    def __init__(self, origem=None, camada=None):
        # camada: até onde vão as personalizações de janelas sobre o interfaces.pck do servidor (0 = nenhuma);
        # None = caminho antigo (base recriada + ajustes), sem camadas
        self.camada = TEMA.get("camada_janelas") if camada is None else camada
        if self.camada not in (None, 0, 1, 2):
            sys.exit(f"Camada {self.camada} das janelas ainda não existe (0 a 2). Nada foi gravado.")
        self.origem = os.path.abspath(origem) if origem else None
        self.carimbos = validar_origem(self.origem) if self.origem else {}
        self.base = Pck(caminho("base_pck"))
        caminho_if = caminho("interfaces_pck")
        if self.camada is not None and self.origem:  # as janelas partem do servidor
            caminho_if = os.path.join(self.origem, "interfaces.pck")
        self.base_if = Pck(caminho_if)
        self.srv = Pck(os.path.join(self.origem, "surfaces.pck")) if self.origem else None
        self.srv_if = Pck(os.path.join(self.origem, "interfaces.pck")) \
            if self.origem and os.path.isfile(os.path.join(self.origem, "interfaces.pck")) else None
        self.surf = SV.Mescla(self.base)
        self.inter = SV.Mescla(self.base_if)
        self.rel = {"origem": self.origem, "assinatura": None, "novos": 0, "atlas": {}, "sempre": [],
                    "so_do_servidor": 0, "mapas_descartados": [], "sobras_surfaces": [], "sobras_interfaces": []}
        self.icones = {}

    def fechar(self):
        for p in (self.base, self.base_if, self.srv, self.srv_if):
            if p:
                p.close()

    def camada_servidor(self):
        if not self.srv:
            return None
        print(f"Camada do servidor ({self.origem})...")
        so = TEMA.get("servidor", {}).get("so_do_servidor", [])
        conflito = sorted(a["caminho"] for s in SLOTS for a in s["alvos"] if SV._casa(a["caminho"].lower(), so))
        if conflito:
            raise PckError("regra so_do_servidor atinge arquivos do tema: " + ", ".join(conflito[:10]))
        r = SV.montar_camada_servidor(self.surf, self.srv, TEMA.get("servidor", {}))
        self.icones = r.pop("_icones")
        self.rel.update({"assinatura": r["assinatura"], "novos": len(r["novos"]), "sempre": r["sempre"],
                         "atlas": {k: v for k, v in r["atlas"].items() if v["modo"] != "base"},
                         "so_do_servidor": len(r["so_do_servidor"]), "mapas_descartados": r["descartados"]})
        print(f"  arquivos novos do servidor: {len(r['novos'])}")
        if so:
            print(f"  mapas de instância: {len(r['so_do_servidor'])} do servidor, {len(r['descartados'])} descartados")
        for k, v in self.rel["atlas"].items():
            print(f"  iconlist_{k}: {v['modo']} (+{v['novos']} ícones)")
        print(f"  assinatura da camada: {r['assinatura'][:16]}…")
        self.mapas_eventos()
        self.janelas_novas()
        return r["assinatura"]

    def janelas_novas(self):
        """Janelas que só o servidor tem e o tema.json manda trazer (servidor.interfaces_do_servidor)."""
        padroes = [p.lower() for p in TEMA.get("servidor", {}).get("interfaces_do_servidor", [])]
        if not padroes or not self.srv_if:
            return
        novas = [k for k in self.srv_if.names() if SV._casa(k, padroes) and self.base_if.find(k) is None]
        for k in sorted(novas):
            self.inter.definir(k, self.srv_if.read_name(k))
        self.rel["janelas_do_servidor"] = len(novas)
        print(f"  janelas novas do servidor no interfaces.pck: {len(novas)}")

    def mapas_eventos(self):
        """Mapas de instância editados, guardados no tema, no lugar dos que vêm do servidor."""
        cfg = TEMA["mapas"].get("eventos")
        if not cfg:
            return
        for nome in cfg["arquivos"]:
            p = os.path.join(PJ.INSTANCIAS, nome)
            if not os.path.isfile(p):
                raise PckError(f"mapa de evento não encontrado: {p}")
            with open(p, "rb") as f:
                self.surf.definir(f"surfaces\\ingame\\{nome}", f.read())
        print(f"  mapas de eventos do tema: {', '.join(cfg['arquivos'])}")

    def sobras(self):
        cfg = TEMA.get("sobras", {})
        protegidos_s = [a["caminho"].lower() for s in SLOTS for a in s["alvos"]]
        if TEMA.get("direcoes_minimapa"):
            protegidos_s.append(TEMA["direcoes_minimapa"]["arquivo"].lower())
        self.rel["sobras_surfaces"] = SV.remover_sobras(self.surf, cfg.get("surfaces", []), protegidos_s) \
            + self.rel["mapas_descartados"]
        if self.camada is not None:  # nada do servidor é removido do interfaces.pck
            print(f"  sobras removidas: surfaces {len(self.rel['sobras_surfaces'])}; interfaces.pck inteiro do servidor")
            return
        import fnmatch
        protegidos_i = [self.base_if.name(e) for e in self.base_if.entries
                        if any(fnmatch.fnmatch(self.base_if.name(e), r["arquivos"].lower())
                               for r in TEMA.get("layout_texto", []))]
        do_srv = set(self.srv_if.names()) if self.srv_if else ()
        if cfg.get("xml_inalcancavel") and not do_srv:
            print("  aviso: sem a origem do servidor, a regra de layouts inalcançáveis não é aplicada")
        self.rel["sobras_interfaces"] = SV.remover_sobras(
            self.inter, cfg.get("interfaces", []), protegidos_i,
            xml_regra=bool(cfg.get("xml_inalcancavel") and do_srv),
            exe_path=os.path.join(caminho("jogo"), "ElementClient.exe"), do_servidor=do_srv)
        print(f"  sobras removidas: surfaces {len(self.rel['sobras_surfaces'])}, "
              f"interfaces {len(self.rel['sobras_interfaces'])}")

    def tema(self):
        print("Validando manifesto...")
        div = verificar_manifesto(self.surf, verbose=True)
        if div:
            sys.exit(f"{len(div)} divergência(s); nada foi gravado.")
        previa, pendentes, usados = {}, [], 0
        for s in SLOTS:
            arte_path = arte_do_slot(s)
            if not arte_path:
                pendentes.append(s["id"])
                continue
            arte = Image.open(arte_path)
            arte.load()
            dados, imagens = montar_alvos(s, arte, self.surf)  # originais lidos da mescla
            for k, v in dados.items():
                self.surf.definir(k, v)
            previa.update(imagens)
            usados += 1
        self.marcacoes(previa, pendentes)
        if self.camada is None:
            self.direcoes(previa)
            novos_if, relatorio = montar_layouts(self.inter, self.srv_if)
        elif self.camada == 0:
            print("  camada 0: janelas iguais às do servidor")
            novos_if, relatorio = {}, []
        else:
            novos_if, relatorio = montar_layouts(self.inter, so_texto=True)
        for k, v in novos_if.items():
            self.inter.definir(k, v)
        if self.camada and self.camada >= 2:
            self.personalizacoes(previa)
            self.fontes_anteriores()
        self.derivadas()
        self.cores_cla()
        if self.camada and self.camada >= 2:
            import titulos
            import acentos_menus
            with open(os.path.join(self.origem or caminho("elements_oficial"), "ElementClient.exe"), "rb") as f:
                fontes_cliente = TP.nomes_de_fonte_do_cliente(f.read())
            try:
                rel = titulos.aplicar(self.inter, TEMA, fontes_cliente)
            except titulos.ErroCabecalho as ex:
                sys.exit(f"ERRO: {ex}. Nada foi gravado.")
            if FUNDO_BUILDS in self.surf.names():
                self.surf.definir(FUNDO_BUILDS, fundo_preto_builds(self.surf.read_name(FUNDO_BUILDS)))
            with open(os.path.join(SAIDA, "titulos.json"), "w", encoding="utf-8") as arquivo:
                json.dump(rel, arquivo, ensure_ascii=False, indent=2)
            print(f"  títulos: {len(rel['ajustados'])} ajustados e {len(rel['padronizados'])} padronizados "
                  f"(cor e centro vertical) em {rel['examinados']} janelas")
            acentos_menus.aplicar(self.surf, TEMA.get("acentos_menus", {}), abrir_imagem, gravar_tga)
            import prompt_grupo
            prompt_grupo.aplicar_confirmacoes(self.inter, self.surf, TEMA["personalizacoes"]["botao_padrao"])
            prompt_grupo.aplicar_grupo(self.inter, self.surf)
            if self.srv_if:  # depois dos títulos, que ainda procuram alguns textos do servidor
                try:
                    n = TD.aplicar(self.inter, self.srv_if, TD.ler())
                except TD.ErroTraducao as ex:
                    sys.exit(f"ERRO: {ex}.")
                print(f"  textos do registro de traduções: {n}")
            import camada_padrao
            self.base_visual = camada_padrao.aplicar(sys.modules[__name__], self.inter, self.surf, self.base)
        print(f"  tema: {usados} slots, {len(novos_if)} layouts ajustados")
        for nome, n in relatorio:
            print(f"    {nome}: {n} ajuste(s)")
        if pendentes:
            print(f"  pendentes ({len(pendentes)}, mantida a arte da versão base): {', '.join(pendentes)}")
        return previa

    def personalizacoes(self, previa):
        """Desenho do tema sobre as janelas do servidor listadas em tema.json -> personalizacoes (até a camada)."""
        cfg = TEMA.get("personalizacoes", {})
        tema = Desenho(PJ.DESENHO)
        ativas = [j for j in cfg.get("janelas", []) if j["camada"] <= self.camada]
        relatorio = {}
        with open(os.path.join(self.origem or caminho("elements_oficial"), "ElementClient.exe"), "rb") as f:
            fontes = TP.nomes_de_fonte_do_cliente(f.read())
        for j in ativas:
            nome = f"interfaces\\{j['janela']}.xml".lower()
            if self.inter.find(nome) is None:
                sys.exit(f"personalizacoes: {nome} não existe no interfaces.pck do servidor; nada foi gravado.")
            desenho = tema.read_name(nome)
            texto, enc, bom = decodificar_xml(self.inter.read_name(nome))
            # só os textos do desenho do tema mudam de nome de fonte; o que é só do servidor fica como está
            t_des, enc_des, bom_des = decodificar_xml(desenho)
            t_des = TP.trocar_fontes(t_des, fontes)
            if j.get("modo") == "tema":  # escolha do usuário: a janela do tema como era, só com os ajustes
                nomes = re.compile(r'<\w+ Name="([^"]*)"')
                novo, enc, bom = t_des, enc_des, bom_des
                rel = {"faltam_do_servidor": sorted(set(nomes.findall(texto)) - set(nomes.findall(novo)))}
            elif j.get("modo") == "servidor":  # a janela do servidor, só com os ajustes
                novo, rel = texto, {}
            else:
                # Descartar só a versão antiga, antes da fusão. Se existir no servidor, o controle fica intacto.
                for controle in j.get("ignorar_no_desenho", []):
                    t_des, n = remover_controle(t_des, controle)
                    if n != 1:
                        sys.exit(f"{nome}: esperado um controle {controle} no desenho, encontrados {n}.")
                novo, rel = TP.transplantar(texto, t_des, j.get("moldura") == "tema")
                if j.get("fundo") == "tema":
                    novo = TP.fundo_do_tema(novo, t_des)
                if j.get("ordem") == "tema":
                    novo = TP.reordenar(novo, t_des)
            for r in j.get("ajustes", []):  # o que o transplante não resolve: posição, imagem ou controle
                novo, _n = aplicar_regra_layout(novo, r, nome)
            if j.get("moldura_imagem"):
                novo = TP.para_o_fundo(TP.imagem_da_moldura(novo, j["moldura_imagem"]), "Img_Title")
            self.inter.definir(nome, bom + novo.encode(enc))
            relatorio[j["janela"]] = rel
            if j["janela"] == "map":  # as letras acompanham o tamanho do minimapa do tema
                self.direcoes(previa)
        # Nas janelas validadas, só os botões comuns acompanham o padrão global.
        validadas = {f"interfaces\\{j['janela']}.xml".lower() for j in cfg.get("janelas", []) if "area" not in j}
        estilo = cfg.get("imagens_do_estilo", [])
        trocadas = 0
        if self.camada >= 2 and (estilo or cfg.get("botao_padrao")):
            for nome in self.inter.names():
                if not nome.endswith(".xml"):
                    continue
                try:
                    texto, enc, bom = decodificar_xml(self.inter.read_name(nome))
                except (UnicodeDecodeError, ValueError):
                    continue
                novo = texto if nome in validadas else TP.trocar_imagens(texto, estilo)[0]
                if cfg.get("botao_padrao"):
                    novo = TP.botoes_padrao(novo, cfg["botao_padrao"])
                if novo != texto:
                    self.inter.definir(nome, bom + novo.encode(enc))
                    trocadas += 1
        print(f"  visual vermelho nas imagens do servidor: {trocadas} janela(s)")
        trad = cfg.get("traducao") if self.camada >= 2 else None
        if trad:
            quantos = 0
            for nome in self.inter.names():
                m = re.fullmatch(r"interfaces\\([^\\]+)\.xml", nome)
                if not m or not re.fullmatch(trad["janelas"], m.group(1)):
                    continue
                texto, enc, bom = decodificar_xml(self.inter.read_name(nome))
                novo, n = TP.traduzir(texto, trad["textos"])
                if n:
                    self.inter.definir(nome, bom + novo.encode(enc))
                    quantos += n
            print(f"  textos traduzidos: {quantos}")
        with open(os.path.join(SAIDA, "transplante.json"), "w", encoding="utf-8") as f:
            json.dump(relatorio, f, ensure_ascii=False, indent=1)
        print(f"  desenho do tema em {len(ativas)} janela(s); o que revisar: saida\\tema\\transplante.json")

    def fontes_anteriores(self):
        """As letras voltam a ser as da interface anterior em todas as janelas: fonte, tamanho e negrito do desenho
        do tema nos controles de mesmo nome, e o nome da fonte na forma que o cliente reconhece. As janelas tc126_*
        são novas do servidor e ficam como vieram."""
        cfg = TEMA.get("personalizacoes", {})
        if not cfg.get("fontes_anteriores"):
            return
        # Tamanhos explícitos (como o título de proteção) têm precedência sobre a fonte herdada.
        tamanhos = {}
        for j in cfg.get("janelas", []):
            if j["camada"] <= self.camada:
                for regra in j.get("ajustes", []):
                    for ctl, attrs in regra.get("texto_controles", {}).items():
                        if "FontSize" in attrs:
                            tamanhos.setdefault(j["janela"] + ".xml", {})[ctl] = attrs["FontSize"]
        with open(os.path.join(self.origem or caminho("elements_oficial"), "ElementClient.exe"), "rb") as f:
            fontes = TP.nomes_de_fonte_do_cliente(f.read())
        mudadas = 0
        tema = Desenho(PJ.DESENHO)
        for e in list(self.inter.entries):
            nome = self.inter.name(e)
            base = nome.split("\\")[-1]
            if not nome.lower().endswith(".xml") or base.lower().startswith("tc126_") or "version01" in nome.lower():
                continue
            try:
                texto, enc, bom = decodificar_xml(self.inter.read_name(nome))
                desenho = decodificar_xml(tema.read_name(nome))[0] if tema.find(nome) is not None else None
                novo = TP.fontes_do_desenho(texto, desenho) if desenho else texto
                for ctl, tamanho in tamanhos.get(base, {}).items():
                    novo = ajustar_texto_controle(novo, nome, ctl, {"FontSize": tamanho})
            except ValueError:
                continue  # XML que não é janela (sem <DIALOG>) fica como está
            novo = TP.trocar_fontes(novo, fontes)
            if novo != texto:
                self.inter.definir(nome, bom + novo.encode(enc))
                mudadas += 1
        print(f"  fontes da interface anterior em {mudadas} janela(s)")

    def derivadas(self):
        """Texturas feitas por código a partir de outra do pacote (tema.json -> texturas_derivadas): recorte, tamanho,
        opacidade e tela transparente. Ex.: os botões discretos da janela de grupo e o aviso de carta do minimapa."""
        for d in TEMA.get("texturas_derivadas", []):
            fonte = self.srv if d.get("do_servidor") and self.srv else self.surf
            orig = fonte.read_name(d["de"])
            im = abrir_imagem(orig).convert("RGBA")
            if d.get("placa"):  # desenhada do zero; a origem só dá o formato do arquivo
                im = placa.desenhar(d["placa"])
            if d.get("borda_vermelha"):
                margem = d["borda_vermelha"]
                pixels = np.array(im)
                rgb = pixels[:, :, :3]
                # Só os filetes coloridos. Preservar preto, sombra, centro e todo o canal alfa.
                filetes = rgb.max(axis=2) != rgb.min(axis=2)
                filetes[margem:-margem, margem:-margem] = False
                intensidade = d.get("intensidade_borda", 1.0)
                if not 0 <= intensidade <= 1:
                    raise ValueError("intensidade_borda deve estar entre 0 e 1")
                brilho = np.rint(rgb[filetes].max(axis=1) * intensidade).astype(np.uint8)
                rgb[filetes] = np.column_stack((brilho, brilho // 5, brilho // 5))
                im = Image.fromarray(pixels)
            if d.get("alargar"):
                # Título largo sem distorcer: pontas e enfeite central intactos, só as faixas lisas entre eles esticam.
                def esticar(faixa, largura_nova, altura_nova):  # alfa pré-multiplicado: a cor não desbota
                    return faixa.convert("RGBa").resize((largura_nova, altura_nova), Image.LANCZOS).convert("RGBA")

                al = d["alargar"]
                ce, cd = al["cap_esq"], al["cap_dir"]
                c0, c1 = al["centro"]
                fe, fd = al["faixa_esq"], al["faixa_dir"]
                lar = al["largura"]
                vao = (lar - ce - cd - (c1 - c0)) // 2
                altura = im.height
                nova = Image.new("RGBA", (lar, altura), (0, 0, 0, 0))
                nova.paste(im.crop((0, 0, ce, altura)), (0, 0))
                nova.paste(esticar(im.crop((fe[0], 0, fe[1], altura)), vao, altura), (ce, 0))
                nova.paste(im.crop((c0, 0, c1, altura)), (ce + vao, 0))
                nova.paste(esticar(im.crop((fd[0], 0, fd[1], altura)), lar - ce - cd - (c1 - c0) - vao, altura),
                           (ce + vao + (c1 - c0), 0))
                nova.paste(im.crop((im.width - cd, 0, im.width, altura)), (lar - cd, 0))
                im = nova
            if d.get("tom_vermelho"):
                # Leva só os pixels avermelhados e coloridos ao matiz e à saturação das demais molduras.
                t = d["tom_vermelho"]
                pixels = np.array(im).astype(np.float32) / 255
                r, g, b = pixels[:, :, 0], pixels[:, :, 1], pixels[:, :, 2]
                vmax, vmin = pixels[:, :, :3].max(axis=2), pixels[:, :, :3].min(axis=2)
                sat = np.where(vmax > 0, (vmax - vmin) / np.maximum(vmax, 1e-6), 0)
                alvo = (sat > 0.15) & (r >= g) & (r >= b)
                sat2 = np.clip(sat * t.get("ganho_saturacao", 1.3), 0, 1)
                val = vmax * t.get("fator_brilho", 1.0)
                h = t["matiz"] % 1.0
                hh = h * 6
                k = int(hh) % 6
                f = hh - int(hh)
                p_, q_, t_ = val * (1 - sat2), val * (1 - sat2 * f), val * (1 - sat2 * (1 - f))
                rgb = {0: (val, t_, p_), 1: (q_, val, p_), 2: (p_, val, t_), 3: (p_, q_, val),
                       4: (t_, p_, val), 5: (val, p_, q_)}[k]
                for i in range(3):
                    pixels[:, :, i] = np.where(alvo, rgb[i], pixels[:, :, i])
                im = Image.fromarray((pixels * 255).clip(0, 255).astype(np.uint8))
            if d.get("borda_interna"):
                # Borda colorida e escurecimento nas margens, para a arte não terminar seca contra a moldura.
                b = d["borda_interna"]
                pixels = np.array(im).astype(np.float32)
                altura, largura = pixels.shape[:2]
                ys, xs = np.mgrid[0:altura, 0:largura]
                dist = np.minimum(np.minimum(xs, ys), np.minimum(largura - 1 - xs, altura - 1 - ys)).astype(np.float32)
                peso = (1 - np.clip(dist / b["sombra"], 0, 1)) * b.get("intensidade", 0.5)
                tinta = np.array(b.get("tinta", [50, 8, 12]), dtype=np.float32)
                pixels[:, :, :3] = pixels[:, :, :3] * (1 - peso[..., None]) + tinta * peso[..., None]
                linha = dist < b["largura"]
                pixels[linha, :3] = np.array(b["cor"], dtype=np.float32)
                pixels[linha, 3] = np.maximum(pixels[linha, 3], 255)
                im = Image.fromarray(pixels.clip(0, 255).astype(np.uint8))
            if d.get("recorte"):
                x0, y0, x1, y1 = d["recorte"]
                if not (0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height):
                    sys.exit(f"texturas_derivadas: recorte {d['recorte']} fora de {d['de']} ({im.width}x{im.height}); "
                             "nada foi gravado.")
                im = im.crop((x0, y0, x1, y1))
            for r in d.get("remendos", []):
                im = remendar_colunas(im, r, d["de"])
            if d.get("tamanho"):
                im = im.resize(tuple(d["tamanho"]), Image.LANCZOS)
            if d.get("opacidade", 1) != 1:
                im.putalpha(im.getchannel("A").point(lambda v, o=d["opacidade"]: int(round(v * o))))
            if d.get("tela"):  # tela transparente maior, com a imagem no canto inferior direito
                tw, th = d["tela"]
                if not (isinstance(tw, int) and isinstance(th, int) and tw >= im.width and th >= im.height):
                    sys.exit(f"texturas_derivadas: tela {d['tela']} menor que a imagem de {d['de']} "
                             f"({im.width}x{im.height}); nada foi gravado.")
                tela = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                tela.paste(im, tuple(d["posicao"]) if d.get("posicao") else (tw - im.width, th - im.height))
                im = tela
            if d.get("escrita"):  # texto desenhado na própria arte: o cliente ignora tamanho e negrito do XML
                e = d["escrita"]
                fonte = ImageFont.truetype(e.get("fonte", "arialbd.ttf"), e["tamanho"])
                ImageDraw.Draw(im).text(tuple(e["centro"]), e["texto"], font=fonte, anchor="mm", fill=tuple(e["cor"]),
                                        stroke_width=e.get("contorno", 1), stroke_fill=(0, 0, 0, 255))
            self.surf.definir(d["para"].lower(), gravar(im, {"formato": d["para"].rsplit(".", 1)[1].lower()}, orig))
        if TEMA.get("texturas_derivadas"):
            print(f"  texturas derivadas: {len(TEMA['texturas_derivadas'])}")

    def cores_cla(self):
        """Peças e cores de texto aprovadas passam para o vermelho do clã (tema.json -> cores_cla). Por último, para
        partir da versão que já iria para o pacote. Relatório em saida\\cores_cla.json."""
        cfg = TEMA.get("cores_cla")
        if not cfg:
            return
        iguais_srv = set()  # layouts que hoje vão iguais aos do servidor: mudar a cor faz a interface substituí-los
        try:
            candidatos = [t["layout"].lower() for t in cfg.get("textos", [])] + \
                [n.lower() for n in CC.alvos_preservacao(self.inter, cfg)]
        except CC.CoresErro as ex:
            sys.exit(f"Cores do clã: {ex}; nada foi gravado.")
        if self.srv_if:
            for k in candidatos:
                if self.srv_if.find(k) is not None and self.inter.find(k) is not None \
                        and self.srv_if.read_name(k) == self.inter.read_name(k):
                    iguais_srv.add(k)
        # na camada 0 só as peças (texturas) mudam de cor; as mudanças nos XML são jogadas fora
        janelas = SV.Mescla(self.base_if) if self.camada == 0 else self.inter
        try:
            uso = CC.janelas_por_textura(self.inter)
            CC.guardar_origens(self.surf, cfg, PASTA_ORIGENS_CORES, uso)
            rel = CC.aplicar(self.surf, janelas, cfg, uso)
        except CC.CoresErro as ex:
            sys.exit(f"Cores do clã: {ex}; nada foi gravado.")
        rel["janelas_novas"] = sorted({t["layout"] for t in rel["textos"]
                                       if t["cores_trocadas"] and t["layout"].lower() in iguais_srv}
                                      | {n for n in rel["layouts_preservados"] if n.lower() in iguais_srv})
        if rel["janelas_novas"]:
            print(f"  aviso: janelas que passam a ser substituídas por causa da cor do texto ou das cópias originais: "
                  f"{', '.join(rel['janelas_novas'])}")
        self.rel["cores_cla"] = {"recoloridas": len(rel["pecas"]), "recusadas": len(rel["recusadas"])}
        with open(os.path.join(SAIDA, "cores_cla.json"), "w", encoding="utf-8") as f:
            json.dump({**rel, "data": agora()}, f, ensure_ascii=False, indent=1)
        trocas = sum(t["cores_trocadas"] for t in rel["textos"])
        print(f"  cores do clã: {len(rel['pecas'])} peça(s) recolorida(s), {trocas} cor(es) de texto; "
              f"{len(rel['preservadas'])} cópia(s) original(is) em {len(rel['layouts_preservados'])} janela(s) preservada(s)")
        if rel["recusadas"]:
            print(f"  AVISO: {len(rel['recusadas'])} peça(s) de cores_cla ficaram com a cor original "
                  f"(não aprovadas ou mudaram na origem); veja saida\\cores_cla.json e rode 'cores prancha'")

    def direcoes(self, previa):
        """Letras de direção do minimapa geradas por código (tema.json -> direcoes_minimapa)."""
        try:
            r = montar_direcoes(self.surf)
        except ErroDirecoes as ex:
            sys.exit(f"Direções do minimapa: {ex}; nada foi gravado.")
        if not r:
            return
        caminho_arq, dados, im = r
        self.surf.definir(caminho_arq, dados)
        previa[TEMA["direcoes_minimapa"]["arquivo"]] = im
        pv = os.path.join(SAIDA, "previa_direcoes_minimapa.png")
        fundo = Image.new("RGBA", im.size, (90, 110, 120, 255))
        fundo.alpha_composite(im)
        fundo.resize((im.width * 2, im.height * 2), Image.NEAREST).save(pv)
        print(f"  direções do minimapa: variante {TEMA['direcoes_minimapa']['variante_ativa']} "
              f"({im.width}x{im.height}); prévia: {pv}")

    def marcacoes(self, previa, pendentes):
        """Mantém o mapa detalhado do servidor e marca os world bosses no mapa M."""
        cfg = TEMA.get("mapas", {})
        if not cfg:
            return
        print("Mapas:")
        # O cliente já desenha os materiais. Os DDS entram pela camada so_do_servidor.
        rel = {"materiais_tiles": 0}
        cb = cfg["bosses"]
        with open(os.path.join(PJ.RECEITAS, cb["arquivo"]), encoding="utf-8") as f:
            bosses = json.load(f)
        marcadores, avisos_mk = marcadores_boss(cb["marcador_px"], cb["cores_tier"])
        for a in avisos_mk:
            print(f"  aviso: {a}")
        alvo = cb["alvo"]
        orig = self.surf.read_name(alvo)
        proibidas = [tuple(c["ret"]) for s in SLOTS if s["id"] == "selo" for a in s["alvos"]
                     if a["caminho"].lower() == alvo.lower() for c in a.get("cobrir", [])]
        base_im = MP.abrir(orig).convert("RGBA")
        reg_leg = []
        if cfg.get("legenda"):
            reg_leg = [MP.desenhar_legenda(base_im, cfg["legenda"], marcadores, cb)]
            proibidas += reg_leg
        try:
            im, regioes, avisos, erro = MP.desenhar_bosses(base_im, bosses, cb, marcadores, proibidas)
        except ValueError as ex:
            sys.exit(f"Mapa M: {ex}; nada foi gravado.")
        regioes = reg_leg + regioes
        novo, alinhadas = MP.editar_dds(orig, im, regioes)
        MP.conferir_fora(orig, novo, alinhadas)
        self.surf.definir(alvo.lower(), novo)
        previa[alvo] = MP.abrir(novo)
        print(f"  bosses: {len(bosses['bosses'])} no mapa M (erro do ajuste {erro:.1f} px)")
        for a in avisos:
            print(f"    aviso: {a}")
        pm = os.path.join(SAIDA, "previa_mapa_m.jpg")
        previa[alvo].convert("RGB").crop((250, 150, 800, 720)).resize((1100, 1140), Image.LANCZOS).save(pm, quality=90)
        print(f"  prévia: {pm}")
        rel["bosses"] = len(bosses["bosses"])
        with open(os.path.join(SAIDA, "mapas.json"), "w", encoding="utf-8") as f:
            json.dump(rel, f, ensure_ascii=False, indent=1)

    def gravar_base_do_visual(self):
        """As texturas de antes da camada padrão, de onde o visual.py faz as outras opções."""
        import camada_padrao
        camada_padrao.gravar_base(SAIDA, getattr(self, "base_visual", None))

    def gravar(self):
        self.gravar_base_do_visual()
        for nome, mescla, conferir in (("surfaces.pck", self.surf, abrir_imagem),
                                       ("interfaces.pck", self.inter, conferir_xml)):
            destino = os.path.join(SAIDA, nome)
            tmp = destino + ".tmp"
            registro = {}
            print(f"Gravando {destino} ({len(mescla.ordem)} entradas)...", flush=True)
            modelo = self.base if nome == "surfaces.pck" else self.base_if
            n = gravar_novo(tmp, mescla.itens(registro), modelo)
            with Pck(tmp) as p:
                if p.count != n or n != len(registro):
                    raise PckError(f"{nome}: contagem divergente ({p.count} / {n} / {len(registro)})")
                base_p = self.base if nome == "surfaces.pck" else self.base_if
                removidas = set(self.rel["sobras_surfaces" if nome == "surfaces.pck" else "sobras_interfaces"])
                faltando = [base_p.name(e) for e in base_p.entries
                            if base_p.name(e) not in removidas and p.find(base_p.name(e)) is None]
                if faltando:
                    raise PckError(f"{nome}: entradas da base perdidas: {faltando[:5]}")
                for e in p.entries:
                    k = p.name(e)
                    d = p.read(e)
                    if SV.sha(d) != registro.get(k):
                        raise PckError(f"{nome}: conteúdo divergente em {k}")
            os.replace(tmp, destino)
            print(f"  conferido: {n} entradas relidas e iguais ao esperado "
                  f"(base {modelo.count} − sobras + novos)")

    def relatorio_json(self):
        p = os.path.join(SAIDA, "sincronizacao.json")
        if self.origem:
            import verificador as VF  # resumo do que a montagem não absorve sozinha (o verificador compara)
            resumo = {"interfaces": VF.resumo_interfaces(self.origem),
                      "efeitos_servidor": VF.resumo_efeitos_servidor(self.origem, carregar_json(
                          "efeitos.json")["arquivos"])}
            with open(p, "w", encoding="utf-8") as f:
                json.dump({**self.rel, "resumo": resumo, "data": agora()}, f, ensure_ascii=False, indent=2)
        elif os.path.exists(p):
            os.remove(p)


def avisar_receitas_divergentes():
    """Aviso (sem abortar) quando a mesma arma tem origem/modelo diferentes nas receitas completa e pública."""
    try:
        completa = {s["alvo"]: s for s in EL.SA.ler_receita(EL.SA.RECEITA)}
        publica = {s["alvo"]: s for s in EL.SA.ler_receita(EL.SA.RECEITA_PUBLICA)}
    except ValueError:
        return  # o erro da receita aparece na montagem
    for alvo, p in publica.items():
        c = completa.get(alvo)
        if c and (c.get("origem"), c.get("modelo")) != (p.get("origem"), p.get("modelo")):
            print(f"  aviso: a arma {alvo} tem origem/modelo diferentes em skins_armas.json e skins_armas_public.json")


def montar_elementos():
    """saida\\elements.data = base oficial + skins_armas.json. Aborta (sem tocar em saida) se a receita tiver erro."""
    print("Montando o elements.data (base oficial + skins_armas.json + torres_alcance.json + receitas extras)...")
    pasta_pcks = EL.pasta_pacotes(TEMA["caminhos"])
    so_skins = os.path.join(SAIDA, EL.PASTA_SO_SKINS)
    tmp_skins = so_skins + ".novo"
    if os.path.exists(tmp_skins):
        shutil.rmtree(tmp_skins)
    avisar_receitas_divergentes()
    try:
        # público primeiro (receita pública, sem o anel), numa pasta temporária; o so_skins só é trocado se o
        # completo também der certo
        info_skins = EL.montar(tmp_skins, pasta_pcks, receita=EL.SA.RECEITA_PUBLICA, mostrar=None, com_torres=False)
        info = EL.montar(SAIDA, pasta_pcks, mostrar=lambda s: print("  " + s.lstrip("\n")))
    except EL.ErroElementos as ex:
        shutil.rmtree(tmp_skins, ignore_errors=True)
        sys.exit(f"ERRO: {ex}")
    if os.path.exists(so_skins):
        shutil.rmtree(so_skins)
    os.replace(tmp_skins, so_skins)
    info["so_skins"] = {k: info_skins[k] for k in ("tamanho", "sha256", "assinatura")}
    print(f"  elements.data público (skins_armas_public.json, sem o anel): saida\\{EL.PASTA_SO_SKINS}\\{EL.NOME}, "
          f"skins {', '.join(str(s['alvo']) for s in info_skins['skins'])}, sha256 {info_skins['sha256'][:12]}…")
    t = info.get("torres")
    ext = [x.descrever(info[x.chave]) for x in EL.extras_registrados() if info.get(x.chave)]
    print(f"  elements.data (extras e jogo): base md5 {info['base']['md5'][:12]}…, "
          f"skins {', '.join(str(s['alvo']) for s in info['skins'])}, "
          + (f"{len(t['torres'])} torre(s) com anel, " if t else "")
          + "".join(f"{e}, " for e in ext)
          + f"sha256 {info['sha256'][:12]}…")
    if t:
        print(f"  extras: {t['pacote_apoio']['nome']} (sha256 {t['pacote_apoio']['sha256'][:12]}…) "
              f"e {len(t['soltos'])} arquivo(s) em saida\\{EL.PASTA_SOLTOS}\\ "
              f"(variante do anel: {t.get('variante', 'linha')})")
    return info


def assinatura_elementos():
    """Assinatura do elements.data atual (base + skins + torres e receitas extras, se estiverem ativas)."""
    return EL.assinatura_atual(pasta_pcks=EL.pasta_pacotes(TEMA["caminhos"]))


def empacotar(origem=None, montagem=None, camada=None):
    if not origem and montagem is None:
        sys.exit("O empacotar precisa da origem do servidor, de onde vêm os mapas de instância. "
                 f"Use: empacotar --origem \"{caminho('origem_servidor')}\". Nada foi gravado.")
    conferir_entradas_locais()
    print(f"Conferindo a {descricao_base()}...")
    conferir_base()
    elementos_info = montar_elementos()
    m = montagem or Montagem(origem, camada)
    m.rel["elementos"] = elementos_info
    try:
        if montagem is None:
            m.camada_servidor()
        m.sobras()
        previa = m.tema()
        if m.srv:
            import textos_imagem
            registro = TD.ler()
            n = textos_imagem.aplicar(m.surf, m.srv, registro, abrir_imagem, gravar_tga)
            print(f"  imagens com texto: {n} em português e {TD.aplicar_imagens(m.surf, m.srv, registro)} como no servidor")
        m.gravar()
        m.rel["gfx"] = montar_gfx()
        m.relatorio_json()
        gerar_previas(previa)
        if m.icones:
            p = SV.previa_icones(m.icones, os.path.join(SAIDA, "previa_icones_novos.png"))
            if p:
                print(f"  prévia: {p}")
        if m.camada and m.camada >= 2 and m.srv_if:
            inventario_traducoes(m.srv_if, m.origem, m.srv)
        if m.carimbos:
            conferir_origem_intacta(m.carimbos)
    finally:
        m.fechar()
    print(f"Pacotes prontos em {SAIDA}")
    return m.rel


PASTA_DECIDIR = os.path.join(TD.PASTA_PAGINA, "decidir")  # página gerada só enquanto há decisão em aberto


def inventario_traducoes(servidor, origem, surf_servidor):
    """Refaz o inventário de traduções a partir dos pacotes montados e mostra o que falta decidir ou registrar."""
    print("Inventário de traduções...", flush=True)
    registro = TD.ler()
    try:
        with Pck(os.path.join(SAIDA, "interfaces.pck")) as inter, Pck(os.path.join(SAIDA, "surfaces.pck")) as surf:
            r = TD.atualizar(servidor, registro, inter, surf, SAIDA, TEMA.get("versao_atual") or "", origem,
                             surf_servidor=surf_servidor)
            if TD.por_situacao(r, *TD.ABERTAS):
                print(f"  escolha em {pagina_de_decisao(r, registro, inter, surf, surf_servidor)}")
            else:
                shutil.rmtree(PASTA_DECIDIR, ignore_errors=True)
            import previa_janela
            apertados = previa_janela.conferir_encaixe(inter, registro)
    except TD.ErroTraducao as ex:
        sys.exit(f"ERRO: {ex}.")
    TD.mostrar(r)
    for x in apertados:
        print(f"  aviso: tradução que não encaixa: {x}")
    print(f"  {len(r['linhas'])} textos em {os.path.join(TD.PASTA_PAGINA, 'inventario', 'index.html')} e docs\\TRADUCOES.md")
    return r


def relatorio_de_mudancas(desde, destino_md=None):
    """Página e texto com tudo o que mudou da versão publicada 'desde' até a montagem de saida\\tema."""
    import previa_janela
    pasta = os.path.join(PJ.RAIZ, "distribuicao", "publica", desde)
    for n in ("interfaces.pck", "surfaces.pck"):
        if not os.path.isfile(os.path.join(pasta, n)):
            sys.exit(f"Falta o {n} da {desde} em {pasta}. Nada foi gravado.")
    registro = TD.ler()
    with Pck(os.path.join(pasta, "interfaces.pck")) as a, Pck(os.path.join(SAIDA, "interfaces.pck")) as b, \
            Pck(os.path.join(pasta, "surfaces.pck")) as sa, Pck(os.path.join(SAIDA, "surfaces.pck")) as sb:
        # a versão publica o minimapa compacto; a montagem tem o grande, guardado ao lado
        a, sa = SV.Mescla(a), SV.Mescla(sa)
        for m, arquivo in ((a, TEMA["minimapa_tamanhos"]["arquivo"]), (sa, TEMA["direcoes_minimapa"]["arquivo"])):
            p = os.path.join(pasta, "minimapa_grande", arquivo.split("\\")[-1])
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    m.definir(arquivo, f.read())
        r = TD.mudancas(a, b, sa, sb, registro)
        previa_janela.marcar_riscos(r["linhas"], b, a, sb, sa)
        programa = os.path.join(caminho("elements_oficial"), "ElementClient.exe")
        if os.path.isfile(programa):
            with open(programa, "rb") as f:
                r["faltam"] = TD.sem_traducao(b, f.read())
        else:
            print(f"  sem {programa}: a lista do que falta traduzir não foi feita")
        p = previa_janela.gravar_pagina(r, registro, b, sb, os.path.join(TD.PASTA_PAGINA, "relatorio"),
                                        TEMA.get("versao_atual") or "", surf_servidor=sa, antes=a, desde=desde)
    print(f"{len(r['linhas'])} mudanças de texto e {len(r['outros'])} outros arquivos desde a {desde}: {p}")
    riscos = [x["risco"] for x in r["linhas"] if x["risco"]]
    print(f"  podem quebrar o layout: {riscos.count('alto')} com risco alto e {riscos.count('atenção')} justos")
    if r.get("faltam"):
        print(f"  ainda sem tradução: {sum(len(x['textos']) for x in r['faltam'])} textos em {len(r['faltam'])} janelas")
    if destino_md:
        with open(destino_md, "w", encoding="utf-8", newline="\n") as f:
            f.write(TD.relatorio(r, registro, desde, "a montagem atual"))
        print(f"  em texto: {destino_md}")


def pagina_de_decisao(r, registro, inter, surf, surf_servidor):
    import previa_janela
    abertas = {"linhas": TD.por_situacao(r, *TD.ABERTAS), "novos": r["novos"]}
    return previa_janela.gravar_pagina(abertas, registro, inter, surf, PASTA_DECIDIR,
                                       TEMA.get("versao_atual") or "", decisao=True, surf_servidor=surf_servidor)


def cmd_traducoes(args):
    """conferir (só lê; código 10 com decisão em aberto, 1 com outro problema), registrar, decidir, inventario e relatorio."""
    if args.acao == "relatorio":
        relatorio_de_mudancas(args.desde or TEMA["versao_atual"], args.arquivo)
        return
    origem = os.path.abspath(args.origem or caminho("elements_oficial"))
    for n in ("interfaces.pck", "surfaces.pck"):
        if not os.path.isfile(os.path.join(origem, n)):
            sys.exit(f"Falta o {n} do servidor em {origem}. Nada foi gravado.")
    registro = TD.ler()
    codigo = 0
    try:
        with Pck(os.path.join(origem, "interfaces.pck")) as srv, Pck(os.path.join(SAIDA, "interfaces.pck")) as inter, \
                Pck(os.path.join(SAIDA, "surfaces.pck")) as surf, Pck(os.path.join(origem, "surfaces.pck")) as srv_surf:
            if args.acao == "conferir":
                r = TD.comparar(srv, registro, inter, srv_surf)
                print(f"{len(r['linhas'])} textos conferidos com o servidor em {origem}")
                TD.mostrar(r)
                abertas = TD.por_situacao(r, *TD.ABERTAS)
                if abertas:
                    print(f"  escolha em {pagina_de_decisao(r, registro, inter, surf, srv_surf)}")
                else:
                    shutil.rmtree(PASTA_DECIDIR, ignore_errors=True)
                outros = TD.impedimentos(SAIDA, registro) if not abertas else []
                for x in outros:
                    print(f"  {x}")
                codigo = 10 if abertas else 1 if outros or TD.por_situacao(r, "fora", "faltando") else 0
                if not codigo:
                    print("  nenhuma tradução afetada e inventário em dia")
            else:
                if args.acao == "registrar":
                    print(f"{TD.registrar(registro, srv, inter, Desenho(PJ.DESENHO))} texto(s) levados ao registro")
                elif args.acao == "decidir":
                    if args.arquivo:
                        with open(args.arquivo, encoding="utf-8-sig") as f:
                            escolhas = TD.ler_escolhas(f.read())
                    else:
                        escolhas = [tuple(args.escolha)] if len(args.escolha) == 4 else []
                    if not escolhas:
                        sys.exit("Diga JANELA CONTROLE TIPO ESCOLHA (manter, servidor, retirar ou \"texto: ...\") ou use "
                                 "--arquivo com as respostas copiadas da página. Nada foi gravado.")
                    print(f"{TD.decidir(registro, srv, escolhas, srv_surf)} decisão(ões) gravada(s); rode o empacotar para levá-las ao tema")
                TD.gravar(registro)
                inventario_traducoes(srv, origem, srv_surf)
    except TD.ErroTraducao as ex:
        sys.exit(f"ERRO: {ex}.")
    sys.exit(codigo)


def empacotar_rapido(slot_ids):
    """Troca só os alvos dos slots pedidos no saida\\tema\\surfaces.pck já montado (segundos em vez de minutos).
    Os originais vêm da versão base, como na montagem completa. Slots do modo 'editar' (selo dos mapas)
    dependem da camada do servidor e das marcações: use a montagem completa para eles."""
    destino = os.path.join(SAIDA, "surfaces.pck")
    if not os.path.isfile(destino):
        sys.exit("Ainda não há saida\\tema\\surfaces.pck. Rode 'empacotar' (completo) uma vez antes.")
    faltam = [x for x in slot_ids if x not in SLOT]
    if faltam:
        sys.exit(f"Slot(s) desconhecido(s): {', '.join(faltam)}")
    novos = {}
    with Pck(caminho("base_pck")) as base:
        for x in slot_ids:
            s = SLOT[x]
            if any(a.get("ajuste") == "editar" for a in s["alvos"]) or not s["alvos"]:
                sys.exit(f"{x}: este slot só entra pela montagem completa (empacotar sem --so). Nada foi gravado.")
            arte_path = arte_do_slot(s)
            if not arte_path:
                sys.exit(f"{x}: sem arte aprovada. Nada foi gravado.")
            for a in s["alvos"]:
                if base.find(a["caminho"]) is None:
                    sys.exit(f"{x}: {a['caminho']} não está na versão base; use a montagem completa.")
            arte = Image.open(arte_path)
            arte.load()
            dados, _imgs = montar_alvos(s, arte, base)
            novos.update(dados)
            print(f"  {x}: {len(dados)} arquivo(s)")
    tmp = destino + ".tmp"
    shutil.copyfile(destino, tmp)
    try:
        with Pck(tmp, "r+b") as p:
            contagem = p.count
            p.replace_files(novos)
        with Pck(tmp) as p:
            if p.count != contagem:
                raise PckError(f"contagem mudou ({contagem} -> {p.count})")
            for nome, dados in novos.items():
                lido = p.read_name(nome)
                if lido != dados:
                    raise PckError(f"conteúdo divergente em {nome}")
                abrir_imagem(lido)
        os.replace(tmp, destino)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    print(f"saida\\tema\\surfaces.pck atualizado ({len(novos)} arquivo(s) trocados, {contagem} entradas conferidas). "
          "Instale com: instalar_tema.bat")


def cmd_empacotar(args):
    if args.so:
        return empacotar_rapido(args.so)
    empacotar(args.origem, camada=args.camada)


# ================================================================ mapas (marcações)

def _marcador_grande(slot_id, px):
    """Arte aprovada do slot (sem o fundo verde), contida em (4px x 4px), ou None."""
    p = arte_do_slot(SLOT[slot_id]) if slot_id in SLOT else None
    if not p:
        return None
    arte = Image.open(p)
    arte.load()
    suj = recortar_sujeito(preparar_fonte(arte, SLOT[slot_id]))
    return conter_em(suj, px * 4, px * 4)


def marcador_boss(px):
    """Marcador aprovado (slot marcador_boss) em px x px, ou None."""
    g = _marcador_grande("marcador_boss", px)
    return reduzir_premultiplicado(g, (px, px)) if g is not None else None


def marcadores_boss(px, cores):
    """({tier: marcador px x px}, avisos). As bandanas de T2/T3 saem da recoloração da caveira aprovada;
    a Rainha usa a arte aprovada do slot marcador_rainha (coroa dourada) ou, sem ela, uma bandana dourada provisória."""
    avisos = []
    base = _marcador_grande("marcador_boss", px)
    if base is None:
        avisos.append("marcador_boss sem arte aprovada; usando o marcador provisório (losango) para todos os tiers")
        m = MP.marcador_padrao(px)
        return {t: m for t in MP.TIERS}, avisos
    rainha = _marcador_grande("marcador_rainha", px)
    if rainha is None:
        avisos.append("marcador_rainha (coroa dourada) sem arte aprovada; usando a bandana dourada provisória")
    grandes = MP.marcadores_por_tier(base, cores, rainha)
    return {t: reduzir_premultiplicado(im, (px, px)) for t, im in grandes.items()}, avisos


def cmd_mapas(args):
    cfg = TEMA["mapas"]
    if args.acao == "importar-tiles":
        cm = cfg["materiais"]
        de = os.path.abspath(args.de or cm["referencia"])
        srv = os.path.join(os.path.abspath(args.servidor or caminho("origem_servidor")), "surfaces.pck")
        antes = {p: (os.path.getsize(p), sha256(p)) for p in (de, srv)}
        with Pck(de) as ref, Pck(srv) as s:
            MP.importar_tiles(ref, s, PJ.TILES, cm)
        for p, v in antes.items():
            if (os.path.getsize(p), sha256(p)) != v:
                sys.exit(f"ATENÇÃO: {p} mudou durante a importação")
        print("Pacotes de referência e do servidor intactos.")
    elif args.acao == "bosses-v4":
        cb = cfg["bosses"]
        arq = os.path.join(PJ.RECEITAS, cb["arquivo"])
        with open(arq, encoding="utf-8") as f:
            bosses = json.load(f)
        with Pck(os.path.abspath(args.de or cb["referencia_world"])) as ref:
            im = MP.abrir(ref.read_name(cb["alvo"]))
        antes = [(b["x_v4"], b["y_v4"]) for b in bosses["bosses"]]
        MP.refinar_caveiras(im, bosses)
        for b, (x, y) in zip(bosses["bosses"], antes):
            print(f"  {b['nome']:22s} ({x:6.1f},{y:6.1f}) -> ({b['x_v4']:6.1f},{b['y_v4']:6.1f})")
        _M, erro = MP.ajuste_afim([p["v4"] for p in bosses["pontos_ref"]], [p["nos"] for p in bosses["pontos_ref"]])
        print(f"  erro do ajuste v4 -> nosso mapa: {erro:.1f} px")
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(bosses, f, ensure_ascii=False, indent=1)
        print(f"Atualizado: {arq}")
    elif args.acao == "recorte-cobertura":
        origem = os.path.abspath(args.origem or caminho("origem_servidor"))
        for slot in args.slots or sorted(coberturas_ia()):
            extrair_recorte_cobertura(slot, origem)


# ================================================================ efeitos (gfx.pck)

def carregar_efeitos():
    ef = EF.Efeitos(caminho("efeitos"))
    try:
        dados = ef.conferir()
    except EF.EfeitosErro as ex:
        sys.exit(f"{ex}\nNada foi gravado.")
    return ef, dados


def montar_gfx():
    """saida\\gfx.pck = gfx.pck da base + todos os efeitos da pasta (sempre). Reaproveita se nada mudou."""
    ef, dados = carregar_efeitos()
    resumo = ef.resumo()
    base_path = caminho("gfx_pck")
    base_sha = identidade_base()
    destino = os.path.join(SAIDA, "gfx.pck")
    cache_p = os.path.join(SAIDA, "gfx.json")
    grupos_txt = "; ".join(g + ": " + ", ".join(fs) for g, fs in resumo["grupos"].items()) or "nenhum"
    print(f"gfx.pck: base + {resumo['arquivos']} efeito(s) ({grupos_txt})")
    if os.path.isfile(cache_p) and os.path.isfile(destino):
        with open(cache_p, encoding="utf-8") as f:
            cache = json.load(f)
        if (cache.get("base") == base_sha and cache.get("efeitos", {}).get("assinatura") == resumo["assinatura"]
                and os.path.getsize(destino) == cache.get("tamanho") and sha256(destino) == cache.get("sha256")):
            print("  gfx.pck reaproveitado (base e efeitos sem mudança)")
            return {**cache, "reaproveitado": True}
    with Pck(base_path) as b:
        nomes = set(b.names())
        trocas = {k: d for k, (_, d) in dados.items() if k in nomes}
        novos = [(bruto, d) for k, (bruto, d) in dados.items() if k not in nomes]
        finais = nomes | set(dados)
        erros, avisos = EF.dependencias(dados, finais.__contains__)
        for nome, ref in avisos:
            print(f"  aviso: {nome.split(chr(92))[-1]} cita {ref}, que não está no gfx.pck (ignorado)")
        if erros:
            sys.exit("Efeitos citam texturas/efeitos que não existem no gfx.pck final:\n  "
                     + "\n  ".join(f"{n} -> {r}" for n, r in erros)
                     + "\nImporte-os para a pasta de efeitos. Nada foi gravado.")
        tmp = destino + ".tmp"
        print(f"  gravando {destino} ({len(trocas)} trocados, {len(novos)} novos)...", flush=True)
        n = gravar_com_trocas(tmp, b, trocas, novos)
        with Pck(tmp) as p:
            if p.count != n or n != b.count + len(novos):
                raise PckError(f"gfx.pck: contagem divergente ({p.count} / {n} / {b.count}+{len(novos)})")
            if set(p.names()) != finais:
                raise PckError("gfx.pck: entradas diferentes do esperado")
            for k, (_, d) in dados.items():
                if EF.sha(p.read_name(k)) != EF.sha(d):
                    raise PckError(f"gfx.pck: efeito com conteúdo divergente: {k}")
            import random
            resto = sorted(nomes - set(dados))
            amostra = random.Random(0).sample(resto, min(3000, len(resto)))
            for k in amostra:
                if p.read_name(k) != b.read_name(k):
                    raise PckError(f"gfx.pck: entrada da base alterada: {k}")
    os.replace(tmp, destino)
    cache = {"base": base_sha, "efeitos": resumo, "sha256": sha256(destino), "tamanho": os.path.getsize(destino),
             "avisos": [f"{n} -> {r}" for n, r in avisos], "data": agora()}
    with open(cache_p, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    print(f"  conferido: {n} entradas (base {n - len(novos)} + {len(novos)} novos), "
          f"{len(dados)} efeitos e {len(amostra)} entradas da base relidas")
    return {**cache, "reaproveitado": False}


def cmd_elementos(args):
    if args.acao == "importar":
        pasta = args.de or caminho("elements_oficial")
        print(f"Importando o elements.data oficial de {pasta}...")
        try:
            meta, mudou = EL.importar(pasta)
        except EL.ErroElementos as ex:
            sys.exit(f"ERRO: {ex}")
        if mudou:
            print(f"Base atualizada: {EL.BASE}")
            if meta.get("md5_anterior"):
                print(f"  md5 anterior: {meta['md5_anterior']}")
        else:
            print("A base já é igual a esse arquivo; nada foi regravado.")
        print(f"  md5 {meta['md5']}  ({meta['tamanho']} bytes, arquivo de {meta.get('data_arquivo', '?')})")
        importar_base_apoio(pasta)


def importar_base_apoio(pasta):
    """Base do pacote de apoio das torres (extras), se a receita das torres existir."""
    try:
        import torres as TR
        nome = TR.ler_receita()["pacote_apoio"]
    except (ValueError, KeyError):
        return
    try:
        meta, mudou = EL.importar_apoio(pasta, nome)
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex}")
    print(f"Pacote de apoio das torres ({nome}): " + ("base atualizada" if mudou else "base já igual; nada regravado")
          + f", sha256 {meta['sha256'][:12]}… ({meta['tamanho']} bytes)")


def cmd_base(args):
    """Pacote de dados da base (base.py): gerar, recriar e conferir. Só lê o servidor e a base de partida."""
    import base as BS
    origem = args.origem or caminho("elements_oficial")
    try:
        if args.acao == "gerar":
            de = os.path.abspath(args.de or pasta_versao(TEMA.get("versao_base") or "v0.1.0"))
            if not all(os.path.isfile(os.path.join(de, p)) for p in BS.PACOTES):
                sys.exit(f"Faltam os pacotes da base de partida em {de}. Nada foi gravado.")
            publicadas = versoes_publicadas()
            if not publicadas:
                sys.exit("Nenhuma versão publicada. Nada foi gravado.")
            v = publicadas[-1]
            esperada = (ler_versao(v).get("servidor") or {}).get("assinatura")
            destino = PJ.BASE_DADOS
            if os.path.isdir(destino) and os.listdir(destino) and not args.substituir:
                sys.exit(f"Já existe um pacote de dados em {destino}; use --substituir. Nada foi gravado.")
            # 1) montagem com a base de partida, registrando cada entrada da base cujo conteúdo é lido
            lidas = {p: set() for p in BS.PACOTES}
            mapa = {os.path.normcase(os.path.join(de, p)): p for p in BS.PACOTES}
            ler_original = Pck.read

            def ler_registrando(self, entry):
                p = mapa.get(os.path.normcase(os.path.abspath(self.path)))
                if p:
                    lidas[p].add(self.name(entry))
                return ler_original(self, entry)

            _BASE_FORCADA[:] = [de]
            Pck.read = ler_registrando
            try:
                m = Montagem(origem)
                try:
                    ass = m.camada_servidor()
                except BaseException:
                    m.fechar()
                    raise
                if ass != esperada:
                    m.fechar()
                    sys.exit(f"O servidor em {origem} não tem a assinatura da {v} ({(esperada or '?')[:16]}…); "
                             "o pacote de dados só pode ser gerado com o servidor de referência. Nada foi gravado.")
                print(f"Montando com a base de partida ({de}) para comparar...")
                empacotar(montagem=m)
            finally:
                Pck.read = ler_original
                _BASE_FORCADA.clear()
            # 2) alvos de slot que só usam o formato e o tamanho do original continuam como molde
            so_formato = {a["caminho"].lower() for s in SLOTS for a in s["alvos"]
                          if a.get("ajuste") in ("cobrir", "quadros")
                          or (a.get("ajuste") == "conter" and a.get("regiao", "tudo") != "auto")}
            extra = {g.lower() for g in (TEMA.get("base") or {}).get("guardar", [])}
            guardar = {p: (n - so_formato) | extra for p, n in lidas.items()}
            if os.path.isdir(destino) and os.listdir(destino):
                ant = os.path.join(PJ.SAIDA, f"base_dados_anterior_{datetime.datetime.now():%Y%m%d_%H%M%S}")
                shutil.move(destino, ant)
                print(f"Pacote de dados anterior movido para {ant}")
            finais = {p: os.path.join(SAIDA, p) for p in PACOTES_TEMA}
            print(f"Gerando o pacote de dados da base (servidor da {v})...")
            rel = BS.gerar(de, origem, finais, destino, ass, v, guardar=guardar)
            for p in rel:
                rel[p]["lidas_pela_montagem"] = len(lidas[p])
            with open(os.path.join(SAIDA, "base_relatorio.json"), "w", encoding="utf-8") as f:
                json.dump(rel, f, ensure_ascii=False, indent=1)
            tot = sum(os.path.getsize(os.path.join(destino, n)) for n in os.listdir(destino))
            print(f"Pacote de dados em {destino}: {tot / 1e6:.1f} MB")
            antigas = [n for r in rel.values() for n in r["antes_das_edicoes"]]
            print(f"  texturas de antes das edições do tema: {len(antigas)} "
                  f"(lista em {os.path.join(SAIDA, 'base_relatorio.json')})")
        elif args.acao == "recriar":
            print(f"Recriando a base em {PJ.SAIDA_BASE}...")
            r = BS.recriar(PJ.BASE_DADOS, origem, PJ.SAIDA_BASE, forcar=args.forcar)
            print("  reaproveitada (servidor e dados sem mudança)" if r["reaproveitada"] else "  pronta")
            for a in r["avisos"]:
                print(f"  aviso: {a}")
        else:
            meta = BS.conferir(PJ.BASE_DADOS)
            print(f"Pacote de dados conferido: {len(meta['arquivos'])} arquivos (servidor da "
                  f"{meta['servidor']['versao']}, gerado em {meta['gerado_em']}).")
            mud = BS.comparar_servidor(PJ.BASE_DADOS, origem)
            print(f"Entradas da base iguais ao servidor que mudaram nele: {len(mud)}")
            for p, n, o in mud[:50]:
                print(f"  {p}: {n} ({o})")
    except (BS.ErroBase, PckError) as ex:
        sys.exit(f"ERRO: {ex}. Nada foi alterado.")


def cmd_efeitos(args):
    ef = EF.Efeitos(caminho("efeitos"))
    if args.acao == "listar":
        linhas, ok = ef.listar()
        print("\n".join(linhas))
        if not ok:
            sys.exit("Há arquivos ausentes ou alterados na pasta de efeitos.")
        return
    origem = os.path.abspath(args.de)
    antes = (os.path.getsize(origem), sha256(origem))
    try:
        feitos = ef.importar(origem, args.grupo, args.feature, args.caminhos)
    except EF.EfeitosErro as ex:
        sys.exit(str(ex))
    if (os.path.getsize(origem), sha256(origem)) != antes:
        sys.exit(f"ATENÇÃO: o pacote de origem mudou durante a importação: {origem}")
    for n in feitos:
        print(f"  importado [{args.grupo}/{args.feature}] {n}")
    print(f"{len(feitos)} arquivo(s) importado(s); pacote de origem intacto. "
          f"Assinatura dos efeitos: {ef.assinatura()[:16]}…")


def gerar_previas(imagens):
    carreg = [(k, v) for k, v in imagens.items() if "载入" in k]
    if carreg:
        ordem = {"1024": 0, "1280": 1, "16-9": 2}
        def chave_c(kv):
            m = re.search(r"载入(1024|1280|16-9)-(\d+)", kv[0])
            return (int(m.group(2)), ordem[m.group(1)])
        carreg.sort(key=chave_c)
        tw, th = 320, 256
        cols = 6
        rows = (len(carreg) + cols - 1) // cols
        folha = Image.new("RGB", (cols * (tw + 6), rows * (th + 22)), (20, 20, 20))
        d = ImageDraw.Draw(folha)
        for i, (k, im) in enumerate(carreg):
            t = im.convert("RGB")
            t.thumbnail((tw, th))
            x, y = (i % cols) * (tw + 6), (i // cols) * (th + 22)
            folha.paste(t, (x, y + 20))
            rotulo(d, (x + 2, y + 2), k.split("\\")[-1])
        p = os.path.join(SAIDA, "previa_carregamento.jpg")
        folha.save(p, quality=85)
        print(f"  prévia: {p}")
    mapas = [(k, v) for k, v in imagens.items() if "\\ingame\\" in k.lower()]
    if mapas:
        tw = 620
        folha = Image.new("RGB", (2 * (tw + 8), ((len(mapas) + 1) // 2) * (round(tw * 0.75) + 26)), (20, 20, 20))
        d = ImageDraw.Draw(folha)
        for i, (k, im) in enumerate(mapas):
            t = im.convert("RGB").crop((0, 128, 1024, 896)).resize((tw, round(tw * 0.75)), Image.LANCZOS)
            x, y = (i % 2) * (tw + 8), (i // 2) * (round(tw * 0.75) + 26)
            folha.paste(t, (x, y + 22))
            rotulo(d, (x + 2, y + 4), k.split("\\")[-1])
        p = os.path.join(SAIDA, "previa_mapas.jpg")
        folha.save(p, quality=88)
        print(f"  prévia: {p}")
    outros = [(k, v) for k, v in imagens.items() if "载入" not in k and "\\ingame\\" not in k.lower()]
    if outros:
        W, x, y, rowh, pos = 1600, 0, 0, 0, []
        for k, im in outros:
            esc = 3 if im.width <= 80 else 1
            w, h = im.width * esc, im.height * esc
            if x + w > W:
                x, y, rowh = 0, y + rowh + 24, 0
            pos.append((x, y, esc)); x += w + 12; rowh = max(rowh, h)
        folha = Image.new("RGBA", (W, y + rowh + 30), (35, 35, 35, 255))
        d = ImageDraw.Draw(folha)
        for (k, im), (x, y, esc) in zip(outros, pos):
            if esc > 1:
                im = im.resize((im.width * esc, im.height * esc), Image.NEAREST)
            folha.alpha_composite(im, (x, y + 18))
            rotulo(d, (x, y + 2), k.split("\\")[-1])
        p = os.path.join(SAIDA, "previa_paineis.png")
        folha.save(p)
        print(f"  prévia: {p}")


# ================================================================ calibração

def tela_grade(w, h):
    im = Image.new("RGB", (w, h), (30, 30, 30))
    d = ImageDraw.Draw(im)
    passo = h * 0.025
    fonte = ImageFont.truetype("arialbd.ttf", max(12, int(passo * 0.7)))
    for i in range(40):
        y1 = h - round(i * passo)
        y0 = h - round((i + 1) * passo)
        cor = (200, 30, 30) if i % 2 else (60, 60, 160)
        d.rectangle((0, y0, w, y1 - 1), fill=cor)
        txt = f"{i * 2.5:.1f}%"
        for x in (10, w // 2 - 40, w - 120):
            d.text((x, y0 + 1), txt, fill="white", font=fonte, stroke_width=2, stroke_fill="black")
    d.text((w // 2, h * 0.3), f"CALIBRACAO {w}x{h}", fill="white", font=ImageFont.truetype("arialbd.ttf", 48),
           anchor="mm", stroke_width=3, stroke_fill="black")
    return im


def cmd_calibrar(args):
    conferir_base()
    novos = {}
    with Pck(caminho("base_pck")) as base:
        for s in SLOTS:
            if s["grupo"] != "carregamento":
                continue
            for a in s["alvos"]:
                im = tela_grade(a["largura"], a["altura"])
                if args.com_cupom:
                    im = aplicar_cupom(im)
                novos[a["caminho"].lower()] = gravar(im, a, base.read_name(a["caminho"]))
                if s["id"] == "carregamento_01":
                    im.convert("RGB").save(os.path.join(SAIDA, f"calibracao_{a['largura']}x{a['altura']}.jpg"))
    destino = os.path.join(SAIDA, "surfaces_calibracao.pck")
    print(f"Montando {destino} ({len(novos)} telas-grade)...")
    montar_pacote(destino, novos)
    print("Pronto. Instale com: python -m codigo.tema.tema_yakuza instalar --pacote saida\\tema\\surfaces_calibracao.pck")


# ================================================================ instalar / restaurar

def jogo_aberto():
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ElementClient.exe", "/FO", "CSV", "/NH"],
                           capture_output=True, timeout=30)
    except Exception as ex:
        sys.exit(f"Não consegui verificar se o jogo está aberto ({ex}). Nada foi copiado.")
    out = r.stdout.decode("ascii", "replace").lower()
    return '"elementclient.exe"' in out


MIN_ENTRADAS = {"surfaces.pck": 1000, "interfaces.pck": 100, "gfx.pck": 10000}


def validar_pck(path, minimo=None):
    nome = os.path.basename(path).lower()
    minimo = minimo or MIN_ENTRADAS.get(nome, 100)
    try:
        with Pck(path) as p:
            if p.count < minimo:
                raise PckError(f"só {p.count} entradas")
    except (PckError, struct.error, OSError) as ex:
        sys.exit(f"Pacote inválido: {path} ({ex}). Nada foi copiado.")


# nome no tema (saida\, distribuicao\vX.Y.Z\) -> caminho relativo na pasta do jogo: EL.destino_no_jogo
AUX_SKINS = ("elements.data.skins_original", "elements.data.skins_estado.json")  # do skins_armas.py aplicar


def validar_arquivo(path, nome):
    if nome == EL.NOME:
        try:
            EL.validar(path)
        except EL.ErroElementos as ex:
            sys.exit(f"Arquivo inválido: {ex}. Nada foi copiado.")
    elif nome.startswith(EL.PASTA_SOLTOS + os.sep):
        if os.path.getsize(path) == 0:  # soltos das torres (.gfx, textura): o hash é conferido na versão
            sys.exit(f"Arquivo vazio: {path}. Nada foi copiado.")
    else:
        validar_pck(path, MIN_ENTRADAS.get(nome))


def limpar_aux_skins(jogo):
    """O tema passou a ser o dono do elements.data: remove o original/estado do skins_armas.py aplicar."""
    for n in AUX_SKINS:
        p = os.path.join(jogo, "data", n)
        if os.path.exists(p):
            os.remove(p)
            print(f"  removido auxiliar do skins_armas.py: data\\{n}")


def instalar_pacotes(origens, rotulo_txt):
    """Copia {nome: origem} para a pasta do jogo (destino = EL.destino_no_jogo(nome)) de forma 'transacional':
    1) copia tudo como <destino>.novo e confere o hash; 2) troca cada um guardando <destino>.anterior;
    3) se algo falhar, devolve os anteriores. O jogo nunca fica com arquivos misturados."""
    jogo = caminho("jogo")
    if not os.path.isdir(jogo):
        sys.exit(f"Pasta do jogo não encontrada: {jogo}")
    if jogo_aberto():
        sys.exit("O jogo (ElementClient.exe) está aberto. Feche o jogo e rode de novo. Nada foi copiado.")
    for nome, origem in origens.items():
        if not os.path.isfile(origem):
            sys.exit(f"Arquivo não encontrado: {origem}. Nada foi copiado.")
        validar_arquivo(origem, nome)
    com_elementos = EL.NOME in origens
    hashes = {n: sha256(o) for n, o in origens.items()}
    no_jogo = {n: os.path.join(jogo, EL.destino_no_jogo(n)) for n in origens}
    iguais = [n for n, o in origens.items()
              if os.path.isfile(no_jogo[n]) and os.path.getsize(no_jogo[n]) == os.path.getsize(o)
              and sha256(no_jogo[n]) == hashes[n]]
    for n in iguais:
        print(f"  {n} já atualizado (mesmo hash no jogo); não será copiado")
    origens = {n: o for n, o in origens.items() if n not in iguais}
    if not origens:
        if com_elementos:
            limpar_aux_skins(jogo)
        print(f"Nada a copiar: o jogo já está com {rotulo_txt}.")
        return
    total = sum(os.path.getsize(o) for o in origens.values())
    livre = shutil.disk_usage(jogo).free
    if livre < total + 200 * 2**20:
        sys.exit(f"Espaço insuficiente em {jogo}: {livre / 2**30:.2f} GB livres. Nada foi copiado.")
    if livre < TEMA["espaco_minimo_gb"] * 2**30:
        print(f"Aviso: pouco espaço livre ({livre / 2**30:.2f} GB).")
    destinos = {n: no_jogo[n] for n in origens}
    for dst in destinos.values():
        os.makedirs(os.path.dirname(dst), exist_ok=True)
    print(f"Copiando {rotulo_txt} para o jogo ({', '.join(origens)})...")

    # 1) cópias .novo
    novos = []
    try:
        for n, origem in origens.items():
            tmp = destinos[n] + ".novo"
            novos.append(tmp)
            shutil.copyfile(origem, tmp)
            if sha256(tmp) != hashes[n]:
                raise OSError(f"cópia de {n} corrompida (hash diferente)")
    except Exception as ex:
        for t in novos:
            if os.path.exists(t):
                os.remove(t)
        sys.exit(f"Falha ao copiar ({ex}). Os pacotes do jogo não foram alterados.")

    # 2) troca, guardando os anteriores
    trocados = []
    try:
        for n in origens:
            dst = destinos[n]
            if os.path.exists(dst):
                os.replace(dst, dst + ".anterior")
            trocados.append(n)
            os.replace(dst + ".novo", dst)
    except Exception as ex:
        for n in reversed(trocados):
            dst = destinos[n]
            if os.path.exists(dst + ".anterior"):
                os.replace(dst + ".anterior", dst)
        for t in novos:
            if os.path.exists(t):
                os.remove(t)
        sys.exit(f"Falha na troca ({ex}). Os pacotes anteriores do jogo foram devolvidos.")

    # 3) confere e limpa
    for n in origens:
        dst = destinos[n]
        if sha256(dst) != hashes[n]:
            sys.exit(f"ATENÇÃO: {n} do jogo não confere com a origem após a cópia. "
                     f"O anterior está em {dst}.anterior.")
        if os.path.exists(dst + ".anterior"):
            os.remove(dst + ".anterior")
        print(f"  conferido: {n} ({os.path.getsize(dst)} bytes, sha256 {hashes[n][:12]}…)")
    if com_elementos:
        limpar_aux_skins(jogo)


def logo_cla_configurado():
    """(ícone RGBA, nome do ícone no atlas, info para o versao.json) do logo do tema.json -> logo_cla."""
    import trocar_logo_cla as L
    cfg = TEMA["logo_cla"]
    imagem = os.path.join(PJ.LOGO, cfg["imagem"])
    if not os.path.isfile(imagem):
        sys.exit(f"Logo do clã não encontrado: {imagem}")
    icone = L.make_icon(imagem)
    info = {"imagem": os.path.basename(imagem), "cla": cfg["cla"], "servidor": cfg["servidor"],
            "sha256_icone": hashlib.sha256(icone.tobytes()).hexdigest()}
    return icone, f"{cfg['servidor']}_{cfg['cla']}.dds", info


def nome_logo():
    return os.path.basename(TEMA["logo_cla"]["imagem"].replace("\\", "/"))


def reaplicar_logo(aplicar=False):
    """Invalida o backup antigo do script de logo (o pacote mudou) e, só com --logo-cla, aplica o logo."""
    jogo = caminho("jogo")
    for n in ("surfaces.pck.bak", "surfaces.pck.logo.json"):
        p = os.path.join(jogo, n)
        if os.path.exists(p):
            os.remove(p)
            print(f"  removido backup antigo do script de logo: {n}")
    if not aplicar:
        print(f"Logo do clã: não aplicado (o jogo mostra o emblema do pacote; use --logo-cla para aplicar o {nome_logo()}).")
        return
    print("Reaplicando o logo do clã (trocar_logo_cla.py)...")
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "codigo.tema.trocar_logo_cla", "--jogo", jogo], cwd=PJ.RAIZ)
    if r.returncode != 0:
        print("Aviso: o script de logo falhou; o tema está instalado, mas sem o logo personalizado.")


def cmd_instalar(args):
    if args.pacote:  # ex.: pacote de calibração (só surfaces.pck)
        origens = {"surfaces.pck": os.path.abspath(args.pacote)}
    else:
        try:
            info = EL.ler_info_saida(SAIDA)
        except EL.ErroElementos as ex:
            sys.exit(f"ERRO: {ex} Nada foi copiado.")
        origens = {n: os.path.join(SAIDA, n) for n in ARQUIVOS_TEMA + tuple(EL.arquivos_extras(info))}
        # o empacotar não grava trees.pck: vai o da versão base, o mesmo que o publicar põe em toda versão
        origens["trees.pck"] = pacote_base("trees.pck")[0]
    instalar_pacotes(origens, "arquivos de saida" if not args.pacote else os.path.basename(args.pacote))
    reaplicar_logo(args.logo_cla)
    print("Tema instalado.")


def arquivos_da_versao(meta):
    """Arquivos que a versão instala: os 4 pacotes (inclusive o trees.pck) + o elements.data, se a versão tiver,
    + o pacote de apoio e os soltos das torres, se ela tiver o anel."""
    el = meta.get("elementos")
    return PACOTES + (((EL.NOME,) + tuple(EL.arquivos_extras(el))) if el else ())


def instalar_versao(versao):
    """Confere e instala uma versão publicada (pacotes + elements.data, se houver)."""
    meta = conferir_versao(versao, arquivos_da_versao(ler_versao(versao)))
    instalar_pacotes({n: caminho_arquivo_versao(versao, n) for n in arquivos_da_versao(meta)},
                     f"versão {versao}")
    el = meta.get("elementos")
    if not (el or {}).get("torres"):
        avisar_restos_torres()
    if not el:
        print(f"  Aviso: a {versao} não tem elements.data; o data\\elements.data do jogo não foi alterado.")
    else:
        base = EL.ler_base_json()
        if base and base.get("md5") != el["base"]["md5"]:
            print(f"  Aviso: o elements.data da {versao} foi montado sobre outra base oficial "
                  f"(md5 {el['base']['md5'][:12]}…; a base atual do tema é {base['md5'][:12]}…). "
                  "Ele pode estar mais velho que o do servidor: rode 'sincronizar' para remontar.")
    return meta


def avisar_restos_torres():
    """Versão sem o anel: os .ecm extras do pacote de apoio e os soltos ficam no jogo, sem efeito (não são apagados)."""
    try:
        import torres as TR
        r = TR.ler_receita()
        rec_apoio, pasta_apoio = r["pacote_apoio"], TR.norm(r["pasta_apoio"]) + "\\"
        soltos = [TR.norm(r["efeito"]["pasta_gfx"]), TR.norm(r["efeito"]["pasta_textura"])]
    except (ValueError, KeyError):
        return
    jogo = caminho("jogo")
    restos = [s for s in soltos if os.path.isdir(os.path.join(jogo, s))]
    p = os.path.join(jogo, rec_apoio)
    if os.path.isfile(p):
        try:
            with Pck(p) as pk:
                if any(n.startswith(pasta_apoio) for n in pk.names()):
                    restos.append(f"{rec_apoio} ({pasta_apoio}*.ecm)")
        except (PckError, OSError, struct.error):
            pass
    if restos:
        print("  Aviso: esta versão não tem o anel das torres. Ficaram no jogo, sem efeito (só os .ecm do anel "
              "os usam): " + "; ".join(restos))


def cmd_restaurar(args):
    publicadas = versoes_publicadas()
    if not args.versao and not publicadas:
        sys.exit("Nenhuma versão publicada em distribuicao. Nada foi feito.")
    versao = args.versao or publicadas[-1]
    print(f"Conferindo a versão {versao}...")
    instalar_versao(versao)
    reaplicar_logo(args.logo_cla)
    print(f"Versão {versao} restaurada.")


# ================================================================ main

def main():
    sys.stdout.reconfigure(line_buffering=True)
    try:
        EL.carregar_extras([_absoluto(c) for c in LOCAL.get("extras_tema") or []])
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex}. Nada foi feito.")
    for d in (GERADA, APROVADA, SAIDA):
        os.makedirs(d, exist_ok=True)
    ap = argparse.ArgumentParser(description="Tema YAKUZA (surfaces.pck + interfaces.pck + gfx.pck)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verificar")
    v.add_argument("--origem", help="pasta do PW original para validar contra a base combinada com o servidor")
    v.set_defaults(f=cmd_verificar)
    sn = sub.add_parser("sincronizar", help="puxa do servidor o que o tema não personaliza")
    sn.add_argument("--origem", help="pasta do PW original intocado (padrão: caminhos.origem_servidor do tema.json)")
    sn.add_argument("--logo-cla", action="store_true", help="usa/publica a versão com o logo do clã embutido")
    sn.set_defaults(f=cmd_sincronizar)
    vs = sub.add_parser("verificar-servidor", help="diz se uma atualização do servidor pede reinstalar ou versão nova")
    vs.add_argument("--origem", help="instalação original do servidor (padrão: caminhos.elements_oficial)")
    vs.set_defaults(f=cmd_verificar_servidor)
    g = sub.add_parser("gerar")
    g.add_argument("slots", nargs="*")
    g.add_argument("--todos", action="store_true", help="todos os slots sem arte aprovada")
    g.add_argument("--novos", action="store_true", help="com --todos: só slots sem nenhuma versão")
    g.add_argument("--grupo", choices=["carregamento", "painel", "icone"])
    g.add_argument("--sim", action="store_true", help="não pedir confirmação")
    g.add_argument("--variantes", action="store_true", help="uma geração por variante do slot (opções para escolha)")
    g.add_argument("--so", nargs="+", help="com --variantes: só estas variantes (ids)")
    g.set_defaults(f=cmd_gerar)
    pr = sub.add_parser("prancha")
    pr.add_argument("--opcoes", metavar="SLOT", help="prancha de opções de um slot: tamanho real + ampliado")
    pr.set_defaults(f=cmd_prancha)
    a = sub.add_parser("aprovar")
    a.add_argument("slot")
    a.add_argument("versao", type=int)
    a.set_defaults(f=cmd_aprovar)
    ep = sub.add_parser("empacotar")
    ep.add_argument("--origem", help="inclui a camada do servidor lida desta pasta do PW original")
    ep.add_argument("--so", nargs="+", metavar="SLOT",
                    help="modo rápido: troca só os arquivos destes slots no saida/surfaces.pck já montado")
    ep.add_argument("--camada", type=int, help="personalizações de janelas até esta camada (padrão: tema.json)")
    ep.set_defaults(f=cmd_empacotar)
    tr = sub.add_parser("traducoes", help="registro e inventário dos textos traduzidos das janelas")
    tr.add_argument("acao", choices=["conferir", "registrar", "decidir", "inventario", "relatorio"])
    tr.add_argument("escolha", nargs="*", help="decidir: JANELA CONTROLE TIPO manter|servidor|retirar|\"texto: ...\"")
    tr.add_argument("--origem", help="instalação original do servidor (padrão: caminhos.elements_oficial)")
    tr.add_argument("--arquivo", help="decidir: respostas copiadas da página; relatorio: onde gravar também em texto")
    tr.add_argument("--desde", help="relatorio: versão publicada com que comparar (padrão: a atual)")
    tr.set_defaults(f=cmd_traducoes)
    c = sub.add_parser("calibrar")
    c.add_argument("--com-cupom", action="store_true", help="desenha também a faixa atual do cupom")
    c.set_defaults(f=cmd_calibrar)
    mm = sub.add_parser("minimapas", help="prévia dos tamanhos do minimapa do instalador (não muda os pacotes)")
    mm.add_argument("--versao", help="versão publicada de onde parte (padrão: a atual)")
    mm.set_defaults(f=cmd_minimapas)
    co_ = sub.add_parser("cores", help="peças recoloridas para o vermelho do clã (tema.json -> cores_cla)")
    cos = co_.add_subparsers(dest="cores_cmd", required=True)
    cos.add_parser("prancha", help="antes e depois das peças (origens da última montagem)").set_defaults(
        f=cmd_cores_prancha)
    coa = cos.add_parser("aprovar", help="grava a aprovação das peças (impressão digital)")
    coa.add_argument("--todas", action="store_true")
    coa.add_argument("--grupo", nargs="+", choices=["botoes", "detalhes", "entrada"])
    coa.add_argument("--caminho", nargs="+")
    coa.set_defaults(f=cmd_cores_aprovar)
    i = sub.add_parser("instalar")
    i.add_argument("--pacote")
    i.add_argument("--logo-cla", action="store_true", help="aplica o logo do clã (tema.json -> logo_cla) após instalar")
    i.set_defaults(f=cmd_instalar)
    r = sub.add_parser("restaurar")
    r.add_argument("--versao", help="versão publicada em distribuicao (padrão: a última publicada)")
    r.add_argument("--logo-cla", action="store_true", help="aplica o logo do clã após restaurar")
    r.set_defaults(f=cmd_restaurar)
    sub.add_parser("versionar").set_defaults(f=cmd_versionar)
    mp_ = sub.add_parser("mapas", help="marcações dos mapas (materiais e bosses)")
    mps = mp_.add_subparsers(dest="acao", required=True)
    x = mps.add_parser("importar-tiles", help="importa os tiles do mapa detalhado (materiais) de uma interface de referência")
    x.add_argument("--de", help="surfaces.pck de referência (padrão: tema.json -> mapas.materiais.referencia)")
    x.add_argument("--servidor", help="pasta do PW original (padrão: caminhos.origem_servidor)")
    x = mps.add_parser("bosses-v4", help="refina as posições dos bosses no world.dds da referência")
    x.add_argument("--de", help="surfaces.pck da referência (padrão: mapas.bosses.referencia_world)")
    x = mps.add_parser("recorte-cobertura",
                       help="extrai do mapa do servidor o recorte de referência das coberturas por IA (e o hash)")
    x.add_argument("slots", nargs="*", help="slots de cobertura (padrão: todos)")
    x.add_argument("--origem", help="pasta do PW original (padrão: caminhos.origem_servidor)")
    mp_.set_defaults(f=cmd_mapas)
    ef = sub.add_parser("efeitos", help="efeitos personalizados do gfx.pck (pasta efeitos\\)")
    efs = ef.add_subparsers(dest="acao", required=True)
    efs.add_parser("listar", help="mostra grupos/features/arquivos e confere os hashes")
    efi = efs.add_parser("importar", help="copia entradas de um .pck para um grupo da pasta de efeitos")
    efi.add_argument("--de", required=True, help="pacote de origem (só leitura), ex.: ...\\gfx.pck")
    efi.add_argument("--grupo", required=True, help="ex.: referencia")
    efi.add_argument("--feature", required=True, help="ex.: atordoamento")
    efi.add_argument("caminhos", nargs="+", help="caminhos no pacote, ex.: gfx\\策划联入\\状态效果\\震晕.gfx")
    ef.set_defaults(f=cmd_efeitos)
    el_ = sub.add_parser("elementos", help="elements.data do tema (base oficial + skins_armas.json)")
    els = el_.add_subparsers(dest="acao", required=True)
    eli = els.add_parser("importar", help="copia o data\\elements.data oficial para entradas\\servidor\\elementos\\")
    eli.add_argument("--de", help="pasta do PW com o elements.data oficial (padrão: caminhos.elements_oficial)")
    el_.set_defaults(f=cmd_elementos)
    bs_ = sub.add_parser("base", help="pacote de dados da base (diferença do servidor) e base recriada")
    bss = bs_.add_subparsers(dest="acao", required=True)
    bsg = bss.add_parser("gerar", help="gera entradas\\base\\dados a partir da base de partida (servidor de referência)")
    bsg.add_argument("--de", help="pasta com os 4 pacotes da base de partida (padrão: distribuicao\\publica\\v0.1.0)")
    bsg.add_argument("--origem", help="instalação do servidor (padrão: caminhos.elements_oficial)")
    bsg.add_argument("--substituir", action="store_true", help="troca um pacote de dados que já existe")
    bsr = bss.add_parser("recriar", help="recria saida\\base a partir do servidor e do pacote de dados")
    bsr.add_argument("--origem", help="instalação do servidor (padrão: caminhos.elements_oficial)")
    bsr.add_argument("--forcar", action="store_true", help="recria mesmo sem mudança")
    bsc = bss.add_parser("conferir", help="confere o pacote de dados e lista o que mudou no servidor")
    bsc.add_argument("--origem", help="instalação do servidor (padrão: caminhos.elements_oficial)")
    bs_.set_defaults(f=cmd_base)
    pb = sub.add_parser("publicar")
    pb.add_argument("versao", help="ex.: v0.1.1")
    pb.add_argument("--descricao")
    pb.add_argument("--sim", action="store_true", help="não pedir confirmação")
    pb.add_argument("--logo-cla", action="store_true", help="embute o logo do clã (tema.json -> logo_cla) na versão")
    pb.set_defaults(f=cmd_publicar)
    sp_ = sub.add_parser("skins-publicas",
                         help="acrescenta o elements.data público (skins_armas_public.json) a uma versão já publicada")
    sp_.add_argument("versao", help="ex.: v1.0.0")
    sp_.set_defaults(f=cmd_skins_publicas)
    args = ap.parse_args()
    if args.cmd == "gerar" and not args.todos and not args.slots:
        ap.error("informe slot(s) ou --todos")
    args.f(args)


if __name__ == "__main__":
    main()
