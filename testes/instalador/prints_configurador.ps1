# Prints das abas do Configurador para a página de download.
# Dirige o Configurador do pacote montado numa pasta de jogo temporária (cópias dos arquivos do servidor) com estado
# temporário: instala com opções de exemplo, põe cada aba num estado fixo, recorta a janela a partir da linha das abas
# (sem o título nem a linha "Pasta do jogo") e grava conteudo\site\prints\<aba>.png e o prints.json.
# Nenhuma instalação do usuário é tocada; tudo é desfeito no fim. Feche o Configurador antes.
# -Abas interface[,efeitos...] grava só essas animações (padrão: todas); as outras mantêm arquivo e aprovação.
param([string[]]$Abas = @('resumo', 'interface', 'efeitos', 'skins', 'resolucao', 'yokebones', 'tesouro'))
$ErrorActionPreference = 'Stop'
$todas = 'resumo', 'interface', 'efeitos', 'skins', 'resolucao', 'yokebones', 'tesouro'
$Abas = @($Abas | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ })
$fora = @($Abas | Where-Object { $todas -notcontains $_ })
if ($fora.Count -or -not $Abas.Count) { Write-Host "Abas desconhecidas: $($fora -join ', '). Use: $($todas -join ', '). Nada foi feito."; exit 1 }
function Gerar($aba) { $Abas -contains $aba }
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms, System.Drawing
$A = [System.Windows.Automation.AutomationElement]
if (Get-Process ConfiguradorYakuza -ErrorAction SilentlyContinue) { Write-Host 'Feche o Configurador Yakuza antes de gerar os prints. Nada foi feito.'; exit 1 }
$raizProjeto = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$exe = Join-Path $raizProjeto 'saida\instalador\pacote\ConfiguradorYakuza.exe'
$versao = (Get-Content -Encoding UTF8 (Join-Path $raizProjeto 'saida\instalador\pacote\conteudo\conteudo.json') -Raw | ConvertFrom-Json).versao
$saidaPrints = Join-Path $raizProjeto 'conteudo\site\prints'
New-Item -ItemType Directory -Force $saidaPrints | Out-Null
$base = Join-Path $env:TEMP ('yakuza_prints_' + [guid]::NewGuid().ToString('N'))
$prova = Join-Path $base 'The Classic PW 1.2.6'
$srv = 'C:\The Classic Games - Default\The Classic PW 1.2.6'
New-Item -ItemType Directory "$prova\data", "$prova\userdata" | Out-Null
'surfaces.pck', 'interfaces.pck', 'gfx.pck', 'trees.pck', 'shaders.pck', 'ElementClient.exe', 'data\elements.data' |
    ForEach-Object { Copy-Item "$srv\$_" "$prova\$_" }
"[Video]`r`nRenderWid = 1366`r`nRenderHei = 768`r`nFullScreen = 0`r`nScaleUI = 0`r`n" | Set-Content -NoNewline "$prova\userdata\SystemSettings.ini"
# um Yokebone de exemplo (Mago feminino), com nome genérico
New-Item -ItemType Directory "$prova\userdata\character\customize\11" | Out-Null
Copy-Item "$srv\userdata\character\customize\11\yokerosa.ini" "$prova\userdata\character\customize\11\Sakura.ini"
$estado = Join-Path $env:TEMP ('yakuza_prints_estado_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $estado | Out-Null
$env:YAKUZA_ESTADO = $estado
[IO.File]::WriteAllText((Join-Path $estado 'configurador.json'), '{"avisar_versao": false}')
# Caça ao Tesouro: print sintético de tela inteira na pasta screenshots do jogo temporário (nunca os prints reais, que
# mostram jogadores e chat); a animação usa "Último print do jogo"
New-Item -ItemType Directory "$prova\screenshots" | Out-Null
& python (Join-Path $PSScriptRoot 'prints_manifesto.py') tesouro_tela $prova "$prova\screenshots\print_quest.png" | Out-Null
if ($LASTEXITCODE) { throw 'não consegui gerar o print sintético da Caça ao Tesouro' }
# Yokebones: um .yokebone de exemplo para importar (nome genérico)
$importar = Join-Path $base 'Hana.yokebone'
& python (Join-Path $PSScriptRoot 'prints_manifesto.py') yokebone "$srv\userdata\character\customize\11\yokerosa.ini" $importar 'Hana' '11' | Out-Null
if ($LASTEXITCODE) { throw 'não consegui gerar o Yokebone de exemplo' }
$p = Start-Process $exe -PassThru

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
function AcharNaRolagem($id) {
    $c = New-Object System.Windows.Automation.PropertyCondition($A::AutomationIdProperty, $id)
    return $script:jan.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $c)
}
function Clicar($id) {
    $e = Esperar { $x = Achar $id; if ($x -and $x.Current.IsEnabled) { $x } } 90
    if (-not $e) { throw "botão $id não ficou disponível" }
    $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function Selecionar($id) {
    $e = Esperar { AcharNaRolagem $id } 30
    if (-not $e) { throw "não achei $id" }
    $e.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
}
function Alternar($id) { (Esperar { AcharNaRolagem $id } 30).GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle() }
function Texto($id) { $e = Achar $id; if ($e) { $e.Current.Name } else { '' } }
function Digitar($id, $txt) { (Esperar { Achar $id } 20).GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue($txt) }
function PrimeiroDaLista($id) {
    $l = Esperar { Achar $id } 20
    $item = Esperar { $l.FindFirst([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition) } 20
    $item.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
}
function EsperarResultado {
    $t = Esperar { $x = Texto 'TxtResTitulo'; if ($x) { $x } } 180
    if (-not $t) { throw 'a operação não terminou' }
    Clicar 'BtnResVoltar'
    $null = Esperar { Achar 'BtnReparar' } 60
}
# Captura só a janela de teste. Outras janelas sobrepostas podem conter dados pessoais.
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class CapturaConfigurador {
    [DllImport("user32.dll")]
    public static extern bool PrintWindow(IntPtr janela, IntPtr dc, uint flags);
}
"@
function ObterImagemConfigurador($janela) {
    $r = $janela.Current.BoundingRectangle
    $handle = [IntPtr]$janela.Current.NativeWindowHandle
    if (!$handle -or $janela.Current.ProcessId -ne $script:p.Id) { throw 'Janela de teste inválida' }
    $imagem = New-Object System.Drawing.Bitmap ([int]$r.Width), ([int]$r.Height)
    $g = [System.Drawing.Graphics]::FromImage($imagem)
    $dc = $g.GetHdc()
    try {
        if (-not [CapturaConfigurador]::PrintWindow($handle, $dc, 2)) { throw 'Falha ao capturar o Configurador' }
    } finally {
        $g.ReleaseHdc($dc)
        $g.Dispose()
    }
    return $imagem
}
# recorte: da linha das abas até o fim da janela, só a parte da direita (sem a faixa lateral, o título e a pasta do jogo)
function Capturar($destino, $espera = 900) {
    Start-Sleep -Milliseconds $espera
    $j = $script:jan.Current.BoundingRectangle
    $abas = (Achar 'AbaResumo').Current.BoundingRectangle
    $x0 = [int]($abas.X - 14); $y0 = [int]($abas.Y - 10)
    $w = [int]($j.X + $j.Width - 10 - $x0); $h = [int]($j.Y + $j.Height - 10 - $y0)
    # diálogo aberto (centralizado na janela inteira): o recorte, do mesmo tamanho, vai para a esquerda até mostrá-lo todo
    $dlg = Achar 'TxtDlgTitulo'
    if ($dlg) { $x0 = [int][math]::Min($x0, $dlg.Current.BoundingRectangle.X - 40) }
    if ($w -lt 500 -or $h -lt 400) { throw "recorte pequeno demais ($w x $h)" }
    $inteira = ObterImagemConfigurador $script:jan
    try {
        $retangulo = [System.Drawing.Rectangle]::new([int]($x0 - $j.X), [int]($y0 - $j.Y), $w, $h)
        $bmp = $inteira.Clone($retangulo, $inteira.PixelFormat)
        try { $bmp.Save($destino, [System.Drawing.Imaging.ImageFormat]::Png) }
        finally { $bmp.Dispose() }
    } finally { $inteira.Dispose() }
}
# print fixo: <aba>.png (e apaga uma animação antiga da mesma aba)
function Foto($aba) {
    Remove-Item (Join-Path $saidaPrints "$aba.webp") -ErrorAction SilentlyContinue
    Capturar (Join-Path $saidaPrints "$aba.png")
    Write-Host "  print: $aba"
}
# animação: quadros NNN_DURACAO.png numa pasta temporária -> <aba>.webp (e apaga o print fixo antigo)
function Animacao($aba, $quadros) {
    Remove-Item (Join-Path $saidaPrints "$aba.png") -ErrorAction SilentlyContinue
    & python (Join-Path $PSScriptRoot 'prints_manifesto.py') animar $quadros (Join-Path $saidaPrints "$aba.webp")
    if ($LASTEXITCODE) { throw "não consegui montar a animação da aba $aba" }
    Write-Host "  animação: $aba"
}
function NovaPastaQuadros($aba) { $d = Join-Path $base "quadros_$aba"; New-Item -ItemType Directory -Force $d | Out-Null; $script:nq = 0; $d }
function Quadro($pasta, $duracao, $espera = 250) {
    Capturar (Join-Path $pasta ('{0:D3}_{1}.png' -f $script:nq, $duracao)) $espera
    $script:nq++
}
# desce a rolagem da aba aos poucos: cada passo move ~6% da área visível a cada 90 ms; pausa no topo e no fim
function Rolagem($aba, $sv) {
    $rol = (AcharNaRolagem $sv).GetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern)
    $rol.SetScrollPercent(-1, 0)
    $pasta = NovaPastaQuadros $aba
    Quadro $pasta 1800 900
    $visivel = $rol.Current.VerticalViewSize
    $passo = if ($visivel -ge 100) { 100 } else { [math]::Max(1, 6 / (100 / $visivel - 1)) }
    $p = 0
    while ($p -lt 100) {
        $p = [math]::Min(100, $p + $passo)
        $rol.SetScrollPercent(-1, $p)
        Quadro $pasta ($(if ($p -ge 100) { 2200 } else { 90 })) 150
    }
    Animacao $aba $pasta
}

# rola suave de onde está até o percentual dado, gravando quadros
function RolarAte($rol, $pasta, $alvo) {
    $visivel = $rol.Current.VerticalViewSize
    if ($visivel -ge 100) { return }
    $passo = [math]::Max(1, 6 / (100 / $visivel - 1))
    $p = $rol.Current.VerticalScrollPercent
    while ([math]::Abs($p - $alvo) -gt 0.01) {
        $p = if ($alvo -gt $p) { [math]::Min($alvo, $p + $passo) } else { [math]::Max($alvo, $p - $passo) }
        $rol.SetScrollPercent(-1, $p)
        Quadro $pasta 90 150
    }
}
function Rol($sv) { (AcharNaRolagem $sv).GetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern) }
# um quadro de outra janela do Configurador (a de recorte), recortado pela própria janela
function QuadroJanela($pasta, $janela, $duracao) {
    Start-Sleep -Milliseconds 900
    $bmp = ObterImagemConfigurador $janela
    $bmp.Save((Join-Path $pasta ('{0:D3}_{1}.png' -f $script:nq, $duracao)), [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    $script:nq++
}
# janela de abrir arquivo do Windows: digita o caminho sem gravar nenhum quadro (ela mostra as pastas do PC)
function EscolherArquivo($titulo, $arq) {
    $cn = New-Object System.Windows.Automation.PropertyCondition($A::NameProperty, $titulo)
    $d = Esperar { $A::RootElement.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cn) } 20
    if (-not $d) { throw "a janela $titulo não abriu" }
    Start-Sleep -Milliseconds 800
    try { $d.SetFocus() } catch { }
    [System.Windows.Forms.SendKeys]::SendWait(($arq -replace '([+^%~(){}\[\]])', '{$1}') + '{ENTER}')
    $null = Esperar { if (-not $A::RootElement.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cn)) { $true } } 20
}

$ok = $false
try {
    $script:jan = Esperar { $p.Refresh(); if ($p.MainWindowHandle -ne 0) { $A::FromHandle($p.MainWindowHandle) } } 30
    # janela em primeiro plano e no tamanho padrão
    $script:jan.SetFocus()
    $tb = Esperar { Achar 'TxtPasta' } 30
    $tb.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue($base)
    Clicar 'BtnConferir'
    $null = Esperar { $b = Achar 'BtnPastaContinuar'; if ($b -and $b.Current.IsEnabled) { $b } } 90
    Clicar 'BtnPastaContinuar'
    # instalação com opções de exemplo
    $null = Esperar { Achar 'RadCompacto' } 30
    Selecionar 'RadCompacto'
    Selecionar 'fundo_inventario_sombra'
    Selecionar 'grupo_dragao'
    Selecionar 'chi_sakura'
    Clicar 'BtnProximo'
    $null = Esperar { Achar 'RadAneis2' } 30
    Alternar 'ChkEfeitoatordoamento'; Alternar 'ChkEfeitobolhas_sacerdote'; Alternar 'ChkEfeitocatapulta'
    Selecionar 'RadAneis2'
    Alternar 'ChkTrees'
    Clicar 'BtnProximo'
    $null = Esperar { AcharNaRolagem 'ChkBesta14891' } 30
    'ChkBesta14891', 'ChkBesta14887', 'ChkBesta14892' | ForEach-Object { Alternar $_ }
    Clicar 'BtnProximo'
    EsperarResultado
    # Skins: modo Avançado com as bestas do preset e mais uma troca, aplicado (sem barra de mudanças no print)
    Selecionar 'AbaSkins'
    Selecionar 'RadSkinsAvancado'
    Clicar 'Dlg_avancado'
    $null = Esperar { $b = Achar 'BtnNovaTroca'; if ($b -and $b.Current.IsEnabled) { $b } } 120
    Clicar 'BtnBestasPreset'
    Clicar 'BtnNovaTroca'
    Digitar 'TxtBuscaAlvo' '14920'
    PrimeiroDaLista 'LstAlvos'
    Clicar 'BtnEditorProximo'
    Digitar 'TxtBuscaVisual' '62436'
    PrimeiroDaLista 'LstVisuais'
    Clicar 'BtnEditorSalvar'
    $null = Esperar { $x = Texto 'TxtContagemSkins'; if ($x -match '^4 de') { $x } } 20
    Clicar 'BtnAplicar'
    EsperarResultado
    # Resumo: desce a rolagem (nenhuma extensão instalada no estado temporário; o botão de importar pode aparecer)
    if (Gerar 'resumo') {
        Start-Sleep -Seconds 3
        Rolagem 'resumo' 'SvResumo'
    }
    # Interface: troca o tamanho do minimapa (a prévia muda), amplia a prévia e desce pelos estilos; volta ao compacto
    if (Gerar 'interface') {
        Selecionar 'AbaInterface'; $null = Esperar { Achar 'RadCompacto' } 20
        $rol = Rol 'SvOpcoes'; $rol.SetScrollPercent(-1, 0)
        $pasta = NovaPastaQuadros 'interface'
        Quadro $pasta 1600 900
        Selecionar 'RadOriginal'; Quadro $pasta 1300 700
        Selecionar 'RadGrande'; Quadro $pasta 1300 700
        Selecionar 'RadCompacto'; Quadro $pasta 1000 700
        # o botão de ampliar: a prévia abre por cima da janela e fecha de novo
        Clicar 'BtnAmpliarPrevia'
        $null = Esperar { Achar 'BtnFecharAmpliada' } 10
        Quadro $pasta 2200 700
        Clicar 'BtnFecharAmpliada'
        $null = Esperar { if (-not (Achar 'BtnFecharAmpliada')) { $true } } 10
        Quadro $pasta 700 400
        RolarAte $rol $pasta 100
        Quadro $pasta 2000 400
        Animacao 'interface' $pasta
    }
    # Efeitos: os efeitos, depois os anéis passando por nenhum, 30 m, 35 m e os dois (o instalado), e as árvores
    if (Gerar 'efeitos') {
        Selecionar 'AbaEfeitos'; $null = Esperar { AcharNaRolagem 'RadAneis2' } 20
        $rol = Rol 'SvEfeitos'; $rol.SetScrollPercent(-1, 0)
        $pasta = NovaPastaQuadros 'efeitos'
        Quadro $pasta 1600 900
        RolarAte $rol $pasta 45
        foreach ($r in 'RadAneis0', 'RadAneis30', 'RadAneis35', 'RadAneis2') { Selecionar $r; Quadro $pasta 1300 700 }
        RolarAte $rol $pasta 100
        Quadro $pasta 2000 400
        Animacao 'efeitos' $pasta
    }
    # Skins: percurso pela troca (lista, arma, visuais, lista), sem salvar
    if (Gerar 'skins') {
        Selecionar 'AbaSkins'; $null = Esperar { $b = Achar 'BtnNovaTroca'; if ($b -and $b.Current.IsEnabled) { $b } } 60
        $pasta = NovaPastaQuadros 'skins'
        Quadro $pasta 2000 900
        Clicar 'BtnNovaTroca'
        Digitar 'TxtBuscaAlvo' 'Entrópico'
        Quadro $pasta 1800 900
        PrimeiroDaLista 'LstAlvos'
        Quadro $pasta 1200 500
        Clicar 'BtnEditorProximo'
        Quadro $pasta 1800 900
        PrimeiroDaLista 'LstVisuais'
        Quadro $pasta 2000 500
        Clicar 'BtnEditorCancelar'
        Quadro $pasta 1400 900
        Animacao 'skins' $pasta
    }
    # Resolução: escolhe tamanhos e o modo (sem aplicar) e desce até o tamanho da interface; volta ao que estava
    if (Gerar 'resolucao') {
        Selecionar 'AbaResolucao'; $null = Esperar { AcharNaRolagem 'Tam_1280x720' } 30
        $rol = Rol 'SvResolucao'; $rol.SetScrollPercent(-1, 0)
        $pasta = NovaPastaQuadros 'resolucao'
        Quadro $pasta 1600 900
        Selecionar 'Tam_1280x720'; Quadro $pasta 1200 600
        Selecionar 'Tam_1600x900'; Quadro $pasta 1200 600
        Selecionar 'RadCheia'; Quadro $pasta 1400 700
        Selecionar 'RadJanela'; Selecionar 'Tam_1366x768'
        RolarAte $rol $pasta 100
        Quadro $pasta 2000 400
        Animacao 'resolucao' $pasta
    }
    # Yokebones: importa um (a tela de classe e nome do Configurador), ele aparece na lista, e é excluído com a confirmação
    if (Gerar 'yokebones') {
        Selecionar 'AbaYokebones'; $null = Esperar { $x = Texto 'TxtContagem'; if ($x -eq '1 Yokebone') { $x } } 30
        $pasta = NovaPastaQuadros 'yokebones'
        Quadro $pasta 1600 900
        Clicar 'BtnImportar'
        EscolherArquivo 'Importar Yokebone' $importar
        $null = Esperar { Achar 'Dlg_gravar' } 20
        Quadro $pasta 2000 700
        Clicar 'Dlg_gravar'
        $null = Esperar { Achar 'Dlg_ok' } 20
        Quadro $pasta 1600 700
        Clicar 'Dlg_ok'
        $null = Esperar { $x = Texto 'TxtContagem'; if ($x -eq '2 Yokebones') { $x } } 30
        Quadro $pasta 1800 700
        Clicar 'Excluir_11_Hana'
        $null = Esperar { Achar 'Dlg_excluir' } 20
        Quadro $pasta 1800 700
        Clicar 'Dlg_excluir'
        $null = Esperar { $x = Texto 'TxtContagem'; if ($x -eq '1 Yokebone') { $x } } 30
        Quadro $pasta 1800 700
        Animacao 'yokebones' $pasta
    }
    # Caça ao Tesouro: o último print do jogo (tela inteira) abre o recorte com o mapa achado; a busca e a coordenada
    if (Gerar 'tesouro') {
        Selecionar 'AbaTesouro'
        $null = Esperar { Achar 'BtnTesouroUltimo' } 30
        $pasta = NovaPastaQuadros 'tesouro'
        Quadro $pasta 1600 900
        Clicar 'BtnTesouroUltimo'
        $condRec = New-Object System.Windows.Automation.PropertyCondition($A::AutomationIdProperty, 'BtnRecorteUsar')
        $usar = Esperar { $A::RootElement.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condRec) } 30
        if (-not $usar) { throw 'a janela de recorte não abriu' }
        $janRec = Esperar { $w = [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($usar)
                            while ($w -and $w.Current.ControlType -ne [System.Windows.Automation.ControlType]::Window) {
                                $w = [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($w) }; $w } 10
        QuadroJanela $pasta $janRec 2600
        $usar.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
        $null = Esperar { $x = Texto 'TxtTesouroStatus'; if ($x -match 'Procurando|Lendo|Preparando') { $x } } 10
        Quadro $pasta 900 50
        $c = Esperar { $x = Texto 'TxtTesouroCoord'; if ($x -match '^\d+ \d+$') { $x } } 240
        if (-not $c) { throw 'a Caça ao Tesouro não achou a coordenada no print sintético' }
        Quadro $pasta 2600 700
        Animacao 'tesouro' $pasta
    }
    $ok = $true
}
finally {
    if (-not $p.HasExited) { $null = $p.CloseMainWindow(); if (-not $p.WaitForExit(8000)) { $p.Kill() } }
    $u = Start-Process $exe -ArgumentList '--desfazer-tudo' -PassThru
    if (-not $u.WaitForExit(120000)) { $u.Kill() }
    Remove-Item -Recurse -Force $estado, $base -ErrorAction SilentlyContinue
}
if ($ok) {
    & python (Join-Path $PSScriptRoot 'prints_manifesto.py') manifesto $saidaPrints $versao ($Abas -join ',')
    Write-Host "Prints em $saidaPrints. Aprove-os antes de montar o site."
} else { exit 1 }
