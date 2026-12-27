#if TESTE
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace ConfiguradorYakuza
{
    /// <summary>Só na compilação de teste (--avisos PASTA): põe o painel em cada situação, com dados de exemplo e fora da tela,
    /// grava o que aparece em avisos.json e as imagens. Os cliques são registrados em vez de executados.</summary>
    public partial class JanelaPrincipal
    {
        readonly List<string> acoes;
        readonly List<object> estados = new List<object>();

        public JanelaPrincipal(string pasta, bool avisos) : this(pasta, new List<string>()) { }

        static bool Visivel(FrameworkElement e) => e.IsVisible && e.ActualWidth > 0;

        static string Rotulo(Button b) => Visivel(b) ? b.Content as string : null;

        async Task Quieto() => await Dispatcher.InvokeAsync(() => { }, System.Windows.Threading.DispatcherPriority.ApplicationIdle);

        void Clicar(Button b)
        {
            if (Visivel(b)) b.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent, b));
        }

        /// <summary>Textos das opções (RadioButton e CheckBox) que passam da largura da própria opção.</summary>
        string[] TextosCortados() => FindVisualChildren<ToggleButton>(PagPainel).Where(b => (b is RadioButton || b is CheckBox) && Visivel(b))
            .SelectMany(b => FindVisualChildren<TextBlock>(b).Where(t => Visivel(t) && Cortado(t, b))).Select(t => t.Text).ToArray();

        /// <summary>O texto sai da opção, ou alguma parte entre os dois (o recuo da borda conta) o recorta.</summary>
        static bool Cortado(TextBlock t, FrameworkElement opcao)
        {
            if (t.TransformToAncestor(opcao).TransformBounds(new Rect(t.RenderSize)).Right > opcao.ActualWidth + 0.5) return true;
            for (DependencyObject x = t; x != null && x != opcao; x = VisualTreeHelper.GetParent(x))
                if (x is FrameworkElement f && LayoutInformation.GetLayoutClip(f) != null) return true;
            return false;
        }

        async Task Estado(string nome, params int[] escalas)
        {
            await Quieto();
            acoes.Clear();
            var bs = FindVisualChildren<Button>(PnlAvisoJogo).Where(Visivel).ToList();
            var faixa = Rotulo(BtnVersaoNova);
            if (faixa != null) Clicar(BtnVersaoNova);
            foreach (var b in bs) Clicar(b);
            var rodape = new[] { BtnOutraPasta, BtnReparar, BtnDesfazer, BtnFecharPainel }.Where(Visivel).ToList();
            var area = new Rect(0, 0, Raiz.ActualWidth, Raiz.ActualHeight);
            var caixas = rodape.Select(b => b.TransformToAncestor(Raiz).TransformBounds(new Rect(b.RenderSize))).ToList();
            estados.Add(new Dictionary<string, object> {
                { "nome", nome }, { "faixa", Visivel(BrdVersao) ? TxtVersaoNova.Text : null }, { "faixa_botao", faixa },
                { "faixa_notas", Visivel(BrdVersao) ? PnlNovidades.Children.OfType<TextBlock>().Select(t => t.Text).ToArray() : new string[0] },
                { "avisos", PnlAvisoJogo.Children.OfType<Border>().Select(b => FindVisualChildren<TextBlock>(b).First().Text).ToArray() },
                { "avisos_botoes", bs.Select(b => b.Content as string).ToArray() },
                { "outros_avisos", PnlAvisos.Children.Count }, { "acoes", acoes.ToArray() },
                { "reparar", Rotulo(BtnReparar) }, { "desfazer", Rotulo(BtnDesfazer) }, { "reaplicar", Rotulo(BtnReaplicar) },
                { "cortados", TextosCortados() }, { "barra", Visivel(BrdMudancas) }, { "passos", Visivel(PnlRodapeInst) },
                { "rodape_inteiro", caixas.All(c => area.Contains(c)) && !caixas.Any(c => caixas.Any(o => o != c && Rect.Intersect(o, c) is Rect i
                                    && !i.IsEmpty && i.Width > 0.5 && i.Height > 0.5)) } });
            foreach (int esc in escalas)
            {
                double f = esc / 100.0;
                var b = new RenderTargetBitmap((int)(Raiz.ActualWidth * f), (int)(Raiz.ActualHeight * f), 96 * f, 96 * f, PixelFormats.Pbgra32);
                b.Render(Raiz);
                var enc = new PngBitmapEncoder();
                enc.Frames.Add(BitmapFrame.Create(b));
                using (var a = File.Create(Path.Combine(imagens, $"{nome}_{esc}.png"))) enc.Save(a);
            }
        }

        void Situacao(string versao, bool desatualizado, bool programaAtualizado, params (string chave, object valor)[] mais)
        {
            situacao.Dados["versao"] = versao;
            situacao.Dados["desatualizado"] = desatualizado;
            situacao.Dados["instalado"] = true;
            situacao.Dados["launcher"] = true;
            foreach (var k in new[] { "trocados", "tela_mudou" }) situacao.Dados.Remove(k);
            foreach (var (k, v) in mais) situacao.Dados[k] = v;
            Atualizada = programaAtualizado ? new ResultadoAtualizacao { Ok = true, Versao = info.Texto("versao") } : null;
            nova = null;
            estadoAtualizacao = null;
            MostrarPainel(null);
            txtResumoYokebones.Text = "2 salvos neste jogo";
            txtResumoResolucao.Text = "1920 × 1080, em janela, interface em tamanho fixo";
            AbaResumo.IsChecked = true;
        }

        async Task GravarAvisos()
        {
            Directory.CreateDirectory(imagens);
            info = await Motor.Rodar("info", null, null, false, null, false);
            if (!info.Ok) { Application.Current.Shutdown(1); return; }
            string vn = info.Texto("versao"), vi = "v1.0.0";
            TxtVersao.Text = "Versão " + vn;
            jogo = @"C:\The Classic Games\The Classic PW 1.2.6";
            situacao = new Resultado { Dados = new Dictionary<string, object> { { "ok", true } } };
            Situacao(vn, false, false);
            situacao.Dados["opcoes"] = OpcoesEscolhidas();  // todas as opções escritas: sem mudança pendente
            var tudo = new (string, object)[] { ("trocados", new object[] { "gfx.pck" }), ("tela_mudou", true), ("launcher", false) };
            void Mudar(bool sim) { if (sim) ChkTrees.IsChecked = ChkTrees.IsChecked != true; else CarregarOpcoes(salvas); }

            Situacao(vn, false, false); await Estado("em_dia", 100);
            Situacao(vi, true, true); await Estado("recem_atualizado", 100, 125, 150);
            Mudar(true); await Estado("recem_atualizado_pendente", 100);
            Mudar(false); await Estado("recem_atualizado_descartado");
            Situacao(vn, false, true); await Estado("jogo_ja_atualizado");
            Situacao(vi, true, false); await Estado("abertura_seguinte", 100, 125, 150);
            Mudar(true); await Estado("abertura_seguinte_pendente", 100);
            Mudar(false); await Estado("abertura_seguinte_descartado");
            Situacao(vn, true, false); await Estado("mesma_versao");
            Situacao(vn, true, true); await Estado("mesma_versao_faixa");
            Situacao(vi, true, true, ("trocados", new object[] { "interfaces.pck", "gfx.pck" })); await Estado("interface_trocada", 100);
            Situacao(vi, true, true);
            nova = new VersaoNova { Versao = "v99.0.0", Novidades = { "Novidade de exemplo" } };
            MostrarVersao(); await Estado("outra_versao_no_site", 100);
            estadoAtualizacao = "pronta"; MostrarVersao(); await Estado("outra_versao_pronta");
            foreach (var (nome, i) in new[] { ("trocados", 0), ("resolucao", 1), ("launcher", 2) })
            {
                Situacao(vn, false, false, tudo[i]); await Estado("reparo_" + nome);
            }
            Situacao(vn, false, false, tudo); await Estado("reparo_todos", 100, 125, 150);
            Mudar(true); await Estado("reparo_pendente");
            Mudar(false);
            Situacao(vi, true, false, tudo); await Estado("reparo_e_versao", 100);
            Situacao(vi, true, true, tudo); await Estado("reparo_e_faixa");
            Situacao(vn, false, false);
            foreach (var a in new[] { AbaInterface, AbaEfeitos, AbaSkins, AbaResolucao, AbaYokebones, AbaTesouro })
            {
                a.IsChecked = true; await Estado("aba_" + a.Name.Substring(3).ToLowerInvariant());
            }
            AbaInterface.IsChecked = true;
            Mudar(true);
            foreach (var a in new[] { AbaInterface, AbaResolucao }) { a.IsChecked = true; await Estado("pendente_aba_" + a.Name.Substring(3).ToLowerInvariant()); }
            Mudar(false);
            Width = MinWidth; Height = MinHeight;
            Situacao(vi, true, true); await Estado("minima_faixa", 100, 150);
            Situacao(vn, false, false, tudo); await Estado("minima_reparo", 100, 150);
            Situacao(vn, false, false);
            RbAtualizarNao.BringIntoView(); await Estado("minima_atualizacoes", 100);
            foreach (var a in new[] { AbaInterface, AbaEfeitos, AbaSkins, AbaResolucao, AbaYokebones, AbaTesouro })
            {
                a.IsChecked = true; await Estado("minima_aba_" + a.Name.Substring(3).ToLowerInvariant());
            }
            Atualizada = new ResultadoAtualizacao { Ok = true, Versao = vn };
            situacao.Dados["instalado"] = false;
            AbrirPasta(); await Estado("pasta_sem_interface");
            AbrirInstalacao(); await Estado("instalando", 100);
            File.WriteAllText(Path.Combine(imagens, "avisos.json"), Motor.Json(estados));
            Application.Current.Shutdown();
        }
    }
}
#endif
