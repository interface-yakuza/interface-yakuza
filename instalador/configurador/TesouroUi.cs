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
        /// <summary>Imagem de um arquivo (PNG, JPG, BMP). Lança InvalidDataException se não for imagem.</summary>
        public static TesouroBusca.Rgb CarregarArquivo(string arquivo)
        {
            try
            {
                using (var fs = File.OpenRead(arquivo))
                {
                    var dec = BitmapDecoder.Create(fs, BitmapCreateOptions.PreservePixelFormat, BitmapCacheOption.OnLoad);
                    return DeBitmap(dec.Frames[0]);
                }
            }
            catch (Exception ex) when (ex is NotSupportedException || ex is FileFormatException || ex is ArgumentException
                                       || ex is InvalidOperationException)
            {
                throw new InvalidDataException("o arquivo não é uma imagem");
            }
        }

        public static TesouroBusca.Rgb DeBitmap(BitmapSource b)
        {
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
