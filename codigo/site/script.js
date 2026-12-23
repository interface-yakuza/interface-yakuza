// Só uma melhoria: sem este script, o cupom continua visível e selecionável.
(function () {
  "use strict";

  function copiarTexto(texto) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(texto);
    }
    var campo = document.createElement("textarea");
    campo.value = texto;
    campo.setAttribute("readonly", "");
    campo.style.position = "fixed";
    campo.style.opacity = "0";
    document.body.appendChild(campo);
    campo.select();
    var ok = document.execCommand("copy");
    campo.remove();
    return ok ? Promise.resolve() : Promise.reject(new Error("cópia recusada"));
  }

  document.querySelectorAll("[data-copiar]").forEach(function (botao) {
    var original = botao.textContent;
    var espera;
    botao.hidden = false;
    botao.addEventListener("click", function () {
      copiarTexto(botao.dataset.copiar).then(function () {
        botao.textContent = "Copiado!";
        botao.classList.add("copiado");
      }, function () {
        botao.textContent = "Selecione o código";
      }).finally(function () {
        clearTimeout(espera);
        espera = setTimeout(function () {
          botao.textContent = original;
          botao.classList.remove("copiado");
        }, 2000);
      });
    });
  });
})();

// "O que vem na interface" e "Como instalar": com o instalador, os caminhos viram abas. Sem este script, aparecem um
// depois do outro, cada um com o seu título.
(function () {
  "use strict";
  var grupos = [];

  document.querySelectorAll("[data-abas]").forEach(function (caixa) {
    var paineis = Array.prototype.slice.call(caixa.querySelectorAll(":scope > .caminho"));
    if (paineis.length < 2) return;
    var lista = document.createElement("div");
    lista.className = "caminhos-abas";
    lista.setAttribute("role", "tablist");
    if (caixa.dataset.abas) lista.setAttribute("aria-label", caixa.dataset.abas);
    var botoes = paineis.map(function (painel) {
      var botao = document.createElement("button");
      botao.type = "button";
      botao.id = "aba-" + painel.id;
      botao.textContent = painel.dataset.rotulo;
      botao.setAttribute("role", "tab");
      botao.setAttribute("aria-controls", painel.id);
      painel.setAttribute("role", "tabpanel");
      painel.setAttribute("aria-labelledby", botao.id);
      lista.appendChild(botao);
      return botao;
    });

    function abrir(indice, focar) {
      paineis.forEach(function (painel, i) {
        var ativo = i === indice;
        painel.hidden = !ativo;
        botoes[i].setAttribute("aria-selected", ativo ? "true" : "false");
        botoes[i].tabIndex = ativo ? 0 : -1;
      });
      if (focar) botoes[indice].focus();
    }

    botoes.forEach(function (botao, i) {
      botao.addEventListener("click", function () { abrir(i); });
      botao.addEventListener("keydown", function (e) {
        var passo = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (passo) {
          e.preventDefault();
          abrir((i + passo + botoes.length) % botoes.length, true);
        }
      });
    });

    caixa.classList.add("com-abas");
    caixa.insertBefore(lista, paineis[0]);
    abrir(0);
    grupos.push({ paineis: paineis, lista: lista, abrir: abrir });
  });

  // Um link para uma aba (ex.: "Ou use os arquivos avulsos" no topo) ou para algo dentro dela (#skins) abre a aba e
  // rola até o alvo.
  function pelo_endereco() {
    var alvo = location.hash ? document.getElementById(location.hash.slice(1)) : null;
    if (!alvo) return;
    grupos.forEach(function (g) {
      for (var i = 0; i < g.paineis.length; i++) {
        if (g.paineis[i].contains(alvo)) {
          g.abrir(i);
          (alvo === g.paineis[i] ? g.lista : alvo).scrollIntoView();
          return;
        }
      }
    });
  }

  pelo_endereco();
  window.addEventListener("hashchange", pelo_endereco);
})();
