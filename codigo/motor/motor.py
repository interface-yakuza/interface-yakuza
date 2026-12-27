"""Linha de comando do motor. Escreve uma linha JSON por evento (progresso) e uma de resultado no fim.

    python motor.py --jogo PASTA [--conteudo PASTA] [--estado PASTA] COMANDO [--opcoes JSON] [--aceitar]

Comandos: info, situacao, conferir, aplicar, reparar, desfazer, recuperar
          (reparar = aplicar, conferindo também o conteúdo do que foi gravado nos pacotes)
Aparências: aparencias; ler-aparencia --arquivo ARQ; exportar-aparencia --pasta 31 --nome N --destino ARQ;
            importar-aparencia --arquivo ARQ [--pasta 31] [--nome N] [--substituir] [--aceitar];
            excluir-aparencia --pasta 31 --nome N
Extensões:  extensoes; importar-extensao --arquivo ARQ [--aceitar]; remover-extensao --id ID
            (guardadas em <estado>\\extensoes; a assinatura é conferida a cada comando que as usa)
Resolução:  resolucao; gravar-resolucao --largura L --altura A --tela-cheia 0|1 [--escala 0|1]; voltar-resolucao
            (refazer_radar no resultado: a tela chama aplicar com a "tela" nova, como no Reparar)
Atualização: conferir-atualizacao / preparar-atualizacao --atualizacao PASTA --versao-anunciada vX.Y.Z
            (sem rede: confere o manifesto baixado com a chave das atualizações e prepara PASTA\\preparo)
Aviso de versão: conferir-aviso --aviso ARQ --assinatura ARQ [--versao-instalada V] (sem rede: só devolve os campos do
            instalador.json baixado se a assinatura conferir; sem V, compara com a versão do conteúdo instalado)
Caça ao Tesouro: extrair-mapa --destino PASTA (só lê: tiles surfaces\\maps\\RRC.dds do surfaces.pck para o cache)
Código de saída: 0 = ok; 1 = impedido ou falhou (o motivo está no resultado).
"""
import argparse
import json
import os
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _base import ErroMotor  # noqa: E402
import aparencias as AP  # noqa: E402
import atualizacao as AT  # noqa: E402
import conteudo as CT  # noqa: E402
import dados_jogo as D  # noqa: E402
import estado as E  # noqa: E402
import extensoes as X  # noqa: E402
import nucleo as N  # noqa: E402
import resolucao as RS  # noqa: E402
import skins_avancadas as SKA  # noqa: E402
import tesouro as TS  # noqa: E402


_saida = None
SA_SUB = 8  # posição do subtipo no registro de arma (a receita do preset troca o subtipo quando muda a animação)


def emitir(d):
    """Para a saída padrão ou, quando o motor roda elevado (sem saída ligada à tela), para o arquivo --saida."""
    linha = (json.dumps(d, ensure_ascii=False) + "\n").encode("utf-8")
    f = _saida or sys.stdout.buffer
    f.write(linha)
    f.flush()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("comando", choices=["info", "situacao", "conferir", "aplicar", "reparar", "desfazer", "recuperar",
                                        "aparencias", "ler-aparencia", "exportar-aparencia", "importar-aparencia", "excluir-aparencia",
                                        "resolucao", "gravar-resolucao", "voltar-resolucao",
                                        "extensoes", "importar-extensao", "remover-extensao", "extrair-mapa",
                                        "catalogo-skins", "exportar-skins", "importar-skins",
                                        "conferir-atualizacao", "preparar-atualizacao", "conferir-aviso"])
    ap.add_argument("--jogo")
    ap.add_argument("--conteudo", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                       "conteudo"))
    ap.add_argument("--estado", default=None)
    ap.add_argument("--opcoes", default=None, help="JSON; sem ele, mantém as opções atuais (ou as padrão)")
    ap.add_argument("--aceitar", action="store_true", help="segue mesmo com os avisos que pedem confirmação")
    ap.add_argument("--pasta", default=None, help="classe e sexo da aparência (ex.: 31)")
    ap.add_argument("--nome", default=None)
    ap.add_argument("--arquivo", default=None)
    ap.add_argument("--destino", default=None)
    ap.add_argument("--substituir", action="store_true")
    ap.add_argument("--largura", type=int, default=None)
    ap.add_argument("--altura", type=int, default=None)
    ap.add_argument("--tela-cheia", type=int, choices=[0, 1], default=None)
    ap.add_argument("--escala", type=int, choices=[0, 1], default=None, help="caixa Tamanho do jogo (ScaleUI)")
    ap.add_argument("--id", default=None, help="id da extensão")
    ap.add_argument("--saida", default=None, help="arquivo que recebe as linhas JSON em vez da saída padrão")
    ap.add_argument("--atualizacao", default=None, help="pasta com atualizacao.json, atualizacao.sig e as partes baixadas")
    ap.add_argument("--versao-anunciada", default=None, help="versão do arquivo de versão do site")
    ap.add_argument("--aviso", default=None, help="instalador.json baixado do site")
    ap.add_argument("--assinatura", default=None, help="instalador.sig baixado do site")
    ap.add_argument("--versao-instalada", default=None, help="versão do programa (padrão: a do conteúdo instalado)")
    a = ap.parse_args(argv)
    if a.saida:
        global _saida
        _saida = open(a.saida, "wb")
    ultimo = [0.0]

    def progresso(**k):
        agora = time.monotonic()
        if agora - ultimo[0] >= 0.1 or k["feito"] >= k["total"]:
            ultimo[0] = agora
            emitir(dict(tipo="progresso", **k))

    try:
        if a.comando == "conferir-aviso":
            if not a.aviso or not a.assinatura:
                raise ErroMotor("aviso_invalido", "Informe o arquivo de versão e a assinatura.")
            bruto = AT.ler_bytes(a.aviso, AT.LIMITE_AVISO)
            sig = AT.ler_bytes(a.assinatura, 64)
            r = AT.conferir_aviso(bruto, sig, a.versao_instalada or CT.Conteudo(a.conteudo).versao)
            emitir(dict({"tipo": "resultado", "ok": True}, **r))
            return 0
        if a.comando.endswith("-atualizacao"):
            if not a.atualizacao or not a.versao_anunciada:
                raise ErroMotor("atualizacao_recusada", "Informe a pasta da atualização e a versão anunciada.")
            raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            bruto = AT.ler_bytes(os.path.join(a.atualizacao, AT.MANIFESTO), AT.LIMITE_MANIFESTO)
            sig = AT.ler_bytes(os.path.join(a.atualizacao, AT.ASSINATURA), 64)
            atual = CT.Conteudo(a.conteudo).versao
            if a.comando == "conferir-atualizacao":
                r = AT.conferir(bruto, sig, atual, a.versao_anunciada, raiz)
            else:
                r = AT.preparar(bruto, sig, atual, a.versao_anunciada, raiz, a.atualizacao,
                                os.path.join(a.atualizacao, "preparo"))
            emitir(dict({"tipo": "resultado", "ok": True}, **r))
            return 0
        if a.comando == "extrair-mapa":
            if not a.destino:
                raise ErroMotor("sem_mapa", "Informe a pasta do cache do mapa.")
            r = TS.extrair_mapa(a.jogo, a.destino, progresso)
            emitir(dict({"tipo": "resultado", "ok": True}, **r))
            return 0
        if a.comando.endswith("-skins"):
            if not a.jogo:
                raise ErroMotor("pasta_errada", "Informe a pasta do jogo.")
            dados = N.Motor(a.jogo, None, a.estado).dados_originais(D.ARQUIVO)
            if a.comando == "catalogo-skins":
                if not a.destino:
                    raise ErroMotor("sem_destino", "Informe a pasta do cache das skins.")
                r = SKA.catalogo(dados, a.jogo, a.destino)
            elif a.comando == "exportar-skins":
                if not a.destino:
                    raise ErroMotor("sem_destino", "Informe o arquivo de destino.")
                r = SKA.exportar(dados, (json.loads(a.opcoes) if a.opcoes else {}).get("skins_avancadas", []), a.destino)
            else:
                if not a.arquivo:
                    raise ErroMotor("arquivo_invalido", "Informe o arquivo a importar.")
                r = SKA.importar(dados, a.arquivo)
            emitir(dict({"tipo": "resultado", "ok": True}, **r))
            return 0
        if "resolucao" in a.comando:
            if not a.jogo:
                raise ErroMotor("pasta_errada", "Informe a pasta do jogo.")
            if a.comando == "resolucao":
                r = dict(RS.ler(a.jogo), modos=RS.modos_do_monitor())
            else:
                antes = RS.valores(a.jogo)
                if a.comando == "gravar-resolucao":
                    if None in (a.largura, a.altura, a.tela_cheia):
                        raise ErroMotor("resolucao_invalida", "Informe a largura, a altura e o modo.")
                    r = RS.gravar(a.jogo, a.largura, a.altura, bool(a.tela_cheia),
                                  escala=None if a.escala is None else bool(a.escala))
                else:
                    r = RS.voltar(a.jogo)
                if r["mudou"]:
                    RS.anotar(E.Estado(a.jogo, a.estado), antes, RS.valores(a.jogo))
                st = N.Motor(a.jogo, None, a.estado).situacao()
                r["refazer_radar"] = bool(st.get("tela_mudou"))
                r["tela_do_jogo"] = st.get("tela_do_jogo")
            emitir(dict({"tipo": "resultado", "ok": True}, **r))
            return 0
        if "aparencia" in a.comando:
            if not a.jogo:
                raise ErroMotor("pasta_errada", "Informe a pasta do jogo.")
            if a.comando == "aparencias":
                r = {"aparencias": AP.listar(a.jogo), "pastas": [AP.descrever(p) for p in AP.PASTAS_1_2_6]}
            elif a.comando == "ler-aparencia":
                r = AP.ler(a.arquivo)
                r = {"nome": r["nome"], "pasta": r["pasta"]}
            elif a.comando == "exportar-aparencia":
                r = AP.exportar(a.jogo, a.pasta, a.nome, a.destino)
            elif a.comando == "excluir-aparencia":
                r = AP.excluir(a.jogo, a.pasta, a.nome, a.estado)
            else:
                r = AP.importar(a.jogo, a.arquivo, a.pasta, a.nome, a.substituir, a.aceitar, a.estado)
            emitir(dict({"tipo": "resultado", "ok": True}, **r))
            return 0
        pasta_ext = X.pasta_padrao(a.estado)
        if a.comando == "importar-extensao":
            if not a.arquivo:
                raise ErroMotor("extensao_recusada", "Informe o arquivo da extensão.")
            r = X.importar(pasta_ext, a.arquivo, a.aceitar)
            emitir(dict({"tipo": "resultado", "ok": True}, **r))
            return 0
        if a.comando == "remover-extensao":
            r = X.remover(pasta_ext, a.id)
            emitir(dict({"tipo": "resultado", "ok": True}, **r))
            return 0
        ct = CT.Conteudo(a.conteudo) if a.comando not in ("desfazer", "recuperar") else None
        avisos_ext, situacao_ext = [], []
        if ct is not None:
            ativas, avisos_ext, situacao_ext = X.carregar(pasta_ext, ct.versao)
            ct.anexar_extensoes(ativas)
        if a.comando == "extensoes":
            r = {"extensoes": situacao_ext, "avisos": avisos_ext}
        elif a.comando == "info":
            r = {"versao": ct.versao, "edicao": ct.info["edicao"], "opcoes": ct.opcoes,
                 "minimapas": ct.info.get("minimapas", {}),
                 "bestas": [{"id": s["alvo"], "arma": s["nome"], "visual": s["visual"], "origem": s["origem"]["id"],
                             "animacao": any(c[0] == SA_SUB and c[1] == "u32" for c in s["campos"])}
                            for s in ct.json("bestas/receita.json")["skins"]] if ct.tem("bestas/receita.json") else [],
                 "efeitos": [{k: e[k] for k in ("id", "nome", "texto")} for e in ct.json("gfx/efeitos.json")["efeitos"]],
                 "extensoes": situacao_ext, "avisos": avisos_ext}
        else:
            if not a.jogo:
                raise ErroMotor("pasta_errada", "Informe a pasta do jogo.")
            m = N.Motor(a.jogo, ct, a.estado, progresso)
            m.avisos += avisos_ext
            opc = json.loads(a.opcoes) if a.opcoes else None
            if a.comando == "situacao":
                r = m.situacao()
            elif a.comando == "conferir":
                r = m.conferir(opc)
            elif a.comando == "aplicar":
                r = m.aplicar(opc, a.aceitar)
            elif a.comando == "reparar":
                r = m.aplicar(opc, a.aceitar, reparar=True)
            elif a.comando == "desfazer":
                r = m.desfazer()
            else:
                r = {"recuperado": m.recuperar(), "avisos": m.avisos}
    except ErroMotor as ex:
        emitir(dict({"tipo": "resultado", "ok": False, "codigo": ex.codigo, "mensagem": ex.mensagem},
                    **({"sugestao": ex.sugestao} if getattr(ex, "sugestao", None) else {})))
        return 1
    except Exception as ex:  # nunca deixar a tela sem resposta
        emitir({"tipo": "resultado", "ok": False, "codigo": "inesperado", "mensagem": f"Erro inesperado: {ex!r}"})
        return 1
    emitir(dict({"tipo": "resultado", "ok": True}, **r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
