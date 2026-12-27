# Dirige o Configurador (pacote montado) em uma pasta temporária com cópias dos pacotes do servidor: conferir, instalar, mudar opções, reparar e desfazer.
# O estado também é temporário; nenhuma instalação do usuário é tocada. Feche o Configurador antes.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms
# Esc enviado só à janela do teste (PostMessage), sem depender do foco nem do teclado de quem usa o PC
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class Tecla {
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
    public static void Esc(IntPtr janela) {
        PostMessage(janela, 0x0100, (IntPtr)0x1B, (IntPtr)0x00010001);
        PostMessage(janela, 0x0101, (IntPtr)0x1B, unchecked((IntPtr)(int)0xC0010001));
        System.Threading.Thread.Sleep(300);
    }
}
"@
$A = [System.Windows.Automation.AutomationElement]
$base = Join-Path $env:TEMP ('yakuza_jogo_' + [guid]::NewGuid().ToString('N'))
$prova = Join-Path $base 'The Classic PW 1.2.6'
$srv = 'C:\The Classic Games - Default\The Classic PW 1.2.6'
New-Item -ItemType Directory "$prova\data", "$prova\userdata" | Out-Null
'surfaces.pck', 'interfaces.pck', 'gfx.pck', 'trees.pck', 'shaders.pck', 'ElementClient.exe', 'data\elements.data' |
    ForEach-Object { Copy-Item "$srv\$_" "$prova\$_" }
"[Video]`r`nRenderWid = 1366`r`nRenderHei = 768`r`nFullScreen = 0`r`nScaleUI = 0`r`n" | Set-Content -NoNewline "$prova\userdata\SystemSettings.ini"
# um Yokebone de verdade (Mago feminino) para a aba Yokebones
New-Item -ItemType Directory "$prova\userdata\character\customize\11" | Out-Null
Copy-Item "$srv\userdata\character\customize\11\yokerosa.ini" "$prova\userdata\character\customize\11\rosa.ini"
$estado = Join-Path $env:TEMP ('yakuza_tela_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $estado | Out-Null
$env:YAKUZA_ESTADO = $estado
[IO.File]::WriteAllText((Join-Path $estado 'configurador.json'), '{"avisar_versao": false}')  # o teste não acessa a internet
$exe = if ($env:YAKUZA_EXE_TELA) { $env:YAKUZA_EXE_TELA } else { Join-Path $PSScriptRoot '..\..\saida\instalador\pacote\ConfiguradorYakuza.exe' }  # outro pacote montado
$antes = (Get-FileHash "$prova\surfaces.pck").Hash
$outros = (Get-FileHash "$prova\shaders.pck", "$prova\data\elements.data").Hash -join ' '
$p = Start-Process $exe -PassThru
$script:falhas = 0
function Conferir($cond, $msg) { if ($cond) { "  ok    $msg" } else { "  FALHA $msg"; $script:falhas++ } }
function Esperar($bloco, $seg = 60) {
    $fim = (Get-Date).AddSeconds($seg)
    while ((Get-Date) -lt $fim) { $r = & $bloco; if ($r) { return $r }; Start-Sleep -Milliseconds 200 }
    return $null
}
function Achar($id) {
    $c = New-Object System.Windows.Automation.PropertyCondition($A::AutomationIdProperty, $id)
    $e = $script:jan.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $c)
    if ($e -and -not $e.Current.IsOffscreen) { return $e }
    return $null
}
# nas opcoes, o item pode estar fora da parte visivel da rolagem
function AcharNaRolagem($id) {
    $c = New-Object System.Windows.Automation.PropertyCondition($A::AutomationIdProperty, $id)
    return $script:jan.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $c)
}
function Clicar($id) {
    $e = Esperar { $x = Achar $id; if ($x -and $x.Current.IsEnabled) { $x } } 60
    if (-not $e) { throw "botao $id nao ficou disponivel" }
    $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function Selecionar($id) { (AcharNaRolagem $id).GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select() }
function Alternar($id) { if (-not (AcharNaRolagem $id)) { throw "nao achei $id" }; (AcharNaRolagem $id).GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle() }
function ClicarNaRolagem($id) {
    $e = Esperar { $x = AcharNaRolagem $id; if ($x -and $x.Current.IsEnabled) { $x } } 60
    if (-not $e) { throw "botao $id nao ficou disponivel" }
    $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function Texto($id) { $e = Achar $id; if ($e) { $e.Current.Name } else { '' } }
try {
    $script:jan = Esperar { $p.Refresh(); if ($p.MainWindowHandle -ne 0) { $A::FromHandle($p.MainWindowHandle) } } 20
    $tb = Esperar { Achar 'TxtPasta' } 30
    Conferir ($null -ne $tb) 'abre na tela da pasta'
    $vp = $tb.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
    $vp.SetValue('C:\Windows')
    Clicar 'BtnConferir'
    Start-Sleep 5
    $b = Achar 'BtnPastaContinuar'
    $lig = $b.Current.IsEnabled
    Conferir ($b -and $lig -eq $false) 'pasta errada nao deixa continuar'
    $vp.SetValue($base)
    Clicar 'BtnConferir'
    $c = Esperar { $b = Achar 'BtnPastaContinuar'; if ($b -and $b.Current.IsEnabled) { $b } } 60
    Conferir ($null -ne $c) 'aceita a pasta de cima (launcher) e libera o Continuar'
    if ($vp.Current.Value -ne $prova) { throw "pasta inesperada: $($vp.Current.Value)" }
    Clicar 'BtnPastaContinuar'
    # primeira instalação: as abas Interface, Efeitos e Skins como passos
    Conferir ($null -ne (Esperar { Achar 'RadCompacto' } 20) -and (Texto 'TxtPasso') -match 'Passo 1 de 3') 'instalação em passos: Interface'
    Conferir (-not (Achar 'AbaResumo').Current.IsEnabled -and -not (Achar 'AbaYokebones').Current.IsEnabled) 'Resumo e Yokebones desligados na instalação'
    $tes = Achar 'AbaTesouro'
    Conferir ($tes -and -not $tes.Current.IsEnabled -and $tes.Current.HelpText -match 'depois de instalar') 'Caça ao Tesouro aparece apagada na instalação'
    Conferir ((Achar 'RadOriginal').GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected) 'minimapa original por padrao'
    Conferir (-not (Achar 'fundo_habilidades_original')) 'sem fundo para a janela de habilidades atual'
    $vis = 'fundo_equipe_tinta', 'fundo_inventario_tinta', 'fundo_personagem_tinta', 'fundo_cla_tinta', 'grupo_dragao', 'status_yakuza', 'chi_original'
    Conferir (-not ($vis | Where-Object { -not (AcharNaRolagem $_).GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected })) 'fundos, grupo e HP/MP da v1.3.0 por padrao'
    Selecionar 'RadOriginal'
    Start-Sleep -Milliseconds 500
    $t0 = Texto 'TxtPrevia'
    Conferir ($t0 -match '%' -and $t0 -notmatch 'faixas') "original sem o aviso das faixas: $t0"
    Selecionar 'RadGrande'
    Start-Sleep -Milliseconds 500
    Conferir ((Texto 'TxtPrevia') -match 'faixas') 'grande com o aviso das faixas'
    Selecionar 'RadOriginal'
    Clicar 'BtnProximo'
    $null = Esperar { Achar 'RadAneis35' } 20
    Conferir ((Texto 'TxtPasso') -match 'Passo 2 de 3') 'passo 2: Efeitos'
    $cx = 'ChkTrees', 'ChkEfeitoatordoamento', 'ChkEfeitobolhas_sacerdote', 'ChkEfeitocatapulta'
    Conferir (-not ($cx | Where-Object { (AcharNaRolagem $_).GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Current.ToggleState -ne 'Off' })) 'efeitos e árvores desligados por padrao'
    Conferir ((AcharNaRolagem 'RadAneis0').GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected) 'nenhum anel por padrao'
    Conferir ($null -eq (AcharNaRolagem 'ChkEfeitovoo_coelho_2022')) 'sem o voo do coelho'
    Clicar 'BtnProximo'
    $null = Esperar { AcharNaRolagem 'ChkBesta14891' } 20
    $cx = 'ChkBesta14891', 'ChkBesta14887', 'ChkBesta14892'
    Conferir (-not ($cx | Where-Object { (AcharNaRolagem $_).GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Current.ToggleState -ne 'Off' })) 'skins desligadas por padrao'
    Conferir ((Texto 'BtnProximo') -eq 'Instalar') 'último passo: Instalar'
    Clicar 'BtnProximo'
    $t = Esperar { $x = Texto 'TxtResTitulo'; if ($x) { $x } } 120
    Conferir ($t -eq 'Interface instalada') "resultado: $t"
    Clicar 'BtnResVoltar'
    Conferir ($null -ne (Esperar { Achar 'BtnReparar' } 60)) 'painel no Resumo'
    # mudar pelas abas: tudo vai para a barra e é aplicado de uma vez
    Selecionar 'AbaInterface'
    $null = Esperar { Achar 'RadCompacto' } 20
    Conferir ((Achar 'RadOriginal').GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected) 'abas partem das opções atuais'
    Conferir ($null -eq (Achar 'BtnAplicar')) 'sem mudança, sem barra'
    # ampliar ao clicar: abre por cima da janela e fecha sem escolher nada
    ClicarNaRolagem 'Ampliar_fundo_inventario_sombra'
    Conferir ($null -ne (Esperar { Achar 'ImgAmpliada' } 5)) 'botão de ampliar da miniatura abre a imagem'
    [Tecla]::Esc($p.MainWindowHandle)
    $fechou = Esperar { if (-not (Achar 'ImgAmpliada')) { 1 } } 5
    Conferir ($null -ne $fechou) 'Esc fecha a imagem ampliada'
    if (-not $fechou) { Clicar 'BtnFecharAmpliada' }
    Conferir ($null -eq (Achar 'BtnAplicar') -and -not (AcharNaRolagem 'fundo_inventario_sombra').GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected) 'ampliar não escolhe nem marca mudança'
    ClicarNaRolagem 'BtnAmpliarPrevia'
    Conferir ($null -ne (Esperar { Achar 'ImgAmpliada' } 5)) 'a prévia do minimapa abre ampliada'
    Clicar 'BtnFecharAmpliada'
    Conferir ($null -ne (Esperar { if (-not (Achar 'ImgAmpliada')) { 1 } } 5)) 'clique fecha a imagem ampliada'
    Conferir ($null -eq (Achar 'BtnAplicar')) 'e nada fica pendente'
    Selecionar 'RadCompacto'
    Selecionar 'fundo_inventario_sombra'
    Selecionar 'grupo_katanas'
    Selecionar 'chi_sakura'
    Selecionar 'AbaEfeitos'
    $null = Esperar { Achar 'RadAneis2' } 20
    Alternar 'ChkTrees'
    Selecionar 'RadAneis2'
    Conferir ((AcharNaRolagem 'TxtAneis').Current.Name -match '30 m.*35 m') 'texto dos dois aneis'
    Alternar 'ChkEfeitocatapulta'
    Selecionar 'AbaSkins'
    $null = Esperar { AcharNaRolagem 'ChkBesta14887' } 20
    Alternar 'ChkBesta14887'
    $m = Texto 'TxtMudancas'
    $rs, $yk = (Achar 'AbaResolucao'), (Achar 'AbaYokebones')
    Conferir ($rs.Current.BoundingRectangle.X -lt $yk.Current.BoundingRectangle.X) 'Resolução antes de Yokebones'
    Conferir (-not $rs.Current.IsEnabled -and -not $yk.Current.IsEnabled -and $rs.Current.HelpText -match 'Termine ou descarte') "Resolução e Yokebones travadas com mudança pendente: $($rs.Current.HelpText)"
    $ts = Achar 'AbaTesouro'
    Conferir (-not $ts.Current.IsEnabled -and $ts.Current.HelpText -match 'Termine ou descarte') "Caça ao Tesouro travada com mudança pendente, como as outras: $($ts.Current.HelpText)"
    Conferir ($m -match '^8 mudanças' -and $m -match 'Ícones de chi → Sakura' -and $m -match 'Fundo do inventário → Sombra' -and $m -match 'Imagem do grupo → Katanas') "barra lista as mudanças: $m"
    Clicar 'BtnAplicar'
    $t = Esperar { $x = Texto 'TxtResTitulo'; if ($x) { $x } } 120
    Conferir ($t -eq 'Opções aplicadas') "resultado: $t"
    Conferir ((Get-ChildItem "$prova\gfx" -Recurse -File).Count -eq 10) 'anéis: 10 arquivos soltos'
    Conferir (((Get-FileHash "$prova\shaders.pck", "$prova\data\elements.data").Hash -join ' ') -ne $outros) 'anéis e skins aplicados'
    Clicar 'BtnResVoltar'
    $null = Esperar { Achar 'BtnReparar' } 60
    $o = (Get-Content -Encoding UTF8 (Get-ChildItem "$estado\jogos\*\estado.json").FullName -Raw | ConvertFrom-Json).opcoes
    Conferir (($o.bestas -join ',') -eq '14887' -and ($o.gfx -join ',') -eq 'catapulta' -and $o.trees -eq $true -and $o.aneis -eq 2) 'uma besta, um efeito e as arvores, como marcado na tela'
    Conferir ($o.fundo_inventario -eq 'sombra' -and $o.grupo -eq 'katanas' -and $o.chi -eq 'sakura' -and $o.status -eq 'yakuza' -and $o.fundo_equipe -eq 'tinta' -and $o.minimapa -eq 'compacto') 'fundo do inventário, grupo e minimapa, como marcado'
    Clicar 'BtnReparar'
    $t = Esperar { $x = Texto 'TxtResTitulo'; if ($x) { $x } } 120
    Conferir ($t -eq 'Interface reparada') "resultado: $t"
    Clicar 'BtnResVoltar'
    $null = Esperar { Achar 'BtnReparar' } 60
    # versão pendente: o estado passa a dizer que o jogo está com uma versão anterior, e o programa é aberto de novo
    $arqEstado = (Get-ChildItem "$estado\jogos\*\estado.json").FullName
    function LerEstado { Get-Content -Encoding UTF8 $arqEstado -Raw | ConvertFrom-Json }
    $versaoAtual = (LerEstado).versao
    $opcoes0 = (LerEstado).opcoes | ConvertTo-Json -Compress -Depth 9
    $null = $p.CloseMainWindow()
    if (-not $p.WaitForExit(15000)) { throw 'o Configurador não fechou' }
    $txt = [IO.File]::ReadAllText($arqEstado)
    [IO.File]::WriteAllText($arqEstado, ($txt -replace '("versao":\s*)"[^"]*"', '$1"v1.0.0"'))
    $p = Start-Process $exe -PassThru
    $script:jan = Esperar { $p.Refresh(); if ($p.MainWindowHandle -ne 0) { $A::FromHandle($p.MainWindowHandle) } } 20
    Conferir ($null -ne (Esperar { Achar 'BtnAtualizarAviso' } 60) -and (Texto 'BtnReparar') -eq 'Atualizar') 'versão anterior no jogo: Atualizar agora no aviso e Atualizar no rodapé'
    Selecionar 'AbaEfeitos'
    Alternar 'ChkTrees'
    Selecionar 'AbaResumo'
    Conferir ($null -ne (Esperar { if (-not (Achar 'BtnAtualizarAviso')) { 1 } } 10) -and (Achar 'BtnAplicar')) 'mudança pendente: o botão do aviso some'
    Clicar 'BtnDescartar'
    Conferir ($null -ne (Esperar { Achar 'BtnAtualizarAviso' } 10)) 'mudança descartada: o botão volta'
    # jogo aberto: um programa inofensivo com o nome do jogo, na pasta de teste
    Copy-Item "$prova\ElementClient.exe" "$base\ElementClient.guardado"
    Copy-Item "$env:SystemRoot\System32\PING.EXE" "$prova\ElementClient.exe" -Force
    $falso = Start-Process "$prova\ElementClient.exe" -ArgumentList '-n 600 127.0.0.1' -WindowStyle Hidden -PassThru
    try {
        Clicar 'BtnAtualizarAviso'
        $t = Esperar { $x = Texto 'TxtResTitulo'; if ($x) { $x } } 60
        Conferir ($t -eq 'Nada foi alterado' -and (LerEstado).versao -eq 'v1.0.0') "jogo aberto: $t"
    } finally {
        if (-not $falso.HasExited) { $falso.Kill(); $null = $falso.WaitForExit(5000) }
        Copy-Item "$base\ElementClient.guardado" "$prova\ElementClient.exe" -Force
    }
    Clicar 'BtnResVoltar'
    Conferir ($null -ne (Esperar { Achar 'BtnAtualizarAviso' } 60)) 'de volta ao painel, o aviso e o botão continuam'
    Clicar 'BtnAtualizarAviso'
    $t = Esperar { $x = Texto 'TxtResTitulo'; if ($x) { $x } } 120
    Conferir ($t -eq 'Interface atualizada') "resultado: $t"
    Clicar 'BtnResVoltar'
    $null = Esperar { Achar 'BtnReparar' } 60
    Conferir (-not (Achar 'BtnAtualizarAviso') -and (Texto 'BtnReparar') -eq 'Reparar') 'jogo atualizado: o aviso sumiu'
    Conferir ((LerEstado).versao -eq $versaoAtual -and ((LerEstado).opcoes | ConvertTo-Json -Compress -Depth 9) -eq $opcoes0) 'opções mantidas'
    # skins: modo Avançado
    function Digitar($id, $txt) { (Achar $id).GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue($txt) }
    function PrimeiroDaLista($id) {
        $l = Achar $id
        $item = Esperar { $l.FindFirst([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition) } 20
        $item.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
        return $item.Current.Name
    }
    function Foto($nome) {
        if (-not $env:YAKUZA_FOTOS) { return }
        Add-Type -AssemblyName System.Drawing
        Start-Sleep -Milliseconds 400
        $r = $script:jan.Current.BoundingRectangle
        $bmp = New-Object System.Drawing.Bitmap ([int]$r.Width), ([int]$r.Height)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.CopyFromScreen([int]$r.X, [int]$r.Y, 0, 0, $bmp.Size)
        $bmp.Save((Join-Path $env:YAKUZA_FOTOS "$nome.png"), [System.Drawing.Imaging.ImageFormat]::Png)
        $g.Dispose(); $bmp.Dispose()
    }
    Selecionar 'AbaSkins'
    $null = Esperar { Achar 'RadSkinsAvancado' } 20
    Selecionar 'RadSkinsAvancado'
    $null = Esperar { Achar 'Dlg_cancelar' } 10
    Foto 'skins_1_aviso_modo'
    Clicar 'Dlg_cancelar'
    Conferir ((Achar 'RadSkinsPreset').GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected -and (AcharNaRolagem 'ChkBesta14887')) 'cancelar o aviso: continua no Preset'
    Selecionar 'RadSkinsAvancado'
    $null = Esperar { Achar 'Dlg_avancado' } 10
    Clicar 'Dlg_avancado'
    $pronto = Esperar { $b = Achar 'BtnNovaTroca'; if ($b -and $b.Current.IsEnabled) { $b } } 90
    Conferir ($null -ne $pronto) 'Avançado: catálogo lido do jogo'
    $aviso = Texto 'TxtAvisoSkins'
    Conferir ($aviso -match 'não foi testada' -and $aviso -match 'desfaz' -and $aviso -notmatch 'conta e risco') "aviso fixo: $aviso"
    Clicar 'BtnBestasPreset'
    Conferir ((Esperar { $x = Texto 'TxtContagemSkins'; if ($x -match '^3 de') { $x } } 10)) 'começar com as bestas do preset: 3 trocas'
    Foto 'skins_2_lista'
    ClicarNaRolagem 'RemoverTroca_14892'
    Conferir ((Esperar { $x = Texto 'TxtContagemSkins'; if ($x -match '^2 de') { $x } } 10)) 'remover uma troca'
    Clicar 'BtnNovaTroca'
    $null = Esperar { Achar 'TxtBuscaAlvo' } 10
    Digitar 'TxtBuscaAlvo' '14892'
    $nome = PrimeiroDaLista 'LstAlvos'
    Conferir ($nome -match 'Trov') "busca por id acha a arma: $nome"
    Foto 'skins_3_alvo'
    Clicar 'BtnEditorProximo'
    $null = Esperar { Achar 'TxtBuscaVisual' } 10
    $n = Texto 'TxtContagemVisual'
    Conferir ($n -match 'compat') "visuais compatíveis: $n"
    Digitar 'TxtBuscaVisual' '61710'
    $nome = PrimeiroDaLista 'LstVisuais'
    Conferir ($nome -match 'Comensal') "visual escolhido: $nome"
    Conferir ((Achar 'ChkSkinAnimacao').Current.IsEnabled) 'arco numa besta: animação experimental disponível'
    Alternar 'ChkSkinAnimacao'
    Digitar 'TxtBuscaVisual' ''
    Foto 'skins_4_visual'
    Clicar 'BtnEditorSalvar'
    Conferir ((Esperar { $x = Texto 'TxtContagemSkins'; if ($x -match '^3 de') { $x } } 10)) 'nova troca salva na lista'
    $m = Texto 'TxtMudancas'
    Conferir ($m -match 'Modo das skins → Avançado' -and $m -match 'Skins do Avançado → 3 trocas') "barra: $m"
    Clicar 'BtnGuiaSkins'
    Conferir ($null -ne (Esperar { Achar 'BtnGuiaSalvar' } 10)) 'guia abre no painel'
    Start-Sleep -Seconds 2
    Foto 'skins_5_guia'
    Clicar 'BtnGuiaVoltar'
    $null = Esperar { Achar 'BtnNovaTroca' } 10
    Clicar 'BtnAplicar'
    $t = Esperar { $x = Texto 'TxtResTitulo'; if ($x) { $x } } 120
    Conferir ($t -eq 'Opções aplicadas') "Avançado aplicado: $t"
    Clicar 'BtnResVoltar'
    $null = Esperar { Achar 'BtnReparar' } 60
    $o = (Get-Content -Encoding UTF8 (Get-ChildItem "$estado\jogos\*\estado.json").FullName -Raw | ConvertFrom-Json).opcoes
    Conferir ($o.skins_modo -eq 'avancado' -and $o.skins_avancadas.Count -eq 3 -and ($o.bestas -join ',') -eq '14887' -and
              ($o.skins_avancadas | Where-Object { $_.alvo -eq 14892 -and $_.origem -eq 61710 -and $_.animacao })) 'estado: Avançado com 3 trocas e o Preset guardado'
    Foto 'skins_6_resumo'
    # volta ao Preset para o resto do teste
    Selecionar 'AbaSkins'
    $null = Esperar { Achar 'RadSkinsPreset' } 20
    Selecionar 'RadSkinsPreset'
    Clicar 'BtnAplicar'
    $t = Esperar { $x = Texto 'TxtResTitulo'; if ($x) { $x } } 120
    Conferir ($t -eq 'Opções aplicadas') "de volta ao Preset: $t"
    Clicar 'BtnResVoltar'
    $null = Esperar { Achar 'BtnReparar' } 60
    $o = (Get-Content -Encoding UTF8 (Get-ChildItem "$estado\jogos\*\estado.json").FullName -Raw | ConvertFrom-Json).opcoes
    Conferir ($o.skins_modo -eq 'preset' -and $o.skins_avancadas.Count -eq 3) 'Preset de novo, com a lista do Avançado guardada'
    # aba Yokebones
    Selecionar 'AbaYokebones'
    $n = Esperar { $x = Texto 'TxtContagem'; if ($x -match 'Yokebone') { $x } } 30
    Conferir ($n -eq '1 Yokebone' -and (AcharNaRolagem 'BtnImportar')) "Yokebones: $n"
    Conferir ((Achar 'AbaResolucao').Current.IsEnabled) 'sem mudança pendente, abas liberadas'
    $yoke = "$prova\userdata\character\customize\11\rosa.ini"
    ClicarNaRolagem 'Excluir_11_rosa'
    Clicar 'Dlg_cancelar'
    Conferir (Test-Path $yoke) 'cancelar não exclui'
    ClicarNaRolagem 'Excluir_11_rosa'
    Clicar 'Dlg_excluir'
    $n = Esperar { $x = Texto 'TxtContagem'; if ($x -eq '0 Yokebones') { $x } } 30
    $copia = Get-ChildItem "$estado\jogos\*\aparencias_anteriores\11\rosa *.ini" -ErrorAction SilentlyContinue
    Conferir ($n -and -not (Test-Path $yoke) -and $copia) 'Yokebone excluído, com cópia guardada'
    Move-Item $copia.FullName $yoke  # devolve para o resto do teste
    # extensões: uma assinada com outra chave é recusada; com a pasta extras no disco, a dele é importada e removida
    function EscolherArquivo($arq) {
        $cn = New-Object System.Windows.Automation.PropertyCondition($A::NameProperty, 'Importar extensão')
        $d = Esperar { $A::RootElement.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cn) } 20
        if (-not $d) { throw 'a janela de escolher arquivo nao abriu' }
        # ÚNICO passo do teste que usa o teclado: a janela de arquivo do Windows não expõe a caixa "Nome" à automação.
        # Ela abre com o foco nessa caixa: digita o caminho e Enter, como o jogador faria. Não use o PC durante o teste.
        Add-Type -AssemblyName System.Windows.Forms
        Start-Sleep -Milliseconds 800
        try { $d.SetFocus() } catch { }
        [System.Windows.Forms.SendKeys]::SendWait(($arq -replace '([+^%~(){}\[\]])', '{$1}') + '{ENTER}')
        $null = Esperar { if (-not $A::RootElement.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cn)) { $true } } 20
    }
    Selecionar 'AbaResumo'
    $falsa = Join-Path $base 'falsa.yakext'
    & "$PSScriptRoot\..\..\saida\instalador\pacote\python\python.exe" -c "import sys; sys.path.insert(0, r'$PSScriptRoot\..\..\codigo\motor'); import extensoes as X; open(r'$falsa', 'wb').write(X.gerar_bytes({'formato': 1, 'id': 'falsa', 'nome': 'Falsa', 'versao': '1.0.0', 'interfaces': ['v1.2.0'], 'operacoes': [{'op': 'solto', 'destino': 'gfx\\falsa\\a.txt', 'arquivo': 'a.bin'}]}, {'a.bin': b'x'}, bytes(range(32))))"
    ClicarNaRolagem 'BtnImportarExtensao'
    EscolherArquivo $falsa
    $null = Esperar { Achar 'Dlg_ok' } 30
    Conferir ((Texto 'TxtDlgTitulo') -eq 'Extensão recusada' -and -not (Test-Path "$estado\extensoes\falsa.yakext")) 'extensão de outra origem é recusada e nada é copiado'
    Clicar 'Dlg_ok'
    $priv = Get-ChildItem "$PSScriptRoot\..\..\saida\extensoes\*.yakext" -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
    if ($priv) {
        ClicarNaRolagem 'BtnImportarExtensao'
        EscolherArquivo $priv.FullName
        $null = Esperar { Achar 'Dlg_ok' } 30
        Conferir ((Texto 'TxtDlgTitulo') -eq 'Extensão importada') 'extensão assinada é importada'
        Clicar 'Dlg_ok'
        $rem = Esperar { $c = New-Object System.Windows.Automation.PropertyCondition($A::AutomationIdProperty, ('BtnRemoverExt_' + $priv.BaseName.Split('-')[0]))
                         $script:jan.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $c) } 30
        Selecionar 'AbaEfeitos'
        # baú 1.1.0 (formato 2): caixa para ligar e lista de tamanho (Grande (5x), Maior (7x), Enorme (10x))
        $idp = $priv.BaseName.Split('-')[0]
        # a extensão diz para quais interfaces serve; fora delas, o programa a deixa desligada, sem as opções
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = [IO.Compression.ZipFile]::OpenRead($priv.FullName)
        $ler = New-Object IO.StreamReader($zip.GetEntry('extensao.json').Open(), [Text.Encoding]::UTF8)
        $serve = @(($ler.ReadToEnd() | ConvertFrom-Json).interfaces) -contains $versaoAtual
        $ler.Dispose(); $zip.Dispose()
        $chk = Esperar { AcharNaRolagem ('ChkExt_' + $idp + '.ligado') } 10
        $cmb = AcharNaRolagem ('CmbExt_' + $idp + '.tamanho')
        $nomes = @()
        if ($cmb) {
            $cmb.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
            Start-Sleep -Milliseconds 400
            $nomes = @($cmb.FindAll([System.Windows.Automation.TreeScope]::Descendants,
                (New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, [System.Windows.Automation.ControlType]::ListItem))) |
                ForEach-Object { $_.Current.Name })
            $cmb.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Collapse()
        }
        $sel = if ($cmb) { @($cmb.GetCurrentPattern([System.Windows.Automation.SelectionPattern]::Pattern).Current.GetSelection())[0].Current.Name } else { '' }
        if (-not $serve) { Conferir ($rem -and -not $chk -and -not $cmb) "baú: não serve para a $versaoAtual e fica sem as opções" }
        else { Conferir ($rem -and $chk -and $chk.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Current.ToggleState -eq 'Off' -and
                  ($nomes -join '|') -eq 'Grande (5x)|Maior (7x)|Enorme (10x)' -and $sel -eq 'Grande (5x)') "baú: caixa desligada e lista de tamanho na aba Efeitos ($($nomes -join ', '); escolhido: $sel)" }
        try { (AcharNaRolagem 'SvEfeitos').GetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern).SetScrollPercent(-1, 100) } catch { }
        Foto 'ext_bau_efeitos'
        Selecionar 'AbaResumo'
        $rem.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
        Clicar 'Dlg_remover'
        $foi = Esperar { if (-not (Get-ChildItem "$estado\extensoes\*.yakext" -ErrorAction SilentlyContinue)) { $true } } 30
        # o painel é relido depois de remover: espera o Resumo sem a extensão antes de seguir
        $ct = New-Object System.Windows.Automation.PropertyCondition($A::NameProperty, 'Nenhuma extensão importada.')
        $limpo = Esperar { $script:jan.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $ct) } 30
        Conferir ($foi -and $limpo) 'remover a extensão'
    } else { '  (sem a pasta extras: importação de extensão assinada não testada)' }
    # extensão de exemplo do formato 2 (só do teste): abas próprias, nomes e prévias por valor, opção na aba Interface
    if (Test-Path (Join-Path $env:USERPROFILE '.yakuza\chave_extensoes.key')) {
        $ex = Join-Path $base 'exemplo.yakext'
        & "$PSScriptRoot\..\..\saida\instalador\pacote\python\python.exe" "$PSScriptRoot\extensao_exemplo.py" $ex --chave-do-projeto
        ClicarNaRolagem 'BtnImportarExtensao'
        EscolherArquivo $ex
        $null = Esperar { Achar 'Dlg_ok' } 30
        if (-not (Achar 'Dlg_ok')) { Foto 'ext_exemplo_sem_dialogo'; "  diálogo: $(Texto 'TxtDlgTitulo') / $(Texto 'TxtDlgTexto')" }
        Conferir ((Texto 'TxtDlgTitulo') -eq 'Extensão importada') 'formato 2: extensão de exemplo importada'
        Clicar 'Dlg_ok'
        $bau = Esperar { AcharNaRolagem 'AbaExt_exemplo_bau' } 30
        $luz = AcharNaRolagem 'AbaExt_exemplo_luzes'
        $ts, $rz = (AcharNaRolagem 'AbaTesouro'), (AcharNaRolagem 'AbaResumo')
        Conferir ($bau -and $luz -and $ts.Current.BoundingRectangle.X -lt $bau.Current.BoundingRectangle.X -and
                  $bau.Current.BoundingRectangle.X -lt $luz.Current.BoundingRectangle.X -and $bau.Current.Name -eq 'Baú' -and
                  [math]::Abs($bau.Current.BoundingRectangle.Bottom - $rz.Current.BoundingRectangle.Bottom) -lt 2 -and
                  $bau.Current.BoundingRectangle.Y -lt $rz.Current.BoundingRectangle.Y) 'abas da extensão por último, depois da Caça ao Tesouro, alinhadas pela base (o selo fica dentro da aba, acima)'
        $rol = (AcharNaRolagem 'SvAbas').GetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern)
        Conferir ($rol.Current.HorizontallyScrollable) 'com abas demais, a barra rola para o lado'
        Selecionar 'AbaExt_exemplo_bau'
        $cmb = Esperar { AcharNaRolagem 'CmbExt_exemplo.destaque' } 10
        $cmb.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
        Start-Sleep -Milliseconds 400
        $itens = $cmb.FindAll([System.Windows.Automation.TreeScope]::Descendants,
            (New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, [System.Windows.Automation.ControlType]::ListItem)))
        $nomes = @($itens | ForEach-Object { $_.Current.Name })
        Conferir (($nomes -join '|') -eq 'Desligado|Grande (5x)|Maior (7x)|Enorme (10x)') "nomes por valor na lista: $($nomes -join ', ')"
        Conferir ($null -eq (Achar 'ImgPreviaExt_exemplo.destaque')) 'desligado: sem prévia'
        ($itens | Where-Object { $_.Current.Name -eq 'Enorme (10x)' }).GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
        $cmb.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Collapse()
        $pv = Esperar { Achar 'ImgPreviaExt_exemplo.destaque' } 10
        Conferir ($pv -and $pv.Current.Name -match 'Enorme') 'prévia do valor escolhido aparece embaixo da lista'
        Foto 'ext_aba_bau'
        Clicar 'BtnAmpliarExt_exemplo.destaque'
        Conferir ($null -ne (Esperar { Achar 'ImgAmpliada' } 5)) 'prévia da extensão abre ampliada'
        Foto 'ext_ampliada'
        Clicar 'BtnFecharAmpliada'
        $null = Esperar { if (-not (Achar 'ImgAmpliada')) { 1 } } 5
        $m = Texto 'TxtMudancas'
        $rs = Achar 'AbaResolucao'
        Conferir ($m -match 'Destaque do baú → Enorme \(10x\)' -and -not $rs.Current.IsEnabled) "mudança na aba da extensão: barra com o nome do valor e Resolução travada ($m)"
        Selecionar 'AbaInterface'
        Conferir ($null -ne (Esperar { AcharNaRolagem 'ChkExt_exemplo.aviso' } 10)) 'opção com "aba": "interface" aparece na aba Interface'
        try { (AcharNaRolagem 'SvOpcoes').GetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern).SetScrollPercent(-1, 100) } catch { }
        Foto 'ext_aba_interface'
        Clicar 'BtnDescartar'
        Selecionar 'AbaResumo'
        $rem = Esperar { $c = New-Object System.Windows.Automation.PropertyCondition($A::AutomationIdProperty, 'BtnRemoverExt_exemplo')
                         $script:jan.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $c) } 30
        $rem.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
        Clicar 'Dlg_remover'
        $foi = Esperar { if (-not (Get-ChildItem "$estado\extensoes\*.yakext" -ErrorAction SilentlyContinue)) { $true } } 30
        $sem = Esperar { if (-not (Achar 'AbaExt_exemplo_bau') -and -not (Achar 'AbaExt_exemplo_luzes')) { $true } } 30
        Conferir ($foi -and $sem -and -not (Test-Path "$estado\extensoes\previas\exemplo")) 'remover a extensão tira as abas e as prévias dela'
    } else { '  (sem a chave das extensões: formato 2 não testado na tela)' }
    # aba Resolucao: 1280x720 em janela com a escala ligada; o radar e refeito sem aviso
    $ini = "$prova\userdata\SystemSettings.ini"
    Selecionar 'AbaResolucao'
    $r0 = Esperar { $x = Texto 'TxtResAtual'; if ($x -match '\d') { $x } } 30
    Conferir ($r0 -eq "1366 $([char]0xD7) 768") "resolucao atual: $r0"
    Selecionar 'Tam_1280x720'
    Alternar 'ChkEscala'
    ClicarNaRolagem 'BtnAplicarRes'
    $ok = Esperar { $c = [IO.File]::ReadAllText($ini); if ($c -match 'RenderWid = 1280' -and (Texto 'TxtResAtual') -match '1280') { $c } } 120
    Conferir ($ok -match 'RenderHei = 720' -and $ok -match 'ScaleUI = 1' -and $ok -match 'FullScreen = 0') 'resolucao e escala gravadas'
    $tela = Esperar { $o = (Get-Content -Encoding UTF8 (Get-ChildItem "$estado\jogos\*\estado.json").FullName -Raw | ConvertFrom-Json).opcoes; if ($o.tela -eq '1280x720') { $o.tela } } 60
    Conferir ($tela -eq '1280x720' -and -not (Achar 'Dlg_ok')) 'radar refeito sem aviso'
    ClicarNaRolagem 'BtnVoltarRes'
    $v = Esperar { $c = [IO.File]::ReadAllText($ini); if ($c -match 'RenderWid = 1366' -and (Texto 'TxtResAtual') -match '1366') { $c } } 120
    Conferir ($v -match 'ScaleUI = 0' -and -not (Test-Path "$ini.yakuza")) 'voltar a anterior'
    # aba Caça ao Tesouro: só lê; cola um print real (entradas\caca_ao_tesouro, fora do git) e confere a coordenada
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    Conferir ((AcharNaRolagem 'AbaTesouro').Current.IsEnabled) 'Caça ao Tesouro liberada de novo sem mudança pendente'
    Selecionar 'AbaTesouro'
    $null = Esperar { Achar 'BtnTesouroColar' } 20
    [System.Windows.Forms.Clipboard]::SetText('isto não é uma imagem')
    Clicar 'BtnTesouroColar'
    $m = Esperar { $x = Texto 'TxtTesouroStatus'; if ($x -match 'imagem') { $x } } 10
    Conferir ($m -match 'Não há imagem') 'tesouro: área de transferência sem imagem é recusada'
    $print = Join-Path $PSScriptRoot '..\..\entradas\caca_ao_tesouro\exemplo_3.png'
    if (Test-Path $print) {
        $pck0 = (Get-FileHash "$prova\surfaces.pck").Hash
        $bmp = [System.Drawing.Image]::FromFile((Resolve-Path $print))
        [System.Windows.Forms.Clipboard]::SetImage($bmp); $bmp.Dispose()
        Clicar 'BtnTesouroColar'
        $c = Esperar { $x = Texto 'TxtTesouroCoord'; if ($x -match '^\d+ \d+$') { $x } } 180
        Conferir ($c -eq '302 959') "tesouro: print colado vira a coordenada do baú ($c)$(if (-not $c) { ' status: ' + (Texto 'TxtTesouroStatus') })"
        Clicar 'BtnTesouroCopiar'
        # a área de transferência pode estar ocupada logo depois do Copiar: tenta de novo
        $cop = Esperar { try { $t = [System.Windows.Forms.Clipboard]::GetText() } catch { $t = '' }; if ($t -match '^\d+, \d+$') { $t } } 10
        Conferir ($cop -eq '302, 959' -and (Get-FileHash "$prova\surfaces.pck").Hash -eq $pck0) 'tesouro: copiar a coordenada; o jogo não muda'
        # o aviso "Não consegui copiar" aparecia à toa quando outro programa abria a área de transferência (Win+V)
        Conferir ((Texto 'TxtTesouroStatus') -match '^Coordenada copiada') "tesouro: a tela confirma a cópia ($(Texto 'TxtTesouroStatus'))"
    } else { '  (sem o print real em entradas\caca_ao_tesouro: busca da aba não testada)' }
    # tela cheia: "Último print do jogo" lê a pasta screenshots do jogo e abre a janela de recorte com o mapa pré-selecionado
    Clicar 'BtnTesouroUltimo'
    $m = Esperar { $x = Texto 'TxtTesouroStatus'; if ($x -match 'Não achei print do jogo') { $x } } 10
    Conferir ($null -ne $m) 'tesouro: sem a pasta screenshots, pede o Print Screen do jogo'
    $cheia = Join-Path $PSScriptRoot '..\..\entradas\caca_ao_tesouro\tela_cheia_1.png'
    if (Test-Path $cheia) {
        New-Item -ItemType Directory "$prova\screenshots" | Out-Null
        Copy-Item $cheia "$prova\screenshots\2026-11-30 13-24-49.png"
        $condRec = New-Object System.Windows.Automation.PropertyCondition($A::AutomationIdProperty, 'JanelaRecorte')
        function AcharRecorte { $A::RootElement.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condRec) }
        function BotaoRecorte($j, $id) { $j.FindFirst([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition($A::AutomationIdProperty, $id))) }
        Clicar 'BtnTesouroUltimo'
        $rec = Esperar { AcharRecorte } 20
        $av = if ($rec) { (BotaoRecorte $rec 'TxtRecorteAviso').Current.Name } else { '' }
        Conferir ($rec -and $av -match 'Achei o mapa da quest') "tesouro: janela de recorte com o mapa pré-selecionado ($av)"
        if ($rec) { (BotaoRecorte $rec 'BtnRecorteCancelar').GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
        $m = Esperar { $x = Texto 'TxtTesouroStatus'; if ($x -match 'Recorte cancelado') { $x } } 10
        Conferir ($null -ne $m -and -not (AcharRecorte)) 'tesouro: cancelar o recorte não procura'
        Clicar 'BtnTesouroUltimo'
        $rec = Esperar { AcharRecorte } 20
        if ($rec) { (BotaoRecorte $rec 'BtnRecorteUsar').GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
        $c = Esperar { $x = Texto 'TxtTesouroCoord'; if ($x -eq '617 806') { $x } } 120
        Conferir ($c -eq '617 806') "tesouro: usar o recorte do print de tela cheia dá a coordenada ($(Texto 'TxtTesouroCoord'))"
    } else { '  (sem entradas\caca_ao_tesouro\tela_cheia_1.png: recorte da tela cheia não testado)' }
}
finally {
    if (-not $p.HasExited) { $null = $p.CloseMainWindow(); if (-not $p.WaitForExit(8000)) { $p.Kill() } }
    # desfazer pelo mesmo caminho do desinstalador
    $u = Start-Process $exe -ArgumentList '--desfazer-tudo' -PassThru
    if (-not $u.WaitForExit(120000)) { $u.Kill() }
    Conferir ($u.ExitCode -eq 0 -and (Get-FileHash "$prova\surfaces.pck").Hash -eq $antes -and ((Get-FileHash "$prova\shaders.pck", "$prova\data\elements.data").Hash -join ' ') -eq $outros -and -not (Test-Path "$prova\gfx")) 'desfazer tudo devolve os arquivos'
    Remove-Item -Recurse -Force $estado, $base
}
if ($script:falhas) { "$($script:falhas) FALHAS"; exit 1 } else { 'TUDO CERTO' }
