using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;

namespace ConfiguradorYakuza
{
    /// <summary>Janela de recorte da Caça ao Tesouro: mostra o print da tela inteira (o Print Screen do jogo, em tela cheia)
    /// com o mapa da quest pré-selecionado; arrastar o mouse marca outro retângulo. Recorte = retângulo em pixels do print.</summary>
    public class JanelaRecorte : Window
    {
        readonly BitmapSource imagem;
        readonly Grid area;
        readonly Rectangle selecao;
        readonly Rectangle[] veu = new Rectangle[4];
        readonly Button usar;
        readonly TextBlock aviso;
        Point? inicio;
        Int32Rect? atual;

        public Int32Rect? Recorte { get; private set; }

        public JanelaRecorte(Window dono, BitmapSource img, (int x0, int y0, int x1, int y1)? sugestao, string titulo)
        {
            imagem = img;
            Owner = dono;
            Title = titulo;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;
            var tela = SystemParameters.WorkArea;
            Width = Math.Min(1280, tela.Width * 0.85);
            Height = Math.Min(820, tela.Height * 0.85);
            MinWidth = 640; MinHeight = 420;
            Background = (Brush)FindResource("Preto");
            Foreground = (Brush)FindResource("Texto");
            ShowInTaskbar = false;
            AutomationProperties.SetAutomationId(this, "JanelaRecorte");

            var raiz = new DockPanel { Margin = new Thickness(20, 16, 20, 16) };
            var topo = new StackPanel { Margin = new Thickness(0, 0, 0, 10) };
            topo.Children.Add(new TextBlock { Text = "Recorte o mapa da quest", Foreground = Brushes.White, FontSize = 20, FontWeight = FontWeights.Bold });
            aviso = new TextBlock { Style = (Style)FindResource("Nota"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 4, 0, 0) };
            AutomationProperties.SetAutomationId(aviso, "TxtRecorteAviso");
            topo.Children.Add(aviso);
            DockPanel.SetDock(topo, Dock.Top);
            raiz.Children.Add(topo);

            var botoes = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 12, 0, 0) };
            var cancelar = new Button { Content = "Cancelar", Style = (Style)FindResource("Secundario"), IsCancel = true };
            AutomationProperties.SetAutomationId(cancelar, "BtnRecorteCancelar");
            usar = new Button { Content = "Usar recorte", Style = (Style)FindResource("Principal"), Margin = new Thickness(10, 0, 0, 0), IsDefault = true };
            AutomationProperties.SetAutomationId(usar, "BtnRecorteUsar");
            usar.Click += (s, e) => { Recorte = atual; DialogResult = true; };
            botoes.Children.Add(cancelar);
            botoes.Children.Add(usar);
            DockPanel.SetDock(botoes, Dock.Bottom);
            raiz.Children.Add(botoes);

            // a área tem o tamanho do print em pixels; o Viewbox reduz para caber, e as posições do mouse já vêm em pixels
            area = new Grid { Width = img.PixelWidth, Height = img.PixelHeight, Background = Brushes.Transparent, Cursor = Cursors.Cross };
            area.Children.Add(new Image { Source = img, Stretch = Stretch.Fill });
            var tela2 = new Canvas { IsHitTestVisible = false };
            for (int i = 0; i < 4; i++) { veu[i] = new Rectangle { Fill = new SolidColorBrush(Color.FromArgb(0x99, 0, 0, 0)) }; tela2.Children.Add(veu[i]); }
            double traco = Math.Max(2, img.PixelWidth / 500.0);
            selecao = new Rectangle { Stroke = (Brush)FindResource("Vermelho"), StrokeThickness = traco, Visibility = Visibility.Collapsed };
            tela2.Children.Add(selecao);
            area.Children.Add(tela2);
            area.MouseLeftButtonDown += Area_Down;
            area.MouseMove += Area_Move;
            area.MouseLeftButtonUp += Area_Up;
            var moldura = new Border { BorderBrush = (Brush)FindResource("Linha"), BorderThickness = new Thickness(1),
                                       Child = new Viewbox { Stretch = Stretch.Uniform, Child = area } };
            raiz.Children.Add(moldura);
            Content = raiz;

            if (sugestao != null)
            {
                var s = sugestao.Value;
                Marcar(new Int32Rect(s.x0, s.y0, s.x1 - s.x0, s.y1 - s.y0));
                aviso.Text = "Achei o mapa da quest (retângulo vermelho). Se estiver certo, clique em \"Usar recorte\". Se não, arraste o mouse sobre o mapa.";
            }
            else
            {
                Marcar(null);
                aviso.Text = "Não achei o mapa da quest neste print. Arraste o mouse sobre o mapa para marcá-lo.";
            }
        }

        void Marcar(Int32Rect? r)
        {
            atual = r;
            usar.IsEnabled = r != null;
            double W = imagem.PixelWidth, H = imagem.PixelHeight;
            if (r == null)
            {
                selecao.Visibility = Visibility.Collapsed;
                Veu(0, 0, 0, 0, 0, 0, 0);
                return;
            }
            var v = r.Value;
            selecao.Visibility = Visibility.Visible;
            Canvas.SetLeft(selecao, v.X); Canvas.SetTop(selecao, v.Y);
            selecao.Width = v.Width; selecao.Height = v.Height;
            Veu(W, H, v.X, v.Y, v.X + v.Width, v.Y + v.Height, 1);
        }

        // escurece o que fica fora da seleção (quatro faixas)
        void Veu(double W, double H, double x0, double y0, double x1, double y1, double op)
        {
            void Faixa(int i, double x, double y, double w, double h)
            {
                Canvas.SetLeft(veu[i], x); Canvas.SetTop(veu[i], y);
                veu[i].Width = Math.Max(0, w); veu[i].Height = Math.Max(0, h); veu[i].Opacity = op;
            }
            Faixa(0, 0, 0, W, y0);
            Faixa(1, 0, y1, W, H - y1);
            Faixa(2, 0, y0, x0, y1 - y0);
            Faixa(3, x1, y0, W - x1, y1 - y0);
        }

        Int32Rect Retangulo(Point a, Point b)
        {
            int x0 = (int)Math.Max(0, Math.Min(a.X, b.X)), y0 = (int)Math.Max(0, Math.Min(a.Y, b.Y));
            int x1 = (int)Math.Min(imagem.PixelWidth, Math.Max(a.X, b.X)), y1 = (int)Math.Min(imagem.PixelHeight, Math.Max(a.Y, b.Y));
            return new Int32Rect(x0, y0, Math.Max(0, x1 - x0), Math.Max(0, y1 - y0));
        }

        void Area_Down(object sender, MouseButtonEventArgs e)
        {
            inicio = e.GetPosition(area);
            area.CaptureMouse();
        }

        void Area_Move(object sender, MouseEventArgs e)
        {
            if (inicio == null) return;
            var r = Retangulo(inicio.Value, e.GetPosition(area));
            if (r.Width > 2 && r.Height > 2) Marcar(r);
        }

        void Area_Up(object sender, MouseButtonEventArgs e)
        {
            if (inicio == null) return;
            var r = Retangulo(inicio.Value, e.GetPosition(area));
            inicio = null;
            area.ReleaseMouseCapture();
            if (r.Width >= 60 && r.Height >= 60)
            {
                Marcar(r);
                aviso.Text = "Recorte marcado. Clique em \"Usar recorte\", ou arraste de novo para refazer.";
            }
            else if (atual != null && (atual.Value.Width < 60 || atual.Value.Height < 60))
            {
                Marcar(null);
                aviso.Text = "Recorte pequeno demais. Arraste sobre o mapa da quest inteiro.";
            }
        }
    }
}
