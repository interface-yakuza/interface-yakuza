using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace ConfiguradorYakuza
{
    public partial class JanelaPrincipal : Window
    {
        readonly string imagens;
        string jogo;
        bool ocupado;
        Resultado info, situacao;
        Resultado conferencia;
        string voltarPara = "pasta";

#if TESTE
        public JanelaPrincipal(string imagens) : this(imagens, null) { }

        JanelaPrincipal(string imagens, List<string> acoes)
        {
            this.acoes = acoes;
#else
        public JanelaPrincipal(string imagens)
        {
#endif
            InitializeComponent();
            this.imagens = imagens;
            if (imagens != null)
            {
                WindowStartupLocation = WindowStartupLocation.Manual;
                Left = -4000; Top = 0; ShowInTaskbar = false; ShowActivated = false;
            }
#if TESTE
            if (acoes != null) { Loaded += async (s, e) => await GravarAvisos(); return; }
#endif
            Loaded += async (s, e) => { if (imagens == null) await Iniciar(); else await GravarImagens(); };
            Closing += (s, e) =>
            {
                if (!ocupado) return;
                e.Cancel = true;
                MessageBox.Show(this, "Espere a operação terminar antes de fechar.", Title, MessageBoxButton.OK,
                                MessageBoxImage.Information);
            };
        }

        void TxtPasta_TextChanged(object sender, TextChangedEventArgs e)
        {
            BtnPastaContinuar.IsEnabled = false;
            PnlConferencia.Children.Clear();
            foreach (RadioButton r in PnlEncontradas.Children)
                r.IsChecked = string.Equals((string)r.Tag, TxtPasta.Text, StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>Lista as instalações achadas no PC, para o jogador só clicar.</summary>
        void ListarPastas(IEnumerable<string> pastas)
        {
            PnlEncontradas.Children.Clear();
            foreach (var p in pastas)
            {
                var r = new RadioButton { Tag = p, GroupName = "Pasta", Margin = new Thickness(0, 6, 0, 0),
                                          Content = new TextBlock { Text = p, TextTrimming = TextTrimming.CharacterEllipsis,
                                                                    TextWrapping = TextWrapping.NoWrap } };
                r.Checked += (s, e) => { if (TxtPasta.Text != p) TxtPasta.Text = p; };
                PnlEncontradas.Children.Add(r);
            }
        }

        // ------------------------------------------------------------ navegação

        void Mostrar(FrameworkElement pagina)
        {
            FecharAmpliada();
            foreach (var p in new FrameworkElement[] { PagCarregando, PagPasta, PagAplicando, PagResultado, PagPainel })
                p.Visibility = p == pagina ? Visibility.Visible : Visibility.Collapsed;
            TrocarLateral(pagina == PagPainel ? AbaAtual() : "geral");
            MostrarVersao();
        }

        // ------------------------------------------------------------ aviso de versão nova e atualização

        VersaoNova nova;
        /// <summary>Atualização trocada nesta abertura (App, antes da janela); null sem nenhuma.</summary>
        public ResultadoAtualizacao Atualizada;
        string estadoAtualizacao;   // null, "baixando", "pronta" ou "falhou"
        string textoAtualizacao;
        string codigoAtualizacao;   // código do motor quando "falhou" ("conferencia": não passou na conferência)
        bool preparando;

        bool AutomaticaPermitida => Atualizador.Permitida && (nova == null || nova.AutomaticaPermitida);
        bool AutomaticaLigada => AutomaticaPermitida && nova != null && Preferencias.Atualizacao == Preferencias.Automatica;

        void MarcarModo()
        {
            string m = Preferencias.Atualizacao;
            RbAtualizarAuto.IsChecked = m == Preferencias.Automatica;
            RbAtualizarAvisar.IsChecked = m == Preferencias.Avisar;
            RbAtualizarNao.IsChecked = m == Preferencias.NaoVerificar;
            RbAtualizarAuto.IsEnabled = AutomaticaPermitida;
            TxtAtualizacaoNota.Visibility = AutomaticaPermitida ? Visibility.Collapsed : Visibility.Visible;
        }

        /// <summary>Consulta em segundo plano; em "não verificar", nada é acessado. No modo automático, prepara a
        /// atualização (baixa e confere); a troca fica para a próxima abertura.</summary>
        async Task ConsultarVersao()
        {
            nova = null;
            estadoAtualizacao = null;
            codigoAtualizacao = null;
            if (Preferencias.AvisarVersao)
            {
                var v = await Versoes.Consultar(info.Texto("versao"));
                nova = Preferencias.AvisarVersao ? v : null;  // pode ter sido desligada durante a consulta
            }
            MarcarModo();
            MostrarVersao();
            if (AutomaticaLigada) await PrepararAtualizacao(nova);
        }

        async Task PrepararAtualizacao(VersaoNova v)
        {
            if (preparando) return;
            preparando = true;
            estadoAtualizacao = "baixando";
            textoAtualizacao = $"Baixando a {v.Versao}…";
            MostrarVersao();
            var r = await Atualizador.Preparar(v.Versao, t => Dispatcher.BeginInvoke(new Action(() =>
            {
                if (estadoAtualizacao == "baixando") { textoAtualizacao = t; MostrarVersao(); }
            })));
            preparando = false;
            if (nova != v || !AutomaticaLigada) return;  // o modo mudou no meio: a preparação fica para a próxima vez
            estadoAtualizacao = r.Ok ? "pronta" : "falhou";
            textoAtualizacao = r.Ok ? null : r.Mensagem;
            codigoAtualizacao = r.Ok ? null : r.Codigo;
            MostrarVersao();
        }

        void Nota(string texto) =>
            PnlNovidades.Children.Add(new TextBlock { Text = texto, TextWrapping = TextWrapping.Wrap, FontSize = 13, Margin = new Thickness(0, 4, 0, 0),
                                                      Foreground = Cor("Creme") });

        /// <summary>Falha de conferência: a versão baixada não confere com a assinatura. Sem botão para a página e sem
        /// sugerir outro caminho: quem alterou a release pode ter alterado também a página.</summary>
        void NotaConferencia(string versao)
        {
            Nota($"A {versao} baixada não passou na conferência de segurança, e nada foi instalado. Não instale essa versão por "
                 + "outro caminho: o Configurador tenta de novo na próxima abertura.");
            BtnVersaoNova.Visibility = Visibility.Collapsed;
        }

        Action acaoVersao;

        /// <summary>Rótulo e ação do botão da faixa, sempre juntos.</summary>
        void BotaoVersao(string rotulo, Action acao)
        {
            BtnVersaoNova.Visibility = Visibility.Visible;
            BtnVersaoNova.Content = rotulo;
            acaoVersao = acao;
        }

        /// <summary>A faixa do topo e, com ela, o aviso do Resumo: só um dos dois pede para atualizar o jogo.</summary>
        void MostrarVersao()
        {
            MostrarFaixa();
            MostrarAvisoDoJogo();
        }

        void MostrarFaixa()
        {
            bool mostra = (nova != null || Atualizada != null)
                          && (PagPasta.Visibility == Visibility.Visible || PagPainel.Visibility == Visibility.Visible);
            BrdVersao.Visibility = mostra ? Visibility.Visible : Visibility.Collapsed;
            if (!mostra) return;
            PnlNovidades.Children.Clear();
            BotaoVersao("Abrir a página", AbrirPagina);
            if (nova == null)
            {
                if (Atualizada.Ok)
                {
                    TxtVersaoNova.Text = $"Atualizado para a {Atualizada.Versao}";
                    if (PodeAtualizarPeloAviso()) BotaoVersao("Atualizar agora", AtualizarOuReparar);
                    else BtnVersaoNova.Visibility = Visibility.Collapsed;
                    Nota(FaixaPedeAtualizar() ? PedidoNaFaixa() : "O jogo só muda quando você aplicar.");
                }
                else if (Atualizada.Conferencia)
                {
                    TxtVersaoNova.Text = "A atualização não foi instalada";
                    NotaConferencia(Atualizada.Versao);
                }
                else
                {
                    TxtVersaoNova.Text = "A atualização não foi instalada";
                    Nota($"O programa continua na versão anterior ({Atualizada.Mensagem}). Baixe a versão nova pela página.");
                }
                return;
            }
            if (estadoAtualizacao == "falhou" && codigoAtualizacao == "conferencia")
            {
                TxtVersaoNova.Text = $"A {nova.Versao} não passou na conferência";
                NotaConferencia(nova.Versao);
                return;
            }
            TxtVersaoNova.Text = estadoAtualizacao == "pronta" ? $"A {nova.Versao} está pronta para instalar" : "Há uma versão nova: " + nova.Versao;
            foreach (var t in nova.Novidades)
                PnlNovidades.Children.Add(new TextBlock { Text = "• " + t, TextWrapping = TextWrapping.Wrap, FontSize = 13 });
            if (estadoAtualizacao == "baixando")
            {
                Nota(textoAtualizacao);
                BtnVersaoNova.Visibility = Visibility.Collapsed;
            }
            else if (estadoAtualizacao == "pronta")
            {
                Nota("Baixada e conferida. Reinicie o Configurador para instalar; o jogo só muda quando você aplicar.");
                BotaoVersao("Reiniciar agora", Reiniciar);
            }
            else if (estadoAtualizacao == "falhou")
            {
                Nota($"A atualização automática não deu certo ({textoAtualizacao}). Baixe pela página.");
            }
        }

        void BtnVersaoNova_Click(object sender, RoutedEventArgs e) => acaoVersao?.Invoke();

        void Reiniciar()
        {
#if TESTE
            if (acoes != null) { acoes.Add("reiniciar"); return; }
#endif
            Atualizador.Reiniciar();
        }

        void AbrirPagina()
        {
#if TESTE
            if (acoes != null) { acoes.Add("pagina"); return; }
#endif
            try
            {
                System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(Versoes.Pagina) { UseShellExecute = true });
            }
            catch (Exception)
            {
                MessageBox.Show(this, "Não consegui abrir o navegador. A página é:\n" + Versoes.Pagina, Title, MessageBoxButton.OK,
                                MessageBoxImage.Information);
            }
        }

        async void RbAtualizacao_Click(object sender, RoutedEventArgs e)
        {
            Preferencias.Atualizacao = RbAtualizarAuto.IsChecked == true ? Preferencias.Automatica
                                     : RbAtualizarAvisar.IsChecked == true ? Preferencias.Avisar : Preferencias.NaoVerificar;
            await ConsultarVersao();
        }

        Brush Cor(string k) => (Brush)FindResource(k);

        TextBlock Linha(string marca, string cor, string texto)
        {
            var t = new TextBlock { Margin = new Thickness(0, 0, 0, 8), TextWrapping = TextWrapping.Wrap };
            t.Inlines.Add(new System.Windows.Documents.Run(marca + "  ") { Foreground = Cor(cor), FontWeight = FontWeights.Bold });
            t.Inlines.Add(new System.Windows.Documents.Run(texto));
            return t;
        }

        Border Aviso(string texto) => new Border
        {
            Background = Cor("PainelClaro"), BorderBrush = Cor("Vermelho"), BorderThickness = new Thickness(3, 0, 0, 0),
            Padding = new Thickness(14, 10, 14, 10), Margin = new Thickness(0, 0, 0, 8),
            Child = new TextBlock { Text = texto, Foreground = Cor("Creme"), TextWrapping = TextWrapping.Wrap }
        };

        /// <summary>O mesmo aviso, com um botão à direita.</summary>
        Border Aviso(string texto, string rotulo, Action acao)
        {
            var b = Aviso(texto);
            var t = (TextBlock)b.Child;
            b.Child = null;
            t.VerticalAlignment = VerticalAlignment.Center;
            var bt = new Button { Content = rotulo, Style = (Style)FindResource("Principal"), Margin = new Thickness(16, 0, 0, 0),
                                  VerticalAlignment = VerticalAlignment.Center };
            System.Windows.Automation.AutomationProperties.SetAutomationId(bt, "BtnAtualizarAviso");
            bt.Click += (s, e) => acao();
            var g = new Grid();
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            Grid.SetColumn(bt, 1);
            g.Children.Add(t);
            g.Children.Add(bt);
            b.Child = g;
            return b;
        }

        async Task Iniciar()
        {
            Mostrar(PagCarregando);
            info = await Motor.Rodar("info", null, null, false, null, false);
            if (!info.Ok) { MostrarResultado("Não foi possível abrir", info, "fechar"); return; }
            TxtVersao.Text = "Versão " + info.Texto("versao");
            MarcarModo();
            _ = ConsultarVersao();
            var conf = Jogo.Configurados();
            var pastas = conf.Concat(Jogo.Encontrados()).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
            ListarPastas(pastas);
            if (conf.Count > 0) { jogo = conf[0]; await AbrirPainel(); return; }
            if (pastas.Count == 1) TxtPasta.Text = pastas[0];  // com mais de uma, o jogador escolhe
            AbrirPasta();
        }

        // ------------------------------------------------------------ pasta

        void AbrirPasta()
        {
            PnlConferencia.Children.Clear();
            BtnPastaContinuar.IsEnabled = false;
            Mostrar(PagPasta);
        }

        void BtnProcurar_Click(object sender, RoutedEventArgs e)
        {
            using (var d = new System.Windows.Forms.FolderBrowserDialog
            {
                Description = "Escolha a pasta do The Classic PW 1.2.6", ShowNewFolderButton = false,
                SelectedPath = Directory.Exists(TxtPasta.Text) ? TxtPasta.Text : ""
            })
                if (d.ShowDialog() == System.Windows.Forms.DialogResult.OK) TxtPasta.Text = Jogo.Normalizar(d.SelectedPath);
        }

        async void BtnConferir_Click(object sender, RoutedEventArgs e)
        {
            string p = Jogo.Normalizar(TxtPasta.Text);
            if (TxtPasta.Text != p) TxtPasta.Text = p;
            PnlConferencia.Children.Clear();
            BtnConferir.IsEnabled = BtnProcurar.IsEnabled = TxtPasta.IsEnabled = false;
            PnlConferencia.Children.Add(Linha("…", "Apagado", "Conferindo os arquivos do jogo"));
            var sit = await Motor.Rodar("recuperar", p, null, false, null, true);
            Resultado r = sit.Ok ? await Motor.Rodar("conferir", p, null, false, null, false) : sit;
            situacao = await Motor.Rodar("situacao", p, null, false, null, false);
            BtnConferir.IsEnabled = BtnProcurar.IsEnabled = TxtPasta.IsEnabled = true;
            MostrarConferencia(r, sit);
            if (BtnPastaContinuar.IsEnabled) { jogo = p; conferencia = r; BtnPastaContinuar.Focus(); }
        }

        void MostrarConferencia(Resultado r, Resultado rec)
        {
            PnlConferencia.Children.Clear();
            if (rec != null && rec.Texto("recuperado") == "revertida")
                PnlConferencia.Children.Add(Aviso("A última operação tinha sido interrompida. O jogo voltou ao estado anterior."));
            bool admin = r.Codigo == "sem_permissao";
            if (r.Ok || admin)
            {
                foreach (var t in new[] { "Jogo encontrado, na versão certa", "Jogo fechado", "Arquivos do jogo íntegros",
                                          "Espaço em disco suficiente" })
                    PnlConferencia.Children.Add(Linha("✔", "Verde", t));
                if (admin)
                    PnlConferencia.Children.Add(Aviso("O Windows vai pedir autorização de administrador para alterar os arquivos desta pasta."));
                foreach (var a in r.Lista("avisos").Concat(r.Lista("confirmar"))) PnlConferencia.Children.Add(Aviso(a));
                BtnPastaContinuar.IsEnabled = true;
            }
            else PnlConferencia.Children.Add(Aviso(r.Mensagem));
        }

        void BtnPastaContinuar_Click(object sender, RoutedEventArgs e) => _ = DepoisDaPasta();

        async Task DepoisDaPasta()
        {
            if (situacao != null && situacao.Verdadeiro("instalado")) await AbrirPainel();
            else AbrirInstalacao();
        }

        // ------------------------------------------------------------ execução

        async Task Executar(string titulo, string comando, string opcoes, string sucesso)
        {
            TxtAplicando.Text = titulo;
            TxtArquivo.Text = "Conferindo os arquivos…";
            Barra.IsIndeterminate = true;
            Mostrar(PagAplicando);
            ocupado = true;
            Action<Dictionary<string, object>> prog = d => Dispatcher.BeginInvoke(new Action(() =>
            {
                string arq = d["arquivo"] as string;
                double total = Num(d["total"]);
                Barra.IsIndeterminate = false;
                Barra.Value = total > 0 ? 100 * Math.Min(Num(d["feito"]), total) / total : 0;
                TxtArquivo.Text = string.IsNullOrEmpty(arq) ? "Concluindo…" : arq;
            }));
            var r = await Motor.Rodar(comando, jogo, opcoes, false, prog, true);
            if (r.Codigo == "confirmar")
            {
                bool seguir = MessageBox.Show(this, r.Mensagem + "\n\nQuer continuar mesmo assim?", Title, MessageBoxButton.YesNo,
                                              MessageBoxImage.Warning, MessageBoxResult.No) == MessageBoxResult.Yes;
                if (!seguir) { ocupado = false; if (situacao != null && situacao.Verdadeiro("instalado")) await AbrirPainel(); else Mostrar(PagPainel); return; }
                r = await Motor.Rodar(comando, jogo, opcoes, true, prog, true);
            }
            ocupado = false;
            situacao = await Motor.Rodar("situacao", jogo, null, false, null, false);
            MostrarResultado(r.Ok ? sucesso : "Nada foi alterado", r, "painel");
        }

        static readonly Dictionary<string, string> Nomes = new Dictionary<string, string>
        {
            { "surfaces.pck", "Arte da interface" }, { "interfaces.pck", "Janelas e minimapa" },
            { "gfx.pck", "Efeitos visuais" }, { "trees.pck", "Árvores" }, { "shaders.pck", "Modelos dos anéis" },
            { @"data\elements.data", "Dados das armas e torres" }
        };

        /// <summary>Nomes para a tela; os arquivos soltos dos anéis viram uma linha só.</summary>
        static List<string> ParaTela(IEnumerable<string> nomes)
        {
            var r = nomes.Where(n => !n.Contains("yakuza_alcance")).Select(Nome).ToList();
            if (nomes.Any(n => n.Contains("yakuza_alcance"))) r.Add("Desenho dos anéis");
            return r;
        }

        static string Nome(string n) => Nomes.TryGetValue(n, out var v) ? v + " (" + n + ")" : n;

        void MostrarResultado(string titulo, Resultado r, string destino)
        {
            TxtResTitulo.Text = titulo;
            PnlResultado.Children.Clear();
            if (!r.Ok) PnlResultado.Children.Add(Aviso(r.Mensagem));
            else
            {
                var alt = ParaTela(r.Lista("alterados"));
                foreach (var n in alt) PnlResultado.Children.Add(Linha("✔", "Verde", n));
                if (alt.Count == 0) PnlResultado.Children.Add(Linha("✔", "Verde", "Tudo já estava certo; nada precisou mudar."));
                foreach (var n in ParaTela(r.Lista("nao_alterados")))
                    PnlResultado.Children.Add(Aviso(n + ": o launcher já tinha trocado este arquivo; ele não foi alterado."));
                if (r.Texto("recuperado") == "revertida")
                    PnlResultado.Children.Add(Aviso("Uma operação anterior tinha sido interrompida e foi desfeita antes desta."));
                foreach (var a in r.Lista("avisos")) PnlResultado.Children.Add(Aviso(a));
                PnlResultado.Children.Add(new TextBlock { Text = "Agora é só abrir o jogo.", Margin = new Thickness(0, 8, 0, 0), Foreground = Cor("Creme") });
            }
            voltarPara = destino;
            BtnResVoltar.Visibility = destino == "fechar" ? Visibility.Collapsed : Visibility.Visible;
            Mostrar(PagResultado);
            BtnResFechar.Focus();
        }

        async void BtnResVoltar_Click(object sender, RoutedEventArgs e)
        {
            if (situacao != null && situacao.Verdadeiro("instalado")) await AbrirPainel();
            else AbrirPasta();
        }

        void BtnFechar_Click(object sender, RoutedEventArgs e) => Close();

#if TESTE
        /// <summary>Só na compilação de teste: abre de verdade, espera a consulta e grava o que a tela mostra.</summary>
        public async Task Relatorio(string saida, string caixa)
        {
            await Task.Delay(Versoes.LimiteMs + 1500);
            for (int k = 0; preparando && k < 900; k++) await Task.Delay(100);  // atualização automática em andamento
            if (caixa != null)  // "sim"/"nao" (programa anterior: caixa de aviso) ou o modo
            {
                string modo = caixa == "sim" ? Preferencias.Avisar : caixa == "nao" ? Preferencias.NaoVerificar : caixa;
                RbAtualizarAuto.IsChecked = modo == Preferencias.Automatica;
                RbAtualizarAvisar.IsChecked = modo == Preferencias.Avisar;
                RbAtualizarNao.IsChecked = modo == Preferencias.NaoVerificar;
                RbAtualizacao_Click(null, null);
                await Task.Delay(1500);
            }
            File.WriteAllText(saida, Motor.Json(new Dictionary<string, object>
            {
                { "aviso", BrdVersao.Visibility == Visibility.Visible }, { "titulo", TxtVersaoNova.Text },
                { "novidades", PnlNovidades.Children.OfType<TextBlock>().Select(t => t.Text).ToArray() },
                { "avisar", Preferencias.AvisarVersao }, { "pagina", Versoes.Pagina }, { "modo", Preferencias.Atualizacao },
                { "estado_atualizacao", estadoAtualizacao }, { "auto_habilitado", RbAtualizarAuto.IsEnabled },
                { "codigo_atualizacao", codigoAtualizacao },
                { "botao_pagina", BrdVersao.Visibility == Visibility.Visible && BtnVersaoNova.Visibility == Visibility.Visible
                                  && (BtnVersaoNova.Content as string) == "Abrir a página" },
                { "aberta", PagPasta.Visibility == Visibility.Visible || PagPainel.Visibility == Visibility.Visible }
            }));
            Application.Current.Shutdown();
        }

        /// <summary>Mede a barra de abas no layout da janela em várias escalas (testes): limites de cada aba, do título e
        /// do rótulo ("bônus"/"extensão"), recorte de layout e altura da barra; com_extensao acrescenta uma aba de extensão.</summary>
        public async Task MedirAbas(string saida, bool com_extensao)
        {
            await Task.Delay(300);
            PagPasta.Visibility = Visibility.Collapsed;
            PagPainel.Visibility = Visibility.Visible;
            if (com_extensao)
                PnlAbas.Children.Add(new RadioButton { Content = TituloComSelo("Aba de extensão"), GroupName = "Aba",
                                                       Style = (Style)FindResource("Aba") });
            UpdateLayout();
            // A janela recebe o DPI do monitor (SetRootDpi não vale numa raiz com janela). A barra de abas vai para uma
            // raiz própria, com o arredondamento de layout de cada escala, e é medida ali.
            var barra = (Grid)SvAbas.Parent;
            var pai = (Panel)barra.Parent;
            int pos = pai.Children.IndexOf(barra);
            double largura = barra.ActualWidth;
            pai.Children.Remove(barra);
            var raiz = new Border { UseLayoutRounding = true, Child = barra, Width = largura };
            var escalas = new List<object>();
            foreach (double s in new[] { 1.0, 1.25, 1.5, 1.75, 2.0 })
            {
                VisualTreeHelper.SetRootDpi(raiz, new DpiScale(s, s));
                foreach (var el in FindVisualChildren<UIElement>(raiz)) el.InvalidateMeasure();
                raiz.InvalidateMeasure();
                raiz.Measure(new Size(largura, double.PositiveInfinity));
                raiz.Arrange(new Rect(raiz.DesiredSize));
                raiz.UpdateLayout();
                await Task.Delay(50);
                var abas = new List<object>();
                foreach (var aba in PnlAbas.Children.OfType<RadioButton>().Where(a => a.Visibility == Visibility.Visible))
                {
                    var textos = FindVisualChildren<TextBlock>(aba).ToList();
                    var rotulo = textos.FirstOrDefault(t => t.Text == "bônus" || (t.Tag as string) == "selo");
                    var titulo = textos.Last(t => t != rotulo);
                    Func<FrameworkElement, double[]> caixa = el =>
                    {
                        var r = el.TransformToAncestor(PnlAbas).TransformBounds(new Rect(0, 0, el.ActualWidth, el.ActualHeight));
                        return new[] { r.Left, r.Top, r.Right, r.Bottom };
                    };
                    var cadeia = new List<FrameworkElement>();
                    for (DependencyObject d = rotulo ?? titulo; d != null && d != PnlAbas; d = VisualTreeHelper.GetParent(d))
                        if (d is FrameworkElement fe) cadeia.Add(fe);
                    abas.Add(new Dictionary<string, object>
                    {
                        { "nome", System.Windows.Automation.AutomationProperties.GetName(aba) is string n && n != "" ? n : titulo.Text },
                        { "aba", caixa(aba) }, { "titulo", caixa(titulo) }, { "rotulo", rotulo == null ? null : caixa(rotulo) },
                        { "recortes", cadeia.Where(fe => System.Windows.Controls.Primitives.LayoutInformation.GetLayoutClip(fe) != null).Select(fe => fe.GetType().Name).ToArray() }
                    });
                }
                escalas.Add(new Dictionary<string, object>
                {
                    { "escala", s }, { "dpi_aplicado", VisualTreeHelper.GetDpi(PnlAbas).DpiScaleX }, { "altura_barra", SvAbas.ActualHeight },
                    { "abas", abas }
                });
            }
            raiz.Child = null;
            pai.Children.Insert(pos, barra);
            File.WriteAllText(saida, Motor.Json(new Dictionary<string, object> { { "escalas", escalas } }));
            Application.Current.Shutdown();
        }
#endif

        // ------------------------------------------------------------ imagens das telas (conferência do visual)

        static IEnumerable<T> FindVisualChildren<T>(DependencyObject d) where T : DependencyObject
        {
            for (int i = 0; d != null && i < VisualTreeHelper.GetChildrenCount(d); i++)
            {
                var c = VisualTreeHelper.GetChild(d, i);
                if (c is T t) yield return t;
                foreach (var x in FindVisualChildren<T>(c)) yield return x;
            }
        }

        async Task GravarImagens()
        {
            Directory.CreateDirectory(imagens);
            info = await Motor.Rodar("info", null, null, false, null, false);
            if (!info.Ok) { Application.Current.Shutdown(1); return; }
            TxtVersao.Text = "Versão " + info.Texto("versao");
            situacao = new Resultado { Dados = new Dictionary<string, object> {
                { "ok", true }, { "instalado", true }, { "versao", info.Texto("versao") }, { "launcher", true },
                { "video", new Dictionary<string, object> { { "largura", 1366 }, { "altura", 768 }, { "escala", 1.0 } } } } };
            jogo = @"C:\The Classic Games\The Classic PW 1.2.6";
            ListarPastas(new[] { jogo, @"D:\Jogos\The Classic Games\The Classic PW 1.2.6" });
            TxtPasta.Text = jogo;
            Mostrar(PagPasta);
            MostrarConferencia(new Resultado { Dados = new Dictionary<string, object> { { "ok", true } } }, null);
            await Gravar("1_pasta");
            MostrarConferencia(Resultado.Erro("jogo_aberto", "O jogo está aberto. Feche-o e tente de novo."), null);
            BtnPastaContinuar.IsEnabled = false;
            await Gravar("2_pasta_impedida");
            // primeira instalação: as abas Interface, Efeitos e Skins como passos
            situacao.Dados["instalado"] = false;
            AbrirInstalacao();
            foreach (var t in new[] { RadOriginal, RadCompacto, RadGrande }) { t.IsChecked = true; await Gravar("3_instalar_interface_" + t.Tag); }
            RadOriginal.IsChecked = true;
            SvOpcoes.ScrollToEnd();
            await Gravar("3_instalar_interface_fundos");
            AbaEfeitos.IsChecked = true;
            foreach (var t in RadiosAneis())
            {
                t.IsChecked = true;
                SvEfeitos.ScrollToVerticalOffset(150);
                await Gravar("3_instalar_efeitos_aneis_" + AneisEscolhidos());
            }
            SvEfeitos.ScrollToEnd();
            await Gravar("3_instalar_efeitos_fim");
            AbaSkins.IsChecked = true;
            await Gravar("3_instalar_skins");
            situacao.Dados["instalado"] = true;
            TxtArquivo.Text = "surfaces.pck"; TxtAplicando.Text = "Instalando"; Barra.Value = 62;
            Mostrar(PagAplicando);
            await Gravar("4_aplicando");
            MostrarResultado("Interface instalada", new Resultado { Dados = new Dictionary<string, object> { { "ok", true },
                { "alterados", new object[] { "surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck", "shaders.pck", @"data\elements.data", @"gfx\yakuza_alcance\a.gfx" } } } }, "painel");
            await Gravar("5_concluido");
            situacao.Dados["trocados"] = new object[] { "gfx.pck" };
            situacao.Dados["opcoes"] = new Dictionary<string, object> { { "minimapa", "compacto" }, { "gfx", new object[] { "atordoamento", "catapulta" } },
                { "trees", false }, { "aneis", 2 }, { "bestas", new object[] { 14891, 14887, 14892 } }, { "fundo_equipe", "original" },
                { "fundo_inventario", "sombra" }, { "fundo_personagem", "original" }, { "grupo", "katanas" } };
            MostrarPainel(null);
            txtResumoYokebones.Text = "15 salvos neste jogo";
            txtResumoResolucao.Text = "2560 × 1000, em janela, interface em tamanho fixo";
            RbAtualizarAuto.IsChecked = true;
            await Gravar("6_painel");
            var anteriores = situacao.Dados["opcoes"];
            situacao.Dados["opcoes"] = OpcoesEscolhidas();
            situacao.Dados["versao"] = "v1.2.2";
            situacao.Dados["trocados"] = new object[] { "interfaces.pck", "surfaces.pck", "gfx.pck" };
            MostrarPainel(null);
            await Gravar("6_painel_apos_launcher");
            situacao.Dados["versao"] = info.Texto("versao");
            situacao.Dados["opcoes"] = anteriores;
            situacao.Dados["trocados"] = new object[] { "gfx.pck" };
            MostrarPainel(null);
            // painel: abas de opções e a barra de mudanças
            AbaInterface.IsChecked = true;
            await Gravar("6_painel_interface");
            Ampliavel.Abrir(VbPrevia);
            await Gravar("6_painel_ampliada_minimapa");
            FecharAmpliada();
            var chi = escolhasVisual.TryGetValue("chi", out var lc) ? lc.FirstOrDefault() : null;
            var imgChi = chi == null ? null : FindVisualChildren<Image>(chi).FirstOrDefault();
            if (imgChi != null) { Ampliavel.Abrir(imgChi); await Gravar("6_painel_ampliada_pequena"); FecharAmpliada(); }
            escolhasVisual["fundo_equipe"].First(x => (string)x.Tag == "sombra").IsChecked = true;
            escolhasVisual["grupo"].First(x => (string)x.Tag == "katanas").IsChecked = true;
            SvOpcoes.ScrollToEnd();
            await Gravar("6_painel_interface_mudancas");
            AbaEfeitos.IsChecked = true;
            RadAneis35.IsChecked = true;
            await Gravar("6_painel_efeitos_mudancas");
            CarregarOpcoes(salvas);
            AbaResumo.IsChecked = true;
            nova = new VersaoNova { Versao = "v1.2.0", Novidades = { "Primeira novidade de exemplo", "Segunda novidade de exemplo" } };
            MostrarPainel(null);
            await Gravar("7_painel_versao_nova");
            AbrirPasta();
            await Gravar("8_pasta_versao_nova");
            // abas Yokebones e Resolução, com dados de exemplo
            nova = null;
            MostrarPainel(null);
            AbaYokebones.IsChecked = true;
            Dictionary<string, object> P(string p, string c, string s) => new Dictionary<string, object> {
                { "pasta", p }, { "nome_classe", c }, { "nome_sexo", s }, { "existe_1_2_6", true } };
            var pastas = new List<Dictionary<string, object>> { P("00", "Guerreiro", "masculino"), P("01", "Guerreiro", "feminino"),
                P("10", "Mago", "masculino"), P("11", "Mago", "feminino"), P("31", "Feiticeira", "feminino"), P("40", "Bárbaro", "masculino"),
                P("60", "Arqueiro", "masculino"), P("61", "Arqueiro", "feminino"), P("70", "Sacerdote", "masculino"), P("71", "Sacerdote", "feminino") };
            Dictionary<string, object> Y(string p, string n, string d, bool v = true) => new Dictionary<string, object>(pastas.First(x => (string)x["pasta"] == p)) {
                { "nome", n }, { "data", d }, { "valida", v } };
            MostrarYokebones(new List<Dictionary<string, object>> { Y("01", "testwrf2", "2025-09-16T10:00:00"), Y("01", "yokewrf", "2025-09-15T10:00:00"),
                Y("11", "yokerosa", "2025-09-15T10:00:00"), Y("11", "yokerosa2", "2025-09-15T10:00:00"), Y("31", "testwff", "2025-09-16T10:00:00"),
                Y("60", "arkizao", "2026-02-28T10:00:00"), Y("71", "allentop", "2025-09-16T10:00:00", false) }, pastas);
            await Gravar("9_yokebones");
            _ = DialogoImportar(@"C:\Users\Jogador\Downloads\yokerosa.yokebone", "yokerosa", "11");
            await Gravar("10_importar_nome_existe");
            dlg?.TrySetResult("cancelar"); Veu.Visibility = Visibility.Collapsed;
            AbaResolucao.IsChecked = true;
            object[] Par(int l, int a) => new object[] { l, a };
            MostrarResolucao(new Dictionary<string, object> {
                { "largura", 2560 }, { "altura", 1000 }, { "tela_cheia", false }, { "escala_ligada", false }, { "pode_voltar", false },
                { "modos", new Dictionary<string, object> {
                    { "tela_cheia", new object[] { Par(800, 600), Par(1024, 768), Par(1280, 720), Par(1366, 768), Par(1600, 900), Par(1920, 1080), Par(2560, 1080) } },
                    { "janela_max", Par(2560, 1000) },
                    { "comuns", new object[] { Par(1280, 720), Par(1366, 768), Par(1600, 900), Par(1920, 1080), Par(2560, 1080) } },
                    { "monitores", new object[] {
                        new Dictionary<string, object> { { "numero", 1 }, { "principal", true }, { "largura", 2560 }, { "altura", 1080 },
                            { "tela_cheia", new object[] { Par(1024, 768), Par(1280, 720), Par(1366, 768), Par(1600, 900), Par(1920, 1080), Par(2560, 1080) } },
                            { "janela_max", Par(2560, 1000) },
                            { "comuns", new object[] { Par(1280, 720), Par(1366, 768), Par(1600, 900), Par(1920, 1080), Par(2560, 1080) } } },
                        new Dictionary<string, object> { { "numero", 2 }, { "principal", false }, { "largura", 1920 }, { "altura", 1080 },
                            { "tela_cheia", new object[] { Par(1024, 768), Par(1280, 720), Par(1366, 768), Par(1600, 900), Par(1920, 1080) } },
                            { "janela_max", Par(1920, 1000) },
                            { "comuns", new object[] { Par(1280, 720), Par(1366, 768), Par(1600, 900), Par(1920, 1080) } } } } } } },
                { "brilho", 100 } });
            await Gravar("11_resolucao");
            RadCheia.IsChecked = true; ChkEscala.IsChecked = true; Efeito();
            SvResolucao.ScrollToEnd();
            await Gravar("12_resolucao_escala");
            // extensões, com dados de exemplo (o texto real vem do manifesto de cada extensão)
            info.Obj("opcoes")["exemplo.ligado"] = new Dictionary<string, object> {
                { "valores", new object[] { false, true } }, { "padrao", false }, { "texto", "Recurso de exemplo" }, { "aba", "efeitos" },
                { "descricao", "Texto do manifesto da extensão, explicando o que o recurso faz no jogo." }, { "extensao", "exemplo" } };
            info.Dados["extensoes"] = new object[] {
                new Dictionary<string, object> { { "id", "exemplo" }, { "nome", "Extensão de exemplo" }, { "versao", "1.0.0" }, { "situacao", "ativa" } },
                new Dictionary<string, object> { { "id", "antiga" }, { "nome", "Outra extensão" }, { "versao", "0.9.0" }, { "situacao", "incompativel" } } };
            info.Dados["avisos"] = new object[] { "A extensão Outra extensão 0.9.0 não é compatível com a interface " + info.Texto("versao")
                                                  + " e ficou desligada até chegar uma versão compatível." };
            situacao.Dados["trocados"] = new object[0];
            var so = (Dictionary<string, object>)situacao.Dados["opcoes"];
            foreach (var k in new[] { "fundo_cla", "status", "chi" }) so[k] = "original";
            so["exemplo.ligado"] = true;
            MostrarPainel(null);
            txtResumoYokebones.Text = "15 salvos neste jogo";
            txtResumoResolucao.Text = "2560 × 1000, em janela, interface em tamanho fixo";
            AbaResumo.IsChecked = true;
            SvResumo.ScrollToEnd();
            await Gravar("13_extensoes_resumo");
            AbaEfeitos.IsChecked = true;
            SvEfeitos.ScrollToEnd();
            await Gravar("13_extensoes_efeitos");
            PnlExtEfeitos.Children.OfType<CheckBox>().First().IsChecked = false;
            await Gravar("13_extensoes_efeitos_mudanca");
            info.Dados["extensoes"] = new object[0]; info.Dados["avisos"] = new object[0];
            info.Obj("opcoes").Remove("exemplo.ligado");
            ((Dictionary<string, object>)situacao.Dados["opcoes"]).Remove("exemplo.ligado");
            MostrarPainel(null);
            AbaResumo.IsChecked = true;
            SvResumo.ScrollToEnd();
            await Gravar("13_extensoes_nenhuma");
            await ImagensTesouro();
            Application.Current.Shutdown();
        }

        async Task Gravar(string nome)
        {
            await Dispatcher.InvokeAsync(() => { }, System.Windows.Threading.DispatcherPriority.ApplicationIdle);
            var b = new RenderTargetBitmap((int)Raiz.ActualWidth, (int)Raiz.ActualHeight, 96, 96, PixelFormats.Pbgra32);
            b.Render(Raiz);
            var enc = new PngBitmapEncoder();
            enc.Frames.Add(BitmapFrame.Create(b));
            using (var f = File.Create(Path.Combine(imagens, nome + ".png"))) enc.Save(f);
        }
    }
}
