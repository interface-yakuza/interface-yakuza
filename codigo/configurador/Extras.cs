using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media.Imaging;

namespace ConfiguradorYakuza
{
    /// <summary>Abas Yokebones e Resolução do painel.</summary>
    public partial class JanelaPrincipal
    {
        // ------------------------------------------------------------ abas e faixa lateral

        string abaCarregada;  // "pasta|aba" já lida do motor, para não reler a cada clique

        string AbaAtual() => AbaInterface.IsChecked == true ? "interface" : AbaEfeitos.IsChecked == true ? "efeitos"
            : AbaSkins.IsChecked == true ? "skins" : AbaYokebones.IsChecked == true ? "yokebones"
            : AbaResolucao.IsChecked == true ? "resolucao" : AbaTesouro.IsChecked == true ? "tesouro"
            : abasExt.Where(x => x.aba.IsChecked == true).Select(x => (string)x.aba.Tag).FirstOrDefault() ?? "resumo";

        /// <summary>Faixa lateral da aba (Resumo e as outras páginas: a de sempre).</summary>
        void TrocarLateral(string aba)
        {
            string arq = aba == "interface" || aba == "efeitos" || aba == "skins" || aba == "yokebones" || aba == "resolucao"
                         || aba == "tesouro"
                ? "lateral_" + aba + ".jpg" : "lateral.jpg";
            ImgLateral.Source = new BitmapImage(new Uri("pack://application:,,,/recursos/" + arq));
        }

        /// <summary>A roda do mouse sobre as abas rola a barra para o lado.</summary>
        void SvAbas_PreviewMouseWheel(object sender, System.Windows.Input.MouseWheelEventArgs e)
        {
            if (SvAbas.ScrollableWidth <= 0) return;
            SvAbas.ScrollToHorizontalOffset(SvAbas.HorizontalOffset - e.Delta / 2.0);
            e.Handled = true;
        }

        async void Aba_Checked(object sender, RoutedEventArgs e)
        {
            if (!IsLoaded) return;
            (sender as FrameworkElement)?.BringIntoView();  // a aba escolhida entra na parte visível da barra
            await MostrarAba(false);
        }

        /// <summary>Mostra a aba escolhida; recarregar=true relê os dados do motor mesmo que já lidos.</summary>
        async Task MostrarAba(bool recarregar)
        {
            FecharAmpliada();
            string aba = AbaAtual();
            SvResumo.Visibility = aba == "resumo" ? Visibility.Visible : Visibility.Collapsed;
            SvOpcoes.Visibility = aba == "interface" ? Visibility.Visible : Visibility.Collapsed;
            SvEfeitos.Visibility = aba == "efeitos" ? Visibility.Visible : Visibility.Collapsed;
            SvSkins.Visibility = aba == "skins" ? Visibility.Visible : Visibility.Collapsed;
            PnlAbaYokebones.Visibility = aba == "yokebones" ? Visibility.Visible : Visibility.Collapsed;
            SvResolucao.Visibility = aba == "resolucao" ? Visibility.Visible : Visibility.Collapsed;
            PnlAbaTesouro.Visibility = aba == "tesouro" ? Visibility.Visible : Visibility.Collapsed;
            foreach (var (_, conteudo, _) in abasExt)
                conteudo.Visibility = (string)conteudo.Tag == aba ? Visibility.Visible : Visibility.Collapsed;
            if (PagPainel.Visibility == Visibility.Visible) TrocarLateral(aba);
            if (instalando) Passo(); else Mudou();
            if ((aba != "yokebones" && aba != "resolucao") || imagens != null) return;
            string chave = jogo + "|" + aba;
            if (!recarregar && abaCarregada == chave) return;
            abaCarregada = chave;
            if (aba == "yokebones") await CarregarYokebones();
            else await CarregarResolucao();
        }

        // ------------------------------------------------------------ diálogo sobre a janela

        TaskCompletionSource<string> dlg;

        TextBlock Paragrafo(string texto, string estilo = null)
        {
            var t = new TextBlock { Text = texto, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 8) };
            if (estilo != null) t.Style = (Style)FindResource(estilo);
            return t;
        }

        Border AvisoAmbar(string texto) => new Border
        {
            Background = Cor("PainelClaro"), BorderBrush = new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromRgb(0xE8, 0xB0, 0x4A)),
            BorderThickness = new Thickness(3, 0, 0, 0), Padding = new Thickness(12, 9, 12, 9), Margin = new Thickness(0, 6, 0, 0),
            Child = new TextBlock { Text = texto, TextWrapping = TextWrapping.Wrap, FontSize = 13 }
        };

        /// <summary>Troca os botões do diálogo aberto; o clique devolve o id.</summary>
        void BotoesDialogo(params (string id, string texto, bool principal)[] botoes)
        {
            PnlDlgBotoes.Children.Clear();
            foreach (var b in botoes)
            {
                var bt = new Button { Content = b.texto, Style = (Style)FindResource(b.principal ? "Principal" : "Secundario"),
                                      Margin = new Thickness(10, 0, 0, 0) };
                System.Windows.Automation.AutomationProperties.SetAutomationId(bt, "Dlg_" + b.id);
                string id = b.id;
                bt.Click += (s, e) => { var t = dlg; dlg = null; Veu.Visibility = Visibility.Collapsed; t?.TrySetResult(id); };
                PnlDlgBotoes.Children.Add(bt);
                if (b.principal) bt.Loaded += (s, e) => bt.Focus();
            }
        }

        Task<string> Dialogo(string titulo, IEnumerable<UIElement> corpo, params (string id, string texto, bool principal)[] botoes)
        {
            FecharAmpliada();  // o diálogo nunca fica por baixo da imagem ampliada
            dlg?.TrySetResult("cancelar");
            dlg = new TaskCompletionSource<string>();
            TxtDlgTitulo.Text = titulo;
            PnlDlgCorpo.Children.Clear();
            foreach (var c in corpo) PnlDlgCorpo.Children.Add(c);
            BotoesDialogo(botoes);
            Veu.Visibility = Visibility.Visible;
            return dlg.Task;
        }

        Task<string> Mensagem(string titulo, string texto, string nota = null)
        {
            var corpo = new List<UIElement> { Paragrafo(texto) };
            if (nota != null) corpo.Add(Paragrafo(nota, "Nota"));
            return Dialogo(titulo, corpo, ("ok", "Entendi", true));
        }

        /// <summary>Roda o comando; com o jogo aberto, pergunta e tenta de novo até o jogador desistir.</summary>
        async Task<Resultado> ComJogoFechado(string porque, Func<Task<Resultado>> f)
        {
            while (true)
            {
                var r = await f();
                if (r.Codigo != "jogo_aberto") return r;
                var resp = await Dialogo("Feche o jogo", new UIElement[] { Paragrafo(porque) },
                                         ("cancelar", "Cancelar", false), ("de_novo", "Tentar de novo", true));
                if (resp != "de_novo") return r;
            }
        }

        // ------------------------------------------------------------ Yokebones

        List<Dictionary<string, object>> yokebones = new List<Dictionary<string, object>>();
        List<Dictionary<string, object>> pastasYokebones = new List<Dictionary<string, object>>();

        static string T(Dictionary<string, object> d, string k) => d.TryGetValue(k, out var v) && v != null ? v.ToString() : "";

        static string NomePasta(Dictionary<string, object> p) => T(p, "nome_classe") + " " + T(p, "nome_sexo");

        async Task CarregarYokebones()
        {
            PnlYokebones.Children.Clear();
            PnlYokebones.Children.Add(Paragrafo("Lendo os Yokebones…", "Nota"));
            var r = await Motor.Rodar("aparencias", jogo, null, false, null, false);
            if (!r.Ok) { PnlYokebones.Children.Clear(); PnlYokebones.Children.Add(Aviso(r.Mensagem)); return; }
            MostrarYokebones(Lista(r.Dados["aparencias"]).OfType<Dictionary<string, object>>().ToList(),
                             Lista(r.Dados["pastas"]).OfType<Dictionary<string, object>>().ToList());
        }

        void MostrarYokebones(List<Dictionary<string, object>> lista, List<Dictionary<string, object>> pastas)
        {
            yokebones = lista;
            pastasYokebones = pastas;
            // pastas fora da 1.2.6 que tenham algo (ex.: copiadas de outro jogo) também aparecem
            foreach (var y in lista)
                if (!pastasYokebones.Any(p => T(p, "pasta") == T(y, "pasta")))
                    pastasYokebones.Add(new Dictionary<string, object> { { "pasta", y["pasta"] }, { "nome_classe", y["nome_classe"] }, { "nome_sexo", y["nome_sexo"] } });
            string antes = (CmbFiltro.SelectedItem as ComboBoxItem)?.Tag as string ?? "";
            CmbFiltro.SelectionChanged -= CmbFiltro_SelectionChanged;
            CmbFiltro.Items.Clear();
            CmbFiltro.Items.Add(new ComboBoxItem { Content = "Todas as classes", Tag = "" });
            foreach (var p in pastasYokebones) CmbFiltro.Items.Add(new ComboBoxItem { Content = NomePasta(p), Tag = T(p, "pasta") });
            CmbFiltro.SelectedItem = CmbFiltro.Items.OfType<ComboBoxItem>().FirstOrDefault(i => (string)i.Tag == antes) ?? CmbFiltro.Items[0];
            CmbFiltro.SelectionChanged += CmbFiltro_SelectionChanged;
            ListarYokebones();
        }

        void CmbFiltro_SelectionChanged(object sender, SelectionChangedEventArgs e) => ListarYokebones();

        static string Data(string iso) =>
            DateTime.TryParse(iso, CultureInfo.InvariantCulture, DateTimeStyles.None, out var d) ? d.ToString("dd/MM/yyyy") : "";

        void ListarYokebones()
        {
            string filtro = (CmbFiltro.SelectedItem as ComboBoxItem)?.Tag as string ?? "";
            PnlYokebones.Children.Clear();
            int n = 0;
            foreach (var p in pastasYokebones)
            {
                string pasta = T(p, "pasta");
                if (filtro != "" && filtro != pasta) continue;
                var itens = yokebones.Where(y => T(y, "pasta") == pasta).ToList();
                if (itens.Count == 0 && filtro == "") continue;
                n += itens.Count;
                var cab = new TextBlock { Margin = new Thickness(0, 4, 0, 4), Foreground = Cor("Creme"), FontWeight = FontWeights.SemiBold };
                cab.Inlines.Add(new System.Windows.Documents.Run(NomePasta(p) + "  "));
                cab.Inlines.Add(new System.Windows.Documents.Run(itens.Count + (itens.Count == 1 ? " Yokebone" : " Yokebones"))
                                { Foreground = Cor("Apagado"), FontWeight = FontWeights.Normal, FontSize = 12 });
                PnlYokebones.Children.Add(cab);
                var caixa = new StackPanel { Margin = new Thickness(0, 0, 0, 10) };
                if (itens.Count == 0)
                    caixa.Children.Add(LinhaYokebone(new TextBlock { Text = "Nenhum Yokebone salvo nesta classe.", Style = (Style)FindResource("Nota") }, ""));
                foreach (var y in itens)
                {
                    bool valida = y.TryGetValue("valida", out var v) && v is bool b && b;
                    var nome = new TextBlock { Text = T(y, "nome"), TextTrimming = TextTrimming.CharacterEllipsis, TextWrapping = TextWrapping.NoWrap,
                                               VerticalAlignment = VerticalAlignment.Center };
                    if (!valida) { nome.Text += "  (arquivo danificado)"; nome.Foreground = Cor("Apagado"); }
                    var item = y;
                    var botoes = new List<Button>();
                    if (valida)
                    {
                        var exp = new Button { Content = "Exportar…", Style = (Style)FindResource("Secundario"), Padding = new Thickness(12, 4, 12, 4),
                                               FontSize = 12.5 };
                        exp.Click += async (s, e) => await Exportar(item);
                        System.Windows.Automation.AutomationProperties.SetName(exp, "Exportar " + T(y, "nome"));
                        botoes.Add(exp);
                    }
                    var exc = new Button { Content = "Excluir", Style = (Style)FindResource("Secundario"), Padding = new Thickness(12, 4, 12, 4),
                                           FontSize = 12.5, Margin = new Thickness(8, 0, 0, 0) };
                    exc.Click += async (s, e) => await Excluir(item);
                    System.Windows.Automation.AutomationProperties.SetName(exc, "Excluir " + T(y, "nome"));
                    System.Windows.Automation.AutomationProperties.SetAutomationId(exc, "Excluir_" + T(y, "pasta") + "_" + T(y, "nome"));
                    botoes.Add(exc);
                    caixa.Children.Add(LinhaYokebone(nome, Data(T(y, "data")), botoes.ToArray()));
                }
                PnlYokebones.Children.Add(caixa);
            }
            if (PnlYokebones.Children.Count == 0)
                PnlYokebones.Children.Add(Paragrafo("Nenhum Yokebone salvo neste jogo. Salve uma aparência na criação ou na edição do personagem, ou importe o de outro jogador.", "Nota"));
            TxtContagem.Text = n + (n == 1 ? " Yokebone" : " Yokebones");
        }

        Border LinhaYokebone(UIElement nome, string data, params Button[] botoes)
        {
            var g = new Grid();
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            g.Children.Add(nome);
            var d = new TextBlock { Text = data, Style = (Style)FindResource("Nota"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(14, 0, 14, 0) };
            Grid.SetColumn(d, 1); g.Children.Add(d);
            var bs = new StackPanel { Orientation = Orientation.Horizontal };
            foreach (var b in botoes) bs.Children.Add(b);
            Grid.SetColumn(bs, 2); g.Children.Add(bs);
            return new Border { Background = Cor("Painel"), BorderBrush = Cor("Linha"), BorderThickness = new Thickness(1), Margin = new Thickness(0, 0, 0, -1),
                                Padding = new Thickness(12, 6, 12, 6), MinHeight = 40, Child = g };
        }

        async Task Exportar(Dictionary<string, object> y)
        {
            var d = new Microsoft.Win32.SaveFileDialog
            {
                // .ini é o formato dos sites de Yokebones; .yokebone leva a classe, mas só o Configurador Yakuza abre
                Title = "Exportar Yokebone", FileName = T(y, "nome"), DefaultExt = ".ini",
                Filter = "Arquivo .ini, como nos sites de Yokebones (*.ini)|*.ini|Yokebone do Configurador Yakuza (*.yokebone)|*.yokebone",
                FilterIndex = 1, AddExtension = true, OverwritePrompt = true,
                InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments)
            };
            if (d.ShowDialog(this) != true) return;
            string destino = d.FileName;
            string ext = d.FilterIndex == 2 ? ".yokebone" : ".ini";
            if (!destino.EndsWith(ext, StringComparison.OrdinalIgnoreCase)) destino = Path.ChangeExtension(destino, ext);
            var r = await Motor.Rodar("exportar-aparencia", jogo, null, false, null, false,
                                      "--pasta", T(y, "pasta"), "--nome", T(y, "nome"), "--destino", destino);
            if (!r.Ok) { await Mensagem("Não foi possível exportar", r.Mensagem); return; }
            if (r.Texto("formato") == "ini")
                await Mensagem("Yokebone exportado", "Arquivo salvo em:\n" + r.Texto("arquivo"),
                               "É o formato dos sites de Yokebones e serve em qualquer lugar. Ele não diz a classe: quem importar escolhe a classe e o sexo (" + NomePasta(y) + ").");
            else
                await Mensagem("Yokebone exportado", "Arquivo salvo em:\n" + r.Texto("arquivo"),
                               "Atenção: o .yokebone só abre no Configurador Yakuza (ele já leva a classe e o sexo). Para sites ou para quem não usa o Configurador, exporte como .ini.");
        }

        async Task Excluir(Dictionary<string, object> y)
        {
            var resp = await Dialogo("Excluir Yokebone", new UIElement[]
            {
                Paragrafo($"Excluir \"{T(y, "nome")}\" ({NomePasta(y)})? Ele some da lista do jogo."),
                Paragrafo("Uma cópia fica guardada na pasta do Configurador, por segurança.", "Nota")
            }, ("cancelar", "Cancelar", false), ("excluir", "Excluir", true));
            if (resp != "excluir") return;
            var r = await ComJogoFechado("O jogo precisa estar fechado para excluir um Yokebone.",
                () => Motor.Rodar("excluir-aparencia", jogo, null, false, null, false, "--pasta", T(y, "pasta"), "--nome", T(y, "nome")));
            if (!r.Ok) { if (r.Codigo != "jogo_aberto") await Mensagem("Não foi possível excluir", r.Mensagem); return; }
            await CarregarYokebones();
        }

        bool ExisteYokebone(string pasta, string nome) =>
            yokebones.Any(y => T(y, "pasta") == pasta && string.Equals(T(y, "nome"), nome, StringComparison.OrdinalIgnoreCase));

        string NomeLivre(string pasta, string nome)
        {
            for (int i = 2; ; i++) { string n = nome + " " + i; if (!ExisteYokebone(pasta, n)) return n; }
        }

        async void BtnImportar_Click(object sender, RoutedEventArgs e)
        {
            var d = new Microsoft.Win32.OpenFileDialog
            {
                Title = "Importar Yokebone", Filter = "Yokebone (*.yokebone; *.ini)|*.yokebone;*.ini", CheckFileExists = true,
                InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments)
            };
            if (d.ShowDialog(this) != true) return;
            var lido = await Motor.Rodar("ler-aparencia", jogo, null, false, null, false, "--arquivo", d.FileName);
            if (!lido.Ok)
            {
                await Mensagem("Não é um Yokebone", lido.Mensagem,
                               "Nada foi gravado. Yokebones de outras versões do jogo (classes que não existem na 1.2.6) não servem.");
                return;
            }
            await DialogoImportar(d.FileName, lido.Texto("nome"), lido.Texto("pasta"));
        }

        async Task DialogoImportar(string arquivo, string nomeOrigem, string origem)
        {
            var dOrigem = pastasYokebones.FirstOrDefault(p => T(p, "pasta") == origem);
            var ficha = new Border { Background = Cor("PainelClaro"), BorderBrush = Cor("Linha"), BorderThickness = new Thickness(1),
                                     Padding = new Thickness(12, 10, 12, 10), Margin = new Thickness(0, 0, 0, 10) };
            var fs = new StackPanel();
            fs.Children.Add(new TextBlock { Text = Path.GetFileName(arquivo), Foreground = System.Windows.Media.Brushes.White, FontWeight = FontWeights.SemiBold,
                                            TextTrimming = TextTrimming.CharacterEllipsis });
            fs.Children.Add(new TextBlock { Text = origem == "" ? "Arquivo solto: não diz para qual classe foi feito." : "Feito para " + NomePasta(dOrigem ?? new Dictionary<string, object>()),
                                            Style = (Style)FindResource("Nota") });
            ficha.Child = fs;
            var cmb = new ComboBox();
            System.Windows.Automation.AutomationProperties.SetName(cmb, "Classe e sexo");
            foreach (var p in pastasYokebones.Where(p => !(p.TryGetValue("existe_1_2_6", out var x) && x is bool b && !b)))
                cmb.Items.Add(new ComboBoxItem { Content = NomePasta(p), Tag = T(p, "pasta") });
            cmb.SelectedItem = cmb.Items.OfType<ComboBoxItem>().FirstOrDefault(i => (string)i.Tag == origem);
            var txtNome = new TextBox { Text = nomeOrigem };
            System.Windows.Automation.AutomationProperties.SetName(txtNome, "Nome no jogo");
            var avisos = new StackPanel();
            var corpo = new List<UIElement>
            {
                ficha,
                new TextBlock { Text = origem == "" ? "Para qual classe e sexo?" : "Classe e sexo", Foreground = Cor("Creme"), FontSize = 13, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 0, 0, 4) },
                cmb,
                new TextBlock { Text = "Nome no jogo", Foreground = Cor("Creme"), FontSize = 13, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 10, 0, 4) },
                txtNome, avisos
            };
            string destino = "", nome = "", sugestao = null;
            bool outra = false, existe = false;
            void Atualizar()
            {
                destino = (cmb.SelectedItem as ComboBoxItem)?.Tag as string ?? "";
                nome = txtNome.Text.Trim();
                outra = origem != "" && destino != "" && destino != origem;
                existe = destino != "" && nome != "" && ExisteYokebone(destino, nome);
                avisos.Children.Clear();
                if (outra)
                    avisos.Children.Add(AvisoAmbar($"Este Yokebone foi feito para {NomePasta(dOrigem)}. Em {(cmb.SelectedItem as ComboBoxItem)?.Content} o rosto e o corpo podem ficar diferentes. Ainda assim, quer gravar?"));
                if (existe)
                {
                    sugestao = NomeLivre(destino, nome);
                    avisos.Children.Add(AvisoAmbar($"Já existe um Yokebone {nome} em {(cmb.SelectedItem as ComboBoxItem)?.Content}. Substituir guarda o antigo no Configurador (dá para recuperar)."));
                }
                var bts = new List<(string, string, bool)> { ("cancelar", "Cancelar", false) };
                if (existe) bts.Add(("outro_nome", $"Gravar como \"{sugestao}\"", false));
                bts.Add(("gravar", existe ? "Substituir" : outra ? "Gravar mesmo assim" : "Importar", true));
                BotoesDialogo(bts.ToArray());
                var principal = PnlDlgBotoes.Children.OfType<Button>().Last();
                principal.IsEnabled = destino != "" && nome != "";
            }
            var tarefa = Dialogo("Importar Yokebone", corpo);
            cmb.SelectionChanged += (s, e) => Atualizar();
            txtNome.TextChanged += (s, e) => Atualizar();
            Atualizar();
            string resp = await tarefa;
            if (resp == "cancelar") return;
            var args = new List<string> { "--arquivo", arquivo, "--pasta", destino, "--nome", resp == "outro_nome" ? sugestao : nome };
            if (resp == "gravar" && existe) args.Add("--substituir");
            bool aceitar = outra;
            var r = await ComJogoFechado("O jogo está aberto. Feche-o para importar o Yokebone: ele só lê a lista ao abrir.",
                                         () => Motor.Rodar("importar-aparencia", jogo, null, aceitar, null, true, args.ToArray()));
            if (r.Codigo == "jogo_aberto") return;
            if (!r.Ok) { await Mensagem("Não foi possível importar", r.Mensagem, "Nada foi gravado."); return; }
            await CarregarYokebones();
            await Mensagem("Yokebone importado", $"{r.Texto("nome")} já está em {r.Texto("nome_classe")} {r.Texto("nome_sexo")}.",
                           "No jogo, ele aparece na lista de aparências salvas da criação ou da edição do personagem.");
        }

        // ------------------------------------------------------------ Resolução

        Dictionary<string, object> res;          // resultado de "resolucao"
        string modo = "janela", escolha = "max";
        int maxL = 1920, maxA = 1040;
        bool montandoRes;

        static int I(object v) => Convert.ToInt32(v, CultureInfo.InvariantCulture);

        static List<int[]> Pares(object v) =>
            Lista(v).Select(x => Lista(x).Select(I).ToArray()).Where(p => p.Length == 2).ToList();

        async Task CarregarResolucao()
        {
            PnlResMsg.Children.Clear();
            var r = await Motor.Rodar("resolucao", jogo, null, false, null, false);
            if (!r.Ok)
            {
                res = null;
                foreach (var c in new UIElement[] { RadJanela, RadCheia, PnlTamanhos, PnlOutro, PnlEscala, BtnAplicarRes, BtnVoltarRes }) c.IsEnabled = false;
                TxtResAtual.Text = "—"; TxtModoAtual.Text = "—"; TxtEscalaAtual.Text = "—";
                PnlResMsg.Children.Add(Aviso(r.Mensagem));
                return;
            }
            MostrarResolucao(r.Dados);
        }

        void MostrarResolucao(Dictionary<string, object> dados)
        {
            res = dados;
            foreach (var c in new UIElement[] { RadJanela, RadCheia, PnlTamanhos, PnlOutro, PnlEscala, BtnAplicarRes }) c.IsEnabled = true;
            int l = I(res["largura"]), a = I(res["altura"]);
            bool cheia = res["tela_cheia"] is bool b && b;
            var modos = (Dictionary<string, object>)res["modos"];
            monitores = modos.TryGetValue("monitores", out var mv) ? Lista(mv).OfType<Dictionary<string, object>>().ToList()
                                                                  : new List<Dictionary<string, object>>();
            if (monitores.Count == 0) monitores.Add(modos);  // motor antigo: só o principal
            int antes = monitor == null ? 0 : I(monitor.TryGetValue("numero", out var na) ? na : 0);
            monitor = monitores.FirstOrDefault(m => m.TryGetValue("numero", out var nm) && I(nm) == antes) ?? monitores[0];
            montandoRes = true;
            CmbMonitor.Items.Clear();
            foreach (var m in monitores)
            {
                bool principal = m.TryGetValue("principal", out var pr) && pr is bool pb2 && pb2;
                string tam = m.ContainsKey("largura") ? $" — {I(m["largura"])} × {I(m["altura"])}" : "";
                CmbMonitor.Items.Add(new ComboBoxItem { Content = $"Monitor {(m.TryGetValue("numero", out var n) ? I(n) : 1)}{(principal ? " (principal)" : "")}{tam}", Tag = m });
            }
            CmbMonitor.SelectedIndex = monitores.IndexOf(monitor);
            montandoRes = false;
            PnlMonitor.Visibility = monitores.Count > 1 ? Visibility.Visible : Visibility.Collapsed;
            LimitesDoMonitor();
            TxtResAtual.Text = $"{l} × {a}";
            TxtModoAtual.Text = cheia ? "Tela cheia" : "Em janela";
            bool? esc = res.TryGetValue("escala_ligada", out var ev) && ev is bool eb ? eb : (bool?)null;
            PnlEscalaAtual.Visibility = PnlEscala.Visibility = esc == null ? Visibility.Collapsed : Visibility.Visible;
            TxtEscalaAtual.Text = esc == true ? "Aumenta junto" : "Tamanho fixo";
            ChkEscala.IsChecked = esc == true;
            BtnVoltarRes.IsEnabled = res.TryGetValue("pode_voltar", out var pv) && pv is bool pb && pb;
            modo = cheia ? "cheia" : "janela";
            string atual = $"{l}x{a}";
            escolha = Opcoes(modo).Contains(atual) ? atual : !cheia && l == maxL && a == maxA ? "max" : cheia ? "1920x1080" : "outra";
            TxtLargura.Text = l.ToString(); TxtAltura.Text = a.ToString();
            montandoRes = true;
            (cheia ? RadCheia : RadJanela).IsChecked = true;
            montandoRes = false;
            Tamanhos();
        }

        /// <summary>"LxA" de cada tamanho oferecido no modo (sem o "max" e o "outra" da janela).</summary>
        List<Dictionary<string, object>> monitores = new List<Dictionary<string, object>>();
        Dictionary<string, object> monitor;

        void LimitesDoMonitor()
        {
            var jm = Pares(new[] { monitor["janela_max"] }).FirstOrDefault();
            if (jm != null) { maxL = jm[0]; maxA = jm[1]; }
        }

        void CmbMonitor_SelectionChanged(object sender, SelectionChangedEventArgs e)
        {
            if (montandoRes || res == null || !(CmbMonitor.SelectedItem is ComboBoxItem it)) return;
            monitor = (Dictionary<string, object>)it.Tag;
            LimitesDoMonitor();
            var op = Opcoes(modo);
            escolha = modo == "janela" ? "max" : op.Contains("1920x1080") ? "1920x1080" : op.LastOrDefault() ?? "";
            Tamanhos();
        }

        List<string> Opcoes(string m)
        {
            var modos = monitor;
            if (modos == null) return new List<string>();
            var lst = m == "cheia" ? Pares(modos["tela_cheia"]).Where(p => p[0] >= 1024 && p[1] >= 720)
                                   : Pares(modos["comuns"]).Where(p => p[0] <= maxL && p[1] <= maxA && !(p[0] == maxL && p[1] == maxA));
            return lst.Select(p => $"{p[0]}x{p[1]}").Distinct().ToList();
        }

        void Modo_Checked(object sender, RoutedEventArgs e)
        {
            if (montandoRes || res == null) return;
            modo = RadCheia.IsChecked == true ? "cheia" : "janela";
            var op = Opcoes(modo);
            escolha = modo == "janela" ? "max" : op.Contains("1920x1080") ? "1920x1080" : op.LastOrDefault() ?? "";
            Tamanhos();
        }

        RadioButton Chip(string valor, string texto, string extra = null)
        {
            var c = new RadioButton { Style = (Style)FindResource("Chip"), GroupName = "Tamanho", Tag = valor, IsChecked = escolha == valor };
            var t = new TextBlock { Text = texto, TextWrapping = TextWrapping.NoWrap };
            if (extra != null) t.Inlines.Add(new System.Windows.Documents.Run("  " + extra) { Foreground = Cor("Apagado"), FontSize = 12 });
            c.Content = t;
            System.Windows.Automation.AutomationProperties.SetAutomationId(c, "Tam_" + valor);
            c.Checked += (s, e) => { escolha = valor; PnlOutro.Visibility = valor == "outra" ? Visibility.Visible : Visibility.Collapsed; Efeito(); };
            return c;
        }

        void Tamanhos()
        {
            // em tela cheia o jogo aplica o brilho dele (Gamma); em janela, não
            int? brilho = res != null && res.TryGetValue("brilho", out var bv) && bv != null ? I(bv) : (int?)null;
            BrdBrilho.Visibility = modo == "cheia" && brilho != null ? Visibility.Visible : Visibility.Collapsed;
            TxtBrilho.Text = $"Em tela cheia o jogo aplica o brilho dele (\"Gamma\"), que hoje está em {brilho} de 100" +
                             (brilho >= 100 ? ", o máximo" : brilho >= 90 ? ", quase no máximo" : "") +
                             ". Em janela ele não faz efeito. Para ajustar, use o controle \"Gamma\" nas configurações do jogo (Sistema).";
            PnlTamanhos.Children.Clear();
            if (modo == "janela") PnlTamanhos.Children.Add(Chip("max", $"{maxL} × {maxA}", "maior que cabe"));
            foreach (var o in Opcoes(modo)) PnlTamanhos.Children.Add(Chip(o, o.Replace("x", " × ")));
            if (modo == "janela") PnlTamanhos.Children.Add(Chip("outra", "Outro…"));
            PnlOutro.Visibility = modo == "janela" && escolha == "outra" ? Visibility.Visible : Visibility.Collapsed;
            TxtLimite.Text = $"de 640 × 480 até {maxL} × {maxA}";
            Efeito();
        }

        /// <summary>Tamanho escolhido; null se o digitado for inválido.</summary>
        int[] Escolhido()
        {
            if (escolha == "max") return new[] { maxL, maxA };
            if (escolha == "outra")
                return int.TryParse(TxtLargura.Text.Trim(), out int l) && int.TryParse(TxtAltura.Text.Trim(), out int a)
                       && l >= 640 && a >= 480 && l <= maxL && a <= maxA ? new[] { l, a } : null;
            var p = escolha.Split('x');
            return p.Length == 2 && int.TryParse(p[0], out int x) && int.TryParse(p[1], out int y) ? new[] { x, y } : null;
        }

        static double Fator(int l, int a) => Math.Max(0.78, Math.Min(1.5, Math.Min(l / 1024.0, a / 768.0)));

        void Outro_TextChanged(object sender, TextChangedEventArgs e) { if (IsLoaded) Efeito(); }

        void ChkEscala_Click(object sender, RoutedEventArgs e) => Efeito();

        void Efeito()
        {
            var t = Escolhido();
            BtnAplicarRes.IsEnabled = res != null && t != null;
            if (t == null) { TxtEfeitoEscala.Text = escolha == "outra" ? $"Digite um tamanho entre 640 × 480 e {maxL} × {maxA}." : ""; return; }
            double f = Fator(t[0], t[1]);
            int pct = (int)Math.Round((f - 1) * 100);
            string quanto = pct > 0 ? pct + "% maior" : pct < 0 ? -pct + "% menor" : "do mesmo tamanho";
            TxtEfeitoEscala.Text = ChkEscala.IsChecked == true
                ? $"Em {t[0]} × {t[1]} a interface fica {quanto} ({f.ToString("0.00", new CultureInfo("pt-BR"))}×)."
                : $"Em {t[0]} × {t[1]}, ligada, a interface ficaria {quanto}.";
        }

        async void BtnAplicarRes_Click(object sender, RoutedEventArgs e)
        {
            var t = Escolhido();
            if (t == null || res == null) return;
            bool cheia = modo == "cheia";
            var args = new List<string> { "--largura", t[0].ToString(), "--altura", t[1].ToString(), "--tela-cheia", cheia ? "1" : "0" };
            bool escala = PnlEscala.Visibility == Visibility.Visible && ChkEscala.IsChecked == true;
            if (PnlEscala.Visibility == Visibility.Visible) args.AddRange(new[] { "--escala", escala ? "1" : "0" });
            await GravarResolucao("gravar-resolucao", args.ToArray(),
                                  $"Resolução trocada para {t[0]} × {t[1]}, {(cheia ? "em tela cheia" : "em janela")}" +
                                  (PnlEscala.Visibility == Visibility.Visible ? $", interface {(escala ? "aumentando junto" : "em tamanho fixo")}" : "") +
                                  ". Abra o jogo para ver.");
        }

        async void BtnVoltarRes_Click(object sender, RoutedEventArgs e) =>
            await GravarResolucao("voltar-resolucao", new string[0], null);

        async Task GravarResolucao(string comando, string[] args, string sucesso)
        {
            PnlResMsg.Children.Clear();
            BtnAplicarRes.IsEnabled = BtnVoltarRes.IsEnabled = false;
            ocupado = true;
            try
            {
                var r = await ComJogoFechado("O jogo está aberto. Feche-o para mudar a resolução: ele regrava a configuração ao fechar e desfaria a troca.",
                                             () => Motor.Rodar(comando, jogo, null, false, null, true, args));
                if (!r.Ok)
                {
                    if (r.Codigo != "jogo_aberto") PnlResMsg.Children.Add(Aviso(r.Mensagem));
                    MostrarResolucao(res);
                    return;
                }
                // com a escala ligada, o radar do minimapa depende da resolução: refaz sem falar disso com o jogador
                string falhou = null;
                if (r.Verdadeiro("refazer_radar")) falhou = await RefazerRadar(r.Texto("tela_do_jogo"));
                await CarregarResolucao();
                if (sucesso == null) sucesso = $"Resolução de antes devolvida: {TxtResAtual.Text}, {TxtModoAtual.Text.ToLower()}.";
                PnlResMsg.Children.Add(Linha("✔", "Verde", sucesso));
                if (falhou != null) PnlResMsg.Children.Add(Aviso("Não consegui atualizar a interface para a resolução nova (" + falhou + "). Feche o jogo e use "
                                                                     + (interfaceTrocada ? "Aplicar, no Resumo." : (Desatualizado() ? "Atualizar" : "Reparar") + ", no rodapé.")));
                MostrarVersao();  // o motivo de reparo pode ter mudado com a troca
            }
            finally { ocupado = false; }
        }

        /// <summary>Reaplica a interface com a tela nova (as mesmas opções). Devolve a mensagem de erro, ou null.</summary>
        async Task<string> RefazerRadar(string tela)
        {
            situacao = await Motor.Rodar("situacao", jogo, null, false, null, false);
            if (!situacao.Ok || !situacao.Verdadeiro("instalado")) return null;
            var o = new Dictionary<string, object>();
            var padrao = info.Obj("opcoes");
            foreach (var k in OpcoesAtuais()) if (padrao.ContainsKey(k.Key)) o[k.Key] = k.Value;
            o["tela"] = tela;
            var r = await Motor.Rodar("aplicar", jogo, Motor.Json(o), false, null, true);  // sem aceitar avisos sozinho
            situacao = await Motor.Rodar("situacao", jogo, null, false, null, false);
            return r.Ok ? null : r.Mensagem;
        }
    }
}
