/* Inicialização do portal Atendas CS: confere a sessão, carrega os dados
   permitidos para o perfil e ajusta o menu (CS ou gestão). */
(function () {
  'use strict';

  function req(metodo, url, corpo) {
    return fetch(url, {
      method: metodo,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-Atendas': '1' },
      body: corpo === undefined ? undefined : JSON.stringify(corpo),
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (r.status === 401) { location.href = '/login.html'; throw new Error(j.erro || 'Sua sessão terminou.'); }
        if (!r.ok) throw new Error(j.erro || 'Não foi possível concluir. Tente de novo.');
        return j;
      });
    });
  }
  window.API = {
    get: function (u) { return req('GET', u); },
    post: function (u, b) { return req('POST', u, b || {}); },
    patch: function (u, b) { return req('PATCH', u, b || {}); },
  };

  var GESTAO_APENAS = ['Visao', 'Diretoria', 'Metas', 'CarteiraGeral', 'Aprovacoes', 'Config', 'Importacao', 'KingPostGestao'];

  function carregarDados() {
    return window.API.get('/api/dados').then(function (d) {
      window.DADOS = d;
      window.__montarD();
      atualizarSino();
    });
  }

  window.__recarregar = function () {
    return carregarDados().then(function () { if (window.__navegar) window.__navegar(); });
  };

  function atualizarSino() {
    if (!window.D || !window.__setBadge) return;
    var P = window.PERFIL || {};
    var n = window.D.alertas(function (f) { return !P.cs || f.cs === P.cs; }).filter(function (a) { return a.grav === 3; }).length;
    window.__setBadge(Math.min(n, 99));
  }

  function ajustarShell(me) {
    var ini = (me.nome || '?').trim().charAt(0).toUpperCase();
    var av = document.getElementById('avatar');
    if (av) { av.textContent = ini; av.setAttribute('aria-label', 'Conta de ' + me.nome); }
    var quem = document.querySelector('#menu-conta .quem');
    if (quem) {
      quem.innerHTML = '';
      var b = document.createElement('b'); b.textContent = me.nome;
      var s = document.createElement('span'); s.textContent = me.perfil === 'gestao' ? 'Gestão de CS, todas as regionais' : 'CS, ' + (me.regional || '');
      quem.appendChild(b); quem.appendChild(s);
    }
    var escopo = document.querySelector('#topo .escopo');
    if (escopo) escopo.textContent = me.perfil === 'gestao' ? 'Gestão' : 'Portal CS';
    var sair = document.querySelector('#menu-conta a[href="#/Login"]');
    if (sair) {
      sair.setAttribute('href', '/login.html');
      sair.addEventListener('click', function (ev) {
        ev.preventDefault(); ev.stopPropagation();
        window.API.post('/api/logout').finally(function () { location.href = '/login.html'; });
      }, true);
    }
    if (me.perfil !== 'gestao') {
      document.querySelectorAll('#menu .grupo').forEach(function (g) {
        var nome = g.querySelector('.grupo-nome');
        if (nome && /GESTÃO|ADMINISTRAÇÃO/.test(nome.textContent)) g.remove();
      });
      document.querySelectorAll('#menu a[data-tela="KingPostGestao"]').forEach(function (a) { a.setAttribute('href', '#/KingPost'); a.setAttribute('data-tela', 'KingPost'); });
      var main = document.querySelector('#menu a[data-tela="Main"] .rotulo');
      if (main) main.textContent = 'Minha carteira';
      GESTAO_APENAS.forEach(function (n) { window.FALLBACK[n] = 'Main'; });
      window.PAGINAS = (window.PAGINAS || []).filter(function (p) { return GESTAO_APENAS.indexOf(p.id) < 0; }).map(function (p) { return p.id === 'Main' ? { id: 'Main', t: 'Minha carteira' } : p; });
      window.TITULOS.Main = 'Minha carteira';
    }
    window.FALLBACK.Login = 'Inicio';
  }

  function iniciar() {
    window.API.get('/api/me').then(function (r) {
      var me = r.usuario;
      window.USUARIO = me;
      window.PERFIL = { cs: me.perfil === 'cs' ? me.cs : null, reg: me.regional, nome: me.nome, perfil: me.perfil };
      return window.API.get('/api/listas').then(function (l) { window.LISTAS = l; return carregarDados(); }).then(function () {
        ajustarShell(me);
        var h = location.hash || '';
        if (me.trocarSenha) location.replace('#/MinhaConta');
        else if (!h || /^#\/?(Login)?$/.test(h)) location.replace('#/Inicio');
        if (window.__aoIniciar) window.__aoIniciar();
        if (me.trocarSenha && window.__toast) window.__toast('Você está com uma senha provisória: troque em Minha conta.');
      });
    }).catch(function (e) {
      var palco = document.getElementById('palco');
      if (palco && location.pathname !== '/login.html') {
        palco.innerHTML = '<p style="padding: 32px; color: #F6A3A9; font-family: Arial, sans-serif">Não foi possível abrir o portal: ' + String(e.message).replace(/</g, '&lt;') + '</p>';
      }
    });
  }
  iniciar();
})();
