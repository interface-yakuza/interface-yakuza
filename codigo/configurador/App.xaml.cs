using System;
using System.Linq;
using System.Threading;
using System.Windows;

namespace ConfiguradorYakuza
{
    public partial class App : Application
    {
        static Mutex unico;

        protected override void OnStartup(StartupEventArgs e)
        {
            base.OnStartup(e);
            DispatcherUnhandledException += (s, a) =>
            {
                MessageBox.Show("Erro inesperado: " + a.Exception.Message, "Configurador Yakuza", MessageBoxButton.OK,
                                MessageBoxImage.Error);
                a.Handled = true;
            };
            // Chamado pelo desinstalador: desfaz em todas as pastas de jogo. Código 0 = tudo certo.
            if (e.Args.Contains("--desfazer-tudo"))
            {
                ShutdownMode = ShutdownMode.OnExplicitShutdown;
                DesfazerTudo();
                return;
            }
            int i = Array.IndexOf(e.Args, "--imagens");   // só para conferir o visual: grava as telas em PNG e sai
            string imagens = i >= 0 && i + 1 < e.Args.Length ? e.Args[i + 1] : null;
#if TESTE
            int c = Array.IndexOf(e.Args, "--consulta");   // --consulta VERSAO SAIDA
            if (c >= 0)
            {
                ShutdownMode = ShutdownMode.OnExplicitShutdown;
                Consulta(e.Args[c + 1], e.Args[c + 2]);
                return;
            }
            int u = Array.IndexOf(e.Args, "--atualizar");  // --atualizar VERSAO SAIDA (sem janela; testes)
            if (u >= 0)
            {
                ShutdownMode = ShutdownMode.OnExplicitShutdown;
                AtualizarTeste(e.Args[u + 1], e.Args[u + 2]);
                return;
            }
            int t = Array.IndexOf(e.Args, "--tesouro");    // --tesouro LISTA.json PASTA_TILES SAIDA.json
            if (t >= 0)
            {
                ShutdownMode = ShutdownMode.OnExplicitShutdown;
                Shutdown(TesouroLote(e.Args[t + 1], e.Args[t + 2], e.Args[t + 3]));
                return;
            }
            int ab = Array.IndexOf(e.Args, "--abas");  // --abas SAIDA [--com-extensao]: mede a barra de abas (testes)
            if (ab >= 0)
            {
                var j = new JanelaPrincipal(null) { WindowStartupLocation = WindowStartupLocation.Manual, Left = -4000, Top = 0,
                                                    ShowInTaskbar = false, ShowActivated = false };
                MainWindow = j;
                j.Show();
                _ = j.MedirAbas(e.Args[ab + 1], e.Args.Contains("--com-extensao"));
                return;
            }
            int av = Array.IndexOf(e.Args, "--avisos");  // --avisos PASTA: avisos e rodapé em cada situação, com imagens (testes)
            if (av >= 0)
            {
                MainWindow = new JanelaPrincipal(e.Args[av + 1], true);
                MainWindow.Show();
                return;
            }
            int l = Array.IndexOf(e.Args, "--relatorio");  // --relatorio SAIDA [--caixa sim|nao]
            if (l >= 0)
            {
                int x = Array.IndexOf(e.Args, "--caixa");
                var j = new JanelaPrincipal(null) { WindowStartupLocation = WindowStartupLocation.Manual, Left = -4000, Top = 0,
                                                    ShowInTaskbar = false, ShowActivated = false };
                MainWindow = j;
                j.Show();
                _ = j.Relatorio(e.Args[l + 1], x >= 0 ? e.Args[x + 1] : null);
                return;
            }
#endif
            unico = new Mutex(true, "YakuzaInterfaceConfigurador", out bool novo);
            if (!novo && imagens == null)
            {
                MessageBox.Show("O Configurador Yakuza já está aberto.", "Configurador Yakuza", MessageBoxButton.OK,
                                MessageBoxImage.Information);
                Shutdown();
                return;
            }
            ResultadoAtualizacao atualizada = null;
            if (imagens == null)
            {
                int a = Array.IndexOf(e.Args, "--apos");  // reaberto pelo próprio Configurador: espera o anterior fechar
                if (a >= 0 && a + 1 < e.Args.Length && int.TryParse(e.Args[a + 1], out int pid)) Atualizador.EsperarAnterior(pid);
                string recuperado = Atualizador.Recuperar();  // troca interrompida ou sobras
                if (recuperado != null)
                    MessageBox.Show(recuperado, "Configurador Yakuza", MessageBoxButton.OK, MessageBoxImage.Information);
                atualizada = Atualizador.AplicarPendente();  // atualização preparada: troca agora, com nada em uso
                if (atualizada != null && atualizada.Ok && atualizada.ExeMudou)
                {
                    Atualizador.Reiniciar();  // este processo ainda é o .exe antigo
                    return;
                }
            }
            MainWindow = new JanelaPrincipal(imagens) { Atualizada = atualizada };
            MainWindow.Show();
        }

        /// <summary>Solta a trava de instância única, para o Configurador atualizado poder abrir antes deste fechar.</summary>
        public static void LiberarInstancia()
        {
            try { unico?.ReleaseMutex(); } catch (Exception) { }
            unico?.Dispose();
            unico = null;
        }

#if TESTE
        /// <summary>Busca de vários prints de uma vez (testes): LISTA = [{"imagem": ARQ, "dica": 1.12|null}, ...].</summary>
        static int TesouroLote(string lista, string tiles, string saida)
        {
            var js = new System.Web.Script.Serialization.JavaScriptSerializer { MaxJsonLength = 1 << 26 };
            var itens = js.Deserialize<System.Collections.Generic.List<System.Collections.Generic.Dictionary<string, object>>>(
                System.IO.File.ReadAllText(lista));
            var r = System.Diagnostics.Stopwatch.StartNew();
            var mapa = new TesouroBusca.Mapa(tiles);
            long msMapa = r.ElapsedMilliseconds;
            var saidas = new System.Collections.Generic.List<object>();
            foreach (var it in itens)
            {
                var d = new System.Collections.Generic.Dictionary<string, object> { { "imagem", it["imagem"] } };
                try
                {
                    var img = TesouroUi.CarregarArquivo((string)it["imagem"]);
                    double? dica = it.TryGetValue("dica", out var dv) && dv != null ? Convert.ToDouble(dv) : (double?)null;
                    // como a aba: a tela inteira vai para a janela de recorte, aqui com a pré-seleção aceita como veio
                    bool inteira = TesouroBusca.EhTelaInteira(img, out var janela);
                    d["tela_inteira"] = inteira;
                    if (janela != null) d["janela"] = new[] { janela.Value.x0, janela.Value.y0, janela.Value.x1, janela.Value.y1 };
                    if (inteira && janela != null)
                        img = img.Recorte(janela.Value.x0, janela.Value.y0, janela.Value.x1, janela.Value.y1);
                    var res = TesouroBusca.Buscar(mapa, img, dica);
                    d["achou"] = res.Achou; d["confiavel"] = res.Confiavel; d["x_reconhecido"] = res.XReconhecido;
                    d["x"] = res.X; d["y"] = res.Y; d["pico"] = res.Pico; d["segundo"] = res.Segundo;
                    d["escala"] = res.Melhor?.Escala ?? 0; d["motivo"] = res.Motivo; d["ms"] = res.Ms; d["pixels_x"] = res.PixelsX;
                    d["candidatos"] = res.Candidatos.Select(c => new double[] { c.CentroX, c.CentroY, c.Pico, c.Escala }).ToList();
                }
                catch (Exception ex) { d["erro"] = ex.Message; }
                saidas.Add(d);
            }
            System.IO.File.WriteAllText(saida, js.Serialize(new System.Collections.Generic.Dictionary<string, object>
            {
                { "ms_mapa", msMapa }, { "resultados", saidas }
            }));
            return 0;
        }

        async void AtualizarTeste(string versao, string saida)
        {
            string recuperado = Atualizador.Recuperar();
            var etapas = new System.Collections.Generic.List<string>();
            // YAKUZA_SO_APLICAR: só aplica a troca já pendente (testes do pendente.json), sem preparar de novo
            var r = Environment.GetEnvironmentVariable("YAKUZA_SO_APLICAR") != null ? new ResultadoAtualizacao { Ok = true }
                  : await Atualizador.Preparar(versao, t => { if (!etapas.Contains(t) && !t.Contains("%")) etapas.Add(t); });
            var pendente = Atualizador.VersaoPendente();
            var aplicada = r.Ok && Environment.GetEnvironmentVariable("YAKUZA_SO_PREPARAR") == null ? Atualizador.AplicarPendente() : null;
            System.IO.File.WriteAllText(saida, Motor.Json(new System.Collections.Generic.Dictionary<string, object>
            {
                { "ok", r.Ok }, { "versao", r.Versao }, { "mensagem", r.Mensagem }, { "codigo", r.Codigo }, { "pendente", pendente },
                { "aplicada", aplicada?.Ok }, { "exe", aplicada?.ExeMudou }, { "mensagem_troca", aplicada?.Mensagem },
                { "recuperado", recuperado }, { "etapas", etapas }
            }));
            Shutdown();
        }

        async void Consulta(string versao, string saida)
        {
            var r = System.Diagnostics.Stopwatch.StartNew();
            var v = await Versoes.Consultar(versao);
            System.IO.File.WriteAllText(saida, Motor.Json(new System.Collections.Generic.Dictionary<string, object>
            {
                { "versao", v?.Versao }, { "novidades", v?.Novidades }, { "ms", r.ElapsedMilliseconds },
                { "automatica", v?.AutomaticaPermitida }
            }));
            Shutdown();
        }
#endif

        async void DesfazerTudo()
        {
            int codigo = 0;
            foreach (var jogo in Jogo.Configurados())
            {
                var r = await Motor.Rodar("desfazer", jogo, null, false, null, true);
                if (r.Ok) continue;
                codigo = 1;
                MessageBox.Show(jogo + "\n\n" + r.Mensagem, "Configurador Yakuza", MessageBoxButton.OK,
                                MessageBoxImage.Warning);
            }
            Shutdown(codigo);
        }
    }
}
