using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace ConfiguradorYakuza
{
    /// <summary>Pastas de jogo: as já configuradas e as encontradas no PC.</summary>
    public static class Jogo
    {
        public const string Pasta = "The Classic PW 1.2.6";

        public static bool Parece(string p)
        {
            try
            {
                return !string.IsNullOrEmpty(p) && File.Exists(Path.Combine(p, "ElementClient.exe"))
                       && File.Exists(Path.Combine(p, "surfaces.pck"));
            }
            catch (Exception) { return false; }
        }

        /// <summary>Pastas com a interface instalada por este Configurador (mais recente primeiro).</summary>
        public static List<string> Configurados()
        {
            var r = new List<Tuple<DateTime, string>>();
            string raiz = Path.Combine(Motor.Estado, "jogos");
            if (Directory.Exists(raiz))
                foreach (var d in Directory.GetDirectories(raiz))
                    foreach (var n in new[] { "estado.json", "operacao.json" })
                        try
                        {
                            string arq = Path.Combine(d, n);
                            if (!File.Exists(arq)) continue;
                            var o = new JavaScriptSerializer { MaxJsonLength = 1 << 26 }
                                .Deserialize<Dictionary<string, object>>(File.ReadAllText(arq));
                            string jogo = o.ContainsKey("jogo") ? o["jogo"] as string : null;
                            if (jogo == null && o.ContainsKey("itens"))   // primeira instalação interrompida
                                foreach (Dictionary<string, object> i in (System.Collections.IEnumerable)o["itens"])
                                    if (((string)i["caminho"]).EndsWith(".pck")) jogo = Path.GetDirectoryName((string)i["caminho"]);
                            if (jogo != null) { r.Add(Tuple.Create(File.GetLastWriteTime(arq), jogo)); break; }
                        }
                        catch (Exception) { }
            return r.OrderByDescending(x => x.Item1).Select(x => x.Item2).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
        }

        /// <summary>Instalações encontradas nos lugares comuns (raiz dos discos e pastas usuais).</summary>
        public static List<string> Encontrados()
        {
            var r = new List<string>();
            var bases = new List<string>();
            foreach (var d in DriveInfo.GetDrives())
                try
                {
                    if (d.DriveType != DriveType.Fixed || !d.IsReady) continue;
                    string raiz = d.RootDirectory.FullName;
                    bases.AddRange(new[] { raiz, Path.Combine(raiz, "Games"), Path.Combine(raiz, "Jogos") });
                }
                catch (Exception) { }
            foreach (var f in new[] { Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86,
                                      Environment.SpecialFolder.UserProfile, Environment.SpecialFolder.DesktopDirectory,
                                      Environment.SpecialFolder.MyDocuments })
                bases.Add(Environment.GetFolderPath(f));
            foreach (var b in bases.Distinct(StringComparer.OrdinalIgnoreCase))
                try
                {
                    if (b == "" || !Directory.Exists(b)) continue;
                    if (Parece(Path.Combine(b, Pasta))) r.Add(Path.Combine(b, Pasta));
                    foreach (var d in Directory.GetDirectories(b, "*Classic*"))
                        if (Parece(Path.Combine(d, Pasta))) r.Add(Path.Combine(d, Pasta));
                }
                catch (Exception) { }
            return r.Distinct(StringComparer.OrdinalIgnoreCase).ToList();
        }

        /// <summary>Aceita a pasta do jogo ou a de cima (a do launcher).</summary>
        public static string Normalizar(string p)
        {
            p = (p ?? "").Trim().Trim('"');
            try
            {
                if (p != "" && !Parece(p) && Parece(Path.Combine(p, Pasta))) return Path.Combine(p, Pasta);
            }
            catch (ArgumentException) { }
            return p;
        }
    }
}
