using System;
using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace ConfiguradorYakuza
{
    /// <summary>Aba "Caça ao Tesouro" e a conversão de imagens WPF ↔ TesouroBusca.Rgb.</summary>
    public static partial class TesouroUi
    {
        // Limites de tamanho (revisão de segurança v1.2.0): uma imagem pequena em bytes e enorme em pixels esgotava a
        // memória ou estourava o cálculo do tamanho. Um print de tela 8K tem ~33 milhões de pixels.
        public const int LadoMaximo = 16384;
        public const long PixelsMaximo = 40000000L;
        public const string GrandeDemais = "a imagem é grande demais";

        public static bool TamanhoAceito(int largura, int altura) =>
            largura > 0 && altura > 0 && largura <= LadoMaximo && altura <= LadoMaximo && (long)largura * altura <= PixelsMaximo;

        /// <summary>Lança InvalidDataException se a imagem passar dos limites.</summary>
        public static void ConferirTamanho(BitmapSource b)
        {
            if (b == null || !TamanhoAceito(b.PixelWidth, b.PixelHeight)) throw new InvalidDataException(GrandeDemais);
        }

        /// <summary>Abre uma imagem de arquivo conferindo as dimensões pelo cabeçalho antes de decodificar os pixels.</summary>
        public static BitmapSource AbrirImagem(string arquivo)
        {
            using (var fs = File.OpenRead(arquivo))
            {
                var cabecalho = BitmapDecoder.Create(fs, BitmapCreateOptions.DelayCreation, BitmapCacheOption.None).Frames[0];
                if (!TamanhoAceito(cabecalho.PixelWidth, cabecalho.PixelHeight)) throw new InvalidDataException(GrandeDemais);
            }
            using (var fs = File.OpenRead(arquivo))
                return BitmapDecoder.Create(fs, BitmapCreateOptions.PreservePixelFormat, BitmapCacheOption.OnLoad).Frames[0];
        }

        /// <summary>Imagem de um arquivo (PNG, JPG, BMP). Lança InvalidDataException se não for imagem ou se for grande demais.</summary>
        public static TesouroBusca.Rgb CarregarArquivo(string arquivo)
        {
            try
            {
                return DeBitmap(AbrirImagem(arquivo));
            }
            catch (InvalidDataException)
            {
                throw;
            }
            catch (Exception ex) when (ex is NotSupportedException || ex is FileFormatException || ex is ArgumentException
                                       || ex is InvalidOperationException)
            {
                throw new InvalidDataException("o arquivo não é uma imagem");
            }
        }

        public static TesouroBusca.Rgb DeBitmap(BitmapSource b)
        {
            ConferirTamanho(b);
            var c = new FormatConvertedBitmap(b, PixelFormats.Bgra32, null, 0);
            int w = c.PixelWidth, h = c.PixelHeight, stride = w * 4;
            var px = new byte[stride * h];
            c.CopyPixels(px, stride, 0);
            return TesouroBusca.Rgb.DeBgra(px, w, h, stride);
        }

        public static BitmapSource ParaBitmap(TesouroBusca.Rgb r)
        {
            var bgr = new byte[r.W * r.H * 3];
            for (int i = 0; i < r.W * r.H; i++)
            {
                bgr[i * 3] = r.P[i * 3 + 2]; bgr[i * 3 + 1] = r.P[i * 3 + 1]; bgr[i * 3 + 2] = r.P[i * 3];
            }
            var b = BitmapSource.Create(r.W, r.H, 96, 96, PixelFormats.Bgr24, null, bgr, r.W * 3);
            b.Freeze();
            return b;
        }
    }
}
