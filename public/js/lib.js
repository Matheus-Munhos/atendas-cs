/* Camada de dados do portal Atendas CS.
   window.__montarD() monta window.D a partir de window.DADOS (vindo de /api/dados).
   É chamada na entrada e sempre que os dados são recarregados depois de salvar algo. */
window.__montarD = function () {
(function () {
  var DD = window.DADOS; var agora = new Date(); var HOJE = new Date(agora.getFullYear(), agora.getMonth(), agora.getDate(), 12);
  var byF = {}; DD.registros.forEach(function (r) { if (!r.f) return; (byF[r.f] = byF[r.f] || []).push(r); });
  Object.keys(byF).forEach(function (k) { byF[k].sort(function (a, b) { return (b.d || '').localeCompare(a.d || ''); }); });
  var FR = {}; DD.franquias.forEach(function (f) { FR[f.f] = f; });
  function dias(d) { return d ? Math.floor((HOJE - new Date(d.slice(0, 10) + 'T12:00:00')) / 86400000) : null; }
  function fmt(d) { return d ? d.slice(8, 10) + '/' + d.slice(5, 7) : '—'; }
  var ABERTO = ['Pendente', 'Escalado', 'Aguardando retorno', 'Não compareceu', 'Reagendar', 'Em andamento'];
  var cache = {};
  function info(f, ref) {
    if (!ref && cache[f]) return cache[f];
    var l = (byF[f] || []).filter(function (r) { return !ref || (r.d || '') <= ref; });
    var base = ref ? new Date(ref + 'T12:00:00') : HOJE;
    var dd = function (d) { return d ? Math.floor((base - new Date(d.slice(0, 10) + 'T12:00:00')) / 86400000) : null; };
    var contato = l.find(function (r) { return ['Sem retorno', 'Não compareceu'].indexOf(r.st) < 0 && r.retorno !== false; });
    var reu = l.find(function (r) { return r.reuniao; });
    var nr = l.find(function (r) { return r.nota != null; });
    var ult = l[0]; var d = contato ? dd(contato.d) : null; var s, motivo = '';
    if (!l.length) { s = 'Sem registro'; motivo = 'Nenhum atendimento nos relatórios'; }
    else if (nr && nr.nota <= 6) { s = 'Risco'; motivo = 'Nota ' + String(nr.nota).replace('.', ',') + ' em ' + fmt(nr.d); }
    else if (d === null) { s = 'Risco'; motivo = 'Só tentativas sem retorno'; }
    else if (d > 45) { s = 'Risco'; motivo = 'Sem contato há ' + d + ' dias'; }
    else if (ult && ult.st === 'Escalado') { s = 'Risco'; motivo = 'Caso escalado em ' + fmt(ult.d); }
    else if (nr && nr.nota < 9) { s = 'Atenção'; motivo = 'Última nota ' + String(nr.nota).replace('.', ','); }
    else if (d > 30) { s = 'Atenção'; motivo = 'Sem contato há ' + d + ' dias'; }
    else if (ult && ABERTO.indexOf(ult.st) >= 0) { s = 'Atenção'; motivo = ult.st; }
    else { s = 'Saudável'; }
    var fr = FR[f] || {};
    var res = { f: f, reg: fr.reg, cs: fr.cs, cidade: fr.cidade, equipe: fr.equipe || [], n: l.length, ultimo: ult, contato: contato, reuniao: reu, nota: nr ? nr.nota : null, notaData: nr ? nr.d : null, saude: s, motivo: motivo, dias: d };
    if (!ref) cache[f] = res;
    return res;
  }
  var COR = { 'Saudável': ['#6FDCCB', 'rgba(14,159,142,0.22)'], 'Atenção': ['#F7B98A', 'rgba(233,134,47,0.22)'], 'Risco': ['#F6A3A9', 'rgba(217,64,74,0.24)'], 'Sem registro': ['#C6D3E6', '#1B2E58'] };
  function alertas(flt) {
    var out = [];
    DD.franquias.filter(flt || function () { return true; }).forEach(function (fr) {
      var i = info(fr.f), l = byF[fr.f] || [];
      if (!l.length) out.push({ tipo: 'Sem nenhum registro', f: fr.f, reg: fr.reg, cs: fr.cs, txt: 'Nenhum atendimento nos relatórios da CS', grav: 2, d: '' });
      else if (i.dias === null) out.push({ tipo: 'Só tentativas sem retorno', f: fr.f, reg: fr.reg, cs: fr.cs, txt: l.length + ' tentativa(s), a última em ' + fmt(l[0].d), grav: 2, d: l[0].d });
      else if (i.dias > 45) out.push({ tipo: 'Sem contato há mais de 45 dias', f: fr.f, reg: fr.reg, cs: fr.cs, txt: 'Último contato em ' + fmt(i.contato.d) + ' (' + i.dias + ' dias)', grav: 2, d: i.contato.d });
      if (i.nota != null && i.nota <= 6) out.push({ tipo: 'Nota baixa', f: fr.f, reg: fr.reg, cs: fr.cs, txt: 'Nota ' + String(i.nota).replace('.', ',') + ' em ' + fmt(i.notaData), grav: 3, d: i.notaData });
      var u = l[0];
      if (u && u.st === 'Escalado') out.push({ tipo: 'Caso escalado', f: fr.f, reg: fr.reg, cs: fr.cs, txt: (u.txt || u.cat || '').slice(0, 140), grav: 3, d: u.d });
      if (u && u.st === 'Não compareceu') out.push({ tipo: 'Não compareceu', f: fr.f, reg: fr.reg, cs: fr.cs, txt: 'Faltou à reunião de ' + fmt(u.d), grav: 1, d: u.d });
      if (u && (u.st === 'Pendente' || u.st === 'Aguardando retorno')) out.push({ tipo: 'Pendência aberta', f: fr.f, reg: fr.reg, cs: fr.cs, txt: (u.txt || u.cat || '').slice(0, 140), grav: 1, d: u.d });
    });
    return out;
  }
  window.D = { DD: DD, FR: FR, byF: byF, dias: dias, fmt: fmt, info: info, COR: COR, alertas: alertas, HOJE: HOJE,
    regs: function (f) { return byF[f] || []; },
    franquias: function (flt) { return DD.franquias.filter(flt || function () { return true; }); },
    br: function (v) { return v == null ? '—' : (Math.round(v * 10) / 10).toFixed(1).replace('.', ','); },
    perfil: window.PERFIL || { cs: null } };
})();
(function () {
  var D = window.D;
  var NOMES = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];
  var p2 = function (n) { return String(n).padStart(2, '0'); };
  var hojeISO = D.HOJE.getFullYear() + '-' + p2(D.HOJE.getMonth() + 1) + '-' + p2(D.HOJE.getDate());
  D.hojeISO = hojeISO;
  var datas = D.DD.registros.map(function (r) { return r.d; }).filter(Boolean).sort();
  var ini = datas.length ? datas[0].slice(0, 7) : hojeISO.slice(0, 7);
  var lista = []; var y = +ini.slice(0, 4), m = +ini.slice(5, 7);
  while ((y * 100 + m) <= (D.HOJE.getFullYear() * 100 + D.HOJE.getMonth() + 1)) {
    var ult = new Date(y, m, 0).getDate();
    lista.push([NOMES[m - 1] + (y !== D.HOJE.getFullYear() ? ' de ' + y : ''), y + '-' + p2(m), y + '-' + p2(m) + '-' + p2(ult), y, NOMES[m - 1] + ' de ' + y]);
    m++; if (m > 12) { m = 1; y++; }
  }
  D.MESES = lista.slice(-12);
  D.mesAtual = D.MESES[D.MESES.length - 1];
  window.__filtro = window.__filtro || { mes: D.mesAtual[0], reg: 'Todas' };
  D.F = function () { return window.__filtro; };
  D.setF = function (k, v, comp) { window.__filtro[k] = v; comp.setState({ _f: Date.now() }); };
  D.mes = function () { return D.MESES.find(function (x) { return x[0] === window.__filtro.mes; }) || D.mesAtual; };
  D.ehAtual = function (M) { return (M || D.mes()) === D.mesAtual; };
  D.ref = function () { var x = D.mes(); return x === D.mesAtual ? null : x[2]; };
})();
};
