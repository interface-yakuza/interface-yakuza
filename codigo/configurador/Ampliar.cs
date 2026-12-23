using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace ConfiguradorYakuza
{
    /// <summary>
    /// Ampliar ao clicar. Ampliavel.Ativo="True" num Image (ou em qualquer
    /// elemento: o conteúdo é desenhado no tamanho natural) abre a imagem por cima da janela. Para miniaturas que já são
    /// botões de escolha, BotaoAmpliar() devolve um botão de canto que amplia sem escolher.
    /// </summary>
    public static class Ampliavel
    {
        public static readonly DependencyProperty AtivoProperty = DependencyProperty.RegisterAttached(
            "Ativo", typeof(bool), typeof(Ampliavel), new PropertyMetadata(false, AoMudar));

        public static bool GetAtivo(DependencyObject o) => (bool)o.GetValue(AtivoProperty);
        public static void SetAtivo(DependencyObject o, bool v) => o.SetValue(AtivoProperty, v);

        static void AoMudar(DependencyObject o, DependencyPropertyChangedEventArgs e)
        {
            if (!(o is FrameworkElement el)) return;
            el.MouseLeftButtonUp -= Clique;
            if (!(bool)e.NewValue) return;
            el.MouseLeftButtonUp += Clique;
            el.Cursor = Cursors.Hand;
            el.ToolTip = "Clique para ampliar";
        }

        static void Clique(object sender, MouseButtonEventArgs e)
        {
            if (sender is FrameworkElement el && Abrir(el)) e.Handled = true;
        }

        /// <summary>A imagem que o elemento mostra: o Source de um Image ou o elemento desenhado no tamanho natural.</summary>
        public static ImageSource Fonte(FrameworkElement el)
        {
            if (el is Image img) return img.Source;
            var alvo = el is Viewbox vb && vb.Child is FrameworkElement filho ? filho : el;
            double l = !double.IsNaN(alvo.Width) ? alvo.Width : alvo.ActualWidth;
            double a = !double.IsNaN(alvo.Height) ? alvo.Height : alvo.ActualHeight;
            if (l < 1 || a < 1) return null;
            l = Math.Min(l, 4096); a = Math.Min(a, 4096);
            var rtb = new RenderTargetBitmap((int)l, (int)a, 96, 96, PixelFormats.Pbgra32);
            var dv = new DrawingVisual();
            using (var dc = dv.RenderOpen())
                dc.DrawRectangle(new VisualBrush(alvo) { Stretch = Stretch.Fill }, null, new Rect(0, 0, l, a));
            rtb.Render(dv);
            rtb.Freeze();
            return rtb;
        }

        public static bool Abrir(FrameworkElement el)
        {
            var fonte = Fonte(el);
            if (fonte == null || !(Window.GetWindow(el) is JanelaPrincipal j)) return false;
            j.Ampliar(fonte, System.Windows.Automation.AutomationProperties.GetName(el));
            return true;
        }

        /// <summary>Botão de canto que amplia a imagem sem marcar a escolha da miniatura.</summary>
        public static Button BotaoAmpliar(Image img, string nome, string id)
        {
            var b = new Button
            {
                Content = "", FontFamily = new FontFamily("Segoe MDL2 Assets"), FontSize = 11, Width = 22, Height = 22,
                Padding = new Thickness(0), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top,
                Margin = new Thickness(0, 2, 2, 0), Cursor = Cursors.Hand, ToolTip = "Ampliar", Focusable = true,
                Background = new SolidColorBrush(Color.FromArgb(0xCC, 0x10, 0x0C, 0x0C)), Foreground = Brushes.White,
                BorderBrush = new SolidColorBrush(Color.FromArgb(0x88, 0xFF, 0xFF, 0xFF)), BorderThickness = new Thickness(1)
            };
            System.Windows.Automation.AutomationProperties.SetName(b, "Ampliar " + nome);
            System.Windows.Automation.AutomationProperties.SetAutomationId(b, "Ampliar_" + id);
            b.Click += (s, e) => { e.Handled = true; Abrir(img); };
            return b;
        }
    }

    public partial class JanelaPrincipal
    {
        /// <summary>Mostra a imagem por cima da janela, no maior tamanho que cabe sem passar do original.</summary>
        public void Ampliar(ImageSource fonte, string nome)
        {
            ImgAmpliada.Source = fonte;
            System.Windows.Automation.AutomationProperties.SetName(ImgAmpliada, string.IsNullOrEmpty(nome) ? "Imagem ampliada" : nome);
            GrdAmpliar.Visibility = Visibility.Visible;
            BtnFecharAmpliada.Focus();
        }

        public bool Ampliada => GrdAmpliar.Visibility == Visibility.Visible;

        public void FecharAmpliada()
        {
            if (GrdAmpliar.Visibility != Visibility.Visible) return;
            GrdAmpliar.Visibility = Visibility.Collapsed;
            ImgAmpliada.Source = null;
        }

        void BtnFecharAmpliada_Click(object sender, RoutedEventArgs e) => FecharAmpliada();

        /// <summary>Botões de prévia (estilo Ampliavel): o Tag é o elemento cuja imagem amplia.</summary>
        void BtnAmpliar_Click(object sender, RoutedEventArgs e)
        {
            if (sender is FrameworkElement b && b.Tag is FrameworkElement alvo) Ampliavel.Abrir(alvo);
        }
    }
}
