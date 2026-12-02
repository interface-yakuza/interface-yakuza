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
    /// Aviso de versão nova: lê um arquivo pequeno em um endereço fixo (GitHub Pages) e só compara versões. Não baixa nem
    /// executa nada, não envia dados do jogador e não usa nenhum endereço vindo do arquivo. A atualização automática
    /// (Atualizador) vem depois do aviso, só no modo automático.
    /// </summary>
    public static class Versoes
    {
        public const string Pagina = "https://interface-yakuza.github.io/#download";
        const string Arquivo = "https://interface-yakuza.github.io/instalador.json";
        public const int LimiteMs = 5000, LimiteBytes = 64 * 1024, LimiteNovidades = 5, LimiteLinha = 120;

        // Só a compilação de teste pode usar outro endereço; na do jogador ele é fixo.
#if TESTE
        static string Endereco => Environment.GetEnvironmentVariable("YAKUZA_SITE_TESTE") ?? "http://127.0.0.1:9/";
#else
        static string Endereco => Arquivo;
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

        /// <summary>Versão nova anunciada, ou null (sem novidade ou qualquer falha). Nunca lança exceção.</summary>
        public static async Task<VersaoNova> Consultar(string versaoAtual)
        {
            try
            {
                var req = (HttpWebRequest)WebRequest.Create(Endereco);
                req.Method = "GET";
                req.AllowAutoRedirect = false;
                req.UserAgent = "ConfiguradorYakuza";
                req.Accept = "application/json";
                req.KeepAlive = false;
                req.CachePolicy = new RequestCachePolicy(RequestCacheLevel.NoCacheNoStore);
                req.Timeout = req.ReadWriteTimeout = LimiteMs;
                var tarefa = Task.Run(() => Ler(req));
                if (await Task.WhenAny(tarefa, Task.Delay(LimiteMs)) != tarefa)
                {
                    _ = tarefa.ContinueWith(t => t.Exception, TaskContinuationOptions.OnlyOnFaulted);
                    req.Abort();
                    return null;
                }
                return Interpretar(await tarefa, versaoAtual);
            }
            catch (Exception) { return null; }
        }

        static byte[] Ler(HttpWebRequest req)
        {
            using (var r = (HttpWebResponse)req.GetResponse())
            {
                if (r.StatusCode != HttpStatusCode.OK || r.ContentLength > LimiteBytes) return null;
                using (var s = r.GetResponseStream())
                using (var m = new MemoryStream())
                {
                    var buf = new byte[4096];
                    int n;
                    while ((n = s.Read(buf, 0, buf.Length)) > 0)
                    {
                        m.Write(buf, 0, n);
                        if (m.Length > LimiteBytes) return null;
                    }
                    return m.ToArray();
                }
            }
        }

        static VersaoNova Interpretar(byte[] dados, string versaoAtual)
        {
            if (dados == null) return null;
            string txt = new UTF8Encoding(false, true).GetString(dados).TrimStart('﻿');
            var d = new JavaScriptSerializer { MaxJsonLength = LimiteBytes, RecursionLimit = 4 }
                .Deserialize<Dictionary<string, object>>(txt);
            if (d == null || !(d.TryGetValue("formato", out var f) && f is int fi && fi == 1)) return null;
            // extensões revogadas valem mesmo sem versão nova: só desligam, e ficam guardadas no PC
            if (d.TryGetValue("extensoes_revogadas", out var er) && er is System.Collections.ArrayList rev)
                Revogacoes.Acrescentar(rev.OfType<string>().Take(Revogacoes.LimiteSite));
            string v = d.TryGetValue("versao", out var vo) ? vo as string : null;
            if (!Maior(v, versaoAtual)) return null;
            var r = new VersaoNova { Versao = v };
            if (d.TryGetValue("atualizacao_automatica", out var aa) && aa is bool ab && !ab) r.AutomaticaPermitida = false;
            if (d.TryGetValue("novidades", out var no) && no is System.Collections.ArrayList lista)
                foreach (var linha in lista.OfType<string>().Take(LimiteNovidades))
                {
                    var limpa = new string(linha.Where(c => !char.IsControl(c)).ToArray()).Trim();
                    if (limpa.Length > LimiteLinha) limpa = limpa.Substring(0, LimiteLinha) + "…";
                    if (limpa != "") r.Novidades.Add(limpa);
                }
            return r;
        }
    }

    /// <summary>Extensões revogadas pelo autor (SHA-256 do manifesto), em extensoes\revogadas.json. A lista só cresce:
    /// o site parar de anunciar ou o PC ficar sem internet não religa nada.</summary>
    public static class Revogacoes
    {
        public const int LimiteSite = 64, LimiteGuardado = 4096;
        static readonly Regex Id = new Regex("^[0-9a-f]{64}\\z");
        public static string Caminho => Path.Combine(Motor.Estado, "extensoes", "revogadas.json");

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
