"""Núcleo: leva o jogo do estado atual ao plano (instalar, mudar opções, reparar, atualizar e desfazer)."""
import contextlib
import hashlib
import os
import struct

from _base import ErroMotor
import camadas as C
import conteudo as CT
import dados_jogo as D
import estado as E
import launcher as L
import modulos as M
import precondicoes as P
import radar as R
import resolucao as RS
from pck import PckError

PACOTES = P.PACOTES


def _aplicar_faixas(dados, faixas, qual):
    """dados com as faixas do registro: qual 1 = antes, 2 = depois."""
    d = bytearray(dados)
    for f in faixas:
        b = bytes.fromhex(f[qual])
        d[f[0]:f[0] + len(b)] = b
    return bytes(d)


PASTA_ANEIS = "yakuza_alcance"  # arquivos soltos nossos: o jogo não tem nada com este nome
AVISO_BASE = 30  # arquivos diferentes do servidor: segue, mas avisa


class Interrupcao(BaseException):
    """Usada só nos testes: simula queda de energia (não é revertida na hora)."""


@contextlib.contextmanager
def trava(pasta):
    """Uma operação por vez na mesma pasta de jogo."""
    os.makedirs(pasta, exist_ok=True)
    f = open(os.path.join(pasta, "trava"), "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise ErroMotor("em_andamento", "Já há uma operação em andamento nesta pasta do jogo.")
        yield
    finally:
        f.close()


def _cabecalho(cab, tamanho):
    return cab[:4] + struct.pack("<I", tamanho) + cab[8:]


class Motor:
    def __init__(self, jogo, conteudo=None, raiz=None, progresso=None, processos=None, gancho=None):
        self.jogo = os.path.realpath(jogo)
        self.ct = conteudo
        self.est = E.Estado(jogo, raiz)
        self.progresso = progresso or (lambda **k: None)
        self._processos = processos          # testes: lista fixa de processos
        self.gancho = gancho or (lambda ponto: None)  # testes: ponto de interrupção
        self.avisos = []
        self._integras = {}  # {pacote: resultado} do reparo em andamento, para não ler tudo duas vezes

    # ------------------------------------------------------------ situação

    def _p(self, nome):
        return os.path.join(self.jogo, nome)

    def situacao_pacote(self, nome, rec):
        """'nao_instalado', 'instalado', 'trocado' (pelo launcher ou por outro programa) ou 'ausente'."""
        p = self._p(nome)
        if rec is None:
            return "nao_instalado"
        if not os.path.isfile(p):
            return "ausente"
        if rec["tipo"] in ("inteiro", "campos", "solto"):
            return "instalado" if E.sha_arquivo(p) == rec["sha"] else "trocado"
        ult = rec["camadas"][-1]
        if os.path.getsize(p) == ult["fim"] and C.impressao(p, ult["pos_tabela"]) == ult["impressao"]:
            return "instalado"
        return "trocado"

    def _so_danificado(self, nome, rec):
        """O pacote não abre mais (sobra ou falta no fim), mas a parte de antes das nossas camadas está inteira: dá para
        voltar a ela. Um pacote que abre foi trocado por outro programa, e a parte dele não pode ser descartada."""
        p, orig = self._p(nome), rec["original"]
        try:
            C.abrir_tabela(p)
            return False
        except PckError:
            pass
        if os.path.getsize(p) < orig["tamanho"]:
            return False
        if "marca" in orig:
            with open(p, "rb") as f:
                return C.marca(f, orig["tamanho"]) == orig["marca"]
        # registro de antes da v1.3.1, sem a marca: a nossa última camada ainda está lá, com sobra depois dela
        ult = rec["camadas"][-1]
        return C.impressao(p, ult["pos_tabela"], ult["fim"]) == ult["impressao"]

    def _conferir_dados(self, nome, rec, camadas):
        if nome not in self._integras:
            self._integras[nome] = self._camadas_integras(nome, rec, camadas)
        return self._integras[nome]

    def _camadas_integras(self, nome, rec, camadas):
        """Confere o conteúdo das entradas gravadas pelas camadas (as que uma camada de cima trocou ficam de fora)."""
        fim = rec["camadas"][len(camadas) - 1]["fim"]
        esperado = {}
        for cam in camadas:
            for r in cam.remover:
                esperado.pop(r, None)
            esperado.update(cam.shas)
        try:
            with open(self._p(nome), "rb") as f:
                t = C.Tabela(f)
                for k, sha in esperado.items():
                    if k in t.indice and t.campos(t.entradas[t.indice[k]])[0] >= fim:
                        continue
                    if k not in t.indice or hashlib.sha1(C.ler_entrada(f, t, k)).hexdigest() != sha:
                        return False
        except PckError:
            return False
        return True

    def situacao(self):
        st = self.est.ler()
        r = {"instalado": st is not None, "operacao_pendente": self.est.operacao_pendente(),
             "versao": st and st["versao"], "edicao": st and st["edicao"],
             "opcoes": st and (self.ct.opcoes_guardadas(st["opcoes"]) if self.ct else st["opcoes"]),
             "pacotes": {}, "launcher": None, "versao_do_instalador": self.ct and self.ct.versao}
        recs = (st or {"pacotes": {}})["pacotes"]
        for n in list(PACOTES) + [k for k in recs if k not in PACOTES]:
            r["pacotes"][n] = self.situacao_pacote(n, recs.get(n))
        cfg = L.caminho(self.jogo)
        if os.path.isfile(cfg):
            with open(cfg, "rb") as f:
                r["launcher"] = L.ligadas(f.read())
        ini = os.path.join(self.jogo, "userdata", "SystemSettings.ini")
        r["tela_do_jogo"] = None  # ainda não aberto: nada a ajustar
        if os.path.isfile(ini):
            with open(ini, "rb") as f:
                dados_ini = f.read()
            r["tela_do_jogo"] = R.tela_do_jogo(dados_ini)
            r["video"] = R.video(dados_ini)
        if st:
            r["tela_mudou"] = r["tela_do_jogo"] is not None and st["opcoes"].get("tela", "") != r["tela_do_jogo"]
        if st:
            r["desatualizado"] = bool(self.ct) and (st["versao"] != self.ct.versao or st.get("conteudo_id") != self.ct.id)
            r["trocados"] = [n for n, s in r["pacotes"].items() if s in ("trocado", "ausente")]
        return r

    def dados_originais(self, nome):
        """O arquivo como era antes das nossas faixas (o catálogo das skins não pode ver as trocas já aplicadas)."""
        p = self._p(nome)
        if not os.path.isfile(p):
            raise ErroMotor("arquivo_ausente", f"O {nome} não foi encontrado na pasta do jogo. Repare os arquivos pelo launcher.")
        with open(p, "rb") as f:
            atual = f.read()
        st = self.est.ler()
        rec = (st or {"pacotes": {}})["pacotes"].get(nome)
        if rec and rec.get("tipo") == "campos" and hashlib.sha256(atual).hexdigest() == rec["sha"]:
            base = _aplicar_faixas(atual, rec["faixas"], 1)
            if hashlib.sha256(base).hexdigest() == rec["original"]["sha"]:
                return base
        return atual

    def recuperar(self):
        if self.est.operacao_pendente() and P.jogo_aberto(self.jogo, self._processos):
            raise ErroMotor("jogo_aberto", "O jogo está aberto. Feche-o para concluir a recuperação da última operação.")
        P.conferir_escrita(self.jogo, self.est.pacotes_da_operacao())
        feito, avisos = self.est.recuperar()
        self.avisos += avisos
        return feito

    # ------------------------------------------------------------ pré-condições

    def conferir(self, opcoes=None, reparar=False):
        """Confere tudo sem alterar nada. Devolve o relatório; levanta ErroMotor no primeiro impedimento."""
        rel = {"avisos": [], "confirmar": []}
        P.conferir_pasta(self.jogo, self.ct)
        if P.jogo_aberto(self.jogo, self._processos):
            raise ErroMotor("jogo_aberto", "O jogo está aberto. Feche-o e tente de novo.")
        if P.launcher_aberto(self.jogo, self._processos):
            rel["avisos"].append("O launcher está aberto. Feche-o para que ele não desfaça as proteções.")
        st = self.est.ler()
        opc = self._opcoes(st, opcoes)
        plano = M.montar_plano(self.ct, opc, self.jogo)
        try:
            acoes = self._planejar(st, plano, reparar)
            rel["avisos"] += plano.avisos
            mexe = [a["nome"] for a in acoes if a["fazer"] != "nada"]
            for a in acoes:
                if a["fazer"] == "nada" or a["situacao"] == "instalado" or a["fazer"] == "esquecer":
                    continue
                if a["nome"].endswith(".pck"):
                    self._conferir_base(a["nome"], rel)
            no_jogo = sum(a["acrescenta"] for a in acoes)
            no_estado = sum(a["guarda"] for a in acoes)
            mesmo = os.path.splitdrive(self.jogo)[0].lower() == os.path.splitdrive(self.est.pasta)[0].lower()
            P.conferir_espaco(self.jogo, no_jogo + (no_estado if mesmo else 0))
            if not mesmo:
                os.makedirs(self.est.pasta, exist_ok=True)
                P.conferir_espaco(self.est.pasta, no_estado)
            P.conferir_escrita(self.jogo, mexe)
            rel["alterar"] = mexe
            rel["bytes"] = no_jogo
        finally:
            plano.fechar()
        return rel

    def _conferir_base(self, nome, rel):
        t = P.abrir_pacote(self.jogo, nome)
        if nome == "interfaces.pck":
            conhecida = self.ct.info.get("interfaces_conhecidas", {}).get(CT.assinatura_interfaces(t))
            if conhecida:
                rel["avisos"].append(f"O jogo já está com a interface Yakuza (igual à {conhecida}), instalada à mão ou por "
                                     "outra instalação deste programa. O Desfazer tudo volta a ela, não ao original do "
                                     "servidor.")
                return
        r = P.conferir_base(nome, t, self.ct)
        if r["diferentes"] > AVISO_BASE:
            rel["confirmar"].append(f"{nome}: {r['diferentes']} arquivos não são os do servidor usado nesta versão. Pode "
                                    "ser outra interface ou uma atualização do servidor.")

    def _opcoes(self, st, opcoes):
        if opcoes is None:
            return self.ct.opcoes_guardadas(st["opcoes"]) if st else self.ct.opcoes_padrao()
        return self.ct.validar_opcoes(opcoes)

    # ------------------------------------------------------------ planejamento

    def _planejar(self, st, plano, reparar=False):
        """O que fazer em cada pacote: nada, gravar, remover ou esquecer (o launcher já trocou e não é mais nosso).

        reparar: confere também o conteúdo do que gravamos, e não só a tabela do pacote (mais demorado)."""
        recs = (st or {"pacotes": {}})["pacotes"]
        acoes = []
        nomes = list(PACOTES)
        for grupo in (plano.camadas, plano.inteiros, plano.campos, plano.soltos, recs):
            nomes += [n for n in grupo if n not in nomes]
        for nome in nomes:
            rec = recs.get(nome)
            sit = self.situacao_pacote(nome, rec)
            danificado = sit == "trocado" and rec["tipo"] == "camadas" and self._so_danificado(nome, rec)
            if danificado:
                sit = "instalado"  # as camadas são descartadas e gravadas de novo
            elif sit in ("trocado", "ausente") and rec["tipo"] == "solto" and PASTA_ANEIS in nome \
                    and (sit == "trocado" or rec["original"] is not None):
                sit = "instalado"  # arquivo só nosso: o que havia antes continua sendo o do registro
            a = {"nome": nome, "situacao": sit, "rec": rec, "fazer": "nada", "acrescenta": 0, "guarda": 0}
            if nome in plano.camadas:
                if not os.path.isfile(self._p(nome)):
                    raise ErroMotor("arquivo_ausente", f"O {nome} não foi encontrado na pasta do jogo. Repare os arquivos "
                                                       "pelo launcher.")
                cam = plano.camadas[nome]
                comuns = 0
                if sit == "instalado" and rec["tipo"] != "camadas":
                    # registro de uma versão que gravava o pacote inteiro (interfaces.pck até a v1.2.0): volta ao
                    # original guardado e aplica as camadas sobre ele
                    a.update(fazer="gravar", camadas=cam, comuns=0, converter=True)
                    a["guarda"] = os.path.getsize(self._p(nome)) * 2
                    a["acrescenta"] = sum(c.tamanho + 8 * 2**20 for c in cam)
                    acoes.append(a)
                    continue
                if sit == "instalado":
                    for x, y in zip(rec["camadas"], cam):
                        if x["assinatura"] != y.assinatura or x["nome"] != y.nome:
                            break
                        comuns += 1
                    if danificado or (reparar and comuns and not self._conferir_dados(nome, rec, cam[:comuns])):
                        comuns = 0
                if not (sit == "instalado" and comuns == len(cam) == len(rec["camadas"])):
                    a.update(fazer="gravar", camadas=cam, comuns=comuns)
                    tam = os.path.getsize(self._p(nome))
                    if sit == "instalado":
                        a["desde"] = rec["camadas"][comuns - 1]["fim"] if comuns else rec["original"]["tamanho"]
                    else:
                        a["desde"] = tam
                    a["guarda"] = tam - a["desde"]
                    a["acrescenta"] = sum(c.tamanho + 8 * 2**20 for c in cam[comuns:])  # tabela: até ~6 MB
            elif nome in plano.inteiros:
                dados = plano.inteiros[nome]()
                sha = hashlib.sha256(dados).hexdigest()
                if not (sit == "instalado" and rec["sha"] == sha):
                    a.update(fazer="gravar", dados=dados, sha=sha, acrescenta=len(dados),
                             guarda=os.path.getsize(self._p(nome)) * 2)
            elif nome in plano.campos:
                self._planejar_campos(a, plano.campos[nome])
            elif nome in plano.soltos:
                ler, sha = plano.soltos[nome]
                p = self._p(nome)
                if not (sit == "instalado" and rec["sha"] == sha and os.path.isfile(p) and E.sha_arquivo(p) == sha):
                    dados = ler()
                    a.update(fazer="gravar", solto=True, dados=dados, sha=sha, acrescenta=len(dados),
                             guarda=os.path.getsize(p) * 2 if os.path.isfile(p) else 0)
            elif sit == "instalado":
                a["fazer"] = "remover"
                if rec["tipo"] == "camadas":
                    a["guarda"] = os.path.getsize(self._p(nome)) - rec["original"]["tamanho"]
                else:
                    a["guarda"] = os.path.getsize(self._p(nome)) if os.path.isfile(self._p(nome)) else 0
            elif rec is not None:
                a["fazer"] = "esquecer"
            acoes.append(a)
        return acoes

    def _planejar_campos(self, a, partes):
        """Arquivo alterado por faixas: parte sempre do original (o de antes das nossas faixas)."""
        p, rec = self._p(a["nome"]), a["rec"]
        if not os.path.isfile(p):
            raise ErroMotor("arquivo_ausente", f"O {a['nome']} não foi encontrado na pasta do jogo. Repare os arquivos "
                                               "pelo launcher.")
        with open(p, "rb") as f:
            atual = f.read()
        if a["situacao"] == "instalado":
            base = _aplicar_faixas(atual, rec["faixas"], 1)
            original = rec["original"]
            if hashlib.sha256(base).hexdigest() != original["sha"]:
                raise ErroMotor("falha", f"O registro de {a['nome']} não confere. Use o reparo do launcher e tente de novo.")
        else:
            base = atual
            original = {"sha": hashlib.sha256(base).hexdigest(), "tamanho": len(base), "mtime_ns": os.stat(p).st_mtime_ns}
        faixas = []
        for texto, gerar in partes:
            try:
                faixas += [(off, novo) for off, novo in gerar(base)]
            except D.Incompativel as ex:
                raise ErroMotor("opcao_incompativel", f"Não dá para aplicar {texto}: {ex}. O servidor pode ter atualizado o "
                                                      "jogo. Desligue essa opção ou espere uma versão nova da interface. "
                                                      "Nada foi alterado.")
        faixas.sort()
        for (o1, b1), (o2, _b2) in zip(faixas, faixas[1:]):
            if o1 + len(b1) > o2:
                raise ErroMotor("falha", f"{a['nome']}: duas opções mexem no mesmo lugar. Nada foi alterado.")
        reg = [[off, base[off:off + len(b)].hex(), b.hex()] for off, b in faixas]
        novo = _aplicar_faixas(base, reg, 2)
        sha = hashlib.sha256(novo).hexdigest()
        if a["situacao"] == "instalado" and sha == rec["sha"]:
            return
        a.update(fazer="gravar", campos=True, dados=novo, sha=sha, faixas=reg, original=original,
                 acrescenta=len(novo), guarda=len(atual))

    # ------------------------------------------------------------ operações

    def aplicar(self, opcoes=None, aceitar=False, reparar=False):
        """Instala, muda opções, atualiza a versão ou repara (opcoes=None mantém as atuais)."""
        with trava(self.est.pasta):
            recuperado = self.recuperar()
            self._integras = {}
            self.ct.conferir()
            rel = self.conferir(opcoes, reparar)
            if rel["confirmar"] and not aceitar:
                raise ErroMotor("confirmar", "\n".join(rel["confirmar"]))
            self.avisos += rel["avisos"] + rel["confirmar"]
            st = self.est.ler()
            opc = self._opcoes(st, opcoes)
            plano = M.montar_plano(self.ct, opc, self.jogo)
            try:
                return dict(self._executar(st, plano, opc, reparar), recuperado=recuperado)
            finally:
                plano.fechar()

    def desfazer(self):
        """Devolve ao que era antes da instalação tudo o que o Configurador mudou: arquivos, config.ini e resolução.

        O que já estava modificado antes continua modificado. O que o launcher já trocou não é alterado."""
        with trava(self.est.pasta):
            recuperado = self.recuperar()
            st = self.est.ler()
            if st is None and not RS.tem_registro(self.est):
                return {"ok": True, "alterados": [], "nao_alterados": [], "avisos": self.avisos,
                        "recuperado": recuperado}
            if P.jogo_aberto(self.jogo, self._processos):
                raise ErroMotor("jogo_aberto", "O jogo está aberto. Feche-o e tente de novo.")
            plano = M.Plano()
            acoes = self._planejar(st, plano)
            P.conferir_escrita(self.jogo, [a["nome"] for a in acoes if a["fazer"] == "remover"])
            os.makedirs(self.est.pasta, exist_ok=True)
            P.conferir_espaco(self.est.pasta, sum(a["guarda"] for a in acoes))
            return dict(self._executar(st, plano, None), recuperado=recuperado)

    def _executar(self, st, plano, opcoes, reparar=False):
        acoes = self._planejar(st, plano, reparar)
        recs = dict((st or {"pacotes": {}})["pacotes"])
        total = sum(a["acrescenta"] for a in acoes) or 1
        feito = [0]

        def avancar(n, nome):
            feito[0] += n
            self.progresso(arquivo=nome, feito=feito[0], total=total)
            self.gancho(f"dados:{nome}")

        tr = E.Transacao(self.est, "desfazer" if opcoes is None else "aplicar")
        alterados, nao_alterados, apagar = [], [], []
        pastas = list((st or {}).get("pastas", []))  # criadas por nós, da mais externa para dentro
        try:
            for a in acoes:
                nome = a["nome"]
                if a["fazer"] == "nada":
                    continue
                self.progresso(arquivo=nome, feito=feito[0], total=total)
                self.gancho(f"antes:{nome}")
                if a["fazer"] == "esquecer":
                    antigo = recs.pop(nome)
                    if antigo["tipo"] in ("inteiro", "solto") and antigo["original"]:
                        apagar.append(antigo["original"]["copia"])
                    nao_alterados.append(nome)
                elif a["fazer"] == "remover":
                    self._remover(tr, a, recs, apagar)
                    alterados.append(nome)
                elif "camadas" in a:
                    self._gravar_camadas(tr, a, recs, avancar, apagar)
                    alterados.append(nome)
                else:
                    if a.get("campos"):
                        self._gravar_campos(tr, a, recs)
                    elif a.get("solto"):
                        pastas += [x for x in self._gravar_solto(tr, a, recs, apagar) if x not in pastas]
                    else:
                        self._gravar_inteiro(tr, a, recs, apagar)
                    avancar(len(a["dados"]), nome)
                    alterados.append(nome)
                self.gancho(f"depois:{nome}")
            em_uso = {os.path.dirname(n) for n, x in recs.items() if x["tipo"] == "solto"}
            for x in reversed(list(pastas)):
                if not any(u == x or u.startswith(x + "\\") for u in em_uso):
                    E.remover_pasta_vazia(self._p(x))
                    pastas.remove(x)
            cfg = self._config(tr, (st or {}).get("config"), ligar=opcoes is not None, apagar=apagar)
            if opcoes is None:
                self._devolver_resolucao(tr, apagar)
            self.gancho("antes:confirmar")
            novo = None
            if opcoes is not None:
                novo = {"formato": E.FORMATO, "jogo": self.jogo, "versao": self.ct.versao,
                        "edicao": self.ct.info["edicao"], "opcoes": opcoes, "pacotes": recs, "config": cfg, "pastas": pastas,
                        "conteudo_id": self.ct.id,
                        "extensoes": {e.id: e.versao for e in getattr(self.ct, "extensoes", [])}}
            tr.confirmar(novo, apagar)
        except Exception as ex:
            avisos = tr.reverter()
            if isinstance(ex, ErroMotor):
                raise
            msg = str(ex) if isinstance(ex, (OSError, PckError, ValueError)) else repr(ex)
            raise ErroMotor("falha", f"Algo deu errado e o jogo foi devolvido ao estado anterior ({msg})."
                            + (" " + " ".join(avisos) if avisos else ""))
        self.progresso(arquivo="", feito=total, total=total)
        return {"ok": True, "alterados": alterados, "nao_alterados": nao_alterados, "avisos": self.avisos,
                "opcoes": opcoes}

    def _gravar_camadas(self, tr, a, recs, avancar, apagar=None):
        nome, p = a["nome"], self._p(a["nome"])
        if a.get("converter"):
            # pacote gravado inteiro por uma versão anterior: volta ao original e segue como não instalado
            orig = a["rec"]["original"]
            dados = self._ler_original(orig, nome)
            tr.guardar_inteiro(p, orig["sha"])
            self.gancho(f"guardado:{nome}")
            E.gravar_arquivo(p, dados, orig["mtime_ns"])
            if apagar is not None:
                apagar.append(orig["copia"])
            a = dict(a, situacao="nao_instalado", desde=len(dados))
            self.gancho(f"convertido:{nome}")
            tr.guardar_cauda(p, len(dados))  # as camadas vêm depois do original: a volta trunca e então restaura
        else:
            tr.guardar_cauda(p, a["desde"])
            self.gancho(f"guardado:{nome}")
        if a["situacao"] == "instalado":
            original = a["rec"]["original"]
            feitas = list(a["rec"]["camadas"][:a["comuns"]])
            C.truncar(p, a["desde"], _cabecalho(bytes.fromhex(original["cabecalho"]), a["desde"]))
            self.gancho(f"truncado:{nome}")
        else:
            with open(p, "rb") as f:
                cab = f.read(12).hex()
                marca = C.marca(f, a["desde"])
            original = {"tamanho": a["desde"], "cabecalho": cab, "mtime_ns": os.stat(p).st_mtime_ns, "marca": marca}
            feitas = []
        for cam in a["camadas"][len(feitas):]:
            r = C.acrescentar(p, cam.itens, lambda n: avancar(n, nome), cam.remover)
            self._conferir_camada(p, nome, cam)
            feitas.append({"nome": cam.nome, "assinatura": cam.assinatura, "fim": r["fim"],
                           "pos_tabela": r["pos_tabela"], "impressao": C.impressao(p, r["pos_tabela"])})
            self.gancho(f"camada:{nome}:{cam.nome}")
        recs[nome] = {"tipo": "camadas", "original": original, "camadas": feitas}

    def _conferir_camada(self, p, nome, cam):
        with open(p, "rb") as f:
            t = C.Tabela(f)
            if any(k in t.indice for k in getattr(cam, "remover", ())):
                raise ErroMotor("falha", f"{nome}: a gravação não conferiu (entrada que devia sair continua). O jogo "
                                         "foi devolvido ao estado anterior; confira o disco e tente de novo.")
            for k, sha in cam.shas.items():
                if k not in t.indice or hashlib.sha1(C.ler_entrada(f, t, k)).hexdigest() != sha:
                    raise ErroMotor("falha", f"{nome}: a gravação não conferiu ({k}). O jogo foi devolvido ao estado "
                                             "anterior; confira o disco e tente de novo.")

    def _copiar_original(self, p):
        """Guarda o arquivo inteiro de antes da instalação. Devolve a descrição."""
        os.makedirs(self.est.originais, exist_ok=True)
        with open(p, "rb") as f:
            dados = f.read()
        sha = hashlib.sha256(dados).hexdigest()
        copia = f"{os.path.basename(p)}.{sha[:12]}"
        E.gravar_arquivo(os.path.join(self.est.originais, copia), dados)
        return {"copia": copia, "sha": sha, "mtime_ns": os.stat(p).st_mtime_ns}

    def _ler_original(self, orig, nome):
        p = os.path.join(self.est.originais, orig["copia"])
        if not os.path.isfile(p) or E.sha_arquivo(p) != orig["sha"]:
            raise ErroMotor("original_ausente", f"A cópia de segurança do {nome} não foi encontrada. Use o reparo do "
                                                "launcher para voltar ao original.")
        with open(p, "rb") as f:
            return f.read()

    def _gravar_inteiro(self, tr, a, recs, apagar):
        nome, p, rec = a["nome"], self._p(a["nome"]), a["rec"]
        if a["situacao"] == "instalado":
            original = rec["original"]
        else:
            original = self._copiar_original(p)
            if rec is not None and rec["original"]["copia"] != original["copia"]:
                apagar.append(rec["original"]["copia"])
        tr.guardar_inteiro(p, a["sha"])
        self.gancho(f"guardado:{nome}")
        E.gravar_arquivo(p, a["dados"])
        if E.sha_arquivo(p) != a["sha"]:
            raise ErroMotor("falha", f"{nome}: a gravação não conferiu.")
        recs[nome] = {"tipo": "inteiro", "original": original, "sha": a["sha"]}

    def _gravar_campos(self, tr, a, recs):
        nome, p = a["nome"], self._p(a["nome"])
        tr.guardar_inteiro(p, a["sha"])
        self.gancho(f"guardado:{nome}")
        E.gravar_arquivo(p, a["dados"])
        if E.sha_arquivo(p) != a["sha"]:
            raise ErroMotor("falha", f"{nome}: a gravação não conferiu.")
        recs[nome] = {"tipo": "campos", "original": a["original"], "faixas": a["faixas"], "sha": a["sha"]}

    def _gravar_solto(self, tr, a, recs, apagar):
        """Arquivo fora dos pacotes. Devolve as pastas criadas, relativas à do jogo."""
        nome, p, rec = a["nome"], self._p(a["nome"]), a["rec"]
        if a["situacao"] == "instalado":
            original = rec["original"]
        else:
            original = self._copiar_original(p) if os.path.isfile(p) else None
            if rec is not None and rec["original"] and (not original or rec["original"]["copia"] != original["copia"]):
                apagar.append(rec["original"]["copia"])
        criadas = [os.path.relpath(x, self.jogo) for x in tr.criar_pastas(os.path.dirname(p), self.jogo)]
        tr.guardar_inteiro(p, a["sha"])
        self.gancho(f"guardado:{nome}")
        E.gravar_arquivo(p, a["dados"])
        if E.sha_arquivo(p) != a["sha"]:
            raise ErroMotor("falha", f"{nome}: a gravação não conferiu.")
        recs[nome] = {"tipo": "solto", "original": original, "sha": a["sha"]}
        return criadas

    def _remover(self, tr, a, recs, apagar):
        nome, p, rec = a["nome"], self._p(a["nome"]), a["rec"]
        orig = rec["original"]
        if rec["tipo"] == "campos":
            with open(p, "rb") as f:
                dados = _aplicar_faixas(f.read(), rec["faixas"], 1)
            if hashlib.sha256(dados).hexdigest() != orig["sha"]:
                raise ErroMotor("falha", f"O registro de {nome} não confere. Use o reparo do launcher para voltar ao original.")
            tr.guardar_inteiro(p, orig["sha"])
            self.gancho(f"guardado:{nome}")
            E.gravar_arquivo(p, dados, orig["mtime_ns"])
            recs.pop(nome)
            return
        if rec["tipo"] == "solto" and orig is None:
            tr.guardar_inteiro(p, None)
            self.gancho(f"guardado:{nome}")
            os.remove(p)
            recs.pop(nome)
            return
        if rec["tipo"] in ("inteiro", "solto"):
            dados = self._ler_original(orig, nome)
            tr.guardar_inteiro(p, orig["sha"])
            self.gancho(f"guardado:{nome}")
            E.gravar_arquivo(p, dados, orig["mtime_ns"])
            apagar.append(orig["copia"])
        else:
            tr.guardar_cauda(p, orig["tamanho"])
            self.gancho(f"guardado:{nome}")
            C.truncar(p, orig["tamanho"], bytes.fromhex(orig["cabecalho"]))
            C.abrir_tabela(p)  # tem de ler como um .pck íntegro
            os.utime(p, ns=(orig["mtime_ns"], orig["mtime_ns"]))
        recs.pop(nome)

    def _devolver_resolucao(self, tr, apagar):
        """Resolução, modo e escala de antes da primeira troca pelo Configurador. Falha aqui vira aviso."""
        if not RS.tem_registro(self.est):
            return
        apagar.append(RS.REGISTRO)
        try:
            novo = RS.ao_desfazer(self.est, self.jogo)
            if novo is None:
                self.avisos.append(RS.MUDOU_DEPOIS)
            else:
                p = RS.caminho(self.jogo)
                tr.guardar_inteiro(p, hashlib.sha256(novo).hexdigest())
                self.gancho("guardado:SystemSettings.ini")
                E.gravar_arquivo(p, novo)
            copia = RS.backup(self.jogo)
            if os.path.isfile(copia):
                tr.guardar_inteiro(copia, None)
                os.remove(copia)
        except (OSError, ValueError, KeyError, ErroMotor) as ex:
            self.avisos.append(f"Não consegui devolver a resolução de antes ({ex}). Ajuste-a nas configurações do jogo.")

    def _config(self, tr, rec, ligar, apagar):
        """Proteções do launcher. Uma falha aqui não impede a instalação: vira aviso."""
        p = L.caminho(self.jogo)
        if not os.path.isfile(p):
            if ligar:
                self.avisos.append(L.INSTRUCAO)
            return rec if ligar else None
        with open(p, "rb") as f:
            dados = f.read()
        sha = hashlib.sha256(dados).hexdigest()
        try:
            if ligar:
                novo = L.ligar(dados)
                if novo == dados:
                    return rec or {"antes": L.ler(dados), "original": None, "sha": None}
                novo_sha = hashlib.sha256(novo).hexdigest()
                if rec is None:
                    rec = {"antes": L.ler(dados), "original": self._copiar_original(p), "sha": novo_sha}
                    velha = None
                else:  # o launcher reescreveu o arquivo: ao desfazer, só as chaves voltam
                    velha = rec["original"]
                    rec = {"antes": rec["antes"], "original": None, "sha": None}
                tr.guardar_inteiro(p, novo_sha)
                self.gancho("guardado:config.ini")
                E.gravar_arquivo(p, novo)
                if velha:
                    apagar.append(velha["copia"])
                return rec
            if rec is None:
                return None
            orig = rec["original"]
            if orig:
                apagar.append(orig["copia"])
            if orig and sha == rec["sha"]:
                novo, mtime, novo_sha = self._ler_original(orig, "config.ini"), orig["mtime_ns"], orig["sha"]
            else:
                novo, mtime = L.definir(dados, rec["antes"]), None
                novo_sha = hashlib.sha256(novo).hexdigest()
            if L.ligadas(novo):
                self.avisos.append(L.CONTINUAM)
            if novo != dados:
                tr.guardar_inteiro(p, novo_sha)
                self.gancho("guardado:config.ini")
                E.gravar_arquivo(p, novo, mtime)
            return None
        except (OSError, UnicodeError, ErroMotor) as ex:
            self.avisos.append(f"Não consegui ajustar o config.ini do launcher ({ex}). "
                               + (L.INSTRUCAO if ligar else "Ajuste as proteções à mão, se quiser."))
            return rec if ligar else None
