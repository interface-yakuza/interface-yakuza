"""Processos que leem as chaves privadas do projeto rodam isolados.

Python com -I -S: sem o site-packages (nem o do usuário), sem as variáveis PYTHON* e sem o diretório do script no caminho
de importação. Só a biblioteca padrão e o código do repositório ficam carregados quando a chave é decifrada.
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def isolado():
    return bool(sys.flags.isolated and sys.flags.no_site)


def rodar_isolado(script, argv, **k):
    """Roda o script de novo, isolado, e devolve o CompletedProcess."""
    return subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", os.path.abspath(script), *argv], **k)


def modulos_de_fora():
    """Módulos carregados que não são da biblioteca padrão do Python em uso nem do repositório."""
    base = os.path.normcase(os.path.abspath(sys.base_prefix)) + os.sep
    raiz = os.path.normcase(RAIZ) + os.sep
    fora = []
    for nome, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None)
        if not f:
            continue
        p = os.path.normcase(os.path.abspath(f))
        if "site-packages" in p or not (p.startswith(base) or p.startswith(raiz)):
            fora.append(nome)
    return sorted(fora)


def exigir():
    """Para antes de ler a chave se o processo não estiver isolado ou tiver algo de fora carregado."""
    if not isolado():
        raise SystemExit("Este passo lê uma chave privada e precisa rodar isolado (python -I -S). Nada foi feito.")
    fora = modulos_de_fora()
    if fora:
        raise SystemExit("Há módulos de fora da biblioteca padrão e do repositório carregados (" + ", ".join(fora[:8])
                         + "). A chave não foi lida.")
