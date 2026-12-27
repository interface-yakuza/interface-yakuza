; Instalador da Interface Yakuza (Inno Setup 6). Chamado pelo montar.py, que passa Versao, Pacote, Saida e Nome.
; Só extrai os arquivos, cria o atalho e o desinstalador; as escolhas e a aplicação ficam no Configurador.
#ifndef Versao
  #error Use o montar.py
#endif

[Setup]
#ifdef Teste
; instalação de teste: não se mistura com a do usuário
AppId={{0D3B7C14-9A5E-4B7B-8E55-TESTE00000001}
AppName=Interface Yakuza (teste)
#else
AppId={{6E0C2B57-5F0B-4E0E-9C1B-7A4D2C1F9A26}
AppName=Interface Yakuza
#endif
AppVersion={#Versao}
AppVerName=Interface Yakuza {#Versao}
AppPublisher=Interface Yakuza
DefaultDirName={localappdata}\YakuzaInterface
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Saida}
OutputBaseFilename={#Nome}
Compression=lzma2/max
SolidCompression=no
WizardStyle=modern
WizardImageFile=..\configurador\recursos\assistente.bmp
WizardSmallImageFile=..\configurador\recursos\assistente_pequena.bmp
SetupIconFile=..\configurador\recursos\icone.ico
UninstallDisplayIcon={app}\ConfiguradorYakuza.exe
UninstallDisplayName=Interface Yakuza
#ifndef Teste
AppMutex=YakuzaInterfaceConfigurador
#endif
CloseApplications=yes
VersionInfoDescription=Instalador da Interface Yakuza

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
ptbr.WelcomeLabel1=Interface Yakuza
ptbr.WelcomeLabel2=Este assistente copia os arquivos e abre o Configurador Yakuza, onde você escolhe a pasta do jogo e as opções.%n%nNada é baixado da internet, e nada é alterado no jogo até você confirmar no Configurador.%n%nFeche o jogo e o launcher antes de continuar.
ptbr.FinishedHeadingLabel=Arquivos copiados
ptbr.FinishedLabelNoIcons=Abra o Configurador Yakuza para instalar a interface no jogo.
ptbr.FinishedLabel=Abra o Configurador Yakuza para instalar a interface no jogo. Depois, use o atalho para trocar opções, reparar ou desfazer.

[Tasks]
Name: "desktop"; Description: "Criar um atalho na área de trabalho"; GroupDescription: "Atalhos:"

[InstallDelete]
; a versão nova substitui tudo, menos o estado e as cópias de segurança (jogos)
Type: filesandordirs; Name: "{app}\conteudo"
Type: filesandordirs; Name: "{app}\motor"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\previa"

[Files]
Source: "{#Pacote}\conteudo\tema\*.dados"; DestDir: "{app}\conteudo\tema"; Flags: ignoreversion nocompression
Source: "{#Pacote}\*"; Excludes: "\conteudo\tema\*.dados"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
#ifndef Teste
Name: "{autoprograms}\Configurador Yakuza"; Filename: "{app}\ConfiguradorYakuza.exe"
Name: "{autodesktop}\Configurador Yakuza"; Filename: "{app}\ConfiguradorYakuza.exe"; Tasks: desktop
#endif

[Run]
Filename: "{app}\ConfiguradorYakuza.exe"; Description: "Abrir o Configurador Yakuza"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\configurador.json"
Type: filesandordirs; Name: "{app}\motor\__pycache__"
Type: filesandordirs; Name: "{app}\_atualizacao"
Type: files; Name: "{app}\ConfiguradorYakuza.exe.old"
Type: files; Name: "{app}\ConfiguradorYakuza.exe.descartado"

[Code]
var
  Desfeito: Boolean;

function InitializeSetup(): Boolean;
var
  Versao: Cardinal;
begin
  Result := RegQueryDWordValue(HKLM, 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full', 'Release', Versao)
            and (Versao >= 528040);
  if not Result then
    MsgBox('Falta o .NET Framework 4.8, que vem com o Windows atualizado. Atualize o Windows pelo Windows Update e '
           + 'execute este instalador de novo.', mbError, MB_OK);
end;

function TemJogoConfigurado(): Boolean;
var
  F: TFindRec;
begin
  Result := False;
  if FindFirst(ExpandConstant('{app}\jogos\*'), F) then
  try
    repeat
      if (F.Name <> '.') and (F.Name <> '..')
         and (FileExists(ExpandConstant('{app}\jogos\') + F.Name + '\estado.json')
              or FileExists(ExpandConstant('{app}\jogos\') + F.Name + '\operacao.json')) then
        Result := True;
    until not FindNext(F);
  finally
    FindClose(F);
  end;
end;

{ Antes de remover: oferece devolver os arquivos do jogo. Na desinstalação silenciosa, desfaz sem perguntar. }
function InitializeUninstall(): Boolean;
var
  R, Codigo: Integer;
begin
  Result := True;
  Desfeito := not TemJogoConfigurado();
  if Desfeito then
    Exit;
  if UninstallSilent then
    R := IDYES
  else
    R := MsgBox('Devolver os arquivos do jogo ao que eram antes da instalação?' + #13#10#13#10
                + 'Sim: desfaz o que o Configurador mudou e remove o programa. Modificações instaladas antes continuam no jogo.' + #13#10
                + 'Não: remove só o programa; a interface continua no jogo.', mbConfirmation, MB_YESNOCANCEL);
  if R = IDCANCEL then
  begin
    Result := False;
    Exit;
  end;
  if R = IDYES then
  begin
    if Exec(ExpandConstant('{app}\ConfiguradorYakuza.exe'), '--desfazer-tudo', '', SW_SHOW, ewWaitUntilTerminated, Codigo)
       and (Codigo = 0) then
      Desfeito := True
    else
    begin
      Result := False;
      if not UninstallSilent then
        MsgBox('Não foi possível desfazer agora. O programa não foi removido.', mbError, MB_OK);
    end;
  end;
end;

procedure CurUninstallStepChanged(Passo: TUninstallStep);
begin
  { As cópias de segurança só são apagadas quando não servem mais. }
  if (Passo = usPostUninstall) and Desfeito then
  begin
    DelTree(ExpandConstant('{app}\jogos'), True, True, True);
    RemoveDir(ExpandConstant('{app}'));
  end;
end;
