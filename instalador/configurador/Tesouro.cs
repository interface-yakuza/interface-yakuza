using System;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;

namespace ConfiguradorYakuza
{
    /// <summary>Aba "Caça ao Tesouro": print do mapa da quest → coordenada do baú.
    /// Só lê: o motor extrai os tiles do mapa do surfaces.pck da pasta do jogo para o cache; a busca é TesouroBusca.</summary>
    public partial class JanelaPrincipal
    {
        TesouroBusca.Mapa mapaTesouro;
        string mapaTesouroChave;
        TesouroBusca.Resultado tesouro;
        TesouroBusca.Rgb tesouroPrint;
        BitmapSource tesouroImagem;
        bool tesouroOcupado, tesouroEsperaClique;

        static string PastaCacheTesouro(string jogo)
        {
            using (var sha = SHA1.Create())
            {
                var h = sha.ComputeHash(Encoding.UTF8.GetBytes((jogo ?? "").ToLowerInvariant().TrimEnd('\\')));
                return System.IO.Path.Combine(Motor.Estado, "tesouro", BitConverter.ToString(h, 0, 6).Replace("-", "").ToLowerInvariant());
            }
        }

        /// <summary>Escala provável do print (px do tile por px do print) pela tela do jogo; só ordena a busca.</summary>
        static double? DicaEscala(string jogo)
        {
            try
            {
                var ini = System.IO.Path.Combine(jogo, "userdata", "SystemSettings.ini");
                if (!File.Exists(ini)) return 1.12;
                int w = 0, h = 0, escala = 0;
                foreach (var l in File.ReadAllLines(ini))
                {
                    var p = l.Split('=');
                    if (p.Length != 2) continue;
                    string k = p[0].Trim();
                    int.TryParse(p[1].Trim(), out int v);
                    if (k == "RenderWid") w = v; else if (k == "RenderHei") h = v; else if (k == "ScaleUI") escala = v;
                }
                double e = escala != 0 && w > 0 && h > 0 ? Math.Max(0.78, Math.Min(1.5, Math.Min(w / 1024.0, h / 768.0))) : 1.0;
                return 1.12 / e;
            }
            catch (Exception) { return null; }
        }

        void StatusTesouro(string texto) => TxtTesouroStatus.Text = texto;

        // ------------------------------------------------------------ entrada do print

        void Janela_PreviewKeyDown(object sender, KeyEventArgs e)
        {
            if (e.Key == Key.Escape && Ampliada)
            {
                FecharAmpliada();
                e.Handled = true;
                return;
            }
            if (e.Key == Key.V && Keyboard.Modifiers == ModifierKeys.Control && PnlAbaTesouro.Visibility == Visibility.Visible
                && PagPainel.Visibility == Visibility.Visible && !(Keyboard.FocusedElement is TextBox))
            {
                e.Handled = true;
                ColarTesouro();
            }
        }

        void BtnTesouroColar_Click(object sender, RoutedEventArgs e) => ColarTesouro();

        void ColarTesouro()
        {
            try
            {
                if (Clipboard.ContainsImage())
                {
                    // confere as dimensões pelo cabeçalho do DIB antes de o Windows decodificar a imagem inteira
                    if (Clipboard.GetData(DataFormats.Dib) is Stream dib && !TesouroUi.DibAceito(dib))
                    {
                        StatusTesouro("Essa imagem é grande demais. Use o print do mapa da quest.");
                        return;
                    }
                    var img = Clipboard.GetImage();
                    if (img != null && !TesouroUi.TamanhoAceito(img.PixelWidth, img.PixelHeight))
                    {
                        StatusTesouro("Essa imagem é grande demais. Use o print do mapa da quest.");
                        return;
                    }
                    if (img != null) { _ = ProcessarTesouro(img); return; }
                }
                if (Clipboard.ContainsFileDropList())
                {
                    var arq = Clipboard.GetFileDropList().Cast<string>().FirstOrDefault();
                    if (arq != null) { AbrirArquivoTesouro(arq); return; }
                }
            }
            catch (Exception) { }
            StatusTesouro("Não há imagem na área de transferência. Recorte o mapa da quest com Win+Shift+S e cole de novo.");
        }

        void BtnTesouroAbrir_Click(object sender, RoutedEventArgs e)
        {
            var d = new Microsoft.Win32.OpenFileDialog { Filter = "Imagens (*.png;*.jpg;*.jpeg;*.bmp)|*.png;*.jpg;*.jpeg;*.bmp|Todos os arquivos|*.*",
                                                         Title = "Print do mapa da quest" };
            if (d.ShowDialog(this) == true) AbrirArquivoTesouro(d.FileName);
        }

        /// <summary>Em tela cheia o Win+Shift+S minimiza o jogo; a tecla Print Screen do jogo salva a tela inteira em
        /// &lt;jogo&gt;\screenshots. Abre o mais recente na janela de recorte (só leitura).</summary>
        void BtnTesouroUltimo_Click(object sender, RoutedEventArgs e)
        {
            string arq = UltimoPrintDoJogo(jogo);
            if (arq == null)
            {
                StatusTesouro("Não achei print do jogo. Aperte Print Screen no jogo (ele salva na pasta screenshots) e clique de novo.");
                return;
            }
            AbrirArquivoTesouro(arq, true, "Último print do jogo (" + File.GetLastWriteTime(arq).ToString("dd/MM HH:mm") + ")");
        }

        static string UltimoPrintDoJogo(string jogo)
        {
            try
            {
                var pasta = new DirectoryInfo(System.IO.Path.Combine(jogo ?? "", "screenshots"));
                if (!pasta.Exists) return null;
                return pasta.EnumerateFiles()
                            .Where(f => new[] { ".bmp", ".png", ".jpg", ".jpeg" }.Contains(f.Extension.ToLowerInvariant()))
                            .OrderByDescending(f => f.LastWriteTimeUtc).FirstOrDefault()?.FullName;
            }
            catch (Exception) { return null; }
        }

        void Tesouro_DragOver(object sender, DragEventArgs e)
        {
            e.Effects = e.Data.GetDataPresent(DataFormats.FileDrop) || e.Data.GetDataPresent(DataFormats.Bitmap)
                ? DragDropEffects.Copy : DragDropEffects.None;
            e.Handled = true;
        }

        void Tesouro_Drop(object sender, DragEventArgs e)
        {
            if (e.Data.GetData(DataFormats.FileDrop) is string[] arqs && arqs.Length > 0) AbrirArquivoTesouro(arqs[0]);
            else if (e.Data.GetData(DataFormats.Bitmap) is BitmapSource b) _ = ProcessarTesouro(b);
        }

        void AbrirArquivoTesouro(string arquivo, bool recortarSempre = false, string titulo = null)
        {
            BitmapSource img;
            try
            {
                img = TesouroUi.AbrirImagem(arquivo);
            }
            catch (InvalidDataException ex)
            {
                StatusTesouro(TesouroUi.CaminhoDeRede(arquivo) ? "Abra a imagem de uma pasta do seu PC (não da rede)."
                              : "Essa imagem é grande demais. Use o print do mapa da quest.");
                _ = ex;
                return;
            }
            catch (Exception)
            {
                StatusTesouro("Esse arquivo não é uma imagem. Use o print do mapa da quest (PNG, JPG ou BMP).");
                return;
            }
            _ = ProcessarTesouro(img, recortarSempre, titulo);
        }

        /// <summary>Tela inteira (ou o print do jogo): abre a janela de recorte com o mapa da quest pré-selecionado.
        /// Devolve a imagem recortada, a própria imagem quando ela já é só o mapa, ou null se o jogador cancelar.</summary>
        BitmapSource RecortarSePreciso(BitmapSource img, bool recortarSempre, string titulo)
        {
            var rgb = TesouroUi.DeBitmap(img);
            bool inteira = TesouroBusca.EhTelaInteira(rgb, out var janela);
            if (!inteira && !recortarSempre) return img;
            var j = new JanelaRecorte(this, img, janela, titulo ?? "Recortar o mapa da quest");
            if (j.ShowDialog() != true || j.Recorte == null) return null;
            var c = new CroppedBitmap(img, j.Recorte.Value);
            c.Freeze();
            return c;
        }

        // ------------------------------------------------------------ busca

        async Task<bool> PrepararMapaTesouro()
        {
            string pasta = PastaCacheTesouro(jogo);
            StatusTesouro("Lendo o mapa do jogo…");
            var r = await Motor.Rodar("extrair-mapa", jogo, null, false, p =>
                Dispatcher.Invoke(() => StatusTesouro($"Lendo o mapa do jogo… {p["feito"]}/{p["total"]}")), false, "--destino", pasta);
            if (!r.Ok)
            {
                StatusTesouro(r.Codigo == "sem_mapa" ? r.Mensagem + " Escolha a pasta do jogo certa." : r.Mensagem);
                return false;
            }
            string chave = pasta + "|" + File.GetLastWriteTimeUtc(System.IO.Path.Combine(pasta, "tiles.json")).Ticks;
            if (mapaTesouro == null || mapaTesouroChave != chave)
            {
                StatusTesouro("Preparando o mapa (só na primeira vez)…");
                mapaTesouro = await Task.Run(() => new TesouroBusca.Mapa(pasta, (etapa, feito, total) =>
                    Dispatcher.Invoke(() => StatusTesouro($"Preparando o mapa (só na primeira vez)… {feito}/{total}"))));
                mapaTesouroChave = chave;
            }
            return true;
        }

        async Task ProcessarTesouro(BitmapSource img, bool recortarSempre = false, string titulo = null)
        {
            if (tesouroOcupado) return;
            img = RecortarSePreciso(img, recortarSempre, titulo);
            if (img == null) { StatusTesouro("Recorte cancelado."); return; }
            tesouroOcupado = true;
            BtnTesouroColar.IsEnabled = BtnTesouroAbrir.IsEnabled = BtnTesouroUltimo.IsEnabled = false;
            try
            {
                tesouroImagem = img;
                tesouroPrint = TesouroUi.DeBitmap(img);
                ImgTesouroPrint.Source = img;
                TxtTesouroVazio.Visibility = Visibility.Collapsed;
                TxtTesouroClique.Visibility = Visibility.Collapsed;
                PnlTesouroResultado.Visibility = Visibility.Collapsed;
                tesouroEsperaClique = false;
                if (tesouroPrint.W < 150 || tesouroPrint.H < 150)
                {
                    StatusTesouro("O print está pequeno demais. Recorte o mapa da quest inteiro.");
                    return;
                }
                if (!await PrepararMapaTesouro()) return;
                StatusTesouro("Procurando no mapa…");
                var mapa = mapaTesouro; var print = tesouroPrint; double? dica = DicaEscala(jogo);
                tesouro = await Task.Run(() => TesouroBusca.Buscar(mapa, print, dica));
                MostrarTesouro();
            }
            catch (Exception ex)
            {
                StatusTesouro("Não consegui procurar: " + ex.Message);
            }
            finally
            {
                tesouroOcupado = false;
                BtnTesouroColar.IsEnabled = BtnTesouroAbrir.IsEnabled = BtnTesouroUltimo.IsEnabled = true;
            }
        }

        // ------------------------------------------------------------ resultado

        void MostrarTesouro()
        {
            var r = tesouro;
            PnlTesouroCandidatos.Visibility = Visibility.Collapsed;
            if (r.Motivo == "print_pequeno")
            {
                StatusTesouro("O print está pequeno demais. Recorte o mapa da quest inteiro.");
                return;
            }
            if (!r.Achou)
            {
                StatusTesouro("Não achei esse pedaço no mapa. Confira se o print é o mapa da quest Caça ao Tesouro.");
                return;
            }
            StatusTesouro(r.Confiavel ? $"Achei em {r.Ms / 1000.0:0.0} s." : "Achei mais de um lugar parecido.");
            if (!r.XReconhecido)
            {
                tesouroEsperaClique = true;
                TxtTesouroClique.Visibility = Visibility.Visible;
            }
            AtualizarResultadoTesouro();
            if (!r.Confiavel)
            {
                PnlTesouroCandidatos.Visibility = Visibility.Visible;
                WrpTesouroCandidatos.Children.Clear();
                foreach (var c in r.Candidatos)
                {
                    var b = new Button { Content = $"{Math.Round(c.CentroX)} {Math.Round(c.CentroY)}", Style = (Style)FindResource("Secundario"),
                                         Margin = new Thickness(0, 0, 8, 6), Tag = c };
                    b.Click += (s, e) =>
                    {
                        tesouro.Melhor = (TesouroBusca.Candidato)((Button)s).Tag;
                        if (tesouro.XReconhecido) TesouroBusca.DefinirPonto(tesouro, tesouro.XPrint, tesouro.YPrint);
                        else TesouroBusca.DefinirPonto(tesouro, (tesouro.RecorteX0 + tesouro.RecorteX1) / 2.0, (tesouro.RecorteY0 + tesouro.RecorteY1) / 2.0);
                        AtualizarResultadoTesouro();
                    };
                    WrpTesouroCandidatos.Children.Add(b);
                }
            }
        }

        string CoordTesouro() => $"{Math.Round(tesouro.X)} {Math.Round(tesouro.Y)}";

        /// <summary>Texto copiado: "x, y", como os jogadores cadastram a coordenada no jogo.</summary>
        string CoordTesouroCopia() => $"{Math.Round(tesouro.X)}, {Math.Round(tesouro.Y)}";

        void AtualizarResultadoTesouro()
        {
            var r = tesouro;
            PnlTesouroResultado.Visibility = Visibility.Visible;
            bool certo = r.Confiavel && r.XReconhecido;
            TxtTesouroCoord.Text = tesouroEsperaClique ? "clique no X" : CoordTesouro();
            BtnTesouroCopiar.IsEnabled = !tesouroEsperaClique;
            TxtTesouroDica.Text = tesouroEsperaClique ? "Clique sobre o X do print para calcular a coordenada."
                : "Vá até a coordenada e procure em volta, dentro do círculo.";
            TxtTesouroConfianca.Text = certo ? "Confiável" : "Duvidoso";
            BrdTesouroConfianca.Background = new SolidColorBrush(certo ? Color.FromRgb(0x6C, 0xC2, 0x7A) : Color.FromRgb(0xE8, 0xB0, 0x4A));
            DesenharMapaTesouro();
        }

        void DesenharMapaTesouro()
        {
            var r = tesouro;
            const int meio = 360;   // px do mapa cheio em volta do ponto (±36 de coordenada: nomes de lugares em volta)
            int cx = (int)Math.Round(r.PixelMapaX), cy = (int)Math.Round(r.PixelMapaY);
            int x0 = cx - meio, y0 = cy - meio;
            var rgb = mapaTesouro.RegiaoRgb(x0, y0, x0 + 2 * meio, y0 + 2 * meio, 2);
            ImgTesouroMapa.Source = TesouroUi.ParaBitmap(rgb);
            CnvTesouro.Children.Clear();
            double k = GrdTesouroMapa.Width / (2.0 * meio);
            var b = r.Melhor;
            var ret = new Rectangle { Width = b.Largura * k, Height = b.Altura * k, Stroke = new SolidColorBrush(Color.FromRgb(0xE8, 0xB0, 0x4A)),
                                      StrokeThickness = 1.5, StrokeDashArray = new DoubleCollection { 4, 3 } };
            Canvas.SetLeft(ret, (b.X0 - x0) * k); Canvas.SetTop(ret, (b.Y0 - y0) * k);
            CnvTesouro.Children.Add(ret);
            if (tesouroEsperaClique) return;   // sem o X, só o recorte achado
            double raio = TesouroBusca.RaioBusca * 10 * k;
            var circ = new Ellipse { Width = 2 * raio, Height = 2 * raio, Stroke = Brushes.Red, StrokeThickness = 2.5,
                                     Fill = new SolidColorBrush(Color.FromArgb(0x30, 0xFF, 0x30, 0x20)) };
            Canvas.SetLeft(circ, (cx - x0) * k - raio); Canvas.SetTop(circ, (cy - y0) * k - raio);
            CnvTesouro.Children.Add(circ);
            var ponto = new Ellipse { Width = 6, Height = 6, Fill = Brushes.White, Stroke = Brushes.Red, StrokeThickness = 1.5 };
            Canvas.SetLeft(ponto, (cx - x0) * k - 3); Canvas.SetTop(ponto, (cy - y0) * k - 3);
            CnvTesouro.Children.Add(ponto);
        }

        void ImgTesouroPrint_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
        {
            if (!tesouroEsperaClique || tesouro?.Melhor == null || tesouroImagem == null || ImgTesouroPrint.ActualWidth <= 0) return;
            var p = e.GetPosition(ImgTesouroPrint);
            double px = p.X * tesouroPrint.W / ImgTesouroPrint.ActualWidth, py = p.Y * tesouroPrint.H / ImgTesouroPrint.ActualHeight;
            tesouro.XPrint = px; tesouro.YPrint = py; tesouro.XReconhecido = true;
            TesouroBusca.DefinirPonto(tesouro, px, py);
            tesouroEsperaClique = false;
            TxtTesouroClique.Visibility = Visibility.Collapsed;
            AtualizarResultadoTesouro();
        }

        /// <summary>Telas da aba para conferir o visual (--imagens). Com YAKUZA_TESOURO_PRINT e YAKUZA_TESOURO_TILES
        /// (print e pasta de tiles extraídos), mostra também um resultado real, o duvidoso e o pedido de clique.</summary>
        async Task ImagensTesouro()
        {
            AbaTesouro.IsChecked = true;
            await Gravar("14_tesouro");
            string arq = Environment.GetEnvironmentVariable("YAKUZA_TESOURO_PRINT");
            string tiles = Environment.GetEnvironmentVariable("YAKUZA_TESOURO_TILES");
            if (string.IsNullOrEmpty(arq) || !File.Exists(arq) || string.IsNullOrEmpty(tiles)
                || !File.Exists(System.IO.Path.Combine(tiles, "tiles.json"))) return;
            mapaTesouro = new TesouroBusca.Mapa(tiles);
            mapaTesouroChave = "imagens";
            tesouroImagem = TesouroUi.AbrirImagem(arq);
            tesouroPrint = TesouroUi.DeBitmap(tesouroImagem);
            ImgTesouroPrint.Source = tesouroImagem;
            TxtTesouroVazio.Visibility = Visibility.Collapsed;
            tesouro = TesouroBusca.Buscar(mapaTesouro, tesouroPrint, 1.12);
            tesouroEsperaClique = false;
            MostrarTesouro();
            await Gravar("14_tesouro_resultado");
            tesouro.Confiavel = false;
            MostrarTesouro();
            await Gravar("14_tesouro_duvidoso");
            tesouro.Confiavel = true;
            tesouro.XReconhecido = false;
            MostrarTesouro();
            await Gravar("14_tesouro_clique");
        }

        void BtnTesouroCopiar_Click(object sender, RoutedEventArgs e)
        {
            if (tesouro == null || tesouroEsperaClique) return;
            string texto = CoordTesouroCopia();
            StatusTesouro(CopiarTexto(texto) ? "Coordenada copiada: " + texto : "Não consegui copiar; anote a coordenada: " + texto);
        }

        /// <summary>Grava o texto direto pela API do Windows. O Clipboard.SetText do WPF grava e depois "fixa" o conteúdo
        /// (OleFlushClipboard); com o histórico da área de transferência (Win+V) ou outro programa que a abre a cada mudança,
        /// a fixação falha com o texto já gravado e o aviso "não consegui copiar" aparecia à toa. Aqui o texto vai como
        /// CF_UNICODETEXT (continua lá depois de fechar o Configurador) e só se tenta de novo quando ela está ocupada ao abrir.</summary>
        static bool CopiarTexto(string texto)
        {
            for (int i = 0; i < 20; i++)
            {
                if (OpenClipboard(IntPtr.Zero))
                {
                    try
                    {
                        if (!EmptyClipboard()) return false;
                        int bytes = (texto.Length + 1) * 2;
                        IntPtr mem = GlobalAlloc(0x0002 /* GMEM_MOVEABLE */, (UIntPtr)bytes);
                        if (mem == IntPtr.Zero) return false;
                        IntPtr dst = GlobalLock(mem);
                        if (dst == IntPtr.Zero) { GlobalFree(mem); return false; }
                        var dados = new char[texto.Length + 1];
                        texto.CopyTo(0, dados, 0, texto.Length);
                        Marshal.Copy(dados, 0, dst, dados.Length);
                        GlobalUnlock(mem);
                        if (SetClipboardData(13 /* CF_UNICODETEXT */, mem) == IntPtr.Zero) { GlobalFree(mem); return false; }
                        return true;   // a memória passa a ser do Windows
                    }
                    finally { CloseClipboard(); }
                }
                System.Threading.Thread.Sleep(25);
            }
            return false;
        }

        [DllImport("user32.dll", SetLastError = true)] static extern bool OpenClipboard(IntPtr dono);
        [DllImport("user32.dll")] static extern bool CloseClipboard();
        [DllImport("user32.dll")] static extern bool EmptyClipboard();
        [DllImport("user32.dll", SetLastError = true)] static extern IntPtr SetClipboardData(uint formato, IntPtr mem);
        [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr GlobalAlloc(uint flags, UIntPtr bytes);
        [DllImport("kernel32.dll")] static extern IntPtr GlobalLock(IntPtr mem);
        [DllImport("kernel32.dll")] static extern bool GlobalUnlock(IntPtr mem);
        [DllImport("kernel32.dll")] static extern IntPtr GlobalFree(IntPtr mem);
    }
}
