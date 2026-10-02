/* studyhub — vanilla JS istemci. Durum: seçili sekme, seçili tarih. Veri: /api/*. */
(function () {
  const $ = (s, el = document) => el.querySelector(s);
  const main = $('#main');
  const state = { tab: 'program', date: todayISO(), mode: 'day', weekN: null, status: null };
  const DAYS = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'];

  function todayISO() { const d = new Date(); return d.toISOString().slice(0, 10); }
  function fmtDate(iso) { const d = new Date(iso + 'T00:00:00'); return d.toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', weekday: 'long' }); }
  function esc(s) { return String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
  async function api(path, body) {
    const r = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
    if (!r.ok) throw new Error(path + ' ' + r.status);
    return r.json();
  }
  function shift(iso, n) { const d = new Date(iso + 'T00:00:00'); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); }

  // ---------- durum şeridi ----------
  async function refreshStatus() {
    try {
      const st = await api('/api/status'); state.status = st;
      const f = (x) => x ? (x.ok ? '✓' : '✗') + ' ' + new Date(x.at + 'Z').toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' }) : '—';
      $('#sync').textContent = `LMS ${f(st.lms)} · Mail ${f(st.outlook)}`;
      $('#pill-assign').textContent = st.open_assignments || '';
      const n = (st.unseen_lms || 0) + (st.unread_important || 0);
      $('#pill-notes').textContent = n || '';
      const b = $('#banner');
      if (n) { b.hidden = false; b.textContent = `${st.unseen_lms} yeni LMS materyali · ${st.unread_important} okunmamış önemli mail — "Önemli Notlar" sekmesine bak.`; } else b.hidden = true;
    } catch (e) { $('#sync').textContent = 'bağlantı yok'; }
  }

  // ---------- PROGRAM ----------
  async function renderProgram() {
    if (state.mode === 'week') return renderWeek();
    const d = await api('/api/day?date=' + state.date);
    const wk = await api('/api/week?date=' + state.date);
    const cur = wk.days.find(x => x.date === state.date);
    main.innerHTML = `
      <div class="day-nav">
        <button class="btn" id="prev">‹</button><button class="btn" id="today">Bugün</button><button class="btn" id="next">›</button>
        <span class="title">${esc(fmtDate(d.date))}</span>
        <span class="muted">Üni W${d.uni_week} · Bootcamp Week ${d.week_n ?? '—'}${d.lab_week ? ' · <span style="color:var(--lab)">lab haftası</span>' : ''}</span>
        <span style="margin-left:auto"><button class="btn small" id="toWeek">Hafta görünümü</button></span>
      </div>
      <div class="weekstrip">${wk.days.map(x => `<button data-d="${x.date}" class="${x.date === state.date ? 'cur' : ''}">${DAYS[new Date(x.date + 'T00:00:00').getDay() === 0 ? 6 : new Date(x.date + 'T00:00:00').getDay() - 1]}<span class="d">${x.date.slice(8)}.${x.date.slice(5, 7)}</span></button>`).join('')}</div>
      ${wk.plain ? `<div class="plain"><strong>${wk.kind === 'camp' ? 'KAMP' : 'Week ' + wk.n} — ${esc(wk.title)}.</strong> ${esc(wk.plain)}</div>` : ''}
      <h3>Üniversite dersleri</h3>
      ${d.classes.length ? d.classes.map(classCard.bind(null, d.date)).join('') : '<div class="muted">Bugün ders yok.</div>'}
      <h3>Çalışma blokları</h3>
      ${d.blocks.length ? d.blocks.map(blockCard).join('') : '<div class="muted">Bugün blok yok.</div>'}`;
    $('#prev').onclick = () => { state.date = shift(state.date, -1); render(); };
    $('#next').onclick = () => { state.date = shift(state.date, 1); render(); };
    $('#today').onclick = () => { state.date = todayISO(); render(); };
    $('#toWeek').onclick = () => { state.mode = 'week'; render(); };
    main.querySelectorAll('.weekstrip button').forEach(b => b.onclick = () => { state.date = b.dataset.d; render(); });
    bindCards();
  }

  function classCard(date, c) {
    const latest = c.latest[0];
    return `<div class="item cls ${c.biweekly ? 'lab' : ''}" data-slot="${c.slot_id}" data-date="${date}">
      <div class="body">
        <div class="head"><span class="name">${esc(c.name)}</span><span class="mono">${c.start}–${c.end}</span><span class="room">${esc(c.room || 'sınıf belirsiz')}</span></div>
        ${c.topic ? `<div class="topic"><strong>Bu hafta (üni W${c.uni_week}):</strong> ${esc(c.topic)}</div>` : '<div class="topic muted">Syllabus\'ta bu hafta için konu yok.</div>'}
        ${latest ? `<div class="lms-mini"><span class="n">LMS'te son materyal:</span> <a href="${esc(latest.url)}" target="_blank" rel="noopener">${esc(latest.name)}</a>${latest.seen ? '' : '<span class="new">yeni</span>'}
          ${latest.explainer_url ? ` · <a href="${esc(latest.explainer_url)}" target="_blank" rel="noopener"><strong>📄 Konu anlatımı (PDF)</strong></a>` : ''}
          ${latest.summary ? `<details><summary>Ne işleniyor (özet)</summary><div class="summ">${esc(latest.summary)}</div></details>` : '<span class="muted"> · özet yok (metin çıkarılamadı ya da henüz işlenmedi)</span>'}</div>` : ''}
        <div class="att">
          <button class="att-yes ${c.attended === true ? 'on' : ''}">Katıldım</button>
          <button class="att-no ${c.attended === false ? 'off' : ''}">Katılmadım</button>
          <input class="att-note" placeholder="derste ne oldu / ödev / not" value="${esc(c.note || '')}">
        </div>
      </div></div>`;
  }

  function blockCard(b) {
    const cls = { bootcamp: 'bc', uni_study: 'us', review: 'rv', holiday: 'hol' }[b.kind] || '';
    const steps = (b.steps && b.steps.length > 1) ? `<ol class="steps">${b.steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol>` : `<div class="txt">${esc(b.text)}</div>`;
    const links = (b.links && b.links.length) ? `<div class="links"><span class="k">${b.kind === 'uni_study' ? 'İzlenecek videolar (Türkçe)' : 'Nereden açılır'}</span><ul>${b.links.map(l => `<li><a href="${esc(l[1])}" target="_blank" rel="noopener">${esc(l[0])}</a>${l[2] ? ' — ' + esc(l[2]) : ''}</li>`).join('')}</ul></div>` : '';
    const how = (b.how && b.how.length) ? `<div class="how">${b.how.map(esc).join('<br>')}</div>` : '';
    const summ = b.summary ? `<details><summary>Derse girmeden önce oku (konu özeti)</summary><div class="summ">${esc(b.summary)}</div></details>` : '';
    const lab = b.lab_note ? `<div class="labnote">Lab haftasında: ${esc(b.lab_note)}</div>` : '';
    const chk = b.kind === 'holiday' ? '' : `<input type="checkbox" class="chk" ${b.done ? 'checked' : ''}>`;
    return `<div class="item ${cls} ${b.done ? 'done' : ''}" data-block="${b.id}">${chk}
      <span class="t">${esc(b.time)}<em>${b.minutes ? b.minutes + ' dk' : ''}</em></span>
      <div class="body">${b.steps && b.steps.length > 1 ? `<div class="txt" hidden></div>` : ''}${steps}${summ}${links}${how}${lab}
        <input class="note-in blk-note" placeholder="not / takıldım" value="${esc(b.note || '')}"></div></div>`;
  }

  function bindCards() {
    main.querySelectorAll('.item[data-block]').forEach(el => {
      const id = el.dataset.block;
      const chk = $('.chk', el);
      if (chk) chk.onchange = async () => { await api('/api/block/' + id, { done: chk.checked }); el.classList.toggle('done', chk.checked); refreshProgress(); };
      const note = $('.blk-note', el);
      if (note) note.onchange = () => api('/api/block/' + id, { note: note.value });
    });
    main.querySelectorAll('.item.cls').forEach(el => {
      const slot = +el.dataset.slot, date = el.dataset.date;
      $('.att-yes', el).onclick = async () => { await api('/api/attendance', { slot_id: slot, date, attended: true }); render(); };
      $('.att-no', el).onclick = async () => { await api('/api/attendance', { slot_id: slot, date, attended: false }); render(); };
      $('.att-note', el).onchange = (e) => api('/api/attendance', { slot_id: slot, date, note: e.target.value });
    });
  }
  function refreshProgress() { const p = $('#wprog'); if (!p) return; const all = main.querySelectorAll('.item.bc .chk'); const d = [...all].filter(c => c.checked).length; p.textContent = `${d}/${all.length} bootcamp bloğu tamamlandı`; }

  async function renderWeek() {
    const wk = await api('/api/week' + (state.weekN ? '?n=' + state.weekN : '?date=' + state.date));
    state.weekN = wk.n;
    const rv = wk.review || {};
    const sc = rv.scores || {};
    const scoreSel = (k, lbl) => `<label>${lbl}<select data-score="${k}"><option value="">–</option>${[1, 2, 3, 4, 5].map(v => `<option ${sc[k] == v ? 'selected' : ''}>${v}</option>`).join('')}</select></label>`;
    main.innerHTML = `
      <div class="day-nav">
        <button class="btn" id="wprev">‹</button><button class="btn" id="wnext">›</button>
        <span class="title">${wk.kind === 'camp' ? 'KAMP (bootcamp durdu)' : 'Week ' + wk.n} · ${esc(wk.dates)}</span><span class="muted">${esc(wk.badge)}</span>
        <span style="margin-left:auto"><button class="btn small" id="toDay">Gün görünümü</button></span>
      </div>
      <div class="row"><label class="toggle"><input type="checkbox" id="labsw" ${wk.lab_week ? 'checked' : ''}> Lab haftası (Pzt Fizik I Lab, Per Fizik II Lab)</label><span class="progress" id="wprog"></span></div>
      <h1>${esc(wk.title)}</h1>
      <div class="plain">${esc(wk.plain)}</div>
      <div class="card"><h3>Ana hedef</h3><p>${esc(wk.goal)}</p><p class="muted"><strong>Neden bu hafta:</strong> ${esc(wk.why)}</p>
        <h3>Konular</h3><ul>${(wk.topics || []).map(t => `<li>${esc(t)}</li>`).join('')}</ul>
        <h3>Kaynaklar</h3><ul>${(wk.resources || []).map(r => `<li><a href="${esc(r[3])}" target="_blank" rel="noopener">${esc(r[2])}</a>${r[1] ? ' — <span class="muted">' + esc(r[1]) + '</span>' : ''}</li>`).join('')}</ul>
        <h3>Practice</h3><ul>${(wk.practice || []).map(t => `<li>${esc(t)}</li>`).join('')}</ul>
        <h3>Assignment</h3><p>${esc(wk.assignment)}</p><h3>Project</h3><p>${esc(wk.project)}</p>
        <h3>Üniversite ile bağ</h3><p>${esc(wk.uni)}</p></div>
      ${wk.days.map(d => `<h2>${esc(fmtDate(d.date))}</h2>${d.classes.map(classCard.bind(null, d.date)).join('')}${d.blocks.map(blockCard).join('')}`).join('')}
      <div class="card gate"><h3>Mastery Gate — bir sonraki haftaya geçmeden</h3>${wk.gate.map(g => `<label><input type="checkbox" data-gate="${g.idx}" ${g.checked ? 'checked' : ''}><span>${esc(g.text)}</span></label>`).join('')}</div>
      <div class="card form" id="review"><h3>Weekly Review — ${wk.kind === 'camp' ? 'Kamp haftası' : 'Week ' + wk.n}</h3>
        <div class="grid"><label>Gerçek deep-work saati<input data-rv="hours" type="number" step="0.5" value="${esc(rv.hours || '')}"></label><label>Çözülen problem/egzersiz<input data-rv="problems" type="number" value="${esc(rv.problems || '')}"></label>
        <label>Mastery Gate geçiyor mu?<select data-rv="gate"><option value="">—</option>${['Evet', 'Kısmen', 'Hayır'].map(v => `<option ${rv.gate === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label></div>
        <label>En zorlandığım 3 konu<textarea data-rv="hard" rows="2">${esc(rv.hard || '')}</textarea></label>
        <label>Açıklayamadığım konu<textarea data-rv="cannot" rows="2">${esc(rv.cannot || '')}</textarea></label>
        <label>Sürekli yaptığım hatalar<textarea data-rv="errors" rows="2">${esc(rv.errors || '')}</textarea></label>
        <div class="grid">${scoreSel('concept', 'Concept understanding')}${scoreSel('coding', 'Coding independently')}${scoreSel('debugging', 'Debugging')}${scoreSel('problem', 'Problem solving')}${scoreSel('consistency', 'Consistency')}</div>
        <div class="row" style="margin-top:8px"><button class="btn primary" id="rvsave">Kaydet</button><span class="muted" id="rvmsg"></span></div></div>`;
    $('#wprev').onclick = () => { if (wk.prev_n) { state.weekN = wk.prev_n; render(); } };
    $('#wnext').onclick = () => { if (wk.next_n) { state.weekN = wk.next_n; render(); } };
    $('#toDay').onclick = () => { state.mode = 'day'; state.date = wk.start; render(); };
    $('#labsw').onchange = async (e) => { await api('/api/week/' + wk.n + '/lab', { lab_week: e.target.checked }); render(); };
    main.querySelectorAll('[data-gate]').forEach(c => c.onchange = () => api('/api/gate', { week_n: wk.n, idx: +c.dataset.gate, checked: c.checked }));
    $('#rvsave').onclick = async () => {
      const body = {}; main.querySelectorAll('[data-rv]').forEach(i => body[i.dataset.rv] = i.value);
      body.scores = {}; main.querySelectorAll('[data-score]').forEach(i => body.scores[i.dataset.score] = i.value);
      await api('/api/review/' + wk.n, body); $('#rvmsg').textContent = 'kaydedildi';
    };
    bindCards(); refreshProgress();
  }

  // ---------- ÖDEVLER ----------
  async function renderAssignments() {
    const list = await api('/api/assignments');
    const now = Date.now();
    const row = a => {
      const due = a.due ? new Date(a.due) : null;
      const cls = a.status !== 'open' ? 'done' : (due && due < now ? 'overdue' : (due && due - now < 3 * 864e5 ? 'soon' : ''));
      return `<div class="card assign ${cls}"><div class="due">${due ? due.toLocaleString('tr-TR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : 'tarih yok'}</div>
        <div><div><strong>${esc(a.course || '')}</strong> ${esc(a.title)}</div><div class="muted mono">${esc(a.source)}${a.description ? ' · ' + esc(a.description) : ''}</div>${a.url ? `<a href="${esc(a.url)}" target="_blank" rel="noopener">aç</a>` : ''}</div>
        <div class="row">${a.status === 'open' ? `<button class="btn small" data-st="done">Yapıldı</button><button class="btn small" data-st="ignored">Yok say</button>` : `<button class="btn small" data-st="open">Geri al</button>`}</div></div>`;
    };
    main.innerHTML = `<h1>Ödevler ve teslimler</h1><p class="muted">LMS ödev modülleri + LMS takvimi + maillerden çıkarılan aksiyonlar + elle eklediklerin. 3 gün içinde olanlar turuncu, geçmişler kırmızı.</p>
      <div class="card form"><div class="grid"><label>Ders<input id="a-course" placeholder="MATH1001"></label><label>Başlık<input id="a-title" placeholder="Ödev 1 teslim"></label><label>Teslim<input id="a-due" type="datetime-local"></label></div><button class="btn primary" id="a-add">Ekle</button></div>
      ${list.map(row).join('') || '<div class="muted">Kayıt yok.</div>'}`;
    main.querySelectorAll('[data-st]').forEach(b => b.onclick = async () => { await api('/api/assignments/' + b.closest('.assign').dataset.id, { status: b.dataset.st }); render(); });
    main.querySelectorAll('.assign').forEach((el, i) => el.dataset.id = list[i].id);
    $('#a-add').onclick = async () => { if (!$('#a-title').value.trim()) { alert('Ödev başlığı gerekli'); return; } await api('/api/assignments', { course: $('#a-course').value, title: $('#a-title').value, due: $('#a-due').value || null }); render(); };
  }

  // ---------- NOTLAR ----------
  async function renderNotes() {
    const [notes, mails, lms] = await Promise.all([api('/api/notes'), api('/api/mails?limit=30'), api('/api/lms?limit=30')]);
    main.innerHTML = `<h1>Önemli notlar</h1>
      <div class="card form"><label>Yeni not<textarea id="n-body" rows="2" placeholder="kendi notun"></textarea></label><div class="row"><input id="n-title" placeholder="başlık" style="flex:1"><input id="n-course" placeholder="ders kodu" style="width:120px"><button class="btn primary" id="n-add">Ekle</button></div></div>
      ${notes.map(n => `<div class="card" data-note="${n.id}"><div class="row"><span class="badge ${n.kind === 'system' ? 'sys' : 'user'}">${n.kind === 'system' ? 'sistem' : 'ben'}</span>${n.course ? `<strong>${esc(n.course)}</strong>` : ''}<strong>${esc(n.title)}</strong><span class="muted mono">${new Date(n.created_at + 'Z').toLocaleString('tr-TR')}</span>
        <span style="margin-left:auto"><button class="btn small n-pin">${n.pinned ? 'Sabit ✓' : 'Sabitle'}</button> <button class="btn small n-del">Sil</button></span></div><div style="white-space:pre-wrap;margin-top:6px">${esc(n.body)}</div></div>`).join('') || '<div class="muted">Not yok.</div>'}
      <h2>Son mailler</h2>
      ${mails.map(m => `<div class="card" data-mail="${m.id}" style="${m.read ? 'opacity:.7' : ''}"><div class="row"><span class="badge ${m.importance || 'normal'}">${m.importance || '—'}</span><span class="mono">${esc(m.category || '')}</span><strong>${esc(m.subject)}</strong><span class="muted mono">${m.received ? new Date(m.received + 'Z').toLocaleString('tr-TR') : ''}</span>${m.read ? '' : '<button class="btn small m-read" style="margin-left:auto">Okundu</button>'}</div>
        <div class="muted">${esc(m.sender)}</div><div style="margin-top:4px">${esc(m.summary || m.preview || '')}</div>${m.action ? `<div><strong>Yapılacak:</strong> ${esc(m.action)}${m.action_due ? ' — ' + m.action_due.slice(0, 10) : ''}</div>` : ''}</div>`).join('') || '<div class="muted">Mail senkronu henüz yok (Outlook bağlantısı için README).</div>'}
      <h2>LMS'e son eklenenler</h2>
      ${lms.map(i => `<div class="card" data-lms="${i.id}"><div class="row"><strong>${esc(i.course)}</strong><span class="mono">${esc(i.modtype)}</span><a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.name)}</a>${i.seen ? '' : '<span class="new" style="background:var(--bad);color:#fff;padding:0 6px;border-radius:999px;font-size:.7rem">yeni</span><button class="btn small l-seen" style="margin-left:auto">Gördüm</button>'}<span class="muted mono">${i.first_seen ? new Date(i.first_seen + 'Z').toLocaleString('tr-TR') : ''}</span></div>
        ${i.explainer_url ? `<div><a href="${esc(i.explainer_url)}" target="_blank" rel="noopener"><strong>📄 Konu anlatımı (PDF)</strong></a> <span class="muted">— hocanın dosyasından üretildi</span></div>` : ''}
        ${i.summary ? `<details><summary>Özet</summary><div class="summ">${esc(i.summary)}</div></details>` : ''}</div>`).join('') || '<div class="muted">LMS senkronu henüz çalışmadı.</div>'}`;
    $('#n-add').onclick = async () => { await api('/api/notes', { title: $('#n-title').value || 'Not', body: $('#n-body').value, course: $('#n-course').value || null }); render(); };
    main.querySelectorAll('[data-note]').forEach(el => { $('.n-pin', el).onclick = async () => { await api('/api/notes/' + el.dataset.note, { pinned: !$('.n-pin', el).textContent.includes('✓') }); render(); }; $('.n-del', el).onclick = async () => { await api('/api/notes/' + el.dataset.note, { delete: true }); render(); }; });
    main.querySelectorAll('.m-read').forEach(b => b.onclick = async () => { await api('/api/mails/' + b.closest('[data-mail]').dataset.mail + '/read', {}); render(); });
    main.querySelectorAll('.l-seen').forEach(b => b.onclick = async () => { await api('/api/lms/' + b.closest('[data-lms]').dataset.lms + '/seen', {}); render(); });
  }

  // ---------- REVIEWLER ----------
  async function renderReviews() {
    const list = await api('/api/reviews');
    main.innerHTML = `<h1>Weekly Reviewler</h1><p class="muted">Formu hafta görünümünün altından doldurursun; burada geçmiş.</p>
      <div style="overflow-x:auto"><table class="tbl"><tr><th>Hafta</th><th>Saat</th><th>Problem</th><th>Blok</th><th>Gate</th><th>Concept</th><th>Coding</th><th>Debug</th><th>Problem</th><th>Consist.</th><th>Zor konular</th><th>Hatalar</th></tr>
      ${list.map(r => `<tr><td>W${r.week_n}<br><span class="muted mono">${esc(r.dates)}</span></td><td>${esc(r.hours || '')}</td><td>${esc(r.problems || '')}</td><td>${r.blocks_done}/${r.blocks_total}</td><td>${esc(r.gate || '')}</td><td>${esc(r.scores.concept || '')}</td><td>${esc(r.scores.coding || '')}</td><td>${esc(r.scores.debugging || '')}</td><td>${esc(r.scores.problem || '')}</td><td>${esc(r.scores.consistency || '')}</td><td>${esc(r.hard || '')}</td><td>${esc(r.errors || '')}</td></tr>`).join('') || '<tr><td colspan="12" class="muted">Henüz review yok.</td></tr>'}
      </table></div>`;
  }

  // ---------- yönlendirme ----------
  async function render() {
    try {
      if (state.tab === 'program') await renderProgram();
      else if (state.tab === 'assignments') await renderAssignments();
      else if (state.tab === 'notes') await renderNotes();
      else await renderReviews();
    } catch (e) { main.innerHTML = `<div class="card">Hata: ${esc(e.message)}</div>`; }
  }
  $('#tabs').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; state.tab = b.dataset.tab; $('#tabs .active').classList.remove('active'); b.classList.add('active'); render(); });
  render(); refreshStatus(); setInterval(refreshStatus, 60000);
})();
