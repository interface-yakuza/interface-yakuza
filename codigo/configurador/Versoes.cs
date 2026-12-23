using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Cache;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ConfiguradorYakuza
{
    public class VersaoNova
    {
        public string Versao;
        public List<string> Novidades = new List<string>();
        /// <summary>false quando o arquivo de versão desliga a atualização automática (o campo só desliga).</summary>
        public bool AutomaticaPermitida = true;
    }

    /// <summary>
    /// Aviso de versão nova: lê um arquivo pequeno e a assinatura dele em dois endereços fixos (GitHub Pages) e só compara
    /// versões. O motor confere a assinatura (chave das atualizações); sem ela válida, nada do arquivo aparece na tela.
    /// Não baixa nem executa nada, não envia dados do jogador e não usa nenhum endereço vindo do arquivo. A atualização
    /// automática (Atualizador) vem depois do aviso, só no modo automático.
    /// </summary>
    public static class Versoes
    {
        public const string Pagina = "https://interface-yakuza.github.io/#download";
        const string Arquivo = "https://interface-yakuza.github.io/instalador.json";
        const string Assinatura = "https://interface-yakuza.github.io/instalador.sig";
        public const int LimiteMs = 5000, LimiteBytes = 64 * 1024, LimiteNovidades = 5, LimiteLinha = 120, BytesAssinatura = 64;

        // Só a compilação de teste pode usar outro endereço; na do jogador ele é fixo.
#if TESTE
        static string Endereco => Environment.GetEnvironmentVariable("YAKUZA_SITE_TESTE") ?? "http://127.0.0.1:9/";
        static string EnderecoAssinatura => Endereco.EndsWith(".json") ? Endereco.Substring(0, Endereco.Length - 5) + ".sig"
                                                                       : Endereco + ".sig";
#else
        static string Endereco => Arquivo;
        static string EnderecoAssinatura => Assinatura;
#endif

        static readonly Regex Formato = new Regex(@"^v(\d{1,3})\.(\d{1,3})\.(\d{1,3})(-beta(\d{0,3}))?\z");

        public static int[] Partes(string v)
        {
            var m = Formato.Match(v ?? "");
            if (!m.Success) return null;
            bool beta = m.Groups[4].Success;
            int nBeta = beta ? (m.Groups[5].Value == "" ? 1 : int.Parse(m.Groups[5].Value)) : 0;
            return new[] { int.Parse(m.Groups[1].Value), int.Parse(m.Groups[2].Value), int.Parse(m.Groups[3].Value),
                           beta ? 0 : 1, nBeta };
        }

        /// <summary>true se a é maior que b; formatos inválidos nunca são maiores.</summary>
        public static bool Maior(string a, string b)
        {
            int[] x = Partes(a), y = Partes(b);
            if (x == null || y == null) return false;
            for (int i = 0; i < x.Length; i++)
                if (x[i] != y[i]) return x[i] > y[i];
            return false;
        }

        /// <summary>Versão nova anunciada com assinatura válida, ou null (sem novidade, sem assinatura válida ou qualquer
        /// falha). Nunca lança exceção.</summary>
        public static async Task<VersaoNova> Consultar(string versaoAtual)
        {
            var pedidos = new List<HttpWebRequest>();
            try
            {
                var arquivo = Pedido(Endereco, "application/json", pedidos);
                var assinatura = Pedido(EnderecoAssinatura, "application/octet-stream", pedidos);
                var tarefas = new[] { Task.Run(() => Ler(arquivo, LimiteBytes)), Task.Run(() => Ler(assinatura, BytesAssinatura)) };
                var ambas = Task.WhenAll(tarefas);
                if (await Task.WhenAny(ambas, Task.Delay(LimiteMs)) != ambas)
                {
                    _ = ambas.ContinueWith(t => t.Exception, TaskContinuationOptions.OnlyOnFaulted);
                    foreach (var p in pedidos) p.Abort();
                    return null;
                }
                byte[] dados = tarefas[0].Result, sig = tarefas[1].Result;
                if (dados == null) return null;
                bool desligada = DesligaAutomatica(dados);
                if (sig == null || sig.Length != BytesAssinatura) return null;
                var r = await Conferir(dados, sig, versaoAtual);
                if (r != null && desligada) r.AutomaticaPermitida = false;
                return r;
            }
            catch (Exception) { return null; }
        }

        static HttpWebRequest Pedido(string endereco, string aceita, List<HttpWebRequest> pedidos)
        {
            var req = (HttpWebRequest)WebRequest.Create(endereco);
            req.Method = "GET";
            req.AllowAutoRedirect = false;
            req.UserAgent = "ConfiguradorYakuza";
            req.Accept = aceita;
            req.KeepAlive = false;
            req.CachePolicy = new RequestCachePolicy(RequestCacheLevel.NoCacheNoStore);
            req.Timeout = req.ReadWriteTimeout = LimiteMs;
            pedidos.Add(req);
            return req;
        }

        static byte[] Ler(HttpWebRequest req, int limite)
        {
            using (var r = (HttpWebResponse)req.GetResponse())
            {
                if (r.StatusCode != HttpStatusCode.OK || r.ContentLength > limite) return null;
                using (var s = r.GetResponseStream())
                using (var m = new MemoryStream())
                {
                    var buf = new byte[4096];
                    int n;
                    while ((n = s.Read(buf, 0, buf.Length)) > 0)
                    {
                        m.Write(buf, 0, n);
                        if (m.Length > limite) return null;
                    }
                    return m.ToArray();
                }
            }
        }

        /// <summary>O campo que desliga a atualização automática vale mesmo sem assinatura válida: ele só desliga, e precisa
        /// funcionar se a chave se perder. Nada mais do arquivo é usado sem a conferência do motor.</summary>
        static bool DesligaAutomatica(byte[] dados)
        {
            try
            {
                string txt = new UTF8Encoding(false, true).GetString(dados).TrimStart('\uFEFF');
                var d = new JavaScriptSerializer { MaxJsonLength = LimiteBytes, RecursionLimit = 4 }
                    .Deserialize<Dictionary<string, object>>(txt);
                return d != null && d.TryGetValue("atualizacao_automatica", out var aa) && aa is bool b && !b;
            }
            catch (Exception) { return false; }
        }

        /// <summary>O motor confere a assinatura do arquivo de versão (Ed25519, chave das atualizações, uso exclusivo do
        /// aviso) e devolve só os campos já validados. Assinatura ausente ou inválida: null, sem nada na tela.</summary>
        static async Task<VersaoNova> Conferir(byte[] dados, byte[] assinatura, string versaoAtual)
        {
            string pasta = Path.Combine(Atualizador.Pasta, "aviso-" + Guid.NewGuid().ToString("N"));
            try
            {
                Directory.CreateDirectory(pasta);
                string arq = Path.Combine(pasta, "instalador.json"), sig = Path.Combine(pasta, "instalador.sig");
                File.WriteAllBytes(arq, dados);
                File.WriteAllBytes(sig, assinatura);
                var c = await Motor.Rodar("conferir-aviso", null, null, false, null, false,
                                          "--aviso", arq, "--assinatura", sig, "--versao-instalada", versaoAtual ?? "");
                if (!c.Ok) return null;
                // revogações assinadas valem mesmo sem versão nova: só desligam, e ficam guardadas no PC
                Revogacoes.Acrescentar(c.Lista("revogadas").Take(Revogacoes.LimiteSite));
                string v = c.Dados.TryGetValue("versao", out var vo) ? vo as string : null;
                if (!Maior(v, versaoAtual)) return null;
                var r = new VersaoNova { Versao = v, AutomaticaPermitida = c.Verdadeiro("automatica") };
                foreach (var linha in c.Lista("novidades").Take(LimiteNovidades))
                {
                    var limpa = new string(linha.Where(ch => !char.IsControl(ch)).ToArray()).Trim();
                    if (limpa.Length > LimiteLinha) limpa = limpa.Substring(0, LimiteLinha) + "…";
                    if (limpa != "") r.Novidades.Add(limpa);
                }
                return r;
            }
            catch (Exception) { return null; }
            finally
            {
                try { if (Directory.Exists(pasta)) Directory.Delete(pasta, true); } catch (Exception) { }
            }
        }
    }

    /// <summary>Extensões revogadas pelo autor (SHA-256 do manifesto), em extensoes\revogadas_assinadas.json: só entram
    /// as que vieram num aviso com assinatura válida (o revogadas.json das versões até a v1.2.1 aceitava aviso sem
    /// assinatura e não é mais lido). A lista só cresce:
    /// o site parar de anunciar ou o PC ficar sem internet não religa nada.</summary>
    public static class Revogacoes
    {
        public const int LimiteSite = 64, LimiteGuardado = 4096;
        static readonly Regex Id = new Regex("^[0-9a-f]{64}\\z");
        public static string Caminho => Path.Combine(Motor.Estado, "extensoes", "revogadas_assinadas.json");

        public static List<string> Guardadas()
        {
            try
            {
                if (File.Exists(Caminho) && new JavaScriptSerializer().Deserialize<object>(File.ReadAllText(Caminho)) is object[] a)
                    return a.OfType<string>().Where(x => Id.IsMatch(x)).Take(LimiteGuardado).ToList();
            }
            catch (Exception) { }
            return new List<string>();
        }

        /// <summary>Acrescenta os identificadores válidos que ainda não estão guardados. Nunca lança exceção.</summary>
        public static bool Acrescentar(IEnumerable<string> novos)
        {
            try
            {
                var lista = Guardadas();
                var acrescentar = novos.Where(x => x != null && Id.IsMatch(x) && !lista.Contains(x)).Distinct().ToList();
                if (acrescentar.Count == 0 || lista.Count + acrescentar.Count > LimiteGuardado) return false;
                lista.AddRange(acrescentar);
                Directory.CreateDirectory(Path.GetDirectoryName(Caminho));
                string tmp = Caminho + ".novo";
                File.WriteAllText(tmp, Motor.Json(lista.ToArray()));
                if (File.Exists(Caminho)) File.Replace(tmp, Caminho, null); else File.Move(tmp, Caminho);
                return true;
            }
            catch (Exception) { return false; }
        }
    }

    /// <summary>Preferências do programa, guardadas ao lado dos arquivos dele.</summary>
    public static class Preferencias
    {
        public const string Automatica = "automatica", Avisar = "avisar", NaoVerificar = "nao_verificar";
        static string Caminho => Path.Combine(Motor.Estado, "configurador.json");

        /// <summary>Modo de atualização. Sem escolha gravada: automática; quem tinha desligado a caixa de aviso de uma
        /// versão anterior ("avisar_versao": false) fica em "não verificar".</summary>
        public static string Atualizacao
        {
            get
            {
                try
                {
                    var d = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(Caminho));
                    if (d.TryGetValue("atualizacao", out var m) && m is string s && (s == Automatica || s == Avisar || s == NaoVerificar))
                        return s;
                    if (d.TryGetValue("avisar_versao", out var v) && v is bool b && !b) return NaoVerificar;
                }
                catch (Exception) { }
                return Automatica;
            }
            set
            {
                try
                {
                    Directory.CreateDirectory(Motor.Estado);
                    string tmp = Caminho + ".tmp";
                    File.WriteAllText(tmp, Motor.Json(new Dictionary<string, object> { { "atualizacao", value } }));
                    if (File.Exists(Caminho)) File.Replace(tmp, Caminho, null); else File.Move(tmp, Caminho);
                }
                catch (Exception) { }
            }
        }

        /// <summary>Fora de "não verificar", o Configurador consulta o arquivo de versão.</summary>
        public static bool AvisarVersao => Atualizacao != NaoVerificar;
    }
}
