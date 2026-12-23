# Referência: arcos disponíveis para skins (`skins_armas.json`)

Levantamento de 03/11/2026 sobre o `elements.data` do servidor (28/10) e os pacotes `models.pck`/`configs.pck`.
Use o **ID** como `"origem"` na receita. "Moda" = arma de moda (Ilusão): no chão aparece o saco genérico de moda.

**Critério:** não dá para medir beleza; a lista é ordenada pelo número de efeitos `.gfx` do `.ecm` (brilho, fogo,
fumaça, partículas) e depois pelo grau (`品`) do modelo. A contagem inclui ~3 efeitos de "item no chão" que quase
todos têm: serve para comparar, não como número absoluto. Confira sempre no visualizador e no jogo.

## Testados na ★Supernova (14887)

| ID | Arco | Resultado |
|---|---|---|
| 50169 | ★★★Caçador de Estrelas | funcionou |
| 16087 | ★Divisor das Águas | funcionou; simples (só 6 efeitos, quase todos de chão) |
| 36525 | ★★★Fluxo de Poeira Estelar | funcionou |
| **60915** | **Startdust Crusaders (moda)** | **escolhido** |

## Destaques

| ID | Arco | Efeitos | Observação |
|---|---|---|---|
| 36525 | ★★★Fluxo de Poeira Estelar | 39 | o que tem mais efeitos; brilho girando e fogo roxo |
| 60915 | Startdust Crusaders (moda) | 39 | o mesmo modelo, com efeito `28品弓.gfx` |
| 60472 / 60474 | Arco Negro / Vermelho da Fênix (moda) | 36 | variações preta e vermelha com fogo |
| 60592 | Arco do Dragão de Gelo (moda) | 34 | grau 20, efeito de "cuspir fogo" |
| 61710 | Arco do Comensal da Morte (moda) | 31 | grau 27, efeitos de caveira e sangue |
| 56360 | ARMA – TOP CLASSE SEASON 12 (moda) | 31 | modelo exclusivo (`darkpack`) |
| 25664 | ★★Fúria do Dragão | 25 | grau 18: fumaça, fogo roxo, "olhos" e flash |
| 62392 | Arco: Andrômeda (moda) | 20 | o da Alma Estilhaçada |
| 49830 | ★★★Caçador Penado | 16 | 5ª fase da linha do Caçador de Estrelas (que é a 3ª) |
| 31710 | ★★Estripador do Arco-íris | 15 | grau 17, fogo e brilho no braço do arco |

Atenção: **61712 Arco YinYang** (37 efeitos) usa o modelo `倭奴铳`, que é uma arma de fogo, não um arco.

## Lista completa (104 modelos de arco)

| Efeitos | Grau | Tipo | Itens (ID nome) | Modelo |
|---|---|---|---|---|
| 39 | 16 | arma | 36525 ★★★Fluxo de Poeira Estelar; 45906 ★★★Fluxo de Poeira Estelar | `models\weapons\人物\弓弩\弓\16品弓\16品弓_升级.ecm` |
| 39 | 16 | moda | 60915 Startdust Crusaders ♂; 60916 Startdust Crusaders ♀ | `configs\jadearmas\custom\ranged\prismatic-stardust\16品弓_升级.ecm` |
| 37 | - | moda | 55240 Arco Yin Yang (M); 55241 Arco Yin Yang (F); 61712 Arco YinYang (+1) | `configs\weapons\custom\illusion\yinyangbow\倭奴铳.ecm` |
| 36 | 16 | arma | 20363 ★★Destruidor de Sois; 32118 ★★★GM – Fluxo de Poeira Estelar; 32144 ★★★GM – Fluxo de Poeira Estelar (+6) | `models\weapons\人物\弓弩\弓\16品弓\16品弓.ecm` |
| 36 | - | moda | 60472 Arco Negro da Fênix  (Masculino); 60473 Arco Negro da Fênix  (Feminino) | `configs\armas\arcov2\60级弓03.ecm` |
| 36 | - | moda | 60474 Arco Vermelho da Fênix (Masculin; 60475 Arco Vermelho da Fênix (Feminino | `configs\armas\arcov3\60级弓03.ecm` |
| 34 | 20 | moda | 60592 Arco doDragão de Gelo (Masculino; 60593 Arco doDragão de Gelo (Feminino) | `configs\z2015\arcos\bow_dragon\20品弓z.ecm` |
| 31 | 27 | moda | 61710 Arco do Comensal da Morte; 61711 Arco do Comensal da Morte | `configs\weapons\custom\illusion\deatheaterbow\27品弓.ecm` |
| 31 | - | moda | 56360 ARMA - TOP CLASSE SEASON 12; 56366 ARMA - TOP CLASSE SEASON 12 | `configs\jadearmas\darkpack\bow.ecm` |
| 25 | 18 | arma | 25394 ; 25664 ★★Fúria do Dragão; 25967 ★★Fúria do Dragão Reencarnado (+2) | `models\weapons\人物\弓弩\弓\18品弓\18品弓.ecm` |
| 20 | 17 | moda | 54210 Arco do Universo (M); 54211 Arco do Universo (F); 61720 Arco do Universo (+3) | `configs\weapons\custom\illusion\galaxybow\17品弓_紫新.ecm` |
| 17 | - | moda | 60856 SEM USO; 60857 SEM USO | `configs\jadearmas\redpack\bow.ecm` |
| 16 | 17 | arma | 49830 ★★★Caçador Penado; 49831 ★★★Caçador da Primavera Celeste; 50171 ★★★Caçador Penado (+4) | `models\weapons\人物\弓弩\弓\新17品弓\新17品弓5档.ecm` |
| 15 | 17 | arma | 50169 ★★★Caçador de Estrelas | `models\weapons\人物\弓弩\弓\新17品弓\新17品弓3档.ecm` |
| 15 | 17 | arma | 50170 ★★★Caçador Agudo | `models\weapons\人物\弓弩\弓\新17品弓\新17品弓4档.ecm` |
| 15 | 17 | arma | 31710 ★★Estripador do Arco-íris; 60541 Estripador do Arco-íris (M); 60542 Estripador do Arco-íris (F) | `models\weapons\人物\弓弩\弓\17品弓\17品弓_紫新.ecm` |
| 15 | 17 | moda | 61706 Arco da Águia Branca; 61707 Arco da Águia Branca; 62735 TOP Classe: EA (+1) | `configs\weapons\custom\illusion\airbornbow\17品弓_紫新.ecm` |
| 15 | 17 | moda | 60899 Nascimento do Ar ♂; 60900 Nascimento do Ar ♀ | `configs\jadearmas\custom\illusion\airbornbow\17品弓_紫新.ecm` |
| 13 | 17 | arma | 25198 ★★★Retorno de Fênix; 25665 ★★Imperador de Jade; 25968 ★★Imperador de Jade Reencarnado (+2) | `models\weapons\人物\弓弩\弓\17品弓\17品弓.ecm` |
| 11 | 17 | arma | 50168 ★★Caçador Veloz | `models\weapons\人物\弓弩\弓\新17品弓\新17品弓2档.ecm` |
| 11 | 17 | moda | 61724 Arco Solar; 61725 Arco Solar; 62396 Arco: Athena (+1) | `configs\weapons\custom\illusion\flamebow\17品弓_紫新.ecm` |
| 11 | 17 | moda | 61726 Arco Arcade; 61727 Arco Arcade | `configs\weapons\custom\illusion\arcadebow\17品弓_紫新.ecm` |
| 11 | 17 | moda | 60886 Magician - Estilingue ♂; 60887 Magician - Estilingue ♀ | `configs\jadearmas\magica\magicalslingshot\17品弹弓.ecm` |
| 10 | 17 | moda | 61708 Arco das Trevas; 61709 Arco das Trevas | `configs\weapons\custom\illusion\darknessbow\17品弓_紫新.ecm` |
| 9 | 15 | arma | 20369 ★Tiro Defletado; 62354 ★Tiro Defletado; 62372 ★Tiro Defletado | `models\weapons\人物\弓弩\15品弓\15品弓黄.ecm` |
| 9 | 15 | arma | 20368 ☆☆☆Tiro Invisível | `models\weapons\人物\弓弩\15品弓\15品弓紫.ecm` |
| 9 | - | moda | 51200 Arco de Camarão (M); 51275 Arco de Camarão (F); 57929 Arco de Camarão (M) (+1) | `models\weapons\人物\时装武器\通用\2015大虾弓\2015大虾弓.ecm` |
| 8 | 15 | arma | 20366 ☆☆Tiro Invisível | `models\weapons\人物\弓弩\15品弓\15品弓.ecm` |
| 8 | - | arma | 8297 ★Arco dos Espíritos Lunares | `models\weapons\人物\弓弩\弓\铁胎弓\月影弓.ecm` |
| 8 | - | arma | 4619 ☆☆☆Arco de Ferro | `models\weapons\人物\弓弩\弓\铁胎弓\铁胎弓极品.ecm` |
| 7 | 16 | moda | 61728 Estilingue Arcade; 61729 Estilingue Arcade | `configs\weapons\custom\illusion\arcadeslingshot\16品弓_升级.ecm` |
| 7 | - | moda | 62355 ★Névoa das Nuvens; 62373 ★Névoa das Nuvens | `models\weapons\人物\弓弩\火枪\炎魂铳\炎魂铳黄.ecm` |
| 6 | 27 | moda | 60872 Magician - Arco ♂; 60873 Magician - Arco ♀ | `configs\jadearmas\magica\magicalbow\27品弓.ecm` |
| 6 | - | arma | 16087 ★Divisor das Águas; 38660 ★Arco Longo do Mestre | `models\weapons\人物\弓弩\弓\龙现之弓\龙现之弓_成长.ecm` |
| 6 | - | arma | 4618 ☆☆☆Arco da Fênix | `models\weapons\人物\弓弩\弓\雀画弓\雀画弓极品.ecm` |
| 6 | - | arma | 5577 ☆☆☆Mie Ying | `models\weapons\人物\弓弩\弓\唳天之弓\唳天之弓极品.ecm` |
| 6 | - | arma | 5578 ☆☆☆Perseguidor da Luz | `models\weapons\人物\弓弩\弓\回天之弓\回天之弓极品.ecm` |
| 5 | 17 | arma | 50167 ★★Espírito Arrasador | `models\weapons\人物\弓弩\弓\新17品弓\新17品弓1档.ecm` |
| 5 | - | arma | 8438 ★★Melancolia Profunda; 16088 ★Onda Celestial Chu; 16329 Onda Celestial Chu (+5) | `models\weapons\人物\弓弩\弓\相思入骨\相思入骨.ecm` |
| 5 | - | arma | 8300 ★Tristeza de Tai Yi; 30233 ★Arco de Guerra Abissal | `models\weapons\人物\弓弩\弓\龙现之弓\太乙破阕弓.ecm` |
| 5 | - | arma | 5573 ☆☆☆Arco Atirador do Sol | `models\weapons\人物\弓弩\弓\龙现之弓\龙现之弓极品.ecm` |
| 5 | - | arma | 5574 ☆☆☆Arco do Chifre da Aguia | `models\weapons\人物\弓弩\弓\灭影之弓\灭影之弓极品.ecm` |
| 4 | 19 | arma | 23873 Arco Grade 17; 28511 ★★Atirador Nebuloso; 32985 ★★★Atirador Nebuloso (+3) | `models\weapons\人物\弓弩\弓\19品弓\19品弓.ecm` |
| 4 | 17 | moda | 61722 Arco Celeste Corrompido; 61723 Arco Celeste Corrompido; 62394 Arco: Cronos (+1) | `configs\weapons\custom\illusion\beautifullydemonicbow\17品弓_紫新.ecm` |
| 4 | - | arma | 224 ☆Arco do Abutre Púrpura; 4805 ☆☆Arco do Abutre Púrpura; 12507 ☆☆Arco Longo do Deus Lunar (+3) | `models\weapons\人物\弓弩\弓\羽魂之弓\羽魂之弓.ecm` |
| 4 | - | arma | 4621 ☆☆☆Arco do Abutre Púrpura; 35425 ★Arco Divino; 40243 ★Arco do Refluxo | `models\weapons\人物\弓弩\弓\羽魂之弓\羽魂之弓极品.ecm` |
| 4 | - | arma | 4622 ☆☆☆Arco das Asas de Prata; 45243 ★Pluma de Arista | `models\weapons\人物\弓弩\弓\银翼之弓\银翼之弓极品.ecm` |
| 4 | - | arma | 5569 ☆Mie Ying; 5584 ☆☆Mie Ying; 9200  (+2) | `models\weapons\人物\弓弩\弓\唳天之弓\唳天之弓.ecm` |
| 4 | - | arma | 8298 ★Arco de Perfurar Nuvens; 10146 ★Perseguidor do Sol | `models\weapons\人物\弓弩\弓\银翼之弓\穿云弓.ecm` |
| 4 | - | arma | 8299 ★Arco da Artilharia Celestial; 10147 ★Sombra Maligna; 14894 ★Chifre Destruidora da Alma | `models\weapons\人物\弓弩\弓\凤翔之弓\神武镇天弓.ecm` |
| 4 | - | arma | 9342 ★Arco do Corcel Branco | `models\weapons\人物\弓弩\弓\墨雨之弓\黄金弓12.ecm` |
| 4 | - | arma | 14893 ★Arco Unicórnio | `models\weapons\人物\弓弩\弓\凤翔之弓\凤翔之弓成长.ecm` |
| 4 | - | arma | 14895 ★Arco Dragão; 16085 ★Enma; 60212 ★Arco Dragão (+1) | `models\weapons\人物\弓弩\弓\灭影之弓\灭影之弓成长.ecm` |
| 4 | - | moda | 60215 ★Funda do Brilho Explosivo | `models\weapons\人物\弓弩\火枪\炎灭铳\炎灭铳.ecm` |
| 4 | - | arma | 4616 ☆☆☆Arco de Bambu | `models\weapons\人物\弓弩\弓\短弓\短弓极品.ecm` |
| 4 | - | arma | 4617 ☆☆☆Arco de Perfurar o Sol | `models\weapons\人物\弓弩\弓\长弓\长弓极品.ecm` |
| 4 | - | arma | 4620 ☆☆☆Arco do Relâmpago-Corrente | `models\weapons\人物\弓弩\弓\鹰击之弓\鹰击之弓极品.ecm` |
| 4 | - | arma | 4623 ☆☆☆Arco do Rasante da Aguia | `models\weapons\人物\弓弩\弓\逐光之弓\逐光之弓极品.ecm` |
| 4 | - | arma | 5565 ☆Arco Atirador do Sol; 5580 ☆☆Arco Atirador do Sol.; 8722  (+1) | `models\weapons\人物\弓弩\弓\龙现之弓\龙现之弓.ecm` |
| 4 | - | arma | 5566 ☆Arco do Chifre da Aguia; 5581 ☆☆Arco do Chifre da Águia.; 8821  (+1) | `models\weapons\人物\弓弩\弓\灭影之弓\灭影之弓.ecm` |
| 4 | - | arma | 5570 ☆Perseguidor da Luz; 5585 ☆☆Perseguidor da Luz | `models\weapons\人物\弓弩\弓\回天之弓\回天之弓.ecm` |
| 4 | - | arma | 5572 ☆☆☆Arco Crescente | `models\weapons\人物\弓弩\弓\凤翔之弓\凤翔之弓极品.ecm` |
| 4 | - | arma | 5575 ☆☆☆Presença de Dragão | `models\weapons\人物\弓弩\弓\墨雨之弓\墨雨之弓极品.ecm` |
| 4 | - | arma | 5576 ☆☆☆Yu Hun | `models\weapons\人物\弓弩\弓\飘渺之弓\飘渺之弓极品.ecm` |
| 4 | - | moda | 38917 Arco Longo de Wildwood (M); 38923 Arco Longo de Wildwood (F); 62188 [EA] Arco Wildwood (M) (+1) | `models\weapons\人物\时装武器\通用\2013粉花弓\2013粉花弓.ecm` |
| 4 | - | moda | 39619 A Fênix e a Árvore (Masculino); 39656 A Fênix e a Árvore (Feminino); 42420 Amor a Primeira Vista (M) (+1) | `models\weapons\人物\时装武器\通用\2013情人节弓\2013情人节弓.ecm` |
| 4 | - | moda | 48196 Gelo Perfurante ♂; 48197 Gelo Perfurante ♀ | `models\weapons\人物\时装武器\通用\2015雪花弓\2015雪花弓.ecm` |
| 3 | - | arma | 214 ☆Arco de Perfurar o Sol; 4801 ☆☆Arco de Perfurar o Sol; 12836 ☆Arco da Serpente de Prata (+1) | `models\weapons\人物\弓弩\弓\长弓\长弓.ecm` |
| 3 | - | arma | 215 ☆Arco da Fênix; 4802 ☆☆Arco da Fênix; 6666  (+4) | `models\weapons\人物\弓弩\弓\雀画弓\雀画弓.ecm` |
| 3 | - | arma | 220 ☆Arco de Ferro; 4803 ☆☆Arco de Ferro.; 6670  (+1) | `models\weapons\人物\弓弩\弓\铁胎弓\铁胎弓.ecm` |
| 3 | - | arma | 223 ☆Arco do Relâmpago-Corrente; 4804 ☆☆Arco do Relâmpago-Corrente; 36120 ★Arco Real | `models\weapons\人物\弓弩\弓\鹰击之弓\鹰击之弓.ecm` |
| 3 | - | arma | 1995 ☆Arco das Asas de Prata; 4354 ★Arco do Dragão Celeste; 4806 ☆☆Arco das Asas de Prata (+2) | `models\weapons\人物\弓弩\弓\银翼之弓\银翼之弓.ecm` |
| 3 | - | arma | 212 ☆Arco de Bambu; 4800 ☆☆Arco de Bambu; 6661  (+3) | `models\weapons\人物\弓弩\弓\短弓\短弓.ecm` |
| 3 | - | arma | 1997 ☆Arco do Rasante da Águia; 4807 ☆☆Arco do Rasante da Aguia; 12327  | `models\weapons\人物\弓弩\弓\逐光之弓\逐光之弓.ecm` |
| 3 | - | arma | 2250 Arco de Madeira | `models\weapons\人物\弓弩\弓\木弓\木弓.ecm` |
| 3 | - | arma | 5564 ☆Arco Crescente; 5579 ☆☆Arco Crescente. | `models\weapons\人物\弓弩\弓\凤翔之弓\凤翔之弓.ecm` |
| 3 | - | arma | 12905 ☆Arco do Relâmpago-Corrente | `models\weapons\人物\弓弩\弓\鹰击之弓\鹰击之弓灰.ecm` |
| 3 | - | arma | 12923 ☆Arco do Abutre Púrpura | `models\weapons\人物\弓弩\弓\羽魂之弓\羽魂之弓灰.ecm` |
| 3 | - | arma | 12941 ☆Arco das Asas de Prata | `models\weapons\人物\弓弩\弓\银翼之弓\银翼之弓灰.ecm` |
| 3 | - | arma | 13702 Fazedor de Bolas de Neve | `models\weapons\人物\弓弩\火枪\短火枪\短火枪.ecm` |
| 2 | 17 | moda | 62390 Arco: GoGo Boy; 62391 Arco: GoGo Boy | `configs\weapons\custom\illusion\rosebow\17品弓_紫新.ecm` |
| 2 | 17 | moda | 60905 Arco das Rosas ♂; 60906 Arco das Rosas ♀ | `configs\jadearmas\custom\illusion\rosebow\17品弓_紫新.ecm` |
| 2 | 17 | moda | 60909 Estilingue das Rosas ♂; 60910 Estilingue das Rosas ♀ | `configs\jadearmas\custom\illusion\roseslingshot\17品弓_紫新.ecm` |
| 2 | - | arma | 5567 ☆Presença de Dragão; 5582 ☆☆Presença de Dragão; 9194  (+8) | `models\weapons\人物\弓弩\弓\墨雨之弓\墨雨之弓.ecm` |
| 2 | - | arma | 5568 ☆Yu Hun; 5583 ☆☆Yu Hun; 14896 ★Arco do Dragão Sem Nome (+3) | `models\weapons\人物\弓弩\弓\飘渺之弓\飘渺之弓.ecm` |
| 2 | - | moda | 57890 Arco de Pan Gu (M); 57891 Arco de Pan Gu (F) | `models\weapons\人物\时装武器\2017\2017射日弓\2017射日弓.ecm` |
| 2 | - | moda | 51530 Arco Longo Escarlate (M); 51531 Arco Longo Escarlate (F) | `models\weapons\人物\时装武器\通用\2016荷花弓\2016荷花弓.ecm` |
| 1 | 29 | arma | 45500 ★★★Arco do Caçador de Demônios | `models\weapons\人物\弓弩\弓\29品弓\29品弓.ecm` |
| 1 | 29 | moda | 60259 Arco Demoníaco III (M); 60260 Arco Demoníaco III (F) | `models\weapons\弓弩\弓\29品弓\29品弓.ecm` |
| 1 | 28 | arma | 42043 ★Legacy Frostgrass Long Bow | `models\weapons\人物\弓弩\弓\28品弓\28品弓.ecm` |
| 1 | 27 | arma | 45806 ★★★Penumbra: Chuva de Flechas; 37856 N/A测试弓 | `models\weapons\人物\弓弩\弓\27品弓\27品弓.ecm` |
| 1 | 26 | arma | 11214 CLOSED BETA | `models\weapons\人物\弓弩\弓\26品弓\26品弓.ecm` |
| 1 | 25 | arma | 33693 N/A25品弓_2011资料片资源未使用_图标待补; 34787 ★★★Domo Celeste | `models\weapons\人物\弓弩\弓\25品弓\25品弓.ecm` |
| 1 | 24 | arma | 33692 N/A24品弓_2011资料片资源未使用_图标待补; 45259 ★Asa de Morcego Agourento | `models\weapons\人物\弓弩\弓\24品弓\24品弓.ecm` |
| 1 | 23 | arma | 33535 ★★Atirador Seráfico: Céu; 54660 ☆Atirador Seráfico: Céu; 54667 ★Atirador Seráfico: Céu (+1) | `models\weapons\人物\弓弩\弓\23品弓\23品弓.ecm` |
| 1 | 22 | moda | 37861 N/A0测试_枪 | `models\weapons\人物\弓弩\弹弓\22品弹弓\22品弹弓.ecm` |
| 1 | 20 | arma | 32263 ★★Caçador de Demônios | `models\weapons\人物\弓弩\弓\20品弓\20品弓.ecm` |
| 1 | 20 | arma | 35369 ★★Observador; 40032 ★★Alívio Mortal | `models\weapons\人物\弓弩\弓\20品弓\20品弓_pk.ecm` |
| 1 | - | moda | 46951 Melodia da Natureza (M); 46952 Melodia da Natureza (F) | `models\weapons\人物\时装武器\通用\2014花弓\2014花弓.ecm` |
| 1 | - | moda | 47661 Arco de Ovelha (M); 47662 Arco de Ovelha (F); 55552 Arco de Ovelha (M) (+1) | `models\weapons\人物\时装武器\通用\2015羊弓\2015羊弓.ecm` |
| 1 | - | moda | 56425 Arco do Deus Evil (M); 56426 Arco do Deus Evil (F); 60319 Arco do Deus Evil (M) (+1) | `models\weapons\人物\时装武器\2017\2017红白弓\2017红白弓.ecm` |
| 1 | - | moda | 56475 Arco da Flor Perfurante♂; 56476 Arco da Flor Perfurante♀; 60341 Arco da Flor Perfurante (M) (+1) | `models\weapons\人物\时装武器\2017\2017台花弓\2017台花弓.ecm` |
| 1 | - | moda | 60998 Arco da Noite (M); 60999 Arco da Noite (F) | `configs\jade\2017\2017生化武器弓箭\2017生化武器弓箭.ecm` |
| 1 | - | moda | 51177 Arco Longo de Jade (M); 51178 Arco Longo de Jade (F) | `models\weapons\人物\时装武器\通用\2015如意弓\2015如意弓.ecm` |
