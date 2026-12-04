using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Cache;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace ConfiguradorYakuza
{
    public class ResultadoAtualizacao
    {
        public bool Ok;
        public bool ExeMudou;
        public string Versao;
        public string Mensagem;
        /// <summary>Código do motor na falha; "conferencia" = o que foi baixado não confere com a assinatura ou com o
        /// manifesto assinado (a tela não manda baixar por outro caminho).</summary>
        public string Codigo;
        public bool Conferencia => Codigo == "conferencia";
    }

    /// <summary>
    /// Atualização automática (nível 2): baixa da release do GitHub o manifesto
    /// assinado e só as partes que mudaram, deixa o motor conferir tudo (sem rede, com o código instalado) e troca os
    /// próprios arquivos com um journal que permite voltar. Endereços montados pela versão; redirecionamentos só para
    /// domínios do GitHub de uma lista fixa. Nunca mexe no jogo nem no estado do jogador.
    /// </summary>
    public static class Atualizador
    {
        /// <summary>Nível 2 nesta versão do programa. Se o antivírus reclamar, a versão seguinte sai com false.</summary>
        public const bool Permitida = true;

        const string Repositorio = "https://github.com/interface-yakuza/interface-yakuza/releases/download/";
        static readonly string[] Dominios = { "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com" };
        const string Exe = "ConfiguradorYakuza.exe";
        const long LimiteManifesto = 2L << 20, LimiteParte = 2L << 30;
#if TESTE
        static string Base => Environment.GetEnvironmentVariable("YAKUZA_RELEASE_TESTE") ?? Repositorio;
        static bool Permitido(Uri u) => (u.Scheme == Uri.UriSchemeHttps && Dominios.Contains(u.Host.ToLowerInvariant()))
            || (u.IsLoopback && Environment.GetEnvironmentVariable("YAKUZA_RELEASE_TESTE") != null);
        const string ChaveDesinstalar = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\{0D3B7C14-9A5E-4B7B-8E55-TESTE00000001}_is1";
#else
        static string Base => Repositorio;
        static bool Permitido(Uri u) => u.Scheme == Uri.UriSchemeHttps && Dominios.Contains(u.Host.ToLowerInvariant());
        const string ChaveDesinstalar = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E0C2B57-5F0B-4E0E-9C1B-7A4D2C1F9A26}_is1";
#endif

        public static string Pasta => Path.Combine(Motor.Raiz, "_atualizacao");
        static string Journal => Path.Combine(Pasta, "journal.json");
        static string Anterior => Path.Combine(Pasta, "anterior");

        class Falha : Exception
        {
            public readonly string Codigo;
            public Falha(string m, string codigo = null) : base(m) { Codigo = codigo; }
        }

        // ------------------------------------------------------------ fluxo

        static string Pendente => Path.Combine(Pasta, "pendente.json");

        /// <summary>Versão já baixada e conferida, esperando a próxima abertura para trocar os arquivos; null sem nenhuma.</summary>
        public static string VersaoPendente()
        {
            try
            {
                var d = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(Pendente));
                return d.TryGetValue("versao", out var v) ? v as string : null;
            }
            catch (Exception) { return null; }
        }

        /// <summary>Baixa e confere em segundo plano; a troca fica pendente para a próxima abertura (AplicarPendente),
        /// quando nada do programa está em uso. Nunca lança exceção; em falha o programa instalado fica como estava.</summary>
        public static async Task<ResultadoAtualizacao> Preparar(string versao, Action<string> andamento)
        {
            var r = new ResultadoAtualizacao { Versao = versao };
            string pasta = Path.Combine(Pasta, versao);
            try
            {
                if (VersaoPendente() == versao) { r.Ok = true; return r; }
                ApagarArquivoSemErro(Pendente);
                if (Versoes.Partes(versao) == null) throw new Falha("versão anunciada fora do formato");
                ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
                Directory.CreateDirectory(pasta);
                string preparo = Path.Combine(pasta, "preparo");
                if (Directory.Exists(preparo)) Directory.Delete(preparo, true);
                andamento?.Invoke($"Conferindo a {versao}…");
                await Task.Run(() =>
                {
                    Baixar(Base + versao + "/atualizacao.json", Path.Combine(pasta, "atualizacao.json"), LimiteManifesto, null);
                    Baixar(Base + versao + "/atualizacao.sig", Path.Combine(pasta, "atualizacao.sig"), 64, null);
                });
                var extras = new[] { "--atualizacao", pasta, "--versao-anunciada", versao };
                var c = await Motor.Rodar("conferir-atualizacao", null, null, false, null, false, extras);
                if (!c.Ok) throw new Falha(c.Mensagem, c.Codigo);
                var partes = c.Lista("partes");
                double total = Math.Max(1, Convert.ToDouble(c.Dados.TryGetValue("bytes", out var b) ? b : 1));
                long feito = 0;
                foreach (var parte in partes)
                {
                    if (parte.IndexOfAny(new[] { '/', '\\', ':' }) >= 0 || parte.Contains("..")) throw new Falha("nome de parte inválido");
                    await Task.Run(() => Baixar(Base + versao + "/" + parte, Path.Combine(pasta, parte), LimiteParte, n =>
                    {
                        feito += n;
                        andamento?.Invoke($"Baixando a {versao}… {Math.Min(99, (int)(feito * 100 / total))}%");
                    }));
                }
                andamento?.Invoke($"Conferindo os arquivos da {versao}…");
                var p = await Motor.Rodar("preparar-atualizacao", null, null, false, null, false, extras);
                if (!p.Ok) throw new Falha(p.Mensagem, p.Codigo);
                var trocar = p.Lista("trocar");
                foreach (var parte in partes) ApagarArquivoSemErro(Path.Combine(pasta, parte));  // já extraídas
                string tmp = Pendente + ".tmp";
                File.WriteAllText(tmp, Motor.Json(new Dictionary<string, object>
                {
                    { "versao", versao }, { "preparo", preparo }, { "trocar", trocar }, { "remover", p.Lista("remover") }
                }));
                File.Move(tmp, Pendente);
                r.Ok = true;
                r.ExeMudou = trocar.Contains(Exe);
            }
            catch (Exception ex)
            {
                r.Mensagem = ex is Falha ? ex.Message : "falha inesperada (" + ex.Message + ")";
                r.Codigo = (ex as Falha)?.Codigo;
                ApagarSemErro(pasta);
            }
            return r;
        }

        /// <summary>Na abertura, antes da janela: troca os arquivos da atualização preparada. Devolve o resultado, ou null
        /// sem atualização pendente. Com o .exe trocado, quem chama reinicia (este processo ainda é o .exe antigo).</summary>
        public static ResultadoAtualizacao AplicarPendente()
        {
            Dictionary<string, object> d;
            try { d = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(Pendente)); }
            catch (Exception) { return null; }
            var r = new ResultadoAtualizacao { Versao = d.TryGetValue("versao", out var v) ? v as string : null };
            try
            {
                var trocar = ((System.Collections.ArrayList)d["trocar"]).OfType<string>().ToList();
                var remover = ((System.Collections.ArrayList)d["remover"]).OfType<string>().ToList();
                string preparo = (string)d["preparo"];
                if (r.Versao == null || !Directory.Exists(preparo)) throw new Falha("atualização preparada incompleta");
                if (!DentroDe(preparo, Pasta) || trocar.Concat(remover).Any(x => !RelSeguro(x)))
                    throw new Falha("atualização preparada com caminho fora da pasta do programa");
                Trocar(r.Versao, preparo, trocar, remover);
                r.Ok = true;
                r.ExeMudou = trocar.Contains(Exe);
                GravarVersaoInstalada(r.Versao);
            }
            catch (Exception ex)
            {
                r.Mensagem = ex is Falha ? ex.Message : "não consegui trocar os arquivos (" + ex.Message + ")";
            }
            ApagarArquivoSemErro(Pendente);
            if (r.Versao != null) ApagarSemErro(Path.Combine(Pasta, r.Versao));
            return r;
        }

        static void ApagarArquivoSemErro(string p)
        {
            try { if (File.Exists(p)) File.Delete(p); } catch (Exception) { }
        }

        // ------------------------------------------------------------ download

        static HttpWebResponse Resposta(HttpWebRequest req)
        {
            try { return (HttpWebResponse)req.GetResponse(); }
            catch (WebException ex) when (ex.Response is HttpWebResponse h) { return h; }
        }

        static void Baixar(string url, string destino, long limite, Action<long> avancou)
        {
            var u = new Uri(url);
            for (int salto = 0; salto < 6; salto++)
            {
                if (!Permitido(u)) throw new Falha("download redirecionado para fora do GitHub (" + u.Host + ")");
                var req = (HttpWebRequest)WebRequest.Create(u);
                req.Method = "GET";
                req.AllowAutoRedirect = false;
                req.UserAgent = "ConfiguradorYakuza";
                req.KeepAlive = false;
                req.Timeout = 20000;
                req.ReadWriteTimeout = 30000;
                req.CachePolicy = new RequestCachePolicy(RequestCacheLevel.NoCacheNoStore);
                using (var r = Resposta(req))
                {
                    int codigo = (int)r.StatusCode;
                    if (codigo >= 300 && codigo < 400)
                    {
                        string loc = r.Headers["Location"];
                        if (string.IsNullOrEmpty(loc)) throw new Falha("redirecionamento sem destino");
                        u = new Uri(u, loc);
                        continue;
                    }
                    if (codigo != 200) throw new Falha($"o GitHub respondeu {codigo} para {Path.GetFileName(destino)}");
                    if (r.ContentLength > limite) throw new Falha($"{Path.GetFileName(destino)} grande demais");
                    string parcial = destino + ".parcial";
                    long n = 0;
                    using (var s = r.GetResponseStream())
                    using (var f = new FileStream(parcial, FileMode.Create, FileAccess.Write, FileShare.None))
                    {
                        var buf = new byte[1 << 16];
                        int lidos;
                        while ((lidos = s.Read(buf, 0, buf.Length)) > 0)
                        {
                            n += lidos;
                            if (n > limite) throw new Falha($"{Path.GetFileName(destino)} grande demais");
                            f.Write(buf, 0, lidos);
                            avancou?.Invoke(lidos);
                        }
                    }
                    if (r.ContentLength >= 0 && n != r.ContentLength)  // conexão caiu: falha comum, nunca "conferência"
                    {
                        ApagarArquivoSemErro(parcial);
                        throw new Falha($"o download de {Path.GetFileName(destino)} não terminou (conexão interrompida)");
                    }
                    if (File.Exists(destino)) File.Delete(destino);
                    File.Move(parcial, destino);
                    return;
                }
            }
            throw new Falha("redirecionamentos demais");
        }

        // ------------------------------------------------------------ troca com journal

        /// <summary>Caminho relativo do programa sem saída da pasta: nada absoluto, sem unidade, sem "." nem "..".</summary>
        static bool RelSeguro(string rel)
        {
            if (string.IsNullOrEmpty(rel) || rel.IndexOf(':') >= 0 || rel.StartsWith("/") || rel.StartsWith("\\")) return false;
            return rel.Split('/', '\\').All(x => x.Length > 0 && x != "." && x != "..");
        }

        static bool DentroDe(string caminho, string pasta)
        {
            try
            {
                string c = Path.GetFullPath(caminho).TrimEnd('\\') + "\\", p = Path.GetFullPath(pasta).TrimEnd('\\') + "\\";
                return c.StartsWith(p, StringComparison.OrdinalIgnoreCase) && c.Length > p.Length;
            }
            catch (Exception) { return false; }
        }

        static string NoPrograma(string rel)
        {
            if (!RelSeguro(rel)) throw new Falha("caminho fora da pasta do programa");
            return Path.Combine(Motor.Raiz, rel.Replace('/', '\\'));
        }
        static string Guardado(string rel) => rel == Exe ? NoPrograma(rel) + ".old" : Path.Combine(Anterior, rel.Replace('/', '\\'));

        static void GravarJournal(Dictionary<string, object> j)
        {
            Directory.CreateDirectory(Pasta);
            string tmp = Journal + ".tmp";
            File.WriteAllText(tmp, Motor.Json(j));
            if (File.Exists(Journal)) File.Replace(tmp, Journal, null); else File.Move(tmp, Journal);
        }

        /// <summary>Move os atuais para "anterior" (o .exe vira .old) e os novos para o lugar, com o .exe por último.</summary>
        static void Trocar(string versao, string preparo, List<string> trocar, List<string> remover)
        {
            if (Directory.Exists(Anterior)) Directory.Delete(Anterior, true);
            // sobras de uma troca anterior: um .old antigo faria o Reverter achar que o .exe já foi trocado.
            // Se não der para apagar (antivírus segurando), a exceção sai antes do journal e nada é tocado.
            foreach (var sobra in new[] { ".old", ".descartado" })
                if (File.Exists(NoPrograma(Exe) + sobra)) File.Delete(NoPrograma(Exe) + sobra);
            var ordem = trocar.Where(x => x != Exe).Select(x => (rel: x, novo: true))
                              .Concat(remover.Where(x => x != Exe).Select(x => (rel: x, novo: false))).ToList();
            if (trocar.Contains(Exe)) ordem.Add((Exe, true));
            var itens = ordem.Select(x => new Dictionary<string, object>
            {
                { "rel", x.rel }, { "novo", x.novo }, { "tinha", File.Exists(NoPrograma(x.rel)) }
            }).ToList();
            GravarJournal(new Dictionary<string, object> { { "estado", "trocando" }, { "versao", versao }, { "preparo", preparo }, { "itens", itens } });
            try
            {
                foreach (var (rel, novo) in ordem)
                {
                    string atual = NoPrograma(rel), velho = Guardado(rel);
                    if (File.Exists(atual))
                    {
                        Directory.CreateDirectory(Path.GetDirectoryName(velho));
                        if (File.Exists(velho)) File.Delete(velho);
                        File.Move(atual, velho);
                    }
                    if (novo)
                    {
                        Directory.CreateDirectory(Path.GetDirectoryName(atual));
                        File.Move(Path.Combine(preparo, rel.Replace('/', '\\')), atual);
                    }
                }
                GravarJournal(new Dictionary<string, object> { { "estado", "concluido" }, { "versao", versao } });
            }
            catch (Exception)
            {
                Reverter();
                throw;
            }
        }

        /// <summary>Volta cada arquivo já trocado ao que era. Devolve true se o .exe em uso precisou ser trocado de volta.</summary>
        static bool Reverter()
        {
            var j = LerJournal();
            bool exe = false;
            if (j == null || !(j.TryGetValue("itens", out var o) && o is System.Collections.ArrayList lista)) return false;
            string preparo = j.TryGetValue("preparo", out var pp) ? pp as string : null;
            if (preparo != null && !DentroDe(preparo, Pasta)) preparo = null;
            foreach (var it in lista.OfType<Dictionary<string, object>>().Reverse())
            {
                string rel = it.TryGetValue("rel", out var ro) ? ro as string : null;
                if (!RelSeguro(rel)) continue;  // diário alterado: nada fora da pasta do programa é tocado
                bool novo = (bool)it["novo"], tinha = (bool)it["tinha"];
                string atual = NoPrograma(rel), velho = Guardado(rel);
                bool feito = tinha ? File.Exists(velho)
                                   : novo && preparo != null && !File.Exists(Path.Combine(preparo, rel.Replace('/', '\\')));
                if (!feito) continue;
                if (novo && File.Exists(atual))
                {
                    if (rel == Exe) { string d = atual + ".descartado"; if (File.Exists(d)) File.Delete(d); File.Move(atual, d); exe = true; }
                    else File.Delete(atual);
                }
                if (tinha && File.Exists(velho)) File.Move(velho, atual);
            }
            File.Delete(Journal);
            ApagarSemErro(Anterior);
            return exe;
        }

        static Dictionary<string, object> LerJournal()
        {
            try { return new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(Journal)); }
            catch (Exception) { return null; }
        }

        /// <summary>Na abertura: termina ou desfaz uma troca interrompida e apaga as sobras. Devolve uma mensagem para o
        /// jogador quando houve algo a contar, ou null.</summary>
        public static string Recuperar()
        {
            string msg = null;
            try
            {
                var j = File.Exists(Journal) ? LerJournal() : null;
                if (j != null && j.TryGetValue("estado", out var e) && (e as string) == "trocando")
                {
                    bool exe = Reverter();
                    msg = "Uma atualização foi interrompida e o programa voltou à versão anterior."
                        + (exe ? " Feche e abra o Configurador de novo." : "");
                }
                else if (j != null)
                {
                    File.Delete(Journal);
                }
                if (!File.Exists(Journal))
                {
                    // sobras: tudo menos a atualização já preparada (que espera esta abertura)
                    string pendente = VersaoPendente();
                    if (Directory.Exists(Pasta))
                        foreach (var d in Directory.GetDirectories(Pasta))
                            if (pendente == null || !string.Equals(Path.GetFileName(d), pendente, StringComparison.OrdinalIgnoreCase))
                                ApagarSemErro(d);
                    if (pendente == null) ApagarSemErro(Pasta);
                    foreach (var sobra in new[] { ".old", ".descartado" })
                        try { if (File.Exists(NoPrograma(Exe) + sobra)) File.Delete(NoPrograma(Exe) + sobra); } catch (Exception) { }
                }
            }
            catch (Exception) { }
            return msg;
        }

        static void ApagarSemErro(string pasta)
        {
            try { if (Directory.Exists(pasta)) Directory.Delete(pasta, true); } catch (Exception) { }
        }

        /// <summary>"Aplicativos instalados" do Windows mostra a versão nova.</summary>
        static void GravarVersaoInstalada(string versao)
        {
            try
            {
                using (var k = Registry.CurrentUser.OpenSubKey(ChaveDesinstalar, true))
                    k?.SetValue("DisplayVersion", versao);  // mesmo formato do Inno (AppVersion)
            }
            catch (Exception) { }
        }

        /// <summary>Abre o Configurador de novo (já atualizado) e fecha este.</summary>
        public static void Reiniciar()
        {
            App.LiberarInstancia();
            Process.Start(new ProcessStartInfo(NoPrograma(Exe), "--apos " + Process.GetCurrentProcess().Id)
            {
                UseShellExecute = false, WorkingDirectory = Motor.Raiz
            });
            System.Windows.Application.Current.Shutdown();
        }

        /// <summary>O Configurador reaberto espera o anterior terminar antes de trocar arquivos.</summary>
        public static void EsperarAnterior(int pid)
        {
            try
            {
                using (var p = Process.GetProcessById(pid))
                    if (p.ProcessName.StartsWith("ConfiguradorYakuza", StringComparison.OrdinalIgnoreCase)) p.WaitForExit(15000);
            }
            catch (Exception) { }  // já terminou
        }
    }
}
