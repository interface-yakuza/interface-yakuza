using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace ConfiguradorYakuza
{
    /// <summary>Uma arma do catálogo, como aparece nas listas do modo Avançado.</summary>
    public class ItemSkin
    {
        public int Id, Grupo, Subtipo, Nivel, Acao, Icone = -1;
        public bool Moda, Tematica;
        public List<int> Grupos = new List<int>();
        public string Categoria = "", Busca = "";
        public Func<int, ImageSource> Icones;
        public string Nome { get; set; }
        public string Detalhe { get; set; }
        public string Selo { get; set; }
        public string SeloDica { get; set; }
        public Brush SeloCor { get; set; }
        public ImageSource Img => Icones?.Invoke(Icone);

        public ItemSkin Copia() => (ItemSkin)MemberwiseClone();
    }

    /// <summary>Uma troca do modo Avançado (a opção skins_avancadas leva só ids e opções).</summary>
    public class TrocaSkin
    {
        public int Alvo, Origem;
        public bool Animacao;
        public string Icone = "manter", Chao = "origem";

        public Dictionary<string, object> ParaOpcao() => new Dictionary<string, object>
            { { "alvo", Alvo }, { "origem", Origem }, { "animacao", Animacao }, { "icone", Icone }, { "chao", Chao } };

        public static TrocaSkin De(object o)
        {
            if (!(o is Dictionary<string, object> d)) return null;
            try
            {
                var t = new TrocaSkin { Alvo = Convert.ToInt32(d["alvo"], CultureInfo.InvariantCulture), Origem = Convert.ToInt32(d["origem"], CultureInfo.InvariantCulture) };
                if (d.TryGetValue("animacao", out var a) && a is bool b) t.Animacao = b;
                if (d.TryGetValue("icone", out var i) && i is string si) t.Icone = si;
                if (d.TryGetValue("chao", out var c) && c is string sc) t.Chao = sc;
                return t;
            }
            catch (Exception) { return null; }
        }
    }

    /// <summary>Modo Avançado da aba Skins: catálogo do jogo do jogador, lista de trocas, editor,
    /// guia, exportar e importar. As regras são as do motor (skins_armas.py); aqui só a mesma conta para filtrar e marcar.</summary>
    public partial class JanelaPrincipal
    {
        const int MaxTrocas = 200;
        const string AvisoSkinsTexto = "A lista vem das armas e skins que existem no seu jogo. A maioria não foi testada e pode ficar com "
                                     + "aparência ou animação estranha. Qualquer troca se desfaz: é só removê-la ou voltar ao Preset.";

        List<TrocaSkin> trocas = new List<TrocaSkin>();
        string catalogoJogo, telaSkins = "lista";
        bool catalogoOk, carregandoCatalogo, voltandoModo;
        string erroCatalogo;
        readonly Dictionary<int, ItemSkin> armasCat = new Dictionary<int, ItemSkin>();
        readonly Dictionary<int, ItemSkin> modaCat = new Dictionary<int, ItemSkin>();
        readonly Dictionary<int, int> acaoSub = new Dictionary<int, int>();
        readonly Dictionary<int, string> nomeSub = new Dictionary<int, string>();
        readonly Dictionary<int, int> grupoSub = new Dictionary<int, int>();
        readonly Dictionary<int, int> armasSub = new Dictionary<int, int>();
        List<Dictionary<string, object>> gruposCat = new List<Dictionary<string, object>>();
        BitmapSource folhaIcones;
        int colunasIcones = 64, ladoIcone = 32;
        readonly Dictionary<int, ImageSource> icones = new Dictionary<int, ImageSource>();
        ItemSkin editorAlvo;
        TrocaSkin editorOriginal;
        bool carregandoEditor;

        static readonly Brush CorOk = new SolidColorBrush(Color.FromRgb(0x7C, 0xC4, 0x7F));
        static readonly Brush CorMeio = new SolidColorBrush(Color.FromRgb(0xE8, 0xB0, 0x4A));
        static readonly Brush CorNao = new SolidColorBrush(Color.FromRgb(0xF5, 0x1F, 0x29));

        static string SemAcento(string s)
        {
            var sb = new StringBuilder();
            foreach (var c in (s ?? "").Normalize(NormalizationForm.FormD))
                if (CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark) sb.Append(c);
            return sb.ToString().Normalize(NormalizationForm.FormC).ToLowerInvariant();
        }

        static int Int(object v) => Convert.ToInt32(v, CultureInfo.InvariantCulture);

        bool TemAvancado => Tem("skins_modo") && Tem("skins_avancadas");
        bool ModoAvancado => TemAvancado && RadSkinsAvancado.IsChecked == true;

        // ------------------------------------------------------------ opções

        /// <summary>Chamado pelo CarregarOpcoes (com carregandoOpcoes ligado).</summary>
        void CarregarSkinsAvancadas(Dictionary<string, object> o)
        {
            PnlModoSkins.Visibility = TemAvancado ? Visibility.Visible : Visibility.Collapsed;
            trocas = Lista(o.TryGetValue("skins_avancadas", out var v) ? v : null).Select(TrocaSkin.De).Where(t => t != null).ToList();
            bool av = TemAvancado && Txt(o, "skins_modo", "preset") == "avancado";
            voltandoModo = true;
            (av ? RadSkinsAvancado : RadSkinsPreset).IsChecked = true;
            voltandoModo = false;
            telaSkins = "lista";
            MostrarModoSkins();
        }

        void OpcoesDasSkins(Dictionary<string, object> o)
        {
            if (!TemAvancado) return;
            o["skins_modo"] = ModoAvancado ? "avancado" : "preset";
            o["skins_avancadas"] = trocas.Select(t => (object)t.ParaOpcao()).ToArray();
        }

        string ValorDasSkins(string k, Dictionary<string, object> o)
        {
            if (k == "skins_modo") return Txt(o, "skins_modo", "preset") == "avancado" ? "Avançado" : "Preset";
            int n = Lista(o.TryGetValue("skins_avancadas", out var v) ? v : null).Count();
            return n == 0 ? "nenhuma troca" : n == 1 ? "1 troca" : $"{n} trocas";
        }

        IEnumerable<string> ResumoSkins(Dictionary<string, object> o)
        {
            if (TemAvancado && Txt(o, "skins_modo", "preset") == "avancado")
                return new[] { "Modo: Avançado", "Trocas: " + ValorDasSkins("skins_avancadas", o) };
            return TemAvancado ? new[] { "Modo: Preset", $"Skins: {Valor("bestas", o)}" } : new[] { $"Skins: {Valor("bestas", o)}" };
        }

        // ------------------------------------------------------------ modo

        async void ModoSkins_Checked(object sender, RoutedEventArgs e)
        {
            if (!IsLoaded || voltandoModo) return;
            if (!carregandoOpcoes && sender == RadSkinsAvancado)
            {
                var resp = await Dialogo("Usar o modo Avançado", new UIElement[]
                {
                    Paragrafo("No modo Avançado, as skins das bestas do preset deixam de ser aplicadas. Se quiser mantê-las, configure-as de novo na lista."),
                    Paragrafo("O botão \"Começar com as bestas do preset\" põe as três na lista para você. A sua escolha do Preset fica guardada para quando voltar a ele.", "Nota")
                }, ("cancelar", "Cancelar", false), ("avancado", "Usar o modo Avançado", true));
                if (resp != "avancado")
                {
                    voltandoModo = true;
                    RadSkinsPreset.IsChecked = true;
                    voltandoModo = false;
                    return;
                }
            }
            telaSkins = "lista";
            MostrarModoSkins();
            Mudou();
        }

        void MostrarModoSkins()
        {
            bool av = ModoAvancado;
            SvSkinsPreset.Visibility = av ? Visibility.Collapsed : Visibility.Visible;
            foreach (var p in new UIElement[] { PnlSkinsLista, PnlEditorSkin, PnlGuiaSkins, TxtSkinsCarregando }) p.Visibility = Visibility.Collapsed;
            if (!av) return;
            if (catalogoJogo != jogo && !carregandoCatalogo) { _ = CarregarCatalogo(); }
            if (carregandoCatalogo)
            {
                TxtSkinsCarregando.Text = "Lendo as armas e os ícones do seu jogo… (na primeira vez pode levar alguns segundos)";
                TxtSkinsCarregando.Visibility = Visibility.Visible;
                return;
            }
            (telaSkins == "editor" ? (UIElement)PnlEditorSkin : telaSkins == "guia" ? PnlGuiaSkins : PnlSkinsLista).Visibility = Visibility.Visible;
            if (telaSkins == "lista") ListarTrocas();
        }

        static string PastaCacheSkins(string jogo)
        {
            using (var sha = SHA1.Create())
            {
                var h = sha.ComputeHash(Encoding.UTF8.GetBytes((jogo ?? "").ToLowerInvariant().TrimEnd('\\')));
                return Path.Combine(Motor.Estado, "skins", BitConverter.ToString(h, 0, 6).Replace("-", "").ToLowerInvariant());
            }
        }

        // ------------------------------------------------------------ catálogo

        async Task CarregarCatalogo()
        {
            carregandoCatalogo = true;
            string pasta = jogo;
            MostrarModoSkins();
            var r = await Motor.Rodar("catalogo-skins", pasta, null, false, null, false, "--destino", PastaCacheSkins(pasta));
            carregandoCatalogo = false;
            if (pasta != jogo) { catalogoJogo = null; MostrarModoSkins(); return; }
            catalogoJogo = pasta;
            armasCat.Clear(); modaCat.Clear(); acaoSub.Clear(); nomeSub.Clear(); grupoSub.Clear(); armasSub.Clear(); icones.Clear();
            gruposCat = new List<Dictionary<string, object>>();
            folhaIcones = null;
            catalogoOk = r.Ok;
            erroCatalogo = r.Ok ? null : r.Mensagem;
            if (r.Ok)
            {
                gruposCat = Lista(r.Dados["grupos"]).OfType<Dictionary<string, object>>().ToList();
                foreach (var g in gruposCat)
                    foreach (var s in Lista(g["subtipos"]).OfType<Dictionary<string, object>>())
                    {
                        int id = Int(s["id"]);
                        acaoSub[id] = s["acao"] == null ? -1 : Int(s["acao"]);
                        nomeSub[id] = T(s, "nome");
                        grupoSub[id] = Int(g["id"]);
                        armasSub[id] = Int(s["armas"]);
                    }
                colunasIcones = r.Dados.TryGetValue("colunas", out var c) ? Int(c) : 64;
                ladoIcone = r.Dados.TryGetValue("icone_lado", out var l) ? Int(l) : 32;
                try
                {
                    using (var fs = File.OpenRead(r.Texto("folha")))
                        folhaIcones = BitmapDecoder.Create(fs, BitmapCreateOptions.None, BitmapCacheOption.OnLoad).Frames[0];
                }
                catch (Exception) { folhaIcones = null; }
                foreach (var a in Lista(r.Dados["armas"]).OfType<Dictionary<string, object>>())
                {
                    var it = new ItemSkin { Id = Int(a["id"]), Nome = T(a, "nome"), Grupo = Int(a["grupo"]), Subtipo = Int(a["subtipo"]),
                                            Nivel = Int(a["nivel"]), Icone = Int(a["icone"]), Icones = IconeDe };
                    it.Acao = acaoSub.TryGetValue(it.Subtipo, out var ac) ? ac : -1;
                    it.Busca = SemAcento(it.Nome);
                    armasCat[it.Id] = it;
                }
                foreach (var m in Lista(r.Dados["moda"]).OfType<Dictionary<string, object>>())
                {
                    var it = new ItemSkin { Id = Int(m["id"]), Nome = T(m, "nome"), Moda = true, Acao = Int(m["acao"]), Categoria = T(m, "categoria"),
                                            Tematica = m["tematica"] is bool tb && tb, Icone = Int(m["icone"]), Icones = IconeDe,
                                            Grupos = Lista(m["grupos"]).Select(Int).ToList() };
                    it.Busca = SemAcento(it.Nome);
                    modaCat[it.Id] = it;
                }
            }
            MostrarModoSkins();
        }

        ImageSource IconeDe(int i)
        {
            if (i < 0 || folhaIcones == null) return null;
            if (icones.TryGetValue(i, out var img)) return img;
            try
            {
                var cb = new CroppedBitmap(folhaIcones, new Int32Rect(i % colunasIcones * ladoIcone, i / colunasIcones * ladoIcone, ladoIcone, ladoIcone));
                cb.Freeze();
                icones[i] = cb;
                return cb;
            }
            catch (Exception) { return icones[i] = null; }
        }

        string NomeGrupo(int g) => T(gruposCat.FirstOrDefault(x => Int(x["id"]) == g) ?? new Dictionary<string, object>(), "nome");

        string NomeSub(int s) => nomeSub.TryGetValue(s, out var n) ? n : "";

        ItemSkin Visual(int id) => armasCat.TryGetValue(id, out var a) ? a : modaCat.TryGetValue(id, out var m) ? m : null;

        /// <summary>"tipo" (arma comum do mesmo tipo), "animacao" (moda da mesma animação), "grupo" ou null (outro grupo).</summary>
        string Compat(ItemSkin alvo, ItemSkin v)
        {
            if (v == null || alvo == null || v.Id == alvo.Id) return null;
            int acaoAlvo = acaoSub.TryGetValue(alvo.Subtipo, out var a) ? a : -1;
            if (v.Moda) return !v.Grupos.Contains(alvo.Grupo) ? null : v.Acao == acaoAlvo ? "animacao" : "grupo";
            return v.Grupo != alvo.Grupo ? null : v.Subtipo == alvo.Subtipo ? "tipo" : "grupo";
        }

        /// <summary>Subtipo que a animação da skin daria ao alvo, ou null quando a animação já é a mesma.</summary>
        int? SubtipoAnimacao(ItemSkin alvo, ItemSkin v)
        {
            int acaoAlvo = acaoSub.TryGetValue(alvo.Subtipo, out var a) ? a : -1;
            if (v.Acao == acaoAlvo) return null;
            if (!v.Moda) return v.Grupo == alvo.Grupo ? v.Subtipo : (int?)null;
            var cand = grupoSub.Where(kv => kv.Value == alvo.Grupo && acaoSub.TryGetValue(kv.Key, out var x) && x == v.Acao)
                               .OrderByDescending(kv => armasSub.TryGetValue(kv.Key, out var n) ? n : 0).ThenBy(kv => kv.Key).ToList();
            return cand.Count > 0 ? cand[0].Key : (int?)null;
        }

        string DicaSelo(string c, ItemSkin alvo) =>
            c == "tipo" ? "Mesmo tipo de arma: o visual encaixa sem mudar a animação."
            : c == "animacao" ? "Mesma animação: a skin foi feita para este tipo de arma."
            : $"Mesmo grupo, outro tipo: a animação continua a de {NomeSub(alvo.Subtipo)}, a menos que você ligue a animação da skin (experimental).";

        const string DicaTematica = "Skin temática (comida, instrumento, objeto): a animação própria dela não vai junto, e a aparência pode ficar estranha.";

        /// <summary>(alvo, visual, motivo): motivo != null quando a troca não vale no jogo de agora.</summary>
        (ItemSkin alvo, ItemSkin visual, string motivo) ConferirTroca(TrocaSkin t)
        {
            armasCat.TryGetValue(t.Alvo, out var alvo);
            var v = Visual(t.Origem);
            if (alvo == null) return (null, v, modaCat.ContainsKey(t.Alvo) ? "arma de moda não pode ser alvo" : $"a arma {t.Alvo} não existe no seu jogo (ou é de um tipo que não aparece na 1.2.6)");
            if (v == null) return (alvo, null, $"o visual {t.Origem} não existe no seu jogo");
            if (Compat(alvo, v) == null) return (alvo, v, $"{v.Nome} é de outro grupo de arma");
            return (alvo, v, null);
        }

        // ------------------------------------------------------------ lista de trocas

        void ListarTrocas()
        {
            TxtAvisoSkins.Text = catalogoOk ? AvisoSkinsTexto
                : "Não foi possível ler as armas do seu jogo: " + erroCatalogo + " Sem isso, o modo Avançado não oferece trocas.";
            foreach (var b in new[] { BtnNovaTroca, BtnBestasPreset, BtnImportarSkins }) b.IsEnabled = catalogoOk && trocas.Count < MaxTrocas;
            BtnImportarSkins.IsEnabled = catalogoOk;
            BtnExportarSkins.IsEnabled = catalogoOk && trocas.Count > 0;
            BtnBestasPreset.Visibility = Itens("bestas").Any(x => x.ContainsKey("origem")) ? Visibility.Visible : Visibility.Collapsed;
            TxtContagemSkins.Text = $"{trocas.Count} de {MaxTrocas} trocas";
            PnlTrocas.Children.Clear();
            if (trocas.Count == 0)
            {
                PnlTrocas.Children.Add(Paragrafo(catalogoOk
                    ? "Nenhuma troca ainda. Use \"+ Nova troca\" para escolher uma arma do seu jogo e o visual dela, ou comece com as bestas do preset."
                    : "Nenhuma troca.", "Nota"));
                return;
            }
            foreach (var t in trocas.ToList()) PnlTrocas.Children.Add(LinhaTroca(t));
        }

        Image Icone32(ItemSkin it) => new Image { Source = it?.Img, Width = 32, Height = 32, Margin = new Thickness(0, 0, 8, 0), VerticalAlignment = VerticalAlignment.Center };

        Border LinhaTroca(TrocaSkin t)
        {
            var (alvo, v, motivo) = catalogoOk ? ConferirTroca(t) : (null, null, "o catálogo do jogo não foi lido");
            var g = new Grid();
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            var sp = new StackPanel();
            var linha = new StackPanel { Orientation = Orientation.Horizontal };
            linha.Children.Add(new Border { Width = 32, Height = 32, Background = Cor("PainelClaro"), Margin = new Thickness(0, 0, 8, 0), Child = Icone32(alvo) });
            linha.Children.Add(new TextBlock { Text = (alvo?.Nome ?? $"Arma {t.Alvo}"), Foreground = Brushes.White, FontWeight = FontWeights.SemiBold,
                                               VerticalAlignment = VerticalAlignment.Center, MaxWidth = 190, TextTrimming = TextTrimming.CharacterEllipsis });
            linha.Children.Add(new TextBlock { Text = "  →  ", Foreground = Cor("Creme"), VerticalAlignment = VerticalAlignment.Center });
            linha.Children.Add(new Border { Width = 32, Height = 32, Background = Cor("PainelClaro"), Margin = new Thickness(0, 0, 8, 0), Child = Icone32(v) });
            linha.Children.Add(new TextBlock { Text = (v?.Nome ?? $"Visual {t.Origem}"), VerticalAlignment = VerticalAlignment.Center, MaxWidth = 210,
                                               TextTrimming = TextTrimming.CharacterEllipsis });
            sp.Children.Add(linha);
            var det = new TextBlock { FontSize = 12, Margin = new Thickness(0, 3, 0, 0), TextWrapping = TextWrapping.Wrap };
            if (motivo != null)
            {
                det.Inlines.Add(new System.Windows.Documents.Run("✖ não vale mais: " + motivo + ". A troca é ignorada ao aplicar.") { Foreground = CorNao });
            }
            else
            {
                string c = Compat(alvo, v);
                det.Inlines.Add(new System.Windows.Documents.Run(c == "grupo" ? "⚠ mesmo grupo" : c == "tipo" ? "✔ mesmo tipo" : "✔ mesma animação")
                                { Foreground = c == "grupo" ? CorMeio : CorOk, ToolTip = DicaSelo(c, alvo) });
                var extras = new List<string> { $"{NomeGrupo(alvo.Grupo)} · {NomeSub(alvo.Subtipo)} · id {alvo.Id}" };
                int? sub = SubtipoAnimacao(alvo, v);
                if (t.Animacao && sub != null) extras.Add($"animação de {NomeSub(sub.Value)} (experimental)");
                if (t.Icone == "origem") extras.Add("ícone da skin");
                if (t.Chao == "manter") extras.Add("chão da arma");
                if (v.Tematica) extras.Add("temática");
                det.Inlines.Add(new System.Windows.Documents.Run("   " + string.Join(" · ", extras)) { Foreground = Cor("Apagado") });
            }
            sp.Children.Add(det);
            g.Children.Add(sp);
            var bs = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            if (motivo == null)
            {
                var ed = new Button { Content = "Editar", Style = (Style)FindResource("Secundario"), Padding = new Thickness(12, 4, 12, 4), FontSize = 12.5 };
                ed.Click += (s, e) => AbrirEditor(t);
                System.Windows.Automation.AutomationProperties.SetName(ed, "Editar a skin de " + (alvo?.Nome ?? t.Alvo.ToString(CultureInfo.InvariantCulture)));
                bs.Children.Add(ed);
            }
            var rm = new Button { Content = "Remover", Style = (Style)FindResource("Secundario"), Padding = new Thickness(12, 4, 12, 4), FontSize = 12.5,
                                  Margin = new Thickness(8, 0, 0, 0) };
            rm.Click += (s, e) => { trocas.Remove(t); ListarTrocas(); Mudou(); };
            System.Windows.Automation.AutomationProperties.SetName(rm, "Remover a skin de " + (alvo?.Nome ?? t.Alvo.ToString(CultureInfo.InvariantCulture)));
            System.Windows.Automation.AutomationProperties.SetAutomationId(rm, "RemoverTroca_" + t.Alvo);
            bs.Children.Add(rm);
            Grid.SetColumn(bs, 1);
            g.Children.Add(bs);
            return new Border { Background = Cor("Painel"), BorderBrush = motivo != null ? CorNao : Cor("Linha"), BorderThickness = new Thickness(1),
                                Margin = new Thickness(0, 0, 0, -1), Padding = new Thickness(10, 7, 10, 7), Child = g };
        }

        async void BtnBestasPreset_Click(object sender, RoutedEventArgs e)
        {
            int n = 0;
            foreach (var b in Itens("bestas").Where(x => x.ContainsKey("origem")))
            {
                int alvo = Int(b["id"]);
                if (trocas.Any(t => t.Alvo == alvo) || trocas.Count >= MaxTrocas) continue;
                trocas.Add(new TrocaSkin { Alvo = alvo, Origem = Int(b["origem"]), Animacao = b.TryGetValue("animacao", out var a) && a is bool ab && ab });
                n++;
            }
            ListarTrocas();
            Mudou();
            if (n == 0) await Mensagem("Bestas do preset", "As bestas do preset já estão na lista. As trocas que você já tinha para elas continuam como estavam.");
        }

        // ------------------------------------------------------------ editor (alvo -> visual)

        void BtnNovaTroca_Click(object sender, RoutedEventArgs e) => AbrirEditor(null);

        void AbrirEditor(TrocaSkin t)
        {
            editorOriginal = t;
            carregandoEditor = true;
            CmbGrupoAlvo.Items.Clear();
            CmbGrupoAlvo.Items.Add(new ComboBoxItem { Content = "Todos os grupos", Tag = 0 });
            foreach (var g in gruposCat) CmbGrupoAlvo.Items.Add(new ComboBoxItem { Content = T(g, "nome"), Tag = Int(g["id"]) });
            CmbGrupoAlvo.SelectedIndex = 0;
            TxtNivelAlvo.Text = ""; TxtBuscaAlvo.Text = ""; TxtBuscaVisual.Text = "";
            ChkVisualComuns.IsChecked = true; ChkVisualModa.IsChecked = true;
            PreencherSubtiposAlvo();
            carregandoEditor = false;
            telaSkins = "editor";
            MostrarModoSkins();
            if (t != null && armasCat.TryGetValue(t.Alvo, out var alvo))
            {
                editorAlvo = alvo;
                MostrarPassoVisual(t);
            }
            else
            {
                editorAlvo = null;
                MostrarPassoAlvo();
            }
        }

        void MostrarPassoAlvo()
        {
            PnlPassoAlvo.Visibility = Visibility.Visible;
            PnlPassoVisual.Visibility = Visibility.Collapsed;
            TxtEditorPasso.Text = (editorOriginal == null ? "Nova troca" : "Editar troca") + " · 1 de 2: escolha a arma alvo";
            BtnEditorVoltar.Visibility = Visibility.Collapsed;
            BtnEditorSalvar.Visibility = Visibility.Collapsed;
            BtnEditorProximo.Visibility = Visibility.Visible;
            FiltrarAlvos();
            if (editorAlvo != null) LstAlvos.SelectedItem = LstAlvos.Items.OfType<ItemSkin>().FirstOrDefault(i => i.Id == editorAlvo.Id);
            BtnEditorProximo.IsEnabled = LstAlvos.SelectedItem != null;
        }

        void PreencherSubtiposAlvo()
        {
            int g = (CmbGrupoAlvo.SelectedItem as ComboBoxItem)?.Tag is int gi ? gi : 0;
            CmbSubtipoAlvo.Items.Clear();
            CmbSubtipoAlvo.Items.Add(new ComboBoxItem { Content = "Todos os tipos", Tag = 0 });
            foreach (var kv in grupoSub.Where(kv => g == 0 || kv.Value == g).OrderBy(kv => NomeGrupo(kv.Value)).ThenBy(kv => NomeSub(kv.Key)))
                CmbSubtipoAlvo.Items.Add(new ComboBoxItem { Content = g == 0 ? $"{NomeSub(kv.Key)} ({NomeGrupo(kv.Value)})" : NomeSub(kv.Key), Tag = kv.Key });
            CmbSubtipoAlvo.SelectedIndex = 0;
        }

        void FiltroAlvo_Changed(object sender, SelectionChangedEventArgs e)
        {
            if (carregandoEditor) return;
            if (sender == CmbGrupoAlvo) { carregandoEditor = true; PreencherSubtiposAlvo(); carregandoEditor = false; }
            FiltrarAlvos();
        }

        void FiltroAlvoTexto_Changed(object sender, TextChangedEventArgs e) { if (!carregandoEditor) FiltrarAlvos(); }

        void FiltrarAlvos()
        {
            int g = (CmbGrupoAlvo.SelectedItem as ComboBoxItem)?.Tag is int gi ? gi : 0;
            int s = (CmbSubtipoAlvo.SelectedItem as ComboBoxItem)?.Tag is int si ? si : 0;
            int.TryParse(TxtNivelAlvo.Text.Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out int nivel);
            string busca = SemAcento(TxtBuscaAlvo.Text.Trim());
            bool porId = int.TryParse(busca, NumberStyles.Integer, CultureInfo.InvariantCulture, out int id);
            var itens = armasCat.Values.Where(a => (g == 0 || a.Grupo == g) && (s == 0 || a.Subtipo == s) && a.Nivel >= nivel
                                                   && (busca == "" || a.Busca.Contains(busca) || (porId && a.Id == id)))
                                       .OrderByDescending(a => porId && a.Id == id).ThenByDescending(a => a.Nivel).ThenBy(a => a.Nome, StringComparer.CurrentCulture)
                                       .Select(a =>
                                       {
                                           var c = a.Copia();
                                           c.Detalhe = $"{NomeGrupo(a.Grupo)} · {NomeSub(a.Subtipo)} · nível {a.Nivel} · id {a.Id}";
                                           bool tem = trocas.Any(t => t.Alvo == a.Id && t != editorOriginal);
                                           c.Selo = tem ? "já tem skin" : "";
                                           c.SeloCor = CorMeio;
                                           c.SeloDica = tem ? "Esta arma já tem uma troca na lista; salvar substitui a anterior." : null;
                                           return c;
                                       }).ToList();
            LstAlvos.ItemsSource = itens;
            TxtContagemAlvo.Text = itens.Count == 1 ? "1 arma" : $"{itens.Count} armas";
            BtnEditorProximo.IsEnabled = false;
        }

        void LstAlvos_SelectionChanged(object sender, SelectionChangedEventArgs e) => BtnEditorProximo.IsEnabled = LstAlvos.SelectedItem != null;

        void BtnEditorProximo_Click(object sender, RoutedEventArgs e)
        {
            if (!(LstAlvos.SelectedItem is ItemSkin it) || !armasCat.TryGetValue(it.Id, out var alvo)) return;
            editorAlvo = alvo;
            var t = editorOriginal != null && editorOriginal.Alvo == alvo.Id ? editorOriginal : trocas.FirstOrDefault(x => x.Alvo == alvo.Id);
            MostrarPassoVisual(t);
        }

        void MostrarPassoVisual(TrocaSkin t)
        {
            PnlPassoAlvo.Visibility = Visibility.Collapsed;
            PnlPassoVisual.Visibility = Visibility.Visible;
            TxtEditorPasso.Text = (editorOriginal == null ? "Nova troca" : "Editar troca") + " · 2 de 2: escolha o visual";
            BtnEditorVoltar.Visibility = Visibility.Visible;
            BtnEditorProximo.Visibility = Visibility.Collapsed;
            BtnEditorSalvar.Visibility = Visibility.Visible;
            var a = editorAlvo;
            var ficha = new StackPanel { Orientation = Orientation.Horizontal };
            ficha.Children.Add(new Border { Width = 32, Height = 32, Background = Cor("Painel"), Margin = new Thickness(0, 0, 8, 0), Child = Icone32(a) });
            var tx = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            tx.Children.Add(new TextBlock { Text = a.Nome, Foreground = Brushes.White, FontWeight = FontWeights.SemiBold });
            tx.Children.Add(new TextBlock { Text = $"Arma alvo · {NomeGrupo(a.Grupo)} · {NomeSub(a.Subtipo)} · nível {a.Nivel} · id {a.Id}", Style = (Style)FindResource("Nota") });
            ficha.Children.Add(tx);
            BrdAlvoEscolhido.Child = ficha;
            carregandoEditor = true;
            CmbSubtipoVisual.Items.Clear();
            CmbSubtipoVisual.Items.Add(new ComboBoxItem { Content = "Todos os tipos", Tag = 0 });
            foreach (var kv in grupoSub.Where(kv => kv.Value == a.Grupo).OrderBy(kv => NomeSub(kv.Key)))
                CmbSubtipoVisual.Items.Add(new ComboBoxItem { Content = NomeSub(kv.Key), Tag = kv.Key });
            CmbSubtipoVisual.SelectedIndex = 0;
            ChkSkinAnimacao.IsChecked = t?.Animacao ?? false;
            ChkSkinIcone.IsChecked = t?.Icone == "origem";
            ChkSkinChao.IsChecked = t?.Chao == "manter";
            carregandoEditor = false;
            FiltrarVisuais();
            if (t != null) LstVisuais.SelectedItem = LstVisuais.Items.OfType<ItemSkin>().FirstOrDefault(i => i.Id == t.Origem);
            if (LstVisuais.SelectedItem != null) LstVisuais.ScrollIntoView(LstVisuais.SelectedItem);
            AtualizarOpcoesTroca();
        }

        void FiltroVisual_Changed(object sender, SelectionChangedEventArgs e) { if (!carregandoEditor) FiltrarVisuais(); }

        void FiltroVisualTexto_Changed(object sender, TextChangedEventArgs e) { if (!carregandoEditor) FiltrarVisuais(); }

        void FiltroVisual_Click(object sender, RoutedEventArgs e) => FiltrarVisuais();

        void FiltrarVisuais()
        {
            var a = editorAlvo;
            if (a == null) return;
            int antes = (LstVisuais.SelectedItem as ItemSkin)?.Id ?? -1;
            int s = (CmbSubtipoVisual.SelectedItem as ComboBoxItem)?.Tag is int si ? si : 0;
            int acaoFiltro = s != 0 && acaoSub.TryGetValue(s, out var af) ? af : -2;
            string busca = SemAcento(TxtBuscaVisual.Text.Trim());
            bool porId = int.TryParse(busca, NumberStyles.Integer, CultureInfo.InvariantCulture, out int id);
            var fonte = (ChkVisualComuns.IsChecked == true ? armasCat.Values : Enumerable.Empty<ItemSkin>())
                        .Concat(ChkVisualModa.IsChecked == true ? modaCat.Values : Enumerable.Empty<ItemSkin>());
            var itens = new List<ItemSkin>();
            foreach (var v in fonte)
            {
                string c = Compat(a, v);
                if (c == null) continue;
                if (s != 0 && (v.Moda ? v.Acao != acaoFiltro : v.Subtipo != s)) continue;
                if (busca != "" && !v.Busca.Contains(busca) && !(porId && v.Id == id)) continue;
                var x = v.Copia();
                x.Detalhe = v.Moda ? $"Moda · {v.Categoria} · id {v.Id}" + (v.Tematica ? " · temática" : "")
                                   : $"Arma comum · {NomeSub(v.Subtipo)} · nível {v.Nivel} · id {v.Id}";
                x.Selo = (c == "tipo" ? "✔ mesmo tipo" : c == "animacao" ? "✔ mesma animação" : "⚠ mesmo grupo") + (v.Tematica ? " · temática" : "");
                x.SeloCor = c == "grupo" || v.Tematica ? CorMeio : CorOk;
                x.SeloDica = DicaSelo(c, a) + (v.Tematica ? "\n" + DicaTematica : "");
                itens.Add(x);
            }
            itens = itens.OrderByDescending(x => porId && x.Id == id).ThenBy(x => x.Selo.StartsWith("⚠") ? 1 : 0).ThenBy(x => x.Moda ? 0 : 1)
                         .ThenByDescending(x => x.Nivel).ThenBy(x => x.Nome, StringComparer.CurrentCulture).ToList();
            LstVisuais.ItemsSource = itens;
            LstVisuais.SelectedItem = itens.FirstOrDefault(x => x.Id == antes);
            TxtContagemVisual.Text = (itens.Count == 1 ? "1 visual compatível" : $"{itens.Count} visuais compatíveis")
                                     + ". Passe o mouse no selo para ver o que esperar.";
            AtualizarOpcoesTroca();
        }

        void LstVisuais_SelectionChanged(object sender, SelectionChangedEventArgs e) => AtualizarOpcoesTroca();

        void OpcaoTroca_Click(object sender, RoutedEventArgs e) { }

        void AtualizarOpcoesTroca()
        {
            var v = LstVisuais.SelectedItem is ItemSkin it ? Visual(it.Id) : null;
            BtnEditorSalvar.IsEnabled = v != null;
            int? sub = v != null && editorAlvo != null ? SubtipoAnimacao(editorAlvo, v) : null;
            ChkSkinAnimacao.IsEnabled = sub != null;
            TxtSkinAnimacao.Text = v == null ? "Animação da skin (experimental)"
                : sub != null ? $"Animação de {NomeSub(sub.Value)} (experimental)" : "Animação: a mesma da arma";
            ChkSkinAnimacao.ToolTip = sub != null
                ? $"Usa a animação de {NomeSub(sub.Value)} em vez da de {NomeSub(editorAlvo.Subtipo)}: o tipo da arma muda só no seu jogo. Projétil e atributos continuam iguais."
                : "A skin já usa a mesma animação da arma alvo; não há o que trocar.";
            ChkSkinAnimacao.Opacity = sub != null ? 1 : 0.6;
        }

        void BtnEditorVoltar_Click(object sender, RoutedEventArgs e) => MostrarPassoAlvo();

        void BtnEditorCancelar_Click(object sender, RoutedEventArgs e) { telaSkins = "lista"; MostrarModoSkins(); }

        async void BtnEditorSalvar_Click(object sender, RoutedEventArgs e)
        {
            if (editorAlvo == null || !(LstVisuais.SelectedItem is ItemSkin v)) return;
            var nova = new TrocaSkin
            {
                Alvo = editorAlvo.Id, Origem = v.Id,
                Animacao = ChkSkinAnimacao.IsEnabled && ChkSkinAnimacao.IsChecked == true,
                Icone = ChkSkinIcone.IsChecked == true ? "origem" : "manter",
                Chao = ChkSkinChao.IsChecked == true ? "manter" : "origem"
            };
            int pos = editorOriginal != null ? trocas.IndexOf(editorOriginal) : -1;
            if (editorOriginal != null) trocas.Remove(editorOriginal);
            int igual = trocas.FindIndex(t => t.Alvo == nova.Alvo);
            if (igual >= 0) { trocas.RemoveAt(igual); if (pos < 0 || igual < pos) pos = igual; }
            if (trocas.Count >= MaxTrocas)
            {
                if (editorOriginal != null) trocas.Insert(Math.Min(Math.Max(pos, 0), trocas.Count), editorOriginal);
                await Mensagem("Lista cheia", $"A lista já tem {MaxTrocas} trocas, o máximo. Remova alguma para acrescentar outra.");
                return;
            }
            if (pos >= 0 && pos <= trocas.Count) trocas.Insert(pos, nova); else trocas.Add(nova);
            telaSkins = "lista";
            MostrarModoSkins();
            Mudou();
        }

        // ------------------------------------------------------------ exportar e importar

        async void BtnExportarSkins_Click(object sender, RoutedEventArgs e)
        {
            if (trocas.Count == 0) return;
            var d = new Microsoft.Win32.SaveFileDialog
            {
                Title = "Exportar skins", FileName = "minhas skins", DefaultExt = ".yakskins", AddExtension = true, OverwritePrompt = true,
                Filter = "Skins do Configurador Yakuza (*.yakskins)|*.yakskins",
                InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments)
            };
            if (d.ShowDialog(this) != true) return;
            string destino = d.FileName.EndsWith(".yakskins", StringComparison.OrdinalIgnoreCase) ? d.FileName : d.FileName + ".yakskins";
            var opc = new Dictionary<string, object> { { "skins_avancadas", trocas.Select(t => (object)t.ParaOpcao()).ToArray() } };
            var r = await Motor.Rodar("exportar-skins", jogo, Motor.Json(opc), false, null, false, "--destino", destino);
            if (!r.Ok) { await Mensagem("Não foi possível exportar", r.Mensagem); return; }
            await Mensagem("Skins exportadas", $"{r.Texto("skins")} {(r.Texto("skins") == "1" ? "troca salva" : "trocas salvas")} em:\n" + r.Texto("arquivo"),
                           "O arquivo leva só os ids, os nomes e as opções das trocas, nada do seu PC. Ele abre no Configurador Yakuza de quem receber, que confere cada troca no jogo dele.");
        }

        async void BtnImportarSkins_Click(object sender, RoutedEventArgs e)
        {
            var d = new Microsoft.Win32.OpenFileDialog
            {
                Title = "Importar skins", CheckFileExists = true,
                Filter = "Skins (*.yakskins; *.json)|*.yakskins;*.json",
                InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments)
            };
            if (d.ShowDialog(this) != true) return;
            var r = await Motor.Rodar("importar-skins", jogo, null, false, null, false, "--arquivo", d.FileName);
            if (!r.Ok) { await Mensagem("Não foi possível importar", r.Mensagem, "Nada mudou na sua lista."); return; }
            var linhas = Lista(r.Dados["linhas"]).OfType<Dictionary<string, object>>().ToList();
            var validas = Lista(r.Dados["trocas"]).Select(TrocaSkin.De).Where(t => t != null).ToList();
            var tabela = new StackPanel();
            foreach (var l in linhas.Take(60))
            {
                string sit = T(l, "situacao");
                var tb = new TextBlock { TextWrapping = TextWrapping.Wrap, FontSize = 12.5, Margin = new Thickness(0, 0, 0, 4) };
                string alvo = T(l, "jogo_alvo") != "" ? T(l, "jogo_alvo") : T(l, "nome_alvo") != "" ? T(l, "nome_alvo") : "arma " + T(l, "alvo");
                string vis = T(l, "jogo_origem") != "" ? T(l, "jogo_origem") : T(l, "nome_origem") != "" ? T(l, "nome_origem") : "visual " + T(l, "origem");
                tb.Inlines.Add(new System.Windows.Documents.Run(sit == "recusada" ? "✖ " : sit == "nome_diferente" ? "⚠ " : "✔ ")
                               { Foreground = sit == "recusada" ? CorNao : sit == "nome_diferente" ? CorMeio : CorOk, FontWeight = FontWeights.SemiBold });
                tb.Inlines.Add(new System.Windows.Documents.Run($"{alvo} → {vis}"));
                if (sit == "recusada") tb.Inlines.Add(new System.Windows.Documents.Run(": " + T(l, "motivo")) { Foreground = Cor("Apagado") });
                if (sit == "nome_diferente")
                    tb.Inlines.Add(new System.Windows.Documents.Run($" (no arquivo: {T(l, "nome_alvo")} → {T(l, "nome_origem")})") { Foreground = Cor("Apagado") });
                tabela.Children.Add(tb);
            }
            if (linhas.Count > 60) tabela.Children.Add(Paragrafo($"… e mais {linhas.Count - 60} linhas.", "Nota"));
            int rec = linhas.Count(l => T(l, "situacao") == "recusada");
            var corpo = new List<UIElement>
            {
                Paragrafo($"{Path.GetFileName(d.FileName)}: {validas.Count} de {linhas.Count} {(linhas.Count == 1 ? "troca vale" : "trocas valem")} no seu jogo"
                          + (rec > 0 ? $"; {rec} {(rec == 1 ? "foi recusada" : "foram recusadas")}." : ".")),
                new ScrollViewer { MaxHeight = 220, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = tabela, Margin = new Thickness(0, 0, 0, 6) },
                AvisoAmbar(AvisoSkinsTexto)
            };
            if (validas.Count == 0)
            {
                await Dialogo("Importar skins", corpo, ("ok", "Entendi", true));
                return;
            }
            corpo.Add(Paragrafo("Somar mantém as suas trocas (a do arquivo vale quando a arma se repete). Substituir troca a sua lista pela do arquivo. "
                                + "Nada é gravado no jogo até você aplicar.", "Nota"));
            var resp = await Dialogo("Importar skins", corpo, ("cancelar", "Cancelar", false), ("substituir", "Substituir as minhas", false),
                                     ("somar", "Somar às minhas", true));
            if (resp != "somar" && resp != "substituir") return;
            var nova = resp == "substituir" ? new List<TrocaSkin>() : trocas.ToList();
            foreach (var t in validas)
            {
                int i = nova.FindIndex(x => x.Alvo == t.Alvo);
                if (i >= 0) nova[i] = t; else nova.Add(t);
            }
            bool cortou = nova.Count > MaxTrocas;
            trocas = nova.Take(MaxTrocas).ToList();
            telaSkins = "lista";
            MostrarModoSkins();
            Mudou();
            if (cortou) await Mensagem("Lista cheia", $"A lista ficou com as primeiras {MaxTrocas} trocas, o máximo.");
        }

        // ------------------------------------------------------------ guia

        string HtmlGuia()
        {
            string modelo;
            using (var s = Application.GetResourceStream(new Uri("pack://application:,,,/recursos/guia_skins.html")).Stream)
            using (var r = new StreamReader(s, Encoding.UTF8))
                modelo = r.ReadToEnd();
            string Esc(string x) => System.Net.WebUtility.HtmlEncode(x ?? "");
            var tab = new StringBuilder();
            if (!catalogoOk || gruposCat.Count == 0)
                tab.Append("<p class=\"nota\">A tabela aparece quando o Configurador consegue ler o elements.data do seu jogo.</p>");
            else
            {
                tab.Append("<table><tr><th>Grupo</th><th>Classes que usam</th><th>Tipo</th><th>Animação</th><th>Armas</th></tr>");
                var acoes = new Dictionary<int, string> { { 0, "Uma mão" }, { 1, "Duas curtas" }, { 2, "Haste longa" }, { 3, "Duplas pesadas" },
                                                          { 4, "Pesada de duas mãos" }, { 6, "Arco" }, { 7, "Besta" }, { 8, "Punhos" }, { 9, "Funda" } };
                foreach (var g in gruposCat)
                {
                    var subs = Lista(g["subtipos"]).OfType<Dictionary<string, object>>().ToList();
                    for (int i = 0; i < subs.Count; i++)
                    {
                        tab.Append("<tr>");
                        if (i == 0)
                            tab.Append($"<td rowspan=\"{subs.Count}\"><b>{Esc(T(g, "nome"))}</b></td><td rowspan=\"{subs.Count}\">"
                                       + Esc(string.Join(", ", Lista(g["classes"]).Select(x => x.ToString()))) + "</td>");
                        int ac = subs[i]["acao"] == null ? -1 : Int(subs[i]["acao"]);
                        tab.Append($"<td>{Esc(T(subs[i], "nome"))}</td><td>{Esc(acoes.TryGetValue(ac, out var an) ? an : ac.ToString(CultureInfo.InvariantCulture))}</td>"
                                   + $"<td class=\"n\">{Esc(T(subs[i], "armas"))}</td></tr>");
                    }
                }
                tab.Append("</table>");
            }
            return modelo.Replace("{{TABELA}}", tab.ToString());
        }

        /// <summary>O WebBrowser (IE) erra os acentos de NavigateToString: tudo fora do ASCII vira entidade.</summary>
        static string ParaEntidades(string html)
        {
            var sb = new StringBuilder(html.Length + 1024);
            foreach (char c in html) sb.Append(c < 128 ? c.ToString() : "&#" + (int)c + ";");
            return sb.ToString();
        }

        void BtnGuiaSkins_Click(object sender, RoutedEventArgs e)
        {
            telaSkins = "guia";
            MostrarModoSkins();
            try { WebGuiaSkins.NavigateToString(ParaEntidades(HtmlGuia())); }
            catch (Exception ex) { telaSkins = "lista"; MostrarModoSkins(); _ = Mensagem("Não foi possível abrir o guia", ex.Message); }
        }

        void BtnGuiaVoltar_Click(object sender, RoutedEventArgs e) { telaSkins = "lista"; MostrarModoSkins(); }

        async void BtnGuiaSalvar_Click(object sender, RoutedEventArgs e)
        {
            var d = new Microsoft.Win32.SaveFileDialog
            {
                Title = "Salvar guia", FileName = "Guia das skins", DefaultExt = ".html", AddExtension = true, OverwritePrompt = true,
                Filter = "Página (*.html)|*.html", InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments)
            };
            if (d.ShowDialog(this) != true) return;
            try
            {
                File.WriteAllText(d.FileName, HtmlGuia(), new UTF8Encoding(false));
                await Mensagem("Guia salvo", "Guia salvo em:\n" + d.FileName, "Abre em qualquer navegador, sem internet.");
            }
            catch (Exception ex) { await Mensagem("Não foi possível salvar", ex.Message); }
        }
    }
}
