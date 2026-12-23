"""Cria o par de chaves das atualizações. Roda uma vez só; nunca sobrescreve uma chave existente.

    python -m codigo.publicacao.criar_chave_atualizacoes

- chave privada: %USERPROFILE%\\.yakuza\\chave_atualizacoes.key (fora dos repositórios; guarde cópias em lugar seguro)
- chave pública: instalador\\motor\\chave_atualizacoes.pub (vai junto com o instalador)

É separada da chave das extensões. Os programas publicados só aceitam atualizações assinadas com esta chave: perder a
privada faz a atualização automática parar até cada jogador baixar um instalador novo, com chave nova.
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
MOTOR = os.path.join(RAIZ, "codigo", "motor")
APOIO = os.path.join(RAIZ, "ferramentas")
sys.path.insert(0, MOTOR)
import atualizacao as A  # noqa: E402
import ed25519 as ED  # noqa: E402

CHAVE_EXTENSOES = os.path.join(MOTOR, "chave_extensoes.pub")
CHAVE_PRIVADA = os.path.join(os.path.expanduser("~"), ".yakuza", "chave_atualizacoes.key")


def criar(privada=CHAVE_PRIVADA, publica=A.CHAVE_PUBLICA, semente=None):
    if os.path.exists(privada):
        raise SystemExit(f"A chave privada das atualizações já existe ({privada}); nada foi feito.")
    if os.path.exists(publica):
        raise SystemExit(f"Já existe uma chave pública das atualizações ({publica}) sem a privada correspondente aqui. "
                         "Restaure a chave privada da cópia de segurança; criar outra faria os programas publicados "
                         "recusarem as atualizações. Nada foi feito.")
    semente = semente or os.urandom(32)
    pub = ED.chave_publica(semente)
    if os.path.isfile(CHAVE_EXTENSOES) and A.ler_chave_publica(CHAVE_EXTENSOES) == pub:
        raise SystemExit("A chave gerada é igual à das extensões; rode de novo.")
    os.makedirs(os.path.dirname(privada), exist_ok=True)
    import importlib.util
    spec = importlib.util.spec_from_file_location("chaves_yakuza", os.path.join(APOIO, "chaves.py"))
    ch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ch)
    ch.gravar_semente(privada, semente)  # cifrada pelo Windows (DPAPI); nunca sobrescreve
    with open(publica, "x", encoding="ascii") as f:
        f.write(pub.hex() + "  # chave publica Ed25519 das atualizacoes do programa\n")
    return privada, publica


def main():
    privada, publica = criar()
    print(f"Chave privada: {privada}\nChave pública: {publica}\n"
          "O arquivo fica cifrado para a sua conta do Windows: guarde também uma cópia de segurança no gerenciador "
          "de senhas. "
          "Nunca a coloque em nenhum repositório.")


if __name__ == "__main__":
    sys.path.insert(0, APOIO)
    import isolado  # a chave nasce num processo isolado, como o da assinatura
    if not isolado.isolado():
        sys.exit(isolado.rodar_isolado(__file__, sys.argv[1:]).returncode)
    main()
