# Interface Yakuza

Tema visual "Yakuza" para o cliente 1.2.6 do Perfect World (servidor The Classic PW), com o instalador que aplica o
tema e as opções no jogo do jogador e a página de download.

- Site: https://interface-yakuza.github.io/
- Instalador para Windows em [Releases](https://github.com/interface-yakuza/interface-yakuza/releases)

| Pasta | O que é |
|---|---|
| `codigo\` | os programas, em camadas: `comum\` (caminhos e leitor de `.pck`), `tema\` (montagem do tema), `motor\` (roda no PC do jogador), `configurador\` (programa em WPF), `instalador\`, `publicacao\` e `site\` |
| `conteudo\` | o que se edita: `desenho\` (janelas XML), `arte\`, `receitas\` (skins, anéis das torres, mapas, efeitos), `site\` (textos, fonte e prints) e `revisoes\` |
| `entradas\` | arquivos do jogo, do servidor e de terceiros que a montagem lê |
| `testes\` | espelha `codigo\` |
| `ferramentas\` | conferidor que roda antes de cada commit, chaves, backup das entradas, atualização de versão e atalhos |
| `docs\` | [documentação](docs/DOCUMENTACAO.md) e guia visual |

Quem usa quem: `tema` lê `conteudo\` e `entradas\`; `instalador` usa `tema`; `publicacao` e `site` usam `instalador`;
o `motor` não usa nada do restante, porque roda sozinho no computador do jogador.

## Estrutura

```
interface-yakuza/
  codigo/             comum/  tema/{janelas,cores,mapa,efeito,itens}  motor/  configurador/  instalador/  publicacao/  site/
  conteudo/           desenho/  arte/{aprovada,opcoes,torres}  receitas/  site/  revisoes/
  entradas/
    base/             dados/ (pacote de dados da base: a diferença em relação ao servidor)  efeitos/base/
    servidor/         elementos/  instancias/  coberturas/  efeitos/servidor/  logo/
    referencia/       efeitos/referencia/  tiles/
    estilo/           referência de estilo das artes
    ferramentas/      python_embutido/ (zip oficial; a cópia extraída é ignorada)
  testes/             ferramentas/  instalador/  site/  tema/
  ferramentas/  docs/
  distribuicao/       publica/vX.Y.Z  extras/vX.Y.Z                                   (fora do git)
  saida/              base/  tema/  instalador/  pagina/  extensoes/  site-github/     (fora do git)
  extras/             pasta local opcional: receitas extras e marcas proibidas          (fora do git)
  local/              local.json deste computador (opcional)                            (fora do git)
```

O material de trabalho (variantes de arte geradas, pranchas, prints) fica fora desta pasta, em `..\material_tema`.
Para trocar alguma pasta, crie `local\local.json`: `{"pastas": {"entradas": "D:\\yakuza\\entradas"}}`.

## Licença

[MIT](LICENSE). Arquivos extraídos do jogo pertencem aos seus donos e não são cobertos por esta licença. A fonte
Protest Revolution (`conteudo\site\fonte`) segue a licença [SIL OFL](conteudo/site/fonte/OFL.txt).

## O que fica fora do repositório

| O quê | Onde | Como obter |
|---|---|---|
| Instalação original do servidor (sem a interface) | `conteudo\receitas\tema.json` → `caminhos.elements_oficial` | baixar do servidor |
| Jogo onde o tema é instalado | `caminhos.jogo` | instalar o jogo |
| Ferramentas | Python 3.13 com `pillow` e `numpy`, Inno Setup 6, .NET SDK | instalar |
| Chave privada das extensões (só para assinar `.yakext`) | `%USERPROFILE%\.yakuza\chave_extensoes.key` | cópia de segurança de quem a criou; nunca vai para o git |
| Chave privada das atualizações (só para assinar os pacotes de atualização) | `%USERPROFILE%\.yakuza\chave_atualizacoes.key` | cópia de segurança de quem a criou; nunca vai para o git |
| Receitas extras e marcas proibidas (opcional) | pasta local `extras\` | sem ela, a montagem gera só a edição pública |

Para outras pastas do jogo, `local\local.json` com
`{"caminhos": {"elements_oficial": "D:\\Jogos\\The Classic PW 1.2.6"}}`.

Todo o resto vem no clone, inclusive o pacote de dados da base (`entradas\base\dados`): a montagem recria a base em
`saida\base\` a partir dele e da instalação do servidor. Se o servidor tiver mudado, a montagem segue o servidor e avisa
quais entradas da base mudaram (`python -m codigo.tema.tema_yakuza base conferir`). A montagem para e diz qual entrada falta e onde
colocá-la.

`python ferramentas\backup_entradas.py criar` guarda num zip (fora desta pasta) o que não está no git.

## Como montar

Os comandos rodam da raiz do repositório. Uma vez, crie o ambiente da montagem:

```bat
python -m venv .venv-montagem
.venv-montagem\Scripts\python -m pip install --require-hashes -r ferramentas\requirements-montagem.txt
git config core.hooksPath .githooks
```

Depois, para cada versão:

```bat
.venv-montagem\Scripts\python -m codigo.tema.tema_yakuza empacotar --origem "<instalação original do servidor>"
.venv-montagem\Scripts\python -m codigo.tema.tema_yakuza publicar vX.Y.Z
.venv-montagem\Scripts\python -m codigo.instalador.montar --edicao publica --versao vX.Y.Z
```

A montagem gera, em `saida\instalador\vX.Y.Z\release\`, o `.exe`, os pacotes da atualização automática (manifesto
assinado e 4 partes) e os arquivos avulsos (`interfaces.pck`, `surfaces.pck` e, opcionais, `gfx.pck` e `trees.pck`), prontos para a release do GitHub. Toda
mudança que o jogador recebe sem escolher nada entra na montagem do tema (`codigo\tema`), nunca só no instalador: a
montagem para se o instalador com o visual padrão não deixar o jogo igual aos avulsos.

Após a revisão do instalador, registre o link com `python -m codigo.site.pagina pacote` e `registrar-release`. O site
sai com `python -m codigo.site.pagina tudo` e é publicado no repositório `interface-yakuza.github.io` com
`python -m codigo.site.pagina site-github`.

Testes, também da raiz: `.venv-montagem\Scripts\python -m testes.tema.testar_mapas` (e os demais em `testes\`).
