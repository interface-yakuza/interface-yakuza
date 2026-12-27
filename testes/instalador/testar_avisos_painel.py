"""Avisos de versão pendente e de reparo, e o rodapé do painel, em cada situação.

    python testar_avisos_painel.py [PASTA_DAS_IMAGENS]

Compila a versão de teste do Configurador e roda o modo --avisos: a janela fica fora da tela, as situações são de exemplo e os
cliques são registrados em vez de executados. Nenhum jogo é tocado. Precisa do pacote montado (montar.py). Com a pasta, as
imagens ficam nela, para conferir o visual em 100%, 125% e 150% e na largura mínima.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import montar as MT  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def rodar(raiz, imagens):
    saida = MT.compilar_configurador("v0.0.0-teste", teste=True)
    app = os.path.join(raiz, "app")
    shutil.copytree(os.path.join(MT.PACOTE, "python"), os.path.join(app, "python"))
    shutil.copytree(os.path.join(MT.PACOTE, "previa"), os.path.join(app, "previa"))
    MT.copiar_motor(os.path.join(app, "motor"))
    for d in ("bestas", "gfx"):
        shutil.copytree(os.path.join(MT.PACOTE, "conteudo", d), os.path.join(app, "conteudo", d))
    shutil.copy(os.path.join(MT.PACOTE, "conteudo", "conteudo.json"), os.path.join(app, "conteudo"))
    for n in ("ConfiguradorYakuza.exe", "ConfiguradorYakuza.exe.config"):
        shutil.copy(os.path.join(saida, n), app)
    subprocess.run([os.path.join(app, "ConfiguradorYakuza.exe"), "--avisos", imagens], timeout=120,
                   env=dict(os.environ, YAKUZA_ESTADO=os.path.join(raiz, "estado"), YAKUZA_SITE_TESTE="http://127.0.0.1:9/"))
    with open(os.path.join(imagens, "avisos.json"), encoding="utf-8") as f:
        return {e["nome"]: e for e in json.load(f)}


def conferir(e):
    pede = lambda x: " ".join(x["faixa_notas"] + x["avisos"])  # noqa: E731
    botoes = lambda x: [b for b in [x["faixa_botao"], *x["avisos_botoes"]] if b]  # noqa: E731
    print("1) Versão pendente")
    x = e["recem_atualizado"]
    ok(x["faixa"].startswith("Atualizado para a v") and x["faixa_botao"] == "Atualizar agora" and x["acoes"] == ["atualizar"]
       and not x["avisos"], "programa recém-atualizado: a faixa tem o botão, e o Resumo não repete")
    ok("v1.0.0" in pede(x) and "Feche o jogo" in pede(x), f"a faixa diz a versão do jogo e pede para fechá-lo: {pede(x)}")
    x = e["abertura_seguinte"]
    ok(x["faixa"] is None and x["avisos_botoes"] == ["Atualizar agora"] and x["acoes"] == ["atualizar"] and "Feche-o" in pede(x),
       f"abertura seguinte: o aviso do Resumo tem o botão: {pede(x)}")
    for n in ("jogo_ja_atualizado", "em_dia"):
        ok(e[n]["faixa"] is None and not e[n]["avisos"] and e[n]["reparar"] == "Reparar", f"{n}: nada pede para atualizar")
    x = e["mesma_versao"]
    ok("arquivos mais novos" in pede(x) and botoes(x) == ["Atualizar agora"], "mesma versão com outro conteúdo: aviso com o botão")
    x = e["mesma_versao_faixa"]
    ok("arquivos mais antigos" in pede(x) and botoes(x) == ["Atualizar agora"] and not x["avisos"], "mesma versão, com a faixa: um botão só")
    for n in ("recem_atualizado", "abertura_seguinte"):
        p, d = e[n + "_pendente"], e[n + "_descartado"]
        ok(not botoes(p) and "Aplique ou descarte" in pede(p) and p["barra"], f"{n}, com mudança pendente: sem o botão")
        ok(botoes(d) == ["Atualizar agora"] and not d["barra"], f"{n}, mudança descartada: o botão volta")
    x = e["interface_trocada"]
    ok("Atualizar agora" not in botoes(x) and x["reaplicar"] and not x["reparar"] and x["outros_avisos"] == 1,
       "arte ou janelas trocadas: só o botão Aplicar do Resumo")
    x = e["outra_versao_no_site"]
    ok(x["faixa_botao"] == "Abrir a página" and x["avisos_botoes"] == ["Atualizar agora"] and x["acoes"] == ["pagina", "atualizar"],
       "outra versão no site: a faixa abre a página, e o Resumo atualiza o jogo")
    x = e["outra_versao_pronta"]
    ok(x["faixa_botao"] == "Reiniciar agora" and x["acoes"] == ["reiniciar", "atualizar"], "versão baixada: a faixa reinicia")
    for n in ("pasta_sem_interface", "instalando"):
        ok(e[n]["faixa"] and not botoes(e[n]) and "Atualizar agora" not in pede(e[n]), f"{n}: a faixa só informa")
    print("2) Reparo")
    for n, t in (("trocados", "Arquivos alterados"), ("resolucao", "resolução do jogo mudou"), ("launcher", "proteções do launcher")):
        x = e["reparo_" + n]
        ok(len(x["avisos"]) == 1 and t in x["avisos"][0] and "Feche o jogo" in x["avisos"][0] and botoes(x) == ["Reparar agora"]
           and x["acoes"] == ["reparar"], f"motivo {n}: um aviso com Reparar agora")
    x = e["reparo_todos"]
    ok(len(x["avisos"]) == 1 and x["avisos"][0].count("\n") == 3 and botoes(x) == ["Reparar agora"], "três motivos: um aviso, um botão")
    ok(not botoes(e["reparo_pendente"]) and len(e["reparo_pendente"]["avisos"]) == 1, "com mudança pendente: sem Reparar agora")
    ok(botoes(e["reparo_e_versao"]) == ["Atualizar agora"] and len(e["reparo_e_versao"]["avisos"]) == 2, "com versão pendente: só Atualizar agora")
    ok(botoes(e["reparo_e_faixa"]) == ["Atualizar agora"] and len(e["reparo_e_faixa"]["avisos"]) == 1, "com a faixa: o botão fica nela")
    print("3) Rodapé")
    abas = [n for n in e if n.startswith("aba_")]
    ok(len(abas) == 6 and all(e[n]["reparar"] == "Reparar" and e[n]["desfazer"] == "Desfazer tudo" for n in abas), "Reparar e Desfazer tudo em todas as abas")
    ok(e["recem_atualizado"]["reparar"] == "Atualizar", "com versão pendente, o botão do rodapé é Atualizar")
    for n in [n for n in e if "pendente" in n]:
        ok(not e[n]["reparar"] and not e[n]["desfazer"], f"{n}: os dois somem")
    cortados = {n: x["cortados"] for n, x in e.items() if x["cortados"]}
    ok(not cortados and "minima_aba_resolucao" in e, f"nenhum texto de opção cortado, em todas as abas, na largura padrão e na mínima {cortados or ''}")
    ok(e["instalando"]["passos"] and not e["instalando"]["reparar"] and not e["instalando"]["desfazer"], "na instalação, só os passos")
    ok(all(x["rodape_inteiro"] for x in e.values()), "botões inteiros e sem se cobrir, inclusive na largura mínima "
       + str([n for n, x in e.items() if not x["rodape_inteiro"]] or ""))
    ok(all(len([b for b in botoes(x) if b in ("Atualizar agora", "Reparar agora")]) <= 1 for x in e.values()), "nunca dois botões de atualizar ou reparar nos avisos")


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_avisos_")
    try:
        imagens = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(raiz, "imagens")
        conferir(rodar(raiz, imagens))
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
