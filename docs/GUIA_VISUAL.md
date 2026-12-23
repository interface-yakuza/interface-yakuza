# Interface Yakuza

## Direção de arte

As três imagens são estudos. Os botões, a tipografia, a posição dos campos e as receitas ilustradas não representam uma captura do cliente.

| Estudo | Aplicação sugerida |
| --- | --- |
| [Clã](arte/opcoes/yakuza/cla.png) | Preferência para o login. Preservar os seis personagens de [cla.png](arte/aprovada/cla.png), o contraste de tinta branca e os pequenos detalhes escarlates. |
| [Dragão](arte/opcoes/yakuza/dragao.png) | Alternativa para a abertura. Reservar a pincelada para o logotipo ou o fundo de uma faixa ampla. |
| [Oni](arte/opcoes/yakuza/oni.png) | Referência para cantos, linhas duplas e ondas discretas. A máscara fica apenas no estudo. |

Para a família Clã, usar superfícies quase pretas (`#0B0B0E`), texto claro (`#F6F3F0`), borda discreta (`#641414`), faixa em vinho (`#550F16`) e pequenos reflexos rubi (`#D52130`). São referências de direção de arte. A textura, o alfa e a iluminação do jogo afetam a cor percebida. Evitar vermelho brilhante em grandes superfícies ou atrás de texto. Manter raridades, estados de combate e indicadores de sistema reconhecíveis.

No login, a ilustração fica acima do formulário, em camada própria. Nas janelas de jogo, deixar personagens fora da grade de itens, do texto e dos alvos de clique. Conferir primeiro as artes em `arte/aprovada`, incluindo `personagem.png`, `inventario.png`, `habilidades.png`, `equipe_fundo.png` e as 18 telas de carregamento. O campo `arte_de` de um slot permite reaproveitar outra arte. O estudo inteiro nunca deve virar o fundo de um menu. Um título desenhado na imagem vai se somar ao texto do cliente.

## Onde alterar

| Elemento | Fonte de edição | Como evitar regressões |
| --- | --- | --- |
| Botão comum | `tema.json → personalizacoes.botao_padrao` e `transplante.botoes_padrao` | Conferir normal, pressionado e sob o mouse. Não substituir ícones de canal, abas ou seleção. |
| Vermelho de botão, faixa e fechar | `tema.json → acentos_menus` e `acentos_menus.PECAS` | Cada trio multiplica vermelho, verde e azul, nessa ordem. Use [1, 1, 1] para neutralizar um grupo. Só o vermelho preexistente é reforçado. Se mudar o caminho da arte, atualizar a lista de peças. |
| Moldura e faixa comuns | `personalizacoes.imagens_do_estilo`, `moldura_imagem` e `imagens_controles` | Preservar cantos, dimensões, alfa e área central extensível. Ao substituir a faixa, atualizar também `titulos.FAIXAS` e `titulos.FAIXA`. |
| Texturas recoloridas do servidor | `cores_cla.alvo`, `pecas`, `aprovadas` | Rodar `python -m codigo.tema.tema_yakuza cores prancha`. Revisar os originais, os grupos e as exceções antes de aprovar novas impressões digitais. A prancha precede os acentos finais. |
| Descrições e confirmação | `texturas_derivadas` para `dica_vermelha.dds`, [modelos dos botões](PROMPT.md) | Não redimensionar a textura nem tornar o centro opaco. Os dois modelos de confirmação do jogo compartilham essa borda. |
| Login e seleção | `personalizacoes.janelas` para `login`, `loginpage`, `loginserverlist`, `select`, `manage` e `manage2` | Preservar nomes, comandos, campos e máscaras. Testar a menor resolução antes de ampliar o painel. |
| Ajuste por janela | `personalizacoes.janelas[].ajustes` | Preferir `ajustar_controles` e `texto_controles`. Conservar a ordem de desenho e evitar duas versões da mesma ação. |

## Por que apareciam dois títulos

A fusão preserva controles do servidor. Quando o desenho antigo usa outro nome para o mesmo título, os dois podem sobreviver. Na camada 2, `titulos.aplicar` roda depois da fusão e das cores. A regra procura uma faixa conhecida e um único rótulo, reserva margens iguais e aplica `Align=1`. As demais molduras listadas em `OUTRAS_MOLDURAS` preservam a altura original do título. O texto é branco e o ajuste de fonte para rótulos compridos é uma estimativa.

1. Para um novo par confirmado, registrar em `DUPLAS` o nome da janela sem extensão, o controle que fica e o que sai da tela. Não esconder um valor dinâmico ou o nome de uma aba por ter o mesmo texto. Quando o controle extra vem só do desenho antigo, considerar `ignorar_no_desenho` antes da fusão.
2. Para nova faixa sem letras gravadas, verificar o caminho no XML montado, incluir o caminho minúsculo em `FAIXAS` e testar com uma janela estreita e uma larga. Para uma exceção, limitar a regra pelo nome da janela.
3. Janelas em `APROVADAS`, entradas sem `area` e painéis `tc126_*` mantêm o layout. As texturas compartilhadas ainda afetam a aparência. Ao aprovar um layout, proteger o resultado em sua própria receita antes de desativar a correção automática.
4. Verificar `saida/tema/titulos.json`. Um arquivo em `revisar` requer inspeção antes de ocultar algo. A ausência de título estático é normal em componentes preenchidos pelo cliente.

## Conferência de uma mudança

Executar em `tema_yakuza` com o Python do ambiente de montagem. Trabalhar sempre a partir dos pacotes oficiais. Uma segunda recoloração sobre um pacote já alterado acumula os ganhos.

```powershell
$env:PYTHONIOENCODING = "utf-8"
$origem = "C:\The Classic Games - Default\The Classic PW 1.2.6"
python -m codigo.tema.tema_yakuza empacotar --origem $origem
python -m codigo.tema.tema_yakuza verificar --origem $origem
python -m codigo.tema.mapa.mapa_visual
python -m unittest testar_janelas testar_titulos testar_ajustes_paineis testar_prompt testar_acentos_menus
python -m testes.tema.testar_transplante
python -m testes.tema.testar_cores_cla
```

`mapa_visual.py` compara a saída com a origem configurada em `elements_oficial`. No diretório `saida/tema/mapa_visual`, filtrar `janelas.csv` pelo XML para saber se mudou por layout, textura ou ambos. Em `texturas.csv`, filtrar o caminho da arte para localizar as janelas e os estados que a usam. Uma referência ausente no pacote pode ser um recurso externo ou inativo. Conferir o cliente antes de substituí-la. Os dois inventários cobrem referências diretas nos diálogos, incluindo variantes e controles ocultos.

As prévias mostram servidor, desenho antigo e montagem. O renderizador simplifica fontes e alinhamento e não simula o cursor. Com o cliente de teste fechado, instalar somente em `- Interface`. Conferir um título longo, uma janela pequena, abas com nomes compridos, o cursor sobre Yes e No, a descrição de uma habilidade e a tela de entrada. Comparar a menor resolução usada e uma resolução ampla. Guardar prints sem dados da conta.
