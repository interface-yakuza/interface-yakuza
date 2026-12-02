using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ConfiguradorYakuza
{
    /// <summary>Resultado do motor: a última linha JSON que ele escreveu.</summary>
    public class Resultado
    {
        public Dictionary<string, object> Dados = new Dictionary<string, object>();
        public bool Ok => Verdadeiro("ok");
        public string Codigo => Texto("codigo");
        public string Mensagem => Texto("mensagem");
        public string Texto(string k) => Dados.TryGetValue(k, out var v) && v != null ? v.ToString() : "";
        public List<string> Lista(string k) =>
            Dados.TryGetValue(k, out var v) && v is IEnumerable e && !(v is string)
                ? e.Cast<object>().Select(x => x.ToString()).ToList() : new List<string>();
        public Dictionary<string, object> Obj(string k) =>
            Dados.TryGetValue(k, out var v) ? v as Dictionary<string, object> : null;
        public bool Verdadeiro(string k) => Dados.TryGetValue(k, out var v) && v is bool b && b;

        public static Resultado Erro(string codigo, string mensagem) => new Resultado
        {
            Dados = new Dictionary<string, object> { { "ok", false }, { "codigo", codigo }, { "mensagem", mensagem } }
        };
    }

    /// <summary>Executa o motor (Python embutido) e lê o progresso e o resultado em JSON.</summary>
    public static class Motor
    {
        public static readonly string Raiz = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        static readonly string Python = Path.Combine(Raiz, "python", "python.exe");
        static readonly string Script = Path.Combine(Raiz, "motor", "motor.py");
        public static readonly string Estado = Environment.GetEnvironmentVariable("YAKUZA_ESTADO") ?? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "YakuzaInterface");

        public static string Json(object o) => new JavaScriptSerializer().Serialize(o);

        static string Aspas(string s)
        {
            // regras do CommandLineToArgvW
            var r = new StringBuilder("\"");
            int barras = 0;
            foreach (char c in s)
            {
                if (c == '\\') { barras++; continue; }
                r.Append('\\', c == '"' ? barras * 2 + 1 : barras);
                barras = 0;
                r.Append(c);
            }
            return r.Append('\\', barras * 2).Append('"').ToString();
        }

        static string Argumentos(string comando, string jogo, string opcoes, bool aceitar, string saida, string[] extras)
        {
            var a = new List<string> { Script, comando, "--conteudo", Path.Combine(Raiz, "conteudo"), "--estado", Estado };
            if (extras != null) a.AddRange(extras);
            if (jogo != null) a.AddRange(new[] { "--jogo", jogo });
            if (opcoes != null) a.AddRange(new[] { "--opcoes", opcoes });
            if (aceitar) a.Add("--aceitar");
            if (saida != null) a.AddRange(new[] { "--saida", saida });
            return string.Join(" ", a.Select(Aspas));
        }

        static Resultado Interpretar(string linha, Action<Dictionary<string, object>> progresso)
        {
            try
            {
                var d = new JavaScriptSerializer { MaxJsonLength = 1 << 26 }.Deserialize<Dictionary<string, object>>(linha);
                if (d == null || !d.ContainsKey("tipo")) return null;
                if ((string)d["tipo"] == "progresso") { progresso?.Invoke(d); return null; }
                return new Resultado { Dados = d };
            }
            catch (Exception) { return null; }
        }

        /// <param name="elevar">se faltar permissão, pede autorização de administrador e repete</param>
        /// <param name="extras">argumentos a mais do comando (ex.: "--pasta", "31")</param>
        public static async Task<Resultado> Rodar(string comando, string jogo, string opcoes, bool aceitar,
                                                  Action<Dictionary<string, object>> progresso, bool elevar,
                                                  params string[] extras)
        {
            if (!File.Exists(Python) || !File.Exists(Script))
                return Resultado.Erro("conteudo_ausente", "Os arquivos do instalador não foram encontrados. Instale de novo.");
            var r = await Task.Run(() => Executar(comando, jogo, opcoes, aceitar, progresso, extras));
            if (elevar && r.Codigo == "sem_permissao")
                r = await Task.Run(() => ExecutarElevado(comando, jogo, opcoes, aceitar, progresso, extras));
            return r;
        }

        static Resultado Executar(string comando, string jogo, string opcoes, bool aceitar,
                                  Action<Dictionary<string, object>> progresso, string[] extras)
        {
            try
            {
                var psi = new ProcessStartInfo(Python, Argumentos(comando, jogo, opcoes, aceitar, null, extras))
                {
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
                    RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8,
                    StandardErrorEncoding = Encoding.UTF8, WorkingDirectory = Raiz
                };
                Resultado res = null;
                using (var p = Process.Start(psi))
                {
                    var erro = p.StandardError.ReadToEndAsync();
                    string linha;
                    while ((linha = p.StandardOutput.ReadLine()) != null)
                        res = Interpretar(linha, progresso) ?? res;
                    p.WaitForExit();
                    return res ?? Resultado.Erro("inesperado", "O motor parou sem resposta. " + erro.Result.Trim());
                }
            }
            catch (Exception ex)
            {
                return Resultado.Erro("inesperado", "Não consegui iniciar o motor: " + ex.Message);
            }
        }

        static Resultado ExecutarElevado(string comando, string jogo, string opcoes, bool aceitar,
                                         Action<Dictionary<string, object>> progresso, string[] extras)
        {
            string saida = Path.Combine(Path.GetTempPath(), "yakuza_" + Guid.NewGuid().ToString("N") + ".jsonl");
            try
            {
                File.WriteAllText(saida, "");
                var psi = new ProcessStartInfo(Python, Argumentos(comando, jogo, opcoes, aceitar, saida, extras))
                {
                    UseShellExecute = true, Verb = "runas", WindowStyle = ProcessWindowStyle.Hidden, WorkingDirectory = Raiz
                };
                Resultado res = null;
                using (var p = Process.Start(psi))
                using (var fs = new FileStream(saida, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    var pendente = new MemoryStream();
                    var buf = new byte[8192];
                    bool fim;
                    do
                    {
                        fim = p.WaitForExit(150);
                        int n;
                        while ((n = fs.Read(buf, 0, buf.Length)) > 0)
                            for (int i = 0; i < n; i++)
                            {
                                if (buf[i] != (byte)'\n') { pendente.WriteByte(buf[i]); continue; }
                                res = Interpretar(Encoding.UTF8.GetString(pendente.ToArray()), progresso) ?? res;
                                pendente.SetLength(0);
                            }
                    } while (!fim);
                }
                return res ?? Resultado.Erro("inesperado", "O motor parou sem resposta.");
            }
            catch (Win32Exception ex) when (ex.NativeErrorCode == 1223)
            {
                return Resultado.Erro("permissao_recusada", "A autorização de administrador foi recusada. Nada foi alterado.");
            }
            catch (Exception ex)
            {
                return Resultado.Erro("inesperado", "Não consegui iniciar o motor como administrador: " + ex.Message);
            }
            finally
            {
                try { File.Delete(saida); } catch (Exception) { }
            }
        }
    }
}
