# Interface Yakuza

Tema visual "Yakuza" para o cliente 1.2.6 do Perfect World (servidor The Classic PW), com o instalador que aplica o
tema e as opções no jogo do jogador e a página de download.

- Site: https://interface-yakuza.github.io/
- Downloads (instalador e arquivos avulsos): [Releases](https://github.com/interface-yakuza/interface-yakuza/releases)

| Pasta | O que é |
|---|---|
| `tema_yakuza\` | montagem do tema: arte aprovada, receitas (skins, anéis das torres, mapas, efeitos), empacotamento, sincronização com o servidor e publicação das versões. Documentação em `tema_yakuza\DOCUMENTACAO.md` |
| `instalador\` | motor em Python (aplica, desfaz e repara por camadas, com diário), Configurador em WPF, atualização automática e o script do Inno Setup |
| `pagina_download\` | gerador da página de download |
| `ferramentas_repo\` | conferidor que roda antes de cada commit, backup das entradas e atualização de versão |

## Estrutura

```
interface-yakuza/
  projeto.py          caminhos do projeto (única fonte)
  tema_yakuza/  instalador/  pagina_download/  ferramentas_repo/   código e arte própria
  entradas/           arquivos que a montagem lê
    base/             dados/ (pacote de dados da base: a diferença em relação ao servidor)  efeitos/base/
    servidor/         elementos/  instancias/  coberturas/  efeitos/servidor/  logo/
    referencia/       efeitos/referencia/  tiles/
    estilo/           referência de estilo das artes
    ferramentas/      python_embutido/ (zip oficial; a cópia extraída é ignorada)
  distribuicao/       publica/vX.Y.Z  extras/vX.Y.Z                                   (ignorado)
  saida/              base/  tema/  instalador/  pagina/  extensoes/  site-github/     (ignorado)
  extras/             pasta local opcional: receitas extras e marcas proibidas          (ignorado)
```

O material de trabalho (variantes de arte geradas, pranchas, prints) fica fora desta pasta, em `..\material_tema`.
Para trocar alguma pasta, crie `local.json` nesta pasta (ignorado pelo git):
`{"pastas": {"entradas": "D:\\yakuza\\entradas"}}`.

## Licença

[MIT](LICENSE). Arquivos extraídos do jogo pertencem aos seus donos e não são cobertos por esta licença. A fonte
Protest Revolution (`pagina_download\fonte`) segue a licença [SIL OFL](pagina_download/fonte/OFL.txt).

## O que fica fora do repositório

| O quê | Onde | Como obter |
|---|---|---|
| Instalação original do servidor (sem a interface) | `tema_yakuza\tema.json` → `caminhos.elements_oficial` | baixar do servidor |
| Jogo onde o tema é instalado | `caminhos.jogo` | instalar o jogo |
| Ferramentas | Python 3.13 com `pillow` e `numpy`, Inno Setup 6, .NET SDK | instalar |
| Chave privada das extensões (só para assinar `.yakext`) | `%USERPROFILE%\.yakuza\chave_extensoes.key` | cópia de segurança de quem a criou; nunca vai para o git |
| Chave privada das atualizações (só para assinar os pacotes de atualização) | `%USERPROFILE%\.yakuza\chave_atualizacoes.key` | cópia de segurança de quem a criou; nunca vai para o git |
| Receitas extras e marcas proibidas (opcional) | pasta local `extras\` | sem ela, a montagem gera só a edição pública |

Para outras pastas do jogo, `tema_yakuza\local.json` com
`{"caminhos": {"elements_oficial": "D:\\Jogos\\The Classic PW 1.2.6"}}`.

Todo o resto vem no clone, inclusive o pacote de dados da base (`entradas\base\dados`): a montagem recria a base em
`saida\base\` a partir dele e da instalação do servidor. Se o servidor tiver mudado, a montagem segue o servidor e avisa
quais entradas da base mudaram (`python tema_yakuza.py base conferir`). A montagem para e diz qual entrada falta e onde
colocá-la.

`python ferramentas_repo\backup_entradas.py criar` guarda num zip (fora desta pasta) o que não está no git.

## Como montar

```bat
cd tema_yakuza
python tema_yakuza.py empacotar --origem "<instalação original do servidor>"
python tema_yakuza.py publicar vX.Y.Z
cd ..\instalador
python montar.py --edicao publica --versao vX.Y.Z
```

O `montar.py` gera, em `saida\instalador\vX.Y.Z\release\`, o `.exe` e os pacotes da atualização automática
(manifesto assinado e 4 partes), prontos para a release do GitHub. O site sai com
`python pagina_download\montar.py tudo` e é publicado no repositório `interface-yakuza.github.io` com
`python pagina_download\montar.py site-github`.

Antes de commitar, ative o conferidor uma vez: `git config core.hooksPath .githooks`.
