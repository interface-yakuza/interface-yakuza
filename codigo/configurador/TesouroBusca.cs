using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ConfiguradorYakuza
{
    /// <summary>
    /// Busca do print da quest Caça ao Tesouro no mapa detalhado.
    /// O mapa é a grade de 8×11 tiles surfaces\maps\RRC.dds (1024 px; 1 px = 1 m), extraídos pelo motor
    /// (extrair-mapa) da pasta do jogo. Etapa grossa no mapa reduzido 8× (FFT, correlação normalizada sobre passa-alta,
    /// várias escalas); etapa fina no mapa reduzido 2× em volta de cada candidato; X vermelho pelo maior grupo de
    /// pixels. Coordenada do jogo: x = (X − 96) / 10, y = (11132 − Y) / 10.
    /// </summary>
    public static class TesouroBusca
    {
        public const int Colunas = 8, Linhas = 11, Lado = 1024;
        public const int Margem = 22;            // moldura da janela da quest, em px do print
        public const double Sigma = 6.0;         // passa-alta, em px do tile cheio
        public const double PicoConfiavel = 0.55, Folga = 1.4, RaioBusca = 5;

        public static double CoordX(double X) => (X - 96) / 10.0;
        public static double CoordY(double Y) => (11132 - Y) / 10.0;
        public static double PixelX(double x) => x * 10 + 96;
        public static double PixelY(double y) => 11132 - y * 10;

        // ------------------------------------------------------------------ resultado

        public class Candidato
        {
            public double Pico, Escala;
            public double X0, Y0;                 // canto do recorte (sem a moldura) no mapa cheio, em px
            public double Largura, Altura;        // tamanho do recorte no mapa cheio, em px
            public double CentroX => CoordX(X0 + Largura / 2);
            public double CentroY => CoordY(Y0 + Altura / 2);
        }

        public class Resultado
        {
            public int RecorteX0, RecorteY0, RecorteX1, RecorteY1;  // área do mapa dentro do print (px do print)
            public bool Achou;                    // o recorte foi achado no mapa
            public bool Confiavel;
            public bool XReconhecido;
            public double X, Y;                   // coordenada do jogo (com casas decimais)
            public double PixelMapaX, PixelMapaY; // ponto no mapa cheio
            public double Pico, Segundo;
            public Candidato Melhor;
            public List<Candidato> Candidatos = new List<Candidato>();
            public string Motivo = "";
            public long Ms;
            public int PixelsX;
            public double XPrint = -1, YPrint = -1; // centro do X no print
        }

        // ------------------------------------------------------------------ imagem

        /// <summary>Imagem RGB simples (bytes R, G, B por pixel).</summary>
        public class Rgb
        {
            public int W, H;
            public byte[] P;
            public Rgb(int w, int h) { W = w; H = h; P = new byte[w * h * 3]; }

            public static Rgb DeBgra(byte[] bgra, int w, int h, int stride)
            {
                var r = new Rgb(w, h);
                for (int y = 0; y < h; y++)
                    for (int x = 0; x < w; x++)
                    {
                        int s = y * stride + x * 4, d = (y * w + x) * 3;
                        r.P[d] = bgra[s + 2]; r.P[d + 1] = bgra[s + 1]; r.P[d + 2] = bgra[s];
                    }
                return r;
            }

            public Rgb Recorte(int x0, int y0, int x1, int y1)
            {
                var r = new Rgb(x1 - x0, y1 - y0);
                for (int y = y0; y < y1; y++)
                    Buffer.BlockCopy(P, (y * W + x0) * 3, r.P, ((y - y0) * r.W) * 3, r.W * 3);
                return r;
            }

            public float[] Cinza()
            {
                var g = new float[W * H];
                for (int i = 0; i < g.Length; i++)
                    g[i] = 0.299f * P[i * 3] + 0.587f * P[i * 3 + 1] + 0.114f * P[i * 3 + 2];
                return g;
            }
        }

        /// <summary>Redução por área (média), para qualquer fator (inclusive não inteiro).</summary>
        public static float[] Reduzir(float[] a, int w, int h, int nw, int nh)
        {
            var r = new float[nw * nh];
            double fx = (double)w / nw, fy = (double)h / nh;
            for (int y = 0; y < nh; y++)
            {
                double ya = y * fy, yb = ya + fy;
                for (int x = 0; x < nw; x++)
                {
                    double xa = x * fx, xb = xa + fx, soma = 0, peso = 0;
                    for (int yy = (int)ya; yy < Math.Min(h, (int)Math.Ceiling(yb)); yy++)
                    {
                        double py = Math.Min(yb, yy + 1) - Math.Max(ya, yy);
                        if (py <= 0) continue;
                        for (int xx = (int)xa; xx < Math.Min(w, (int)Math.Ceiling(xb)); xx++)
                        {
                            double px = Math.Min(xb, xx + 1) - Math.Max(xa, xx);
                            if (px <= 0) continue;
                            soma += a[yy * w + xx] * px * py;
                            peso += px * py;
                        }
                    }
                    r[y * nw + x] = (float)(peso > 0 ? soma / peso : 0);
                }
            }
            return r;
        }

        static void Caixa1D(float[] a, int w, int h, int raio, bool horizontal)
        {
            int n = horizontal ? w : h, linhas = horizontal ? h : w;
            Parallel.For(0, linhas, l =>
            {
                var tmp = new double[n + 2 * raio + 1];
                // borda replicada
                for (int i = 0; i < n + 2 * raio + 1; i++)
                {
                    int k = Math.Min(n - 1, Math.Max(0, i - raio - 1));
                    float v = horizontal ? a[l * w + k] : a[k * w + l];
                    tmp[i] = (i == 0 ? 0 : tmp[i - 1]) + v;
                }
                int largura = 2 * raio + 1;
                for (int i = 0; i < n; i++)
                {
                    double m = (tmp[i + largura] - tmp[i]) / largura;
                    if (horizontal) a[l * w + i] = (float)m; else a[i * w + l] = (float)m;
                }
            });
        }

        /// <summary>a − desfoque (3 passadas de caixa, aproximando uma gaussiana de desvio sigma).</summary>
        public static float[] PassaAlta(float[] a, int w, int h, double sigma)
        {
            int raio = Math.Max(1, (int)(Math.Round(Math.Sqrt(12 * sigma * sigma / 3 + 1)) - 1) / 2);
            var b = (float[])a.Clone();
            for (int k = 0; k < 3; k++) { Caixa1D(b, w, h, raio, true); Caixa1D(b, w, h, raio, false); }
            var r = new float[a.Length];
            for (int i = 0; i < a.Length; i++) r[i] = a[i] - b[i];
            return r;
        }

        // ------------------------------------------------------------------ DDS

        /// <summary>Lê um .dds (DXT1, DXT3, DXT5 ou sem compressão de 24/32 bits) como RGB.</summary>
        public static Rgb LerDds(byte[] d)
        {
            if (d.Length < 128 || d[0] != 'D' || d[1] != 'D' || d[2] != 'S' || d[3] != ' ')
                throw new InvalidDataException("não é um arquivo DDS");
            int h = BitConverter.ToInt32(d, 12), w = BitConverter.ToInt32(d, 16);
            int pfFlags = BitConverter.ToInt32(d, 80);
            string fourcc = System.Text.Encoding.ASCII.GetString(d, 84, 4);
            int bits = BitConverter.ToInt32(d, 88);
            var r = new Rgb(w, h);
            int o = 128;
            if ((pfFlags & 4) != 0 && (fourcc == "DXT1" || fourcc == "DXT3" || fourcc == "DXT5"))
            {
                int tam = fourcc == "DXT1" ? 8 : 16;
                int bw = (w + 3) / 4, bh = (h + 3) / 4;
                Parallel.For(0, bh, by =>
                {
                    var cor = new byte[4 * 3];
                    for (int bx = 0; bx < bw; bx++)
                    {
                        int b = o + (by * bw + bx) * tam + (tam - 8);
                        if (b + 8 > d.Length) return;
                        int c0 = d[b] | d[b + 1] << 8, c1 = d[b + 2] | d[b + 3] << 8;
                        Rgb565(c0, cor, 0); Rgb565(c1, cor, 3);
                        bool quatro = fourcc != "DXT1" || c0 > c1;
                        for (int k = 0; k < 3; k++)
                        {
                            if (quatro)
                            {
                                cor[6 + k] = (byte)((2 * cor[k] + cor[3 + k]) / 3);
                                cor[9 + k] = (byte)((cor[k] + 2 * cor[3 + k]) / 3);
                            }
                            else
                            {
                                cor[6 + k] = (byte)((cor[k] + cor[3 + k]) / 2);
                                cor[9 + k] = 0;
                            }
                        }
                        uint idx = BitConverter.ToUInt32(d, b + 4);
                        for (int py = 0; py < 4; py++)
                            for (int px = 0; px < 4; px++)
                            {
                                int x = bx * 4 + px, y = by * 4 + py;
                                int i = (int)(idx >> (2 * (py * 4 + px)) & 3);
                                if (x >= w || y >= h) continue;
                                int dst = (y * w + x) * 3;
                                r.P[dst] = cor[i * 3]; r.P[dst + 1] = cor[i * 3 + 1]; r.P[dst + 2] = cor[i * 3 + 2];
                            }
                    }
                });
                return r;
            }
            if (bits == 32 || bits == 24)
            {
                int mr = BitConverter.ToInt32(d, 92), mg = BitConverter.ToInt32(d, 96), mb = BitConverter.ToInt32(d, 100);
                int bpp = bits / 8;
                int sr = Deslocamento(mr), sg = Deslocamento(mg), sb = Deslocamento(mb);
                for (int i = 0; i < w * h && o + i * bpp + bpp <= d.Length; i++)
                {
                    uint v = bpp == 4 ? BitConverter.ToUInt32(d, o + i * 4)
                                      : (uint)(d[o + i * 3] | d[o + i * 3 + 1] << 8 | d[o + i * 3 + 2] << 16);
                    r.P[i * 3] = (byte)((v & (uint)mr) >> sr);
                    r.P[i * 3 + 1] = (byte)((v & (uint)mg) >> sg);
                    r.P[i * 3 + 2] = (byte)((v & (uint)mb) >> sb);
                }
                return r;
            }
            throw new InvalidDataException("formato DDS não suportado: " + fourcc);
        }

        static int Deslocamento(int mascara)
        {
            if (mascara == 0) return 0;
            int s = 0;
            while (((mascara >> s) & 1) == 0) s++;
            return s;
        }

        static void Rgb565(int c, byte[] o, int i)
        {
            int r = c >> 11 & 31, g = c >> 5 & 63, b = c & 31;
            o[i] = (byte)(r << 3 | r >> 2); o[i + 1] = (byte)(g << 2 | g >> 4); o[i + 2] = (byte)(b << 3 | b >> 2);
        }

        // ------------------------------------------------------------------ mapa

        /// <summary>Mapa do jogador: tiles extraídos pelo motor (pasta com tiles.json e RRC.dds) e o mapa 8× em cache.</summary>
        public class Mapa
        {
            public readonly string Pasta;
            public readonly int W8 = Colunas * Lado / 8, H8 = Linhas * Lado / 8;
            public float[] Cinza8;                       // mapa 8× em cinza
            public bool[] Tile = new bool[Colunas * Linhas];
            readonly Dictionary<int, Rgb> tiles = new Dictionary<int, Rgb>();
            internal float[] Alta8;                      // passa-alta do mapa 8×
            internal Dictionary<long, Complexo> Fft8 = new Dictionary<long, Complexo>();
            internal double[] Int8, Int8q;               // imagens integrais do passa-alta

            public Mapa(string pasta, Action<string, int, int> progresso = null)
            {
                Pasta = pasta;
                var idx = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(
                    File.ReadAllText(Path.Combine(pasta, "tiles.json")));
                var pck = (Dictionary<string, object>)idx["pck"];
                string carimbo = pck["tamanho"] + "|" + pck["mtime_ns"] + "|" + pck["caminho"];
                var lista = ((System.Collections.ArrayList)idx["tiles"]).Cast<Dictionary<string, object>>().ToList();
                foreach (var t in lista)
                    Tile[Convert.ToInt32(t["linha"]) * Colunas + Convert.ToInt32(t["coluna"])] = true;
                string cache = Path.Combine(pasta, "mapa8.bin");
                if (!LerCache(cache, carimbo))
                {
                    Cinza8 = new float[W8 * H8];
                    int feitos = 0;
                    foreach (var t in lista)
                    {
                        int l = Convert.ToInt32(t["linha"]), c = Convert.ToInt32(t["coluna"]);
                        var rgb = LerDds(File.ReadAllBytes(Path.Combine(pasta, (string)t["arquivo"])));
                        var g = Reduzir(rgb.Cinza(), rgb.W, rgb.H, Lado / 8, Lado / 8);
                        for (int y = 0; y < Lado / 8; y++)
                            Array.Copy(g, y * (Lado / 8), Cinza8, (l * Lado / 8 + y) * W8 + c * Lado / 8, Lado / 8);
                        progresso?.Invoke("mapa", ++feitos, lista.Count);
                    }
                    GravarCache(cache, carimbo);
                }
                Alta8 = PassaAlta(Cinza8, W8, H8, Sigma / 8);
                Int8 = Integral(Alta8, W8, H8, false);
                Int8q = Integral(Alta8, W8, H8, true);
            }

            bool LerCache(string arq, string carimbo)
            {
                try
                {
                    using (var r = new BinaryReader(File.OpenRead(arq)))
                    {
                        if (r.ReadString() != carimbo || r.ReadInt32() != W8 || r.ReadInt32() != H8) return false;
                        var b = r.ReadBytes(W8 * H8 * 4);
                        if (b.Length != W8 * H8 * 4) return false;
                        Cinza8 = new float[W8 * H8];
                        Buffer.BlockCopy(b, 0, Cinza8, 0, b.Length);
                        return true;
                    }
                }
                catch (Exception) { return false; }
            }

            void GravarCache(string arq, string carimbo)
            {
                try
                {
                    string tmp = arq + ".tmp";
                    using (var w = new BinaryWriter(File.Create(tmp)))
                    {
                        w.Write(carimbo); w.Write(W8); w.Write(H8);
                        var b = new byte[Cinza8.Length * 4];
                        Buffer.BlockCopy(Cinza8, 0, b, 0, b.Length);
                        w.Write(b);
                    }
                    if (File.Exists(arq)) File.Delete(arq);
                    File.Move(tmp, arq);
                }
                catch (Exception) { }
            }

            public Rgb TileRgb(int linha, int coluna)
            {
                int k = linha * Colunas + coluna;
                if (linha < 0 || coluna < 0 || linha >= Linhas || coluna >= Colunas || !Tile[k]) return null;
                lock (tiles)
                {
                    if (tiles.TryGetValue(k, out var t)) return t;
                    t = LerDds(File.ReadAllBytes(Path.Combine(Pasta, $"{linha:00}{coluna}.dds")));
                    if (tiles.Count > 12) tiles.Clear();
                    tiles[k] = t;
                    return t;
                }
            }

            /// <summary>Recorte colorido do mapa cheio [x0, x1) × [y0, y1), reduzido por red (inteiro).</summary>
            public Rgb RegiaoRgb(int x0, int y0, int x1, int y1, int red)
            {
                int w = (x1 - x0) / red, h = (y1 - y0) / red;
                var r = new Rgb(w, h);
                for (int y = 0; y < h; y++)
                    for (int x = 0; x < w; x++)
                    {
                        int sr = 0, sg = 0, sb = 0, n = 0;
                        for (int dy = 0; dy < red; dy++)
                            for (int dx = 0; dx < red; dx++)
                            {
                                int X = x0 + x * red + dx, Y = y0 + y * red + dy;
                                if (X < 0 || Y < 0) continue;
                                var t = TileRgb(Y / Lado, X / Lado);
                                if (t == null) continue;
                                int i = ((Y % Lado) * t.W + X % Lado) * 3;
                                sr += t.P[i]; sg += t.P[i + 1]; sb += t.P[i + 2]; n++;
                            }
                        if (n == 0) continue;
                        int d = (y * w + x) * 3;
                        r.P[d] = (byte)(sr / n); r.P[d + 1] = (byte)(sg / n); r.P[d + 2] = (byte)(sb / n);
                    }
                return r;
            }
        }

        // ------------------------------------------------------------------ FFT e correlação

        internal class Complexo
        {
            public int N, M;      // linhas, colunas (potências de 2)
            public float[] Re, Im;
            public Complexo(int n, int m) { N = n; M = m; Re = new float[n * m]; Im = new float[n * m]; }
        }

        static void Fft1(float[] re, float[] im, bool inversa)
        {
            int n = re.Length;
            for (int i = 1, j = 0; i < n; i++)
            {
                int bit = n >> 1;
                for (; (j & bit) != 0; bit >>= 1) j ^= bit;
                j ^= bit;
                if (i < j)
                {
                    float t = re[i]; re[i] = re[j]; re[j] = t;
                    t = im[i]; im[i] = im[j]; im[j] = t;
                }
            }
            for (int len = 2; len <= n; len <<= 1)
            {
                double ang = 2 * Math.PI / len * (inversa ? 1 : -1);
                float wr = (float)Math.Cos(ang), wi = (float)Math.Sin(ang);
                int meio = len >> 1;
                for (int i = 0; i < n; i += len)
                {
                    float cr = 1, ci = 0;
                    for (int k = 0; k < meio; k++)
                    {
                        int a = i + k, b = a + meio;
                        float tr = re[b] * cr - im[b] * ci, ti = re[b] * ci + im[b] * cr;
                        re[b] = re[a] - tr; im[b] = im[a] - ti;
                        re[a] += tr; im[a] += ti;
                        float ncr = cr * wr - ci * wi;
                        ci = cr * wi + ci * wr; cr = ncr;
                    }
                }
            }
        }

        static void Fft2(Complexo c, bool inversa, int linhasUsadas = int.MaxValue)
        {
            int N = c.N, M = c.M;
            // linhas (só as que têm dados na ida: o resto é zero)
            Parallel.For(0, Math.Min(N, linhasUsadas), y =>
            {
                var re = new float[M]; var im = new float[M];
                Array.Copy(c.Re, y * M, re, 0, M); Array.Copy(c.Im, y * M, im, 0, M);
                Fft1(re, im, inversa);
                Array.Copy(re, 0, c.Re, y * M, M); Array.Copy(im, 0, c.Im, y * M, M);
            });
            Parallel.For(0, M, x =>
            {
                var re = new float[N]; var im = new float[N];
                for (int y = 0; y < N; y++) { re[y] = c.Re[y * M + x]; im[y] = c.Im[y * M + x]; }
                Fft1(re, im, inversa);
                for (int y = 0; y < N; y++) { c.Re[y * M + x] = re[y]; c.Im[y * M + x] = im[y]; }
            });
            if (inversa)
            {
                float k = 1f / (N * M);
                for (int i = 0; i < c.Re.Length; i++) { c.Re[i] *= k; c.Im[i] *= k; }
            }
        }

        static int Pot2(int n) { int p = 1; while (p < n) p <<= 1; return p; }

        static double[] Integral(float[] a, int w, int h, bool quadrado)
        {
            var ii = new double[(w + 1) * (h + 1)];
            for (int y = 0; y < h; y++)
            {
                double linha = 0;
                for (int x = 0; x < w; x++)
                {
                    double v = a[y * w + x];
                    linha += quadrado ? v * v : v;
                    ii[(y + 1) * (w + 1) + x + 1] = ii[y * (w + 1) + x + 1] + linha;
                }
            }
            return ii;
        }

        static double Janela(double[] ii, int w, int x, int y, int tw, int th)
        {
            int W = w + 1;
            return ii[(y + th) * W + x + tw] - ii[y * W + x + tw] - ii[(y + th) * W + x] + ii[y * W + x];
        }

        /// <summary>Correlação normalizada do molde (já com passa-alta) sobre o mapa M (passa-alta), em todas as
        /// posições válidas. Devolve o mapa de picos (w−tw+1 × h−th+1), com −1 onde a janela é quase lisa.</summary>
        static float[] Ncc(float[] M, int w, int h, double[] ii, double[] iiq, Complexo FM, float[] T, int tw, int th)
        {
            double media = T.Average(v => (double)v);
            double tn2 = 0;
            var t = new float[T.Length];
            for (int i = 0; i < T.Length; i++) { t[i] = (float)(T[i] - media); tn2 += (double)t[i] * t[i]; }
            double tn = Math.Sqrt(tn2), tvar = tn2 / T.Length;
            var FT = new Complexo(FM.N, FM.M);
            for (int y = 0; y < th; y++) Array.Copy(t, y * tw, FT.Re, y * FT.M, tw);
            Fft2(FT, false, th);
            // correlação: IFFT(FM × conj(FT))
            for (int i = 0; i < FT.Re.Length; i++)
            {
                float ar = FM.Re[i], ai = FM.Im[i], br = FT.Re[i], bi = -FT.Im[i];
                FT.Re[i] = ar * br - ai * bi;
                FT.Im[i] = ar * bi + ai * br;
            }
            Fft2(FT, true);
            int vw = w - tw + 1, vh = h - th + 1, n = tw * th;
            var r = new float[Math.Max(0, vw) * Math.Max(0, vh)];
            Parallel.For(0, Math.Max(0, vh), y =>
            {
                for (int x = 0; x < vw; x++)
                {
                    double s = Janela(ii, w, x, y, tw, th), s2 = Janela(iiq, w, x, y, tw, th);
                    double vs = s2 - s * s / n;
                    if (vs / n < 0.3 * tvar || vs <= 1e-6) { r[y * vw + x] = -1; continue; }
                    r[y * vw + x] = (float)(FT.Re[y * FT.M + x] / (tn * Math.Sqrt(vs)));
                }
            });
            return r;
        }

        // ------------------------------------------------------------------ X vermelho

        /// <summary>Centro do maior grupo de pixels vermelhos dentro do retângulo, ou (−1, −1). n = pixels do grupo;
        /// segundo = pixels do segundo maior grupo.</summary>
        public static (double x, double y, int n, int segundo) AcharX(Rgb im, int x0, int y0, int x1, int y1)
        {
            int w = im.W, h = im.H;
            var marca = new bool[w * h];
            var pts = new List<int>();
            for (int y = Math.Max(0, y0); y < Math.Min(h, y1); y++)
                for (int x = Math.Max(0, x0); x < Math.Min(w, x1); x++)
                {
                    int i = (y * w + x) * 3;
                    if (im.P[i] > 170 && im.P[i + 1] < 110 && im.P[i + 2] < 90) { marca[y * w + x] = true; pts.Add(y * w + x); }
                }
            var visto = new bool[w * h];
            var grupos = new List<(int n, double sx, double sy)>();
            const int tol = 3;
            foreach (int p0 in pts)
            {
                if (visto[p0]) continue;
                var pilha = new Stack<int>();
                pilha.Push(p0); visto[p0] = true;
                int n = 0; double sx = 0, sy = 0;
                while (pilha.Count > 0)
                {
                    int p = pilha.Pop(), px = p % w, py = p / w;
                    n++; sx += px; sy += py;
                    for (int dy = -tol; dy <= tol; dy++)
                        for (int dx = -tol; dx <= tol; dx++)
                        {
                            int qx = px + dx, qy = py + dy;
                            if (qx < 0 || qy < 0 || qx >= w || qy >= h) continue;
                            int q = qy * w + qx;
                            if (marca[q] && !visto[q]) { visto[q] = true; pilha.Push(q); }
                        }
                }
                grupos.Add((n, sx, sy));
            }
            if (grupos.Count == 0) return (-1, -1, 0, 0);
            grupos.Sort((a, b) => b.n.CompareTo(a.n));
            var g = grupos[0];
            return (g.sx / g.n, g.sy / g.n, g.n, grupos.Count > 1 ? grupos[1].n : 0);
        }

        // ------------------------------------------------------------------ área do mapa no print

        static bool Sepia(Rgb im, int x, int y)
        {
            int i = (y * im.W + x) * 3;
            int r = im.P[i], g = im.P[i + 1], b = im.P[i + 2];
            return r >= g && g >= b && r - b > 40 && r - b < 115 && r > 90;
        }

        /// <summary>Retângulo do mapa da quest no print: linhas e colunas quase todas em sépia, cortando a moldura
        /// fina e a tela em volta. Sem um retângulo claro, corta a margem fixa.</summary>
        public static (int x0, int y0, int x1, int y1) AreaDoMapa(Rgb im)
        {
            int w = im.W, h = im.H;
            var col = new int[w]; var lin = new int[h];
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                    if (Sepia(im, x, y)) { col[x]++; lin[y]++; }
            int x0 = -1, x1 = -1, y0 = -1, y1 = -1;
            for (int x = 0; x < w; x++) if (col[x] > 0.6 * h) { if (x0 < 0) x0 = x; x1 = x; }
            for (int y = 0; y < h; y++) if (lin[y] > 0.6 * w) { if (y0 < 0) y0 = y; y1 = y; }
            const int dentro = 3;   // afasta da borda (antialias da moldura)
            if (x0 >= 0 && y0 >= 0 && x1 - x0 > 0.5 * w && y1 - y0 > 0.5 * h)
                return (x0 + dentro, y0 + dentro, x1 + 1 - dentro, y1 + 1 - dentro);
            int m = Math.Min(Margem, Math.Min(w, h) / 6);
            return (m, m, w - m, h - m);
        }

        // ------------------------------------------------------------------ janela da quest numa tela inteira

        /// <summary>Retângulo da janela do mapa da quest num print da tela inteira (o Print Screen do jogo, em tela cheia):
        /// máscara de sépia reduzida 4×, maior região quase quadrada e cheia; depois só as colunas e linhas quase todas
        /// em sépia (tira a rocha ou o chão parecidos ao lado). Null quando não há candidato.</summary>
        public static (int x0, int y0, int x1, int y1)? JanelaDoMapa(Rgb im)
        {
            const int k = 4;
            int w = im.W / k, h = im.H / k;
            if (w < 8 || h < 8) return null;
            var grade = new bool[w * h];
            for (int gy = 0; gy < h; gy++)
                for (int gx = 0; gx < w; gx++)
                {
                    int n = 0;
                    for (int dy = 0; dy < k; dy++)
                        for (int dx = 0; dx < k; dx++)
                            if (Sepia(im, gx * k + dx, gy * k + dy)) n++;
                    grade[gy * w + gx] = n * 2 > k * k;
                }
            var visto = new bool[w * h];
            var fila = new Queue<int>();
            (int x0, int y0, int x1, int y1)? melhor = null;
            long melhorArea = 0;
            for (int i = 0; i < grade.Length; i++)
            {
                if (!grade[i] || visto[i]) continue;
                visto[i] = true; fila.Enqueue(i);
                int n = 0, xa = i % w, xb = xa, ya = i / w, yb = ya;
                while (fila.Count > 0)
                {
                    int p = fila.Dequeue(), px = p % w, py = p / w;
                    n++;
                    if (px < xa) xa = px; if (px > xb) xb = px; if (py < ya) ya = py; if (py > yb) yb = py;
                    if (px > 0) Vizinho(p - 1); if (px < w - 1) Vizinho(p + 1);
                    if (py > 0) Vizinho(p - w); if (py < h - 1) Vizinho(p + w);
                }
                int bw = xb - xa + 1, bh = yb - ya + 1;
                if (bw * k < 120 || bh * k < 120) continue;
                double prop = bw / (double)bh, cheio = n / (double)(bw * bh);
                if (prop < 0.6 || prop > 1.6 || cheio < 0.55) continue;
                if ((long)bw * bh > melhorArea) { melhorArea = (long)bw * bh; melhor = (xa * k, ya * k, (xb + 1) * k, (yb + 1) * k); }
            }
            if (melhor == null) return null;
            var (rx0, ry0, rx1, ry1) = melhor.Value;
            rx1 = Math.Min(rx1, im.W); ry1 = Math.Min(ry1, im.H);
            var col = new int[rx1 - rx0]; var lin = new int[ry1 - ry0];
            for (int y = ry0; y < ry1; y++)
                for (int x = rx0; x < rx1; x++)
                    if (Sepia(im, x, y)) { col[x - rx0]++; lin[y - ry0]++; }
            var (cx0, cx1) = MaiorCorrida(col, 0.6 * (ry1 - ry0));
            var (cy0, cy1) = MaiorCorrida(lin, 0.6 * (rx1 - rx0));
            if (cx1 - cx0 < 120 || cy1 - cy0 < 120) return (rx0, ry0, rx1, ry1);
            return (rx0 + cx0, ry0 + cy0, rx0 + cx1, ry0 + cy1);

            void Vizinho(int q) { if (grade[q] && !visto[q]) { visto[q] = true; fila.Enqueue(q); } }
        }

        static (int ini, int fim) MaiorCorrida(int[] v, double limite)
        {
            int bi = 0, bf = 0, ini = -1;
            for (int i = 0; i <= v.Length; i++)
            {
                bool dentro = i < v.Length && v[i] > limite;
                if (dentro && ini < 0) ini = i;
                if (!dentro && ini >= 0) { if (i - ini > bf - bi) { bi = ini; bf = i; } ini = -1; }
            }
            return (bi, bf);
        }

        /// <summary>A imagem é a tela inteira (pede recorte), e não só o mapa: grande, e a janela da quest, se achada,
        /// ocupa menos de 60% dela. Os recortes do Win+Shift+S têm a janela ocupando quase tudo.</summary>
        public static bool EhTelaInteira(Rgb im, out (int x0, int y0, int x1, int y1)? janela)
        {
            janela = JanelaDoMapa(im);
            if (janela == null) return Math.Max(im.W, im.H) >= 900;
            var j = janela.Value;
            return (double)(j.x1 - j.x0) * (j.y1 - j.y0) < 0.6 * im.W * im.H;
        }

        // ------------------------------------------------------------------ busca

        static float[] Molde(Rgb print, double fator, double sigma, out int tw, out int th)
        {
            tw = Math.Max(8, (int)Math.Round(print.W * fator));
            th = Math.Max(8, (int)Math.Round(print.H * fator));
            var g = Reduzir(print.Cinza(), print.W, print.H, tw, th);
            return PassaAlta(g, tw, th, sigma);
        }

        static IEnumerable<double> Escalas(double? dica)
        {
            var todas = new List<double>();
            for (int i = 0; i <= 28; i++) todas.Add(Math.Round(0.6 + 0.05 * i, 2));
            if (dica == null) return todas;
            return todas.OrderBy(s => Math.Abs(s - dica.Value));
        }

        /// <summary>Procura o print no mapa. dica: escala provável (px do tile por px do print), só para a ordem.</summary>
        public static Resultado Buscar(Mapa mapa, Rgb printInteiro, double? dica = null)
        {
            var sw = Stopwatch.StartNew();
            var res = new Resultado();
            var area = AreaDoMapa(printInteiro);
            res.RecorteX0 = area.x0; res.RecorteY0 = area.y0; res.RecorteX1 = area.x1; res.RecorteY1 = area.y1;
            if (area.x1 - area.x0 < 120 || area.y1 - area.y0 < 120)
            {
                res.Motivo = "print_pequeno";
                res.Ms = sw.ElapsedMilliseconds;
                return res;
            }
            var print = printInteiro.Recorte(area.x0, area.y0, area.x1, area.y1);
            int W = mapa.W8, H = mapa.H8;
            // etapa grossa (8×)
            var achados = new List<Candidato>();
            int ondeParou = 0;
            foreach (double s in Escalas(dica))
            {
                ondeParou++;
                var T = Molde(print, s / 8, Sigma / 8, out int tw, out int th);
                if (tw >= W || th >= H) continue;
                int fh = Pot2(H + th), fw = Pot2(W + tw);
                long chave = (long)fh << 32 | (uint)fw;
                Complexo FM;
                lock (mapa.Fft8)
                    if (!mapa.Fft8.TryGetValue(chave, out FM))
                    {
                        FM = new Complexo(fh, fw);
                        for (int y = 0; y < H; y++) Array.Copy(mapa.Alta8, y * W, FM.Re, y * fw, W);
                        Fft2(FM, false, H);
                        mapa.Fft8.Clear();
                        mapa.Fft8[chave] = FM;
                    }
                var r = Ncc(mapa.Alta8, W, H, mapa.Int8, mapa.Int8q, FM, T, tw, th);
                int vw = W - tw + 1, vh = H - th + 1;
                // até 3 picos por escala, sem sobreposição
                var copia = (float[])r.Clone();
                for (int k = 0; k < 3; k++)
                {
                    int melhor = -1; float pv = -2;
                    for (int i = 0; i < copia.Length; i++) if (copia[i] > pv) { pv = copia[i]; melhor = i; }
                    if (melhor < 0 || pv <= 0) break;
                    int by = melhor / vw, bx = melhor % vw;
                    achados.Add(new Candidato { Pico = pv, Escala = s, X0 = bx * 8, Y0 = by * 8, Largura = print.W * s, Altura = print.H * s });
                    for (int y = Math.Max(0, by - th); y < Math.Min(vh, by + th); y++)
                        for (int x = Math.Max(0, bx - tw); x < Math.Min(vw, bx + tw); x++) copia[y * vw + x] = -2;
                }
                if (dica != null && ondeParou >= 3)
                {
                    var top = Melhores(achados);
                    // para cedo com um pico claro (o refinamento sobe o pico; a 8× os prints reais deram 0,59 a 0,82)
                    if (top.Count > 0 && top[0].Pico >= 0.5 && (top.Count < 2 || top[0].Pico >= 1.6 * top[1].Pico)) break;
                }
            }
            var cands = Melhores(achados);
            if (cands.Count == 0 || cands[0].Pico < 0.25)
            {
                res.Motivo = "nao_achado";
                res.Candidatos = cands;
                res.Ms = sw.ElapsedMilliseconds;
                return res;
            }
            // etapa fina (2×) nos candidatos
            var finos = new List<Candidato>();
            foreach (var c in cands.Take(3)) finos.Add(Refinar(mapa, print, c) ?? c);
            finos.Sort((a, b) => b.Pico.CompareTo(a.Pico));
            // Em regiões lisas, o ruído e a moldura da quest podem dominar o recorte.
            // Confirme o mesmo local com menos detalhe, preservando as coordenadas finas.
            if (finos[0].Pico >= 0.25 && finos[0].Pico < PicoConfiavel && finos.Count > 1
                && finos[0].Pico >= Folga * finos[1].Pico)
            {
                const int margem = 6;
                var interno = print.Recorte(margem, margem, print.W - margem, print.H - margem);
                foreach (int red in new[] { 8, 12, 16 })
                {
                    var picos = finos.Select(c => Refinar(mapa, interno, c, red, 6 * red)).ToList();
                    if (picos.Any(c => c == null)) continue;
                    var melhor = picos[0];
                    double segundo = picos.Skip(1).Max(c => c.Pico);
                    if (melhor.Pico < PicoConfiavel || melhor.Pico < Folga * segundo
                        || Math.Abs(melhor.CentroX - finos[0].CentroX) > 1
                        || Math.Abs(melhor.CentroY - finos[0].CentroY) > 1) continue;
                    for (int i = 0; i < finos.Count; i++) finos[i].Pico = picos[i].Pico;
                    finos.Sort((a, b) => b.Pico.CompareTo(a.Pico));
                    break;
                }
            }
            res.Candidatos = finos;
            res.Melhor = finos[0];
            res.Pico = finos[0].Pico;
            res.Segundo = finos.Skip(1).Select(c => c.Pico).DefaultIfEmpty(0).Max();
            // a confiança compara os picos refinados dos três melhores lugares (na etapa grossa, áreas repetitivas como
            // o mar dão segundos lugares altos que somem no refinamento)
            res.Achou = res.Pico >= 0.35;
            res.Confiavel = res.Pico >= PicoConfiavel && res.Pico >= Folga * res.Segundo;
            if (!res.Achou) res.Motivo = "nao_achado";
            else if (!res.Confiavel) res.Motivo = "duvidoso";
            // X vermelho dentro da área que casou
            var vermelho = AcharX(printInteiro, area.x0, area.y0, area.x1, area.y1);
            res.PixelsX = vermelho.n;
            if (vermelho.n >= 80 && vermelho.segundo < 80)
            {
                res.XReconhecido = true;
                res.XPrint = vermelho.x; res.YPrint = vermelho.y;
                DefinirPonto(res, vermelho.x, vermelho.y);
            }
            else
            {
                res.XReconhecido = false;
                DefinirPonto(res, (area.x0 + area.x1) / 2.0, (area.y0 + area.y1) / 2.0);
            }
            res.Ms = sw.ElapsedMilliseconds;
            return res;
        }

        /// <summary>Coordenada do jogo de um ponto do print (px do print inteiro), pelo recorte achado.</summary>
        public static void DefinirPonto(Resultado res, double px, double py)
        {
            var b = res.Melhor;
            res.PixelMapaX = b.X0 + (px - res.RecorteX0) * b.Escala;
            res.PixelMapaY = b.Y0 + (py - res.RecorteY0) * b.Escala;
            res.X = CoordX(res.PixelMapaX);
            res.Y = CoordY(res.PixelMapaY);
        }

        static List<Candidato> Melhores(List<Candidato> todos)
        {
            var ord = todos.OrderByDescending(c => c.Pico).ToList();
            var r = new List<Candidato>();
            foreach (var c in ord)
            {
                bool sobrepoe = r.Any(o => Math.Abs((o.X0 + o.Largura / 2) - (c.X0 + c.Largura / 2)) < Math.Max(o.Largura, c.Largura) * 0.6
                                         && Math.Abs((o.Y0 + o.Altura / 2) - (c.Y0 + c.Altura / 2)) < Math.Max(o.Altura, c.Altura) * 0.6);
                if (!sobrepoe) r.Add(c);
                if (r.Count == 3) break;
            }
            return r;
        }

        static Candidato Refinar(Mapa mapa, Rgb print, Candidato c, int red = 2, double sigma = Sigma)
        {
            const int mg = 48;
            int X0 = ((int)c.X0 - mg) / red * red, Y0 = ((int)c.Y0 - mg) / red * red;
            int X1 = (int)(c.X0 + print.W * (c.Escala + 0.07) + mg), Y1 = (int)(c.Y0 + print.H * (c.Escala + 0.07) + mg);
            X1 = X0 + (X1 - X0) / red * red; Y1 = Y0 + (Y1 - Y0) / red * red;
            var rgb = mapa.RegiaoRgb(X0, Y0, X1, Y1, red);
            int w = rgb.W, h = rgb.H;
            var R = PassaAlta(rgb.Cinza(), w, h, sigma / red);
            var ii = Integral(R, w, h, false); var iiq = Integral(R, w, h, true);
            // um tamanho de FFT para todas as escalas (o do maior molde): a transformada da região é feita uma vez
            int twMax = (int)Math.Round(print.W * (c.Escala + 0.06) / red) + 1, thMax = (int)Math.Round(print.H * (c.Escala + 0.06) / red) + 1;
            int fh = Pot2(h + thMax), fw = Pot2(w + twMax);
            var FM = new Complexo(fh, fw);
            for (int y = 0; y < h; y++) Array.Copy(R, y * w, FM.Re, y * fw, w);
            Fft2(FM, false, h);
            Candidato melhor = null;
            for (int k = -6; k <= 6; k++)
            {
                double s = Math.Round(c.Escala + 0.01 * k, 3);
                if (s <= 0.3) continue;
                var T = Molde(print, s / red, sigma / red, out int tw, out int th);
                if (tw >= w || th >= h) continue;
                var r = Ncc(R, w, h, ii, iiq, FM, T, tw, th);
                int vw = w - tw + 1;
                int bi = -1; float pv = -2;
                for (int i = 0; i < r.Length; i++) if (r[i] > pv) { pv = r[i]; bi = i; }
                if (bi < 0) continue;
                if (melhor == null || pv > melhor.Pico)
                    melhor = new Candidato { Pico = pv, Escala = s, X0 = X0 + (bi % vw) * red, Y0 = Y0 + (bi / vw) * red,
                                             Largura = print.W * s, Altura = print.H * s };
            }
            return melhor;
        }
    }
}
