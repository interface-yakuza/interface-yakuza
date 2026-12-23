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

        /// <summary>Caminho de rede (\\servidor\... ou //servidor/...): abrir faria o Windows mandar as credenciais.</summary>
        public static bool CaminhoDeRede(string arquivo) =>
            arquivo != null && (arquivo.StartsWith(@"\\") || arquivo.StartsWith("//"));

        /// <summary>Só PNG, JPG e BMP, pela assinatura do arquivo (não por qualquer codec instalado no Windows).</summary>
        public static bool FormatoAceito(byte[] cabecalho, int n) =>
            (n >= 8 && cabecalho[0] == 0x89 && cabecalho[1] == 0x50 && cabecalho[2] == 0x4E && cabecalho[3] == 0x47)
            || (n >= 3 && cabecalho[0] == 0xFF && cabecalho[1] == 0xD8 && cabecalho[2] == 0xFF)
            || (n >= 2 && cabecalho[0] == 0x42 && cabecalho[1] == 0x4D);

        /// <summary>Dimensões de uma imagem DIB da área de transferência pelo cabeçalho (BITMAPINFOHEADER), sem decodificar.</summary>
        public static bool DibAceito(Stream dib)
        {
            var h = new byte[12];
            if (dib == null || dib.Read(h, 0, 12) < 12) return false;
            int largura = BitConverter.ToInt32(h, 4), altura = Math.Abs(BitConverter.ToInt32(h, 8));
            return TamanhoAceito(largura, altura);
        }

        /// <summary>Abre uma imagem de arquivo conferindo o local, o formato e as dimensões antes de decodificar os pixels.</summary>
        public static BitmapSource AbrirImagem(string arquivo)
        {
            if (CaminhoDeRede(arquivo)) throw new InvalidDataException("imagens de pastas da rede não são aceitas");
            using (var fs = File.OpenRead(arquivo))
            {
                var c = new byte[8];
                if (!FormatoAceito(c, fs.Read(c, 0, 8))) throw new NotSupportedException("formato não aceito");
                fs.Position = 0;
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
