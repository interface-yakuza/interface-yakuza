using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace ConfiguradorYakuza
{
    /// <summary>Abas de opções (Interface, Efeitos e Skins), a barra de mudanças, a primeira instalação em passos e o
    /// Resumo.</summary>
    public partial class JanelaPrincipal
    {
        bool instalando, carregandoOpcoes;
        Dictionary<string, object> salvas = new Dictionary<string, object>();  // as do jogo (na instalação, as padrão)
        readonly Dictionary<string, List<RadioButton>> escolhasVisual = new Dictionary<string, List<RadioButton>>();

        static readonly (string opcao, string painel, string nome)[] Fundos =
        {
            ("fundo_equipe", "equipe_fundo", "Equipe (T)"), ("fundo_inventario", "inventario", "Inventário (B)"),
            ("fundo_personagem", "personagem", "Personagem (C)"),
            ("fundo_cla", "cla", "Clã (G)")
        };
        static readonly (string id, string nome)[] Estilos = { ("original", "Original"), ("tinta", "Tinta"), ("sombra", "Sombra") };
        static readonly (string id, string nome)[] Grupos = { ("torii", "Torii"), ("katanas", "Katanas"), ("dragao", "Dragão"), ("nenhuma", "Nenhuma") };
        // escolhas com prévia em miniatura, além dos fundos e do grupo (melhorias do teste no jogo, 26/11/2026)
        static readonly (string opcao, string painel, (string id, string nome)[] escolhas, double altura)[] MaisVisual =
        {
            ("status", "quadro_alvo", new[] { ("original", "Original"), ("yakuza", "YAKUZA"), ("serpente", "Dragão serpenteando") }, 52),
            ("chi", "icone_chi", new[] { ("original", "Original"), ("chama", "Chama"), ("sakura", "Sakura") }, 40)
        };
        static readonly Dictionary<string, string> Rotulos = new Dictionary<string, string>
        {
            { "minimapa", "Minimapa" }, { "fundo_equipe", "Fundo da equipe" }, { "fundo_inventario", "Fundo do inventário" },
            { "fundo_personagem", "Fundo do personagem" }, { "fundo_cla", "Fundo do clã" }, { "grupo", "Imagem do grupo" },
            { "status", "Imagem do HP e MP" }, { "chi", "Ícones de chi" }, { "gfx", "Efeitos" }, { "aneis", "Anéis das torres" }, { "trees", "Árvores" }, { "bestas", "Skins" },
            { "skins_modo", "Modo das skins" }, { "skins_avancadas", "Skins do Avançado" }
        };
        static readonly Dictionary<string, string> AbaDaOpcao = new Dictionary<string, string>
        {
            { "minimapa", "interface" }, { "fundo_equipe", "interface" }, { "fundo_inventario", "interface" }, { "fundo_personagem", "interface" },
            { "fundo_cla", "interface" }, { "grupo", "interface" }, { "status", "interface" }, { "chi", "interface" }, { "gfx", "efeitos" }, { "aneis", "efeitos" },
            { "trees", "efeitos" }, { "bestas", "skins" }, { "skins_modo", "skins" }, { "skins_avancadas", "skins" }
        };

        // ------------------------------------------------------------ leitura das opções

        Dictionary<string, object> OpcoesAtuais()
        {
            var o = situacao?.Obj("opcoes");
            if (o != null) return o;
            var r = new Dictionary<string, object>();
            foreach (var k in info.Obj("opcoes")) r[k.Key] = ((Dictionary<string, object>)k.Value)["padrao"];
            return r;
        }

        /// <summary>O valor padrão da opção no conteúdo (o que já vem nos pacotes).</summary>
        string Padrao(string opcao) =>
            info.Obj("opcoes").TryGetValue(opcao, out var d) ? (string)((Dictionary<string, object>)d)["padrao"] : null;

        static bool Bool(Dictionary<string, object> o, string k) => o.TryGetValue(k, out var v) && v is bool b && b;

        static string Txt(Dictionary<string, object> o, string k, string padrao) =>
            o.TryGetValue(k, out var v) && v is string s ? s : padrao;

        /// <summary>A opção existe no conteúdo deste programa.</summary>
        bool Tem(string opcao) => info?.Obj("opcoes") != null && info.Obj("opcoes").ContainsKey(opcao);

        static int Aneis(Dictionary<string, object> o) =>
            o.TryGetValue("aneis", out var v) && v != null && !(v is bool) ? Convert.ToInt32(v, CultureInfo.InvariantCulture) : 0;

        static IEnumerable<object> Lista(object v) =>
            v is IEnumerable e && !(v is string) ? e.Cast<object>() : Enumerable.Empty<object>();

        /// <summary>Itens do conteúdo (efeitos ou bestas).</summary>
        List<Dictionary<string, object>> Itens(string chave) =>
            Lista(info.Dados.TryGetValue(chave, out var v) ? v : null).OfType<Dictionary<string, object>>().ToList();

        /// <summary>Ids ligados de uma opção em lista.</summary>
        static List<object> Ids(Dictionary<string, object> o, string opcao) =>
            Lista(o.TryGetValue(opcao, out var v) ? v : null).ToList();

        static object[] Marcados(Panel painel) =>
            painel.Children.OfType<CheckBox>().Where(c => c.IsChecked == true).Select(c => c.Tag).ToArray();

        /// <summary>"todos", "nenhum" ou os nomes dos ligados.</summary>
        string Resumo(string chave, string nome, List<object> ligados, string todos, string nenhum)
        {
            var itens = Itens(chave);
            var sim = itens.Where(x => ligados.Any(l => Equals(Convert.ToString(l, CultureInfo.InvariantCulture),
                                                                 Convert.ToString(x["id"], CultureInfo.InvariantCulture))))
                           .Select(x => (string)x[nome]).ToList();
            return sim.Count == 0 ? nenhum : sim.Count == itens.Count ? todos : string.Join(", ", sim);
        }

        static BitmapImage Imagem(string arq)
        {
            if (!File.Exists(arq)) return null;
            var bi = new BitmapImage();
            bi.BeginInit();
            bi.CacheOption = BitmapCacheOption.OnLoad;
            bi.UriSource = new Uri(arq);
            bi.EndInit();
            return bi;
        }

        static double Num(object v) => Convert.ToDouble(v, CultureInfo.InvariantCulture);

        // ------------------------------------------------------------ controles das abas

        /// <summary>Uma caixa por item, com o id dele em Tag.</summary>
        void Caixas(Panel painel, string prefixo, string chave, string nome, string texto, List<object> ligados)
        {
            painel.Children.Clear();
            foreach (var x in Itens(chave))
            {
                string n = (string)x[nome], t = (string)x[texto];
                var p = new StackPanel();
                p.Children.Add(new TextBlock { Text = n });
                if (t != "") p.Children.Add(new TextBlock { Text = chave == "bestas" ? "Visual: " + t : t, Style = (Style)FindResource("Nota") });
                var c = new CheckBox { Content = p, Tag = x["id"],
                                       IsChecked = ligados.Any(l => Convert.ToString(l, CultureInfo.InvariantCulture) == Convert.ToString(x["id"], CultureInfo.InvariantCulture)) };
                c.Checked += (s, e) => Mudou();  // Checked/Unchecked: valem para mouse, teclado e automação
                c.Unchecked += (s, e) => Mudou();
                System.Windows.Automation.AutomationProperties.SetAutomationId(c, prefixo + x["id"]);
                System.Windows.Automation.AutomationProperties.SetName(c, n);
                painel.Children.Add(c);
            }
        }

        static Brush Xadrez()
        {
            var g = new DrawingGroup();
            g.Children.Add(new GeometryDrawing(new SolidColorBrush(Color.FromRgb(0x33, 0x33, 0x33)), null, new RectangleGeometry(new Rect(0, 0, 12, 12))));
            var c = new GeometryGroup();
            c.Children.Add(new RectangleGeometry(new Rect(0, 0, 6, 6)));
            c.Children.Add(new RectangleGeometry(new Rect(6, 6, 6, 6)));
            g.Children.Add(new GeometryDrawing(new SolidColorBrush(Color.FromRgb(0x44, 0x44, 0x44)), null, c));
            return new DrawingBrush(g) { TileMode = TileMode.Tile, Viewport = new Rect(0, 0, 12, 12), ViewportUnits = BrushMappingMode.Absolute };
        }

        RadioButton Miniatura(string opcao, string painel, string estilo, string nome, double altura, bool xadrez, bool marcado)
        {
            var img = new Image { Source = Imagem(Path.Combine(Motor.Raiz, "previa", "visual", painel, estilo + ".png")), Height = altura,
                                  Stretch = Stretch.Uniform };
            RenderOptions.SetBitmapScalingMode(img, BitmapScalingMode.HighQuality);
            var sp = new StackPanel();
            var quadro = new Grid();  // a imagem e, no canto, o botão de ampliar (clicar na miniatura escolhe)
            quadro.Children.Add(xadrez ? (UIElement)new Border { Background = Xadrez(), Child = img } : img);
            System.Windows.Automation.AutomationProperties.SetName(img, (Rotulos.TryGetValue(opcao, out var rn) ? rn : opcao) + ": " + nome);
            quadro.Children.Add(Ampliavel.BotaoAmpliar(img, nome, opcao + "_" + estilo));
            sp.Children.Add(quadro);
            sp.Children.Add(new TextBlock { Text = nome, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 3, 0, 1) });
            var r = new RadioButton { Style = (Style)FindResource("Miniatura"), GroupName = opcao, Tag = estilo, Content = sp, IsChecked = marcado };
            System.Windows.Automation.AutomationProperties.SetAutomationId(r, opcao + "_" + estilo);
            System.Windows.Automation.AutomationProperties.SetName(r, (Rotulos.TryGetValue(opcao, out var ro) ? ro : opcao) + ": " + nome);
            r.Checked += (s, e) => Mudou();
            if (!escolhasVisual.ContainsKey(opcao)) escolhasVisual[opcao] = new List<RadioButton>();
            escolhasVisual[opcao].Add(r);
            return r;
        }

        void MontarVisual(Dictionary<string, object> o)
        {
            escolhasVisual.Clear();
            PnlFundos.Children.Clear();
            foreach (var f in Fundos)
            {
                var g = new Grid { Margin = new Thickness(0, 6, 0, 6) };
                g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(130) });
                g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                g.Children.Add(new TextBlock { Text = f.nome, VerticalAlignment = VerticalAlignment.Center });
                var w = new WrapPanel();
                foreach (var e in Estilos)
                    w.Children.Add(Miniatura(f.opcao, f.painel, e.id, e.nome, f.painel == "cla" ? 48 : 92, false, Txt(o, f.opcao, Padrao(f.opcao)) == e.id));
                Grid.SetColumn(w, 1);
                g.Children.Add(w);
                PnlFundos.Children.Add(g);
            }
            PnlGrupo.Children.Clear();
            foreach (var gr in Grupos)
                PnlGrupo.Children.Add(Miniatura("grupo", "grupo_mascote", gr.id, gr.nome, 44, true, Txt(o, "grupo", Padrao("grupo")) == gr.id));
            foreach (var (opcao, painel, escolhas, altura) in MaisVisual)
            {
                var p = opcao == "status" ? PnlStatus : PnlChi;
                p.Children.Clear();
                (opcao == "status" ? PnlSecaoStatus : PnlSecaoChi).Visibility = Tem(opcao) ? Visibility.Visible : Visibility.Collapsed;
                if (!Tem(opcao)) continue;
                foreach (var e in escolhas)
                    p.Children.Add(Miniatura(opcao, painel, e.id, e.nome, altura, true, Txt(o, opcao, Padrao(opcao)) == e.id));
            }
        }

        string EscolhaVisual(string opcao) =>
            escolhasVisual.TryGetValue(opcao, out var l) ? l.FirstOrDefault(r => r.IsChecked == true)?.Tag as string : null;

        /// <summary>Põe nas abas as opções dadas (as do jogo, ou as padrão na instalação).</summary>
        void CarregarOpcoes(Dictionary<string, object> o)
        {
            carregandoOpcoes = true;
            salvas = new Dictionary<string, object>(o);
            Caixas(PnlEfeitos, "ChkEfeito", "efeitos", "nome", "texto", Ids(o, "gfx"));
            Caixas(PnlBestas, "ChkBesta", "bestas", "arma", "visual", Ids(o, "bestas"));
            CarregarSkinsAvancadas(o);
            MontarExtensoes(o);
            ChkTrees.IsChecked = Bool(o, "trees");
            int n = Aneis(o);
            foreach (var r in RadiosAneis()) r.IsChecked = (string)r.Tag == n.ToString(CultureInfo.InvariantCulture);
            if (!RadiosAneis().Any(r => r.IsChecked == true)) RadAneis0.IsChecked = true;
            PnlAneis.Visibility = Tem("aneis") ? Visibility.Visible : Visibility.Collapsed;
            AbaSkins.Visibility = Tem("bestas") ? Visibility.Visible : Visibility.Collapsed;
            PnlSecaoVisual.Visibility = Tem("grupo") ? Visibility.Visible : Visibility.Collapsed;
            if (Tem("grupo")) MontarVisual(o);
            string t = Txt(o, "minimapa", "grande");
            (t == "original" ? RadOriginal : t == "compacto" ? RadCompacto : RadGrande).IsChecked = true;
            Previa(Tamanho());
            PreviaAneis();
            carregandoOpcoes = false;
            Mudou();
        }

        RadioButton[] RadiosAneis() => new[] { RadAneis0, RadAneis30, RadAneis35, RadAneis2 };

        int AneisEscolhidos() =>
            int.Parse((string)(RadiosAneis().FirstOrDefault(r => r.IsChecked == true) ?? RadAneis0).Tag, CultureInfo.InvariantCulture);

        string Tamanho() => RadOriginal.IsChecked == true ? "original" : RadCompacto.IsChecked == true ? "compacto" : "grande";

        Dictionary<string, object> OpcoesEscolhidas()
        {
            var o = new Dictionary<string, object> { { "minimapa", Tamanho() }, { "gfx", Marcados(PnlEfeitos) }, { "trees", ChkTrees.IsChecked == true } };
            if (Tem("aneis")) o["aneis"] = AneisEscolhidos();
            if (Tem("bestas")) o["bestas"] = Marcados(PnlBestas);
            if (Tem("grupo"))
            {
                foreach (var f in Fundos) o[f.opcao] = EscolhaVisual(f.opcao) ?? Padrao(f.opcao);
                o["grupo"] = EscolhaVisual("grupo") ?? Padrao("grupo");
            }
            foreach (var mv in MaisVisual)
                if (Tem(mv.opcao)) o[mv.opcao] = EscolhaVisual(mv.opcao) ?? Padrao(mv.opcao);
            OpcoesDasSkins(o);
            OpcoesDasExtensoes(o);
            return o;
        }

        void Aneis_Checked(object sender, RoutedEventArgs e) { if (IsLoaded) { PreviaAneis(); Mudou(); } }

        void Tamanho_Checked(object sender, RoutedEventArgs e) { if (IsLoaded) { Previa(Tamanho()); Mudou(); } }

        void Opcao_Click(object sender, RoutedEventArgs e) => Mudou();

        void PreviaAneis()
        {
            int n = AneisEscolhidos();
            ImgAneis.Source = Imagem(Path.Combine(Motor.Raiz, "previa", "aneis_" + n + ".jpg"));
            TxtAneis.Text = (n == 0 ? "As torres ficam como no jogo, sem marca no chão."
                : n == 30 ? "Linha a 30 m: quem entra nela começa a levar tiro da torre."
                : n == 35 ? "Linha a 35 m: até onde a torre continua atirando em quem já é alvo."
                : "Linha contínua a 30 m (a torre começa a atirar) e tracejada a 35 m (até onde ela continua atirando).")
                + (n != 0 ? " As torres de nível 2 e 3 têm o anel delas (47 e 35 m). A cor é a do time da torre." : "");
        }

        /// <summary>Tela do jogo em miniatura, com o minimapa no tamanho real dele.</summary>
        void Previa(string tam)
        {
            double l = SystemParameters.PrimaryScreenWidth, a = SystemParameters.PrimaryScreenHeight, esc = 1;
            bool doJogo = false;
            var v = situacao?.Obj("video");
            if (v != null) { l = Num(v["largura"]); a = Num(v["altura"]); esc = Num(v["escala"]); doJogo = true; }
            else
            {
                var fonte = PresentationSource.FromVisual(this);
                if (fonte != null) { l *= fonte.CompositionTarget.TransformToDevice.M11; a *= fonte.CompositionTarget.TransformToDevice.M22; }
            }
            CvPrevia.Width = l; CvPrevia.Height = a;
            CvPrevia.Background = new LinearGradientBrush(new GradientStopCollection
            {
                new GradientStop(Color.FromRgb(0x5d, 0x76, 0x86), 0), new GradientStop(Color.FromRgb(0x86, 0x95, 0x94), 0.42),
                new GradientStop(Color.FromRgb(0x4d, 0x5b, 0x3d), 0.46), new GradientStop(Color.FromRgb(0x2e, 0x37, 0x25), 1)
            }, 90);
            var bi = Imagem(Path.Combine(Motor.Raiz, "previa", tam + ".png"));
            if (bi != null)
            {
                ImgPrevia.Source = bi;
                ImgPrevia.Width = 440 * esc; ImgPrevia.Height = 330 * esc;
                Canvas.SetLeft(ImgPrevia, l - 440 * esc);
                Canvas.SetTop(ImgPrevia, 0);
            }
            double moldura = 0;
            var ms = info?.Obj("minimapas");
            if (ms != null && ms.TryGetValue(tam, out var mv) && mv != null) moldura = Num(mv) * esc;
            string tela = $"{l:0}×{a:0}";
            string txt = doJogo ? $"Prévia na resolução do seu jogo ({tela}" + (esc != 1 ? ", opção \"Tamanho\" ligada)" : ")")
                                : $"Prévia na resolução deste monitor ({tela})";
            if (moldura > 0) txt += $": o mapa ocupa {moldura / a:0%} da altura da tela.";
            if (tam != "original") txt += " No zoom mais afastado podem aparecer faixas sem mapa: é um limite do jogo, e quanto menor o mapa, menos aparecem.";
            TxtPrevia.Text = txt;
        }

        // ------------------------------------------------------------ mudanças pendentes

        /// <summary>Texto comparável de um valor de opção; objetos (as trocas das skins) viram "chave=valor" em ordem.</summary>
        static string Canonico(object i) =>
            i is IDictionary d ? string.Join(";", d.Keys.Cast<object>().Select(k => Convert.ToString(k, CultureInfo.InvariantCulture)).OrderBy(k => k, StringComparer.Ordinal)
                                                    .Select(k => k + "=" + Canonico(d[k])))
            : i is bool bo ? (bo ? "true" : "false") : Convert.ToString(i, CultureInfo.InvariantCulture);

        static bool Igual(object a, object b)
        {
            if (a is IEnumerable x && !(a is string) && !(a is IDictionary) && b is IEnumerable y && !(b is string) && !(b is IDictionary))
            {
                var sa = x.Cast<object>().Select(Canonico).OrderBy(i => i, StringComparer.Ordinal).ToList();
                var sb = y.Cast<object>().Select(Canonico).OrderBy(i => i, StringComparer.Ordinal).ToList();
                return sa.SequenceEqual(sb);
            }
            return Canonico(a) == Canonico(b);
        }

        string Valor(string k, Dictionary<string, object> o)
        {
            switch (k)
            {
                case "gfx": return Resumo("efeitos", "nome", Ids(o, "gfx"), "todos", "nenhum");
                case "bestas": return Resumo("bestas", "arma", Ids(o, "bestas"), "todas", "nenhuma");
                case "skins_modo":
                case "skins_avancadas": return ValorDasSkins(k, o);
                case "aneis": { int n = Aneis(o); return n == 0 ? "nenhum" : n == 2 ? "os dois (30 e 35 m)" : $"só o de {n} m"; }
                case "trees": return Bool(o, "trees") ? "simplificadas" : "como no jogo";
                case "grupo": { var g = Txt(o, "grupo", Padrao("grupo")); return Grupos.FirstOrDefault(x => x.id == g).nome ?? g; }
                case "minimapa": { var m = Txt(o, "minimapa", "grande"); return char.ToUpper(m[0]) + m.Substring(1); }
                default:
                    if (k.Contains(".")) return ValorDeExtensao(k, o);
                    if (k.StartsWith("fundo_")) { var e = Txt(o, k, Padrao(k)); return Estilos.FirstOrDefault(x => x.id == e).nome ?? e; }
                    var mv = MaisVisual.FirstOrDefault(x => x.opcao == k);
                    if (mv.opcao != null) { var e = Txt(o, k, Padrao(k)); return mv.escolhas.FirstOrDefault(x => x.id == e).nome ?? e; }
                    return Convert.ToString(o.TryGetValue(k, out var v) ? v : "", CultureInfo.InvariantCulture);
            }
        }

        List<string> Mudancas()
        {
            var agora = OpcoesEscolhidas();
            return agora.Keys.Where(k => !salvas.ContainsKey(k) || !Igual(agora[k], salvas[k])).ToList();
        }

        bool pendente;          // há mudança escolhida e ainda não aplicada
        bool interfaceTrocada;  // arte ou janelas substituídas no jogo: o Resumo mostra o "Aplicar vX"

        /// <summary>Atualiza a barra de mudanças e as marcas nas abas.</summary>
        void Mudou()
        {
            if (carregandoOpcoes || info == null) return;
            var m = instalando ? new List<string>() : Mudancas();
            var agora = OpcoesEscolhidas();
            foreach (var (aba, nome, id) in new[] { (AbaInterface, "Interface", "interface"), (AbaEfeitos, "Efeitos", "efeitos"), (AbaSkins, "Skins", "skins") })
            {
                var t = new TextBlock();
                t.Inlines.Add(new Run(nome));
                if (m.Any(k => AbaIdDaOpcao(k) == id))
                    t.Inlines.Add(new Run("  ●") { Foreground = new SolidColorBrush(Color.FromRgb(0xE8, 0xB0, 0x4A)), FontSize = 10 });
                aba.Content = t;
                System.Windows.Automation.AutomationProperties.SetName(aba, nome);
            }
            foreach (var (aba, _, titulo) in abasExt)  // abas das extensões: o selo "extensão" e a marca de mudança
            {
                var g = TituloComSelo(titulo);
                if (m.Any(k => AbaIdDaOpcao(k) == (string)aba.Tag))  // o título é o texto que não é o selo
                    g.Children.OfType<TextBlock>().First(x => (x.Tag as string) != "selo")
                     .Inlines.Add(new Run("  ●") { Foreground = new SolidColorBrush(Color.FromRgb(0xE8, 0xB0, 0x4A)), FontSize = 10 });
                aba.Content = g;
                System.Windows.Automation.AutomationProperties.SetName(aba, titulo);
            }
            TravarAbasExtras(instalando ? "Disponível depois de instalar a interface."
                : m.Count > 0 ? AvisoAbasTravadas : null);
            bool barra = m.Count > 0 && AbaAtual() != "yokebones" && AbaAtual() != "resolucao" && AbaAtual() != "tesouro";
            BrdMudancas.Visibility = barra ? Visibility.Visible : Visibility.Collapsed;
            // Com edições pendentes, só a barra de mudanças deve aplicar as escolhas.
            Visibility Se(bool v) => v ? Visibility.Visible : Visibility.Collapsed;
            BtnReaplicar.Visibility = Se(!instalando && interfaceTrocada && m.Count == 0);
            BtnReparar.Visibility = Se(!interfaceTrocada && m.Count == 0);
            BtnDesfazer.Visibility = Se(m.Count == 0);
            if (pendente != m.Count > 0)
            {
                pendente = m.Count > 0;
                MostrarVersao();
            }
            PnlRodape.Visibility = barra || instalando ? Visibility.Collapsed : Visibility.Visible;
            PnlRodapeInst.Visibility = instalando ? Visibility.Visible : Visibility.Collapsed;
            TxtMudancas.Inlines.Clear();
            if (m.Count > 0)
            {
                TxtMudancas.Inlines.Add(new Run($"{m.Count} {(m.Count == 1 ? "mudança" : "mudanças")} para aplicar: ") { FontWeight = FontWeights.SemiBold, Foreground = Brushes.White });
                TxtMudancas.Inlines.Add(new Run(string.Join("; ", m.Select(k => $"{(Rotulos.TryGetValue(k, out var r) ? r : RotuloDeExtensao(k))} → {Valor(k, agora)}"))));
            }
        }

        const string AvisoAbasTravadas = "Termine ou descarte as mudanças da Interface, Efeitos ou Skins para liberar esta aba.";

        /// <summary>Resolução, Yokebones e Caça ao Tesouro ficam travadas enquanto houver mudança pendente nas abas de
        /// opções (ou durante a instalação), com o motivo ao passar o mouse. null libera. (A Caça ao Tesouro só lê, mas
        /// segue a mesma regra.)</summary>
        void TravarAbasExtras(string motivo)
        {
            foreach (var a in new[] { AbaResolucao, AbaYokebones, AbaTesouro })
            {
                a.IsEnabled = motivo == null;
                a.ToolTip = motivo;
            }
        }

        void BtnDescartar_Click(object sender, RoutedEventArgs e) => CarregarOpcoes(salvas);

        Dictionary<string, object> ComTela(Dictionary<string, object> o)
        {
            o["tela"] = situacao?.Texto("tela_do_jogo") ?? "";
            return o;
        }

        async void BtnAplicar_Click(object sender, RoutedEventArgs e) =>
            await Executar("Aplicando as opções", "aplicar", Motor.Json(ComTela(OpcoesEscolhidas())), "Opções aplicadas");

        // ------------------------------------------------------------ primeira instalação: as mesmas abas, em passos

        string[] Passos() => Tem("bestas") ? new[] { "interface", "efeitos", "skins" } : new[] { "interface", "efeitos" };

        void AbrirInstalacao()
        {
            instalando = true;
            voltarPara = "pasta";
            TxtPainelTitulo.Text = "Escolha as opções";
            TxtPainelPasta.Text = "Pasta do jogo: " + jogo;
            AbaResumo.IsEnabled = false;
            TravarAbasExtras("Disponível depois de instalar a interface.");
            CarregarOpcoes(OpcoesAtuais());
            Mostrar(PagPainel);
            if (AbaInterface.IsChecked == true) _ = MostrarAba(false); else AbaInterface.IsChecked = true;
            Passo();
        }

        void Passo()
        {
            if (!instalando) return;
            var ps = Passos();
            int i = Math.Max(0, Array.IndexOf(ps, AbaAtual()));
            string nome = AbaAtual() == "efeitos" ? "Efeitos" : AbaAtual() == "skins" ? "Skins" : "Interface";
            TxtPasso.Text = $"Passo {i + 1} de {ps.Length}: {nome}";
            BtnProximo.Content = i == ps.Length - 1 ? "Instalar" : "Próximo";
            Mudou();
        }

        RadioButton AbaDe(string id) => id == "efeitos" ? AbaEfeitos : id == "skins" ? AbaSkins : AbaInterface;

        async void BtnProximo_Click(object sender, RoutedEventArgs e)
        {
            var ps = Passos();
            int i = Array.IndexOf(ps, AbaAtual());
            if (i >= 0 && i < ps.Length - 1) { AbaDe(ps[i + 1]).IsChecked = true; return; }
            await Executar("Instalando", "aplicar", Motor.Json(ComTela(OpcoesEscolhidas())), "Interface instalada");
        }

        void BtnPassoVoltar_Click(object sender, RoutedEventArgs e)
        {
            var ps = Passos();
            int i = Array.IndexOf(ps, AbaAtual());
            if (i > 0) AbaDe(ps[i - 1]).IsChecked = true;
            else Mostrar(PagPasta);
        }

        // ------------------------------------------------------------ painel e resumo

        async Task AbrirPainel()
        {
            Mostrar(PagCarregando);
            TxtCarregando.Text = "Conferindo os arquivos do jogo…";
            var rec = await Motor.Rodar("recuperar", jogo, null, false, null, true);
            situacao = await Motor.Rodar("situacao", jogo, null, false, null, false);
            if (!rec.Ok) { MostrarResultado("Operação interrompida", rec, "painel"); return; }
            if (!situacao.Ok) { MostrarResultado("Não foi possível conferir", situacao, "painel"); return; }
            if (!situacao.Verdadeiro("instalado")) { TxtPasta.Text = jogo; AbrirPasta(); return; }
            MostrarPainel(rec);
        }

        TextBlock txtResumoYokebones, txtResumoResolucao;

        void MostrarPainel(Resultado rec)
        {
            instalando = false;
            AbaResumo.IsEnabled = true;
            TravarAbasExtras(null);
            TxtPainelTitulo.Text = "Sua interface";
            var o = OpcoesAtuais();
            TxtPainelPasta.Text = "Pasta do jogo: " + jogo;
            PnlAvisos.Children.Clear();
            if (rec != null && rec.Texto("recuperado") == "revertida")
                PnlAvisos.Children.Add(Aviso("A última operação tinha sido interrompida. O jogo voltou ao estado anterior."));
            string vi = situacao.Texto("versao"), vn = info.Texto("versao");
            bool outra = Desatualizado();
            var trocados = situacao.Lista("trocados");
            bool arte = trocados.Contains("surfaces.pck"), janelas = trocados.Contains("interfaces.pck");
            bool alterada = interfaceTrocada = arte || janelas;
            if (Atualizada != null && Atualizada.Ok && !outra) Atualizada = null;  // o jogo já recebeu a versão do programa
            if (alterada)
            {
                TxtPainelTitulo.Text = "Suas configurações salvas";
                string estado = arte && janelas
                    ? "Os arquivos do jogo mudaram e a interface salva não está aplicada."
                    : "Parte dos arquivos da interface foi substituída.";
                PnlAvisos.Children.Add(Aviso($"{estado} Suas opções foram mantidas. Você pode aplicar a {vn} agora ou ajustar as opções nas abas."));
                SvResumo.ScrollToTop();
            }
            BtnReaplicar.Content = $"Aplicar {vn}";
            PnlOpcoesAtuais.Children.Clear();
            PnlOpcoesAtuais.Children.Add(LinhaResumo(alterada ? "Última aplicação" : "Versão", new[] { vi }, null));
            var interfaceK = new List<string> { "minimapa" };
            if (Tem("grupo")) interfaceK.AddRange(new[] { "fundo_equipe", "fundo_inventario", "fundo_personagem", "fundo_cla", "grupo" });
            interfaceK.AddRange(MaisVisual.Select(x => x.opcao).Where(Tem));
            PnlOpcoesAtuais.Children.Add(LinhaResumo("Interface", interfaceK.Select(k => $"{Rotulos[k]}: {Valor(k, o)}"), AbaInterface));
            var efeitosK = new List<string> { "gfx" };
            if (Tem("aneis")) efeitosK.Add("aneis");
            efeitosK.Add("trees");
            PnlOpcoesAtuais.Children.Add(LinhaResumo("Efeitos", efeitosK.Select(k => $"{Rotulos[k]}: {Valor(k, o)}"), AbaEfeitos));
            if (Tem("bestas")) PnlOpcoesAtuais.Children.Add(LinhaResumo("Skins", ResumoSkins(o), AbaSkins));
            ResumoExtensoes(o);
            var r = LinhaResumo("Resolução", new[] { "…" }, AbaResolucao, "abrir");
            txtResumoResolucao = (TextBlock)((StackPanel)r.Children[1]).Children[0];
            PnlOpcoesAtuais.Children.Add(r);
            var y = LinhaResumo("Yokebones", new[] { "…" }, AbaYokebones, "abrir", ultima: true);
            txtResumoYokebones = (TextBlock)((StackPanel)y.Children[1]).Children[0];
            PnlOpcoesAtuais.Children.Add(y);
            BtnReparar.Content = outra ? "Atualizar" : "Reparar";
            BtnReparar.ToolTip = outra ? "Leva a versão deste programa ao jogo, com as suas opções." : "Confere os arquivos da interface e refaz os trocados ou danificados, com as suas opções.";
            CarregarOpcoes(o);
            Mostrar(PagPainel);
            if (AbaResumo.IsChecked == true) _ = MostrarAba(false); else AbaResumo.IsChecked = true;
            if (imagens == null) _ = CompletarResumo();
        }

        /// <summary>Uma linha do resumo: título, valores (um por linha) e o link para a aba.</summary>
        Grid LinhaResumo(string titulo, IEnumerable<string> valores, RadioButton aba, string link = "mudar", bool ultima = false)
        {
            var g = new Grid { Margin = new Thickness(0, 6, 0, 6) };
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(130) });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            g.Children.Add(new TextBlock { Text = titulo, Foreground = Cor("Creme"), FontWeight = FontWeights.SemiBold });
            var sp = new StackPanel();
            foreach (var v in valores)
            {
                var t = new TextBlock { TextWrapping = TextWrapping.Wrap };
                int i = v.IndexOf(": ", StringComparison.Ordinal);
                if (i > 0) { t.Inlines.Add(new Run(v.Substring(0, i + 2))); t.Inlines.Add(new Run(v.Substring(i + 2)) { Foreground = Brushes.White, FontWeight = FontWeights.SemiBold }); }
                else t.Inlines.Add(new Run(v) { Foreground = Brushes.White, FontWeight = FontWeights.SemiBold });
                sp.Children.Add(t);
            }
            Grid.SetColumn(sp, 1);
            g.Children.Add(sp);
            if (aba != null)
            {
                var h = new Hyperlink(new Run(link)) { Foreground = Cor("Creme") };
                h.Click += (s, e) => { if (aba.IsEnabled) aba.IsChecked = true; };
                System.Windows.Automation.AutomationProperties.SetName(h, $"{link} {titulo}");
                var tl = new TextBlock(h) { FontSize = 12.5, Margin = new Thickness(12, 0, 0, 0) };
                Grid.SetColumn(tl, 2);
                g.Children.Add(tl);
            }
            return g;
        }

        async Task CompletarResumo()
        {
            var yk = await Motor.Rodar("aparencias", jogo, null, false, null, false);
            if (txtResumoYokebones != null)
            {
                int n = yk.Ok ? Lista(yk.Dados["aparencias"]).Count() : -1;
                txtResumoYokebones.Text = n < 0 ? "não foi possível ler" : n == 0 ? "nenhum salvo neste jogo" : $"{n} {(n == 1 ? "salvo" : "salvos")} neste jogo";
            }
            var rs = await Motor.Rodar("resolucao", jogo, null, false, null, false);
            if (txtResumoResolucao != null)
            {
                if (!rs.Ok) { txtResumoResolucao.Text = "o jogo ainda não criou a configuração"; return; }
                bool cheia = rs.Verdadeiro("tela_cheia");
                string esc = rs.Dados.TryGetValue("escala_ligada", out var ev) && ev is bool eb ? (eb ? ", interface aumentando junto" : ", interface em tamanho fixo") : "";
                txtResumoResolucao.Text = $"{rs.Texto("largura")} × {rs.Texto("altura")}, {(cheia ? "em tela cheia" : "em janela")}{esc}";
            }
        }

        bool Desatualizado() => situacao.Dados.ContainsKey("desatualizado")
            ? situacao.Verdadeiro("desatualizado") : situacao.Texto("versao") != info.Texto("versao");

        // ------------------------------------------------------------ atualizar e reparar pelo aviso

        const string PedidoPendente = "Aplique ou descarte as mudanças para ";

        /// <summary>O jogo aberto no painel está com outra versão, e nada além do Atualizar resolve.</summary>
        bool JogoPedeAtualizar() => PagPainel.Visibility == Visibility.Visible && !instalando && situacao != null
            && situacao.Verdadeiro("instalado") && Desatualizado() && !interfaceTrocada;

        bool PodeAtualizarPeloAviso() => JogoPedeAtualizar() && !pendente;

        /// <summary>Logo depois da atualização do programa, a faixa do topo faz o pedido, e o Resumo não o repete.</summary>
        bool FaixaPedeAtualizar() => nova == null && Atualizada != null && Atualizada.Ok && JogoPedeAtualizar();

        string PedidoNaFaixa()
        {
            string vi = situacao.Texto("versao");
            string estado = vi != info.Texto("versao") ? $"O jogo ainda está com a {vi}." : "O jogo ainda está com arquivos mais antigos.";
            return estado + " " + (pendente ? PedidoPendente + "atualizar o jogo."
                                            : "Feche o jogo e clique em Atualizar agora. As suas escolhas são mantidas.");
        }

        List<string> MotivosDeReparo()
        {
            var m = new List<string>();
            var trocados = situacao.Lista("trocados");
            if (trocados.Count > 0) m.Add("Arquivos alterados: " + string.Join(", ", ParaTela(trocados)) + ".");
            if (situacao.Verdadeiro("tela_mudou")) m.Add("A resolução do jogo mudou, e a interface precisa ser ajustada.");
            if (situacao.Dados.TryGetValue("launcher", out var l) && l is bool lb && !lb) m.Add("As proteções do launcher estão desligadas.");
            return m;
        }

        string avisoDoJogo;

        /// <summary>No Resumo, o aviso de versão pendente e o de reparo. Só um deles tem botão. Refeito quando o conteúdo muda.</summary>
        void MostrarAvisoDoJogo()
        {
            string versao = null, reparo = null, rotulo = null;
            if (info != null && situacao != null && !instalando && !interfaceTrocada && situacao.Verdadeiro("instalado"))
            {
                string vi = situacao.Texto("versao"), vn = info.Texto("versao");
                bool outra = Desatualizado();
                if (outra && !FaixaPedeAtualizar())
                    versao = (vi != vn ? $"O jogo está com a {vi}. " : "Este programa traz arquivos mais novos que os do jogo. ")
                             + (pendente ? PedidoPendente + (vi != vn ? $"instalar a {vn}." : "atualizar o jogo.")
                                : vi != vn ? $"Feche-o e clique em Atualizar agora para instalar a {vn} com as suas opções."
                                : "Feche o jogo e clique em Atualizar agora para instalar com as suas opções.");
                var motivos = MotivosDeReparo();
                if (motivos.Count > 0)
                    reparo = string.Join("\n", motivos) + "\n" + (outra ? "Atualizar o jogo também resolve isto."
                             : pendente ? PedidoPendente + "reparar." : "Feche o jogo e clique em Reparar agora.");
                if (!pendente) rotulo = outra ? "Atualizar agora" : "Reparar agora";
            }
            string chave = versao + "|" + reparo + "|" + rotulo;
            if (chave == avisoDoJogo) return;
            avisoDoJogo = chave;
            PnlAvisoJogo.Children.Clear();
            if (versao != null) PnlAvisoJogo.Children.Add(rotulo != null ? Aviso(versao, rotulo, AtualizarOuReparar) : Aviso(versao));
            if (reparo != null) PnlAvisoJogo.Children.Add(rotulo == "Reparar agora" ? Aviso(reparo, rotulo, AtualizarOuReparar) : Aviso(reparo));
        }

        void BtnReparar_Click(object sender, RoutedEventArgs e) => AtualizarOuReparar();

        /// <summary>Aplica a versão do programa com as opções que já estão no jogo.</summary>
        async void AtualizarOuReparar()
        {
            if (ocupado) return;
#if TESTE
            if (acoes != null) { acoes.Add(Desatualizado() ? "atualizar" : "reparar"); return; }
#endif
            var o = new Dictionary<string, object>();
            var padrao = info.Obj("opcoes");
            foreach (var k in OpcoesAtuais()) if (padrao.ContainsKey(k.Key)) o[k.Key] = k.Value;
            if (!string.IsNullOrEmpty(situacao.Texto("tela_do_jogo")) || situacao.Verdadeiro("tela_mudou"))
                o["tela"] = situacao.Texto("tela_do_jogo");
            bool outra = Desatualizado();
            await Executar(outra ? "Atualizando" : "Reparando", outra ? "aplicar" : "reparar", Motor.Json(o), outra ? "Interface atualizada" : "Interface reparada");
        }

        const string TextoDesfazer = "Desfazer tudo o que o Configurador mudou neste jogo?\n\n"
            + "Os arquivos e a resolução voltam ao que eram antes da instalação pelo Configurador. Modificações instaladas antes "
            + "disso continuam no jogo, e as aparências do Yokebones também.\n\n"
            + "Para voltar ao original do servidor, atualize o jogo pelo launcher depois de desfazer.";

        async void BtnDesfazer_Click(object sender, RoutedEventArgs e)
        {
            if (MessageBox.Show(this, TextoDesfazer, Title, MessageBoxButton.YesNo,
                                MessageBoxImage.Question, MessageBoxResult.No) != MessageBoxResult.Yes) return;
            await Executar("Desfazendo", "desfazer", null, "Jogo devolvido ao que era antes");
        }

        void BtnOutraPasta_Click(object sender, RoutedEventArgs e) { TxtPasta.Text = ""; AbrirPasta(); }
    }
}
