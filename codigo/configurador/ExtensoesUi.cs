using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;

namespace ConfiguradorYakuza
{
    /// <summary>Extensões (.yakext): importar e remover no Resumo e os recursos delas nas abas. O motor confere a
    /// assinatura; aqui só se mostra o que ele diz. Nada é específico de uma extensão: nome, textos e opções vêm do
    /// manifesto.</summary>
    public partial class JanelaPrincipal
    {
        /// <summary>Opções das extensões no conteúdo ('id.opção'), com o manifesto de cada uma.</summary>
        IEnumerable<KeyValuePair<string, Dictionary<string, object>>> OpcoesDeExtensao() =>
            (info?.Obj("opcoes") ?? new Dictionary<string, object>())
                .Where(k => k.Value is Dictionary<string, object> d && d.ContainsKey("extensao"))
                .Select(k => new KeyValuePair<string, Dictionary<string, object>>(k.Key, (Dictionary<string, object>)k.Value));

        List<Dictionary<string, object>> Extensoes() => Itens("extensoes");

        static readonly string[] AbasDoInstalador = { "interface", "efeitos", "skins" };

        /// <summary>Aba de uma opção de extensão: interface, efeitos, skins ou "ext:&lt;extensão&gt;:&lt;aba&gt;" (formato 2).</summary>
        string AbaDaExtensao(string k)
        {
            var d = OpcoesDeExtensao().FirstOrDefault(x => x.Key == k).Value;
            string a = d != null && d.TryGetValue("aba", out var ao) ? ao as string : null;
            if (a == null) return "efeitos";
            if (AbasDoInstalador.Contains(a)) return a;
            string ext = (string)d["extensao"];
            return AbasDaExtensao(ext).Any(x => x.id == a) ? $"ext:{ext}:{a}" : "efeitos";
        }

        IEnumerable<(string id, string titulo)> AbasDaExtensao(string ext) =>
            Extensoes().Where(e => (string)e["id"] == ext && (string)e["situacao"] == "ativa")
                       .SelectMany(e => e.TryGetValue("abas", out var a) && a is System.Collections.ArrayList l
                                        ? l.OfType<Dictionary<string, object>>() : Enumerable.Empty<Dictionary<string, object>>())
                       .Select(a => ((string)a["id"], (string)a["titulo"]));

        string AbaIdDaOpcao(string opcao) =>
            AbaDaOpcao.TryGetValue(opcao, out var a) ? a : opcao.Contains(".") ? AbaDaExtensao(opcao) : null;

        string NomeDaExtensao(string id) =>
            Extensoes().Where(e => (string)e["id"] == id).Select(e => (string)e["nome"]).FirstOrDefault() ?? id;

        /// <summary>Controle de cada opção de extensão ('id.opção'): CheckBox ou ComboBox (itens com Tag = valor).</summary>
        readonly Dictionary<string, Control> controlesExt = new Dictionary<string, Control>();

        /// <summary>Abas criadas para as extensões: (aba, conteúdo, título), na ordem.</summary>
        readonly List<(RadioButton aba, ScrollViewer conteudo, string titulo)> abasExt = new List<(RadioButton, ScrollViewer, string)>();

        static string TextoValor(object v) => v is bool b ? (b ? "true" : "false") : Convert.ToString(v, CultureInfo.InvariantCulture);

        static string NomeDoValor(Dictionary<string, object> d, object v)
        {
            if (d != null && d.TryGetValue("nomes", out var n) && n is Dictionary<string, object> nomes
                && nomes.TryGetValue(TextoValor(v), out var x) && x is string s) return s;
            return v is bool b ? (b ? "ligado" : "desligado") : Convert.ToString(v, CultureInfo.InvariantCulture);
        }

        static string PreviaDoValor(Dictionary<string, object> d, object v) =>
            d != null && d.TryGetValue("previas", out var p) && p is Dictionary<string, object> pv
            && pv.TryGetValue(TextoValor(v), out var c) && c is string arq && File.Exists(arq) ? arq : null;

        /// <summary>Cria as abas das extensões (entre Skins e Resolução) e põe cada opção na aba dela, numa seção com o nome
        /// da extensão depois das opções do instalador.</summary>
        void MontarExtensoes(Dictionary<string, object> o)
        {
            string abaAntes = AbaAtual();
            controlesExt.Clear();
            foreach (var (aba, conteudo, _) in abasExt)
            {
                PnlAbas.Children.Remove(aba);
                GrdAbasExt.Children.Remove(conteudo);
            }
            abasExt.Clear();
            var paineis = new Dictionary<string, StackPanel>
            {
                { "interface", PnlExtInterface }, { "efeitos", PnlExtEfeitos }, { "skins", PnlExtSkins }
            };
            foreach (var p in paineis.Values) p.Children.Clear();
            var opcoes = OpcoesDeExtensao().ToList();
            // abas próprias: só as que têm alguma opção valendo (extensão ativa)
            foreach (var ext in opcoes.Select(x => (string)x.Value["extensao"]).Distinct())
                foreach (var (id, titulo) in AbasDaExtensao(ext))
                {
                    string chave = $"ext:{ext}:{id}";
                    if (!opcoes.Any(x => AbaDaExtensao(x.Key) == chave)) continue;
                    var painel = new StackPanel { Margin = new Thickness(0, 0, 10, 0) };
                    var sv = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Visibility = Visibility.Collapsed,
                                                Content = painel, Tag = chave };
                    var rb = new RadioButton { Content = TituloComSelo(titulo), GroupName = "Aba", Style = (Style)FindResource("Aba"), Tag = chave };
                    rb.Checked += Aba_Checked;
                    System.Windows.Automation.AutomationProperties.SetAutomationId(rb, $"AbaExt_{ext}_{id}");
                    System.Windows.Automation.AutomationProperties.SetName(rb, titulo);
                    PnlAbas.Children.Add(rb);  // por último, depois da Caça ao Tesouro (decisão do usuário, 01/12/2026)
                    GrdAbasExt.Children.Add(sv);
                    abasExt.Add((rb, sv, titulo));
                    paineis[chave] = painel;
                }
            foreach (var grupo in opcoes.GroupBy(x => (AbaDaExtensao(x.Key), (string)x.Value["extensao"])))
            {
                var painel = paineis[grupo.Key.Item1];
                painel.Children.Add(new TextBlock { Text = NomeDaExtensao(grupo.Key.Item2), Style = (Style)FindResource("Secao") });
                foreach (var (k, d) in grupo.Select(x => (x.Key, x.Value)))
                    painel.Children.Add(ControleDeExtensao(k, d, o.TryGetValue(k, out var v) ? v : d["padrao"]));
            }
            var volta = abasExt.FirstOrDefault(x => (string)x.aba.Tag == abaAntes).aba;
            if (volta != null) volta.IsChecked = true;
            else if (abaAntes.StartsWith("ext:")) AbaResumo.IsChecked = true;  // a aba sumiu com a extensão
        }

        /// <summary>Título da aba com o selo "extensão" acima, dentro da aba, como o "bônus" da Caça ao Tesouro.</summary>
        StackPanel TituloComSelo(string titulo)
        {
            var p = new StackPanel();
            p.Children.Add(new TextBlock { Text = "extensão", FontSize = 10, FontWeight = FontWeights.Normal, Opacity = 0.9,
                                           Foreground = new SolidColorBrush(Color.FromRgb(0xE8, 0xB0, 0x4A)),
                                           HorizontalAlignment = HorizontalAlignment.Right, LineHeight = 12,
                                           LineStackingStrategy = LineStackingStrategy.BlockLineHeight, IsHitTestVisible = false,
                                           Tag = "selo" });
            p.Children.Add(new TextBlock { Text = titulo });
            return p;
        }

        FrameworkElement ControleDeExtensao(string k, Dictionary<string, object> d, object atual)
        {
            var valores = Lista(d["valores"]).ToList();
            string texto = d.TryGetValue("texto", out var t) ? Convert.ToString(t, CultureInfo.InvariantCulture) : k;
            string desc = d.TryGetValue("descricao", out var ds) ? Convert.ToString(ds, CultureInfo.InvariantCulture) : "";
            if (valores.Count == 2 && valores.All(x => x is bool) && !d.ContainsKey("nomes") && !d.ContainsKey("previas"))
            {
                var p = new StackPanel();
                p.Children.Add(new TextBlock { Text = texto });
                if (desc != "") p.Children.Add(new TextBlock { Text = desc, Style = (Style)FindResource("Nota") });
                var c = new CheckBox { Content = p, Tag = k, IsChecked = atual is bool b && b };
                c.Checked += (s, e) => Mudou();
                c.Unchecked += (s, e) => Mudou();
                System.Windows.Automation.AutomationProperties.SetAutomationId(c, "ChkExt_" + k);
                System.Windows.Automation.AutomationProperties.SetName(c, texto);
                controlesExt[k] = c;
                return c;
            }
            var bloco = new StackPanel();
            bloco.Children.Add(new TextBlock { Text = texto });
            var cb = new ComboBox { Tag = k, HorizontalAlignment = HorizontalAlignment.Left, MinWidth = 180, Margin = new Thickness(0, 4, 0, 8) };
            foreach (var v in valores) cb.Items.Add(new ComboBoxItem { Content = NomeDoValor(d, v), Tag = v });
            cb.SelectedItem = cb.Items.OfType<ComboBoxItem>().FirstOrDefault(x => Igual(x.Tag, atual));
            System.Windows.Automation.AutomationProperties.SetAutomationId(cb, "CmbExt_" + k);
            System.Windows.Automation.AutomationProperties.SetName(cb, texto);
            bloco.Children.Add(cb);
            if (desc != "") bloco.Children.Add(new TextBlock { Text = desc, Style = (Style)FindResource("Nota") });
            if (d.ContainsKey("previas"))
            {
                var img = new Image { Stretch = Stretch.Uniform, MaxHeight = 200, HorizontalAlignment = HorizontalAlignment.Left,
                                      Margin = new Thickness(0, 2, 0, 10) };
                RenderOptions.SetBitmapScalingMode(img, BitmapScalingMode.HighQuality);
                System.Windows.Automation.AutomationProperties.SetAutomationId(img, "ImgPreviaExt_" + k);
                var botao = new Button { Style = (Style)FindResource("Ampliavel"), Content = img, Tag = img,
                                         HorizontalAlignment = HorizontalAlignment.Left };
                botao.Click += BtnAmpliar_Click;
                System.Windows.Automation.AutomationProperties.SetAutomationId(botao, "BtnAmpliarExt_" + k);
                void Trocar()
                {
                    string arq = cb.SelectedItem is ComboBoxItem it ? PreviaDoValor(d, it.Tag) : null;
                    img.Source = arq == null ? null : Imagem(arq);
                    botao.Visibility = img.Visibility = img.Source == null ? Visibility.Collapsed : Visibility.Visible;
                    System.Windows.Automation.AutomationProperties.SetName(botao, $"Ampliar a prévia: {(cb.SelectedItem as ComboBoxItem)?.Content}");
                    System.Windows.Automation.AutomationProperties.SetName(img, $"Prévia: {texto} → {(cb.SelectedItem as ComboBoxItem)?.Content}");
                }
                Trocar();
                cb.SelectionChanged += (s, e) => Trocar();
                bloco.Children.Add(botao);
            }
            cb.SelectionChanged += (s, e) => Mudou();
            controlesExt[k] = cb;
            return bloco;
        }

        void OpcoesDasExtensoes(Dictionary<string, object> o)
        {
            foreach (var kv in controlesExt)
            {
                if (kv.Value is CheckBox c) o[kv.Key] = c.IsChecked == true;
                else if (kv.Value is ComboBox cb && cb.SelectedItem is ComboBoxItem it) o[kv.Key] = it.Tag;
            }
        }

        string ValorDeExtensao(string k, Dictionary<string, object> o)
        {
            var d = OpcoesDeExtensao().FirstOrDefault(x => x.Key == k).Value;
            return NomeDoValor(d, o.TryGetValue(k, out var x) ? x : null);
        }

        string RotuloDeExtensao(string k)
        {
            var d = OpcoesDeExtensao().FirstOrDefault(x => x.Key == k).Value;
            return d != null && d.TryGetValue("texto", out var t) ? Convert.ToString(t, CultureInfo.InvariantCulture) : k;
        }

        /// <summary>Avisos do motor sobre extensões (recusada, alterada, incompatível) e a lista no Resumo.</summary>
        void ResumoExtensoes(Dictionary<string, object> o)
        {
            foreach (var a in info.Lista("avisos")) PnlAvisos.Children.Add(Aviso(a));
            PnlExtensoes.Children.Clear();
            var lista = Extensoes();
            if (lista.Count == 0)
            {
                PnlExtensoes.Children.Add(new TextBlock { Text = "Nenhuma extensão importada.", Foreground = Cor("Creme"), Margin = new Thickness(0, 4, 0, 4) });
                return;
            }
            foreach (var e in lista)
            {
                string id = (string)e["id"], sit = (string)e["situacao"];
                var g = new Grid { Margin = new Thickness(0, 6, 0, 6) };
                g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
                var sp = new StackPanel();
                var t = new TextBlock { TextWrapping = TextWrapping.Wrap };
                t.Inlines.Add(new Run((string)e["nome"]) { Foreground = Brushes.White, FontWeight = FontWeights.SemiBold });
                if (e["versao"] != null) t.Inlines.Add(new Run("  " + e["versao"]) { Foreground = Cor("Creme") });
                sp.Children.Add(t);
                string estado = sit == "ativa"
                    ? string.Join("; ", OpcoesDeExtensao().Where(x => (string)x.Value["extensao"] == id)
                                                          .Select(x => $"{RotuloDeExtensao(x.Key)}: {ValorDeExtensao(x.Key, o)}"))
                    : sit == "incompativel" ? "desligada: não é compatível com esta versão da interface"
                    : sit == "revogada" ? "desligada: revogada pelo autor (remova ou importe uma versão nova)"
                    : "ignorada: arquivo alterado ou de outra origem";
                sp.Children.Add(new TextBlock { Text = estado, Style = (Style)FindResource("Nota"), TextWrapping = TextWrapping.Wrap });
                g.Children.Add(sp);
                var b = new Button { Content = "Remover", Style = (Style)FindResource("Secundario"), Margin = new Thickness(12, 0, 0, 0),
                                     VerticalAlignment = VerticalAlignment.Center };
                b.Click += async (s, ev) => await RemoverExtensao(id, (string)e["nome"]);
                System.Windows.Automation.AutomationProperties.SetAutomationId(b, "BtnRemoverExt_" + id);
                System.Windows.Automation.AutomationProperties.SetName(b, "Remover " + e["nome"]);
                Grid.SetColumn(b, 1);
                g.Children.Add(b);
                PnlExtensoes.Children.Add(g);
            }
        }

        async void BtnImportarExtensao_Click(object sender, RoutedEventArgs e)
        {
            var d = new Microsoft.Win32.OpenFileDialog { Filter = "Extensão da interface (*.yakext)|*.yakext", Title = "Importar extensão" };
            if (d.ShowDialog(this) != true) return;
            await ImportarExtensao(d.FileName);
        }

        async Task ImportarExtensao(string arquivo)
        {
            var r = await Motor.Rodar("importar-extensao", null, null, false, null, false, "--arquivo", arquivo);
            if (r.Codigo == "confirmar")
            {
                if (await Dialogo("Extensão mais velha", new UIElement[] { Paragrafo(r.Mensagem) },
                                  ("cancelar", "Manter a atual", false), ("trocar", "Trocar", true)) != "trocar") return;
                r = await Motor.Rodar("importar-extensao", null, null, true, null, false, "--arquivo", arquivo);
            }
            if (!r.Ok)
            {
                await Mensagem("Extensão recusada", r.Mensagem);
                return;
            }
            var ext = r.Obj("extensao");
            await RecarregarExtensoes();
            await Mensagem("Extensão importada", $"{ext["nome"]} {ext["versao"]} foi importada.",
                           "O recurso aparece desligado na aba; ligue e aplique para usar.");
        }

        async Task RemoverExtensao(string id, string nome)
        {
            bool ligada = OpcoesDeExtensao().Any(x => (string)x.Value["extensao"] == id
                                                       && OpcoesAtuais().TryGetValue(x.Key, out var v) && !Igual(v, x.Value["padrao"]));
            string msg = $"Remover a extensão {nome}?" + (ligada ? " O recurso dela sai do jogo agora." : "");
            if (await Dialogo("Remover extensão", new UIElement[] { Paragrafo(msg) },
                              ("cancelar", "Cancelar", false), ("remover", "Remover", true)) != "remover") return;
            var r = await Motor.Rodar("remover-extensao", null, null, false, null, false, "--id", id);
            if (!r.Ok) { await Mensagem("Não foi possível remover", r.Mensagem); return; }
            await RecarregarExtensoes();
            if (ligada) BtnReparar_Click(this, new RoutedEventArgs());  // leva o jogo ao plano sem a extensão
        }

        /// <summary>Relê o conteúdo e a situação (com as extensões de agora) e remonta o painel.</summary>
        async Task RecarregarExtensoes()
        {
            info = await Motor.Rodar("info", null, null, false, null, false);
            if (jogo != null) situacao = await Motor.Rodar("situacao", jogo, null, false, null, false);
            if (situacao != null && situacao.Verdadeiro("instalado")) MostrarPainel(null);
        }
    }
}
