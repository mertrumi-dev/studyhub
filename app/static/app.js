/* studyhub — vanilla JS istemci.
   Yönlendirme adres çubuğundaki #'tan okunur (geri tuşu çalışsın, sayfa yenilense de aynı yerde kalınsın):
     #/today/2026-10-05   #/week/4   #/week/4/review   #/assignments   #/notes   #/questions   #/questions/item/12   #/questions/week/1
   Veri: /api/* (Flask). Her ekran render* fonksiyonu: API'den çek → HTML üret → olayları bağla. */
(function () {
  'use strict';
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const main = $('#main');
  const state = { day: null, week: null, weeks: null, open: new Set(), assignFilter: 'open', revealed: new Set() };
  const DAYNAMES = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'];
  const SHORT = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'];
  const CHEV = '<svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';

  // ---------- yardımcılar ----------
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  // Yalnızca http(s) ve site içi yollar bağlantı olur (veride "javascript:" gibi bir şey olsa bile çalışmaz).
  const safeUrl = u => (/^(https?:\/\/|\/)/i.test(String(u || '')) ? esc(u) : '#');
  const pad = n => String(n).padStart(2, '0');
  // Yerel tarih (toISOString UTC verir; Türkiye'de gece 00:00–03:00 arası "dün" çıkardı).
  const localISO = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const todayISO = () => localISO(new Date());
  const parseISO = iso => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
  const addDays = (iso, n) => { const d = parseISO(iso); d.setDate(d.getDate() + n); return localISO(d); };
  const weekdayIdx = iso => (parseISO(iso).getDay() + 6) % 7;            // Pazartesi = 0
  const mondayOf = iso => addDays(iso, -weekdayIdx(iso));
  const fmtLong = iso => parseISO(iso).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' });
  const fmtShort = iso => `${iso.slice(8)}.${iso.slice(5, 7)}`;
  const toMin = t => { const [h, m] = String(t).split(':').map(Number); return h * 60 + (m || 0); };
  const nowMin = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes(); };
  const utc = s => (s ? new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : s + 'Z') : null);   // sunucu UTC'yi eksiz yazar

  async function api(path, body) {
    const r = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
    if (!r.ok) {                                  // sunucunun Türkçe hata mesajı varsa onu göster
      let msg = ''; try { msg = (await r.json()).error || ''; } catch (_) {}
      throw new Error(msg || `${path} → ${r.status}`);
    }
    return r.json();
  }
  let toastTimer;
  function toast(msg) {
    let t = $('.toast');
    if (!t) { t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
    t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 3000);
  }
  // POST'u dene; hata olursa kullanıcıya söyle ve false dön (sessizce kaybolan kayıt olmasın).
  async function save(path, body) {
    try { await api(path, body); return true; } catch (e) { toast('Kaydedilemedi: ' + e.message); return false; }
  }

  // Blok metninden kısa başlık: ilk cümle ya da ':' öncesi; çok uzunsa ' — ' öncesi; o da olmazsa kelimeden kes.
  function shortTitle(text) {
    const t = String(text || '').trim();
    const first = (...seps) => seps.map(s => t.indexOf(s, 12)).filter(i => i > 0).sort((a, b) => a - b)[0];
    const p1 = first('. ', ': ');
    if (p1 && p1 <= 90) return t.slice(0, p1);
    const p2 = first(' — ');
    if (p2 && p2 <= 90) return t.slice(0, p2);
    if (t.length <= 90) return t.replace(/\.$/, '');
    return t.slice(0, t.lastIndexOf(' ', 85)) + '…';
  }
  // Ders adı çoğu zaman kodu zaten içeriyor ("CS 1011 Intro ..."); kodu iki kez yazma.
  const className = c => (String(c.name || '').replace(/\s/g, '').startsWith(c.code) ? c.name : `${c.code} · ${c.name}`);
  const LANE = { bootcamp: 'boot', review: 'boot', uni_study: 'okul', holiday: 'ders' };
  const TAG = { bootcamp: 'Bootcamp', review: 'Değerlendirme', uni_study: 'Ders çalışması', holiday: 'Tatil' };
  const ROLE = { review: 'tekrar', check: 'mini test', maint: 'koruma', wr: 'haftalık değerlendirme', catchup: 'telafi', camp: 'vize kampı' };

  // Saat düzeni (8 Ekim 2026 akşamı geri geldi): her görevin önerilen başlangıcı b.clock, Kaan değiştirdiyse b.clock_user;
  // sunucu geçerli olanı b.start olarak verir, süre b.minutes. b.time yalnızca gün içi sıra numarasıdır (sunucu anahtarı).
  // Saati olmayan görev (önceki günden kalan telafi) listenin başında durur, Kaan saat verir.
  const classList = day => day.classes.map(c => ({ type: 'class', key: `c${c.slot_id}-${day.date}`, s: toMin(c.start), e: toMin(c.end), c }))
    .sort((x, y) => x.s - y.s);
  const blockSpan = b => { if (!b.start) return [-1, -1]; const s = toMin(b.start); return [s, s + (b.minutes || 0)]; };
  const taskList = day => day.blocks.map(b => { const [s, e] = blockSpan(b); return { type: 'block', key: 'b' + b.id, s, e, b }; })
    .sort((x, y) => x.s - y.s || String(x.b.time).localeCompare(String(y.b.time)));
  // Günün akışı: dersler + görevler tek, saate göre sıralı liste.
  const timeline = day => classList(day).concat(taskList(day)).sort((x, y) => x.s - y.s || (x.type === 'class' ? -1 : 1));
  const hhmm = m => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
  const isTask = b => b.kind === 'bootcamp' || b.kind === 'uni_study' || b.kind === 'review';
  // Ölçerler artık saat değil görev sayar: { boot: 3, bootDone: 1, okul: 2, okulDone: 0 }
  function totals(blocks) {
    const t = { boot: 0, okul: 0, bootDone: 0, okulDone: 0 };
    for (const b of blocks) {
      const k = b.kind === 'bootcamp' || b.kind === 'review' ? 'boot' : b.kind === 'uni_study' ? 'okul' : null;
      if (!k) continue;
      t[k] += 1; if (b.done) t[k + 'Done'] += 1;
    }
    return t;
  }
  function meters(t, suffix) {
    return [['boot', 'Bootcamp'], ['okul', 'Ders çalışması']].map(([k, l]) => {
      const goal = t[k], did = t[k + 'Done'], pct = goal ? Math.min(100, did / goal * 100) : 0, txt = `${did}/${goal} görev`;
      return `<div class="meter"><div class="top"><span class="lbl"><span class="dot ${k}"></span>${l}${suffix || ''}</span><span class="val">${txt}</span></div>
        <div class="bar ${k}" role="progressbar" aria-label="${l}" aria-valuemin="0" aria-valuemax="${goal}" aria-valuenow="${did}" aria-valuetext="${txt}"><i style="width:${pct}%"></i></div></div>`;
    }).join('');
  }

  // ---------- durum şeridi + sekme sayaçları ----------
  async function refreshStatus() {
    try {
      const st = await api('/api/status');
      const f = (x, name) => !x ? `${name} —` : `${name} ${x.ok ? '✓' : '<span class="bad">✗</span>'} ${utc(x.at).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })}`;
      $('#sync').innerHTML = `${f(st.lms, 'LMS')} · ${f(st.outlook, 'Mail')}`;
      $('#cnt-assign').textContent = st.open_assignments || '';
      $('#cnt-notes').textContent = ((st.unseen_lms || 0) + (st.unread_important || 0)) || '';
    } catch (e) { $('#sync').textContent = 'sunucuya ulaşılamadı'; }
  }

  // =====================================================================
  // BUGÜN
  // =====================================================================
  async function renderToday(date) {
    const [day, assigns, lms] = await Promise.all([api('/api/day?date=' + date), api('/api/assignments'), api('/api/lms?limit=40')]);
    state.day = day;
    const isToday = date === todayISO();
    const mon = mondayOf(date);
    const strip = SHORT.map((n, i) => {
      const d = addDays(mon, i);
      return `<button type="button" data-go="${d}" ${d === date ? 'aria-current="date"' : ''} class="${d === todayISO() ? 'is-today' : ''}" aria-label="${DAYNAMES[i]} ${fmtLong(d)}">${n}<span>${fmtShort(d)}</span></button>`;
    }).join('');
    const sub = [
      day.week_n ? (day.week_n > 100 ? 'Sınav kampı' : `Bootcamp hafta ${day.week_n}/40`) + (day.week_title ? ' · ' + esc(shortTitle(day.week_title)) : '') : '',
      day.uni_week >= 1 ? `Okul haftası ${day.uni_week}` : '',
      (day.labs_week || []).length ? `<span class="lab">Lab haftası: ${esc(day.labs_week.join(', '))}</span>` : ''
    ].filter(Boolean).map(s => `<span>${s}</span>`).join('');
    const tasks = taskList(day), flow = timeline(day);
    const beforeStart = day.plan_start && date < day.plan_start;
    // Ödevler günün işi: bugün bakarken teslimine 7 günden az kalan (ya da tarihi girilmemiş) açık ödevler listenin başında.
    const hw = isToday ? sortOpen(assigns).filter(a => !a.due || Date.parse(a.due) - Date.now() < 7 * 864e5) : [];

    main.innerHTML = `<div class="wrap">
      <header class="day">
        <div class="daynav">
          <button type="button" class="btn navbtn" data-go="${addDays(date, -1)}" aria-label="Önceki gün">‹</button>
          <div class="strip" role="group" aria-label="Bu haftanın günleri">${strip}</div>
          <button type="button" class="btn navbtn" data-go="${addDays(date, 1)}" aria-label="Sonraki gün">›</button>
        </div>
        <div class="row"><h1>${esc(day.dayname)}, ${esc(fmtLong(date))}${isToday ? ' <span class="sr">(bugün)</span>' : ''}</h1>
          ${isToday ? '' : `<button type="button" class="btn small" data-go="${todayISO()}">Bugüne dön</button>`}</div>
        <p class="sub">${sub}</p>
        <div class="meters" id="meters"></div>
        <div id="next"></div>
      </header>
      <section class="flow" aria-labelledby="todoh"><h2 id="todoh">Günün akışı</h2>
        ${hw.length ? `<div class="hw"><p class="k2">Ödevler — teslime 7 günden az kalan ya da tarihi girilmemiş</p>${hw.map(hwItem).join('')}</div>` : ''}
        ${tasks.some(it => isTask(it.b)) ? '<p class="hint">Saatler öneri: işin çıkarsa görevi aç, saatini değiştir. Liste yeni saate göre dizilir.</p>' : ''}
        ${tasks.some(it => it.b.overdue) ? `<p class="hint late">Önce kalanlar: önceki günlerden kalan ${tasks.filter(it => it.b.overdue).length} görev en üstte (ders sırası bozulmasın).${day.held ? ' Günlük tekrar/hazırlık telafi bitince açılır.' : ''}</p>` : ''}
        ${flow.length ? flow.map(it => `<div class="tl"><div class="time">${it.type === 'class' ? `${esc(it.c.start)}<br>${esc(it.c.end)}`
            : it.s >= 0 ? `${hhmm(it.s)}<br>${hhmm(it.e)}` : it.b.done ? '—' : '<span class="nt">saat<br>ver</span>'}</div>${it.type === 'class' ? classItem(day, it) : blockItem(day, it)}</div>`).join('')
          : (beforeStart
            ? `<div class="empty">Plan ${esc(fmtLong(day.plan_start))} ${esc(DAYNAMES[weekdayIdx(day.plan_start)])} başlıyor. <button type="button" class="btn small" data-go="${esc(day.plan_start)}">İlk güne git</button></div>`
            : '<div class="empty">Bu gün için görev yok.</div>')}
      </section>
      <aside aria-label="Takip">${assignPanel(assigns)}${lmsPanel(lms)}</aside>
    </div>`;
    updateDayChrome();
    bindToday();
  }

  function hwItem(a) {
    const d = dueInfo(a);
    return `<article class="card hwi" data-aid="${a.id}"><span class="due ${d.cls}">${esc(d.txt)}</span>
      <div><div><b>${esc(a.course || '')}</b> ${a.url ? `<a href="${safeUrl(a.url)}" target="_blank" rel="noopener">${esc(a.title)}</a>` : esc(a.title)}</div>
        ${a.details && a.details.what ? `<div class="muted">${esc(a.details.what)}</div>` : ''}
        <div class="acts"><button type="button" class="btn small" data-hwdone="${a.id}">Teslim ettim</button><a class="btn small" href="#/assignments">Ayrıntı</a></div></div></article>`;
  }

  function classItem(day, it) {
    const c = it.c, open = state.open.has(it.key);
    const latest = (c.latest || []).map(matCard).join('');
    return `<article class="item class" id="${it.key}">
      <button type="button" class="head" aria-expanded="${open}" aria-controls="${it.key}-b">
        <span class="tag ders">Ders</span>
        <span class="ttl">${esc(className(c))}<small>${esc(c.room || 'sınıf belirsiz')}${c.topic ? ' · ' + esc(c.topic) : ''}</small></span>
        ${c.attended === true ? '<span class="tag ok">katıldım</span>' : ''}${CHEV}</button>
      <div class="body" id="${it.key}-b" ${open ? '' : 'hidden'}>
        ${c.topic ? `<p><b>Bu hafta (okul haftası ${c.uni_week}):</b> ${esc(c.topic)}${c.topic_edited ? ' <span class="muted">(senin düzeltmen)</span>' : ''}</p>` : '<p class="muted">Syllabus\'ta bu hafta için konu yok.</p>'}
        <label class="f">Derste gerçekte işlenen konu farklıysa yaz (panel buna göre dosya seçer; boş bırakırsan syllabus)<input class="topic-edit" data-code="${esc(c.code)}" data-week="${c.uni_week}" value="${c.topic_edited ? esc(c.topic) : ''}" placeholder="ör. Chapter 4: while döngüsü"></label>
        ${latest ? `<div><p class="k2">LMS'teki son dosyalar</p><div class="links">${latest}</div></div>` : ''}
        <div class="att" data-slot="${c.slot_id}" data-date="${day.date}">
          <button type="button" class="btn small yes" aria-pressed="${c.attended === true}">Katıldım</button>
          <button type="button" class="btn small no" aria-pressed="${c.attended === false}">Katılmadım</button>
        </div>
        <label class="f">Derste ne oldu (ödev, duyuru, not)<input class="att-note" data-slot="${c.slot_id}" data-date="${day.date}" value="${esc(c.note || '')}"></label>
      </div></article>`;
  }

  function matCard(m) {
    return `<div class="mat"><div class="mh"><b>${esc(m.course)}</b><a href="${safeUrl(m.url)}" target="_blank" rel="noopener">${esc(m.name)}</a>${m.seen ? '' : '<span class="newb">yeni</span>'}</div>
      ${m.explainer_url || m.quizable ? `<div class="row">${m.explainer_url ? `<a class="btn small" href="${safeUrl(m.explainer_url)}" target="_blank" rel="noopener">Konu anlatımı (PDF)</a>` : ''}
        ${m.quizable ? `<a class="btn small" href="#/questions/item/${m.id}">${m.quiz === 'ok' ? 'Sorular (15)' : 'Soruları üret'}</a>` : ''}</div>` : ''}
      ${m.summary ? `<details><summary>Özeti oku</summary><div class="summ">${esc(m.summary)}</div></details>` : ''}</div>`;
  }

  // Vize kampı (21 Ekim 2026): hocanın mailde duyurduğu sınav tarihi/konuları (worker exam_scope_pending). Kapsam plandan farklıysa duyuru geçerli.
  function examBox(b) {
    if (b.role !== 'camp' || !b.course) return '';
    const sc = b.exam_scope || [];
    if (!sc.length) return `<p class="hint">Bu ders için mailde sınav konusu duyurusu bulunamadı; kapsam syllabus'a göre. LMS duyurularına da bak.</p>`;
    const kind = { vize: 'Vize', quiz: 'Quiz', final: 'Final' };
    return `<div class="exam"><p class="k2">Hocanın sınav duyurusu (mail)</p>${sc.map(x => `<div class="mat">
      <div class="mh"><b>${esc(kind[x.kind] || 'Sınav')}</b>${x.at ? `<span>${esc(fmtLong(x.at.slice(0, 10)))} ${esc(x.at.slice(11, 16))}</span>` : ''}<span class="muted">${esc(x.subject || '')}</span></div>
      ${x.topics && x.topics.length ? `<ul>${x.topics.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}
      ${x.note ? `<p>${esc(x.note)}</p>` : ''}</div>`).join('')}<p class="hint">Duyurudaki konu plandakinden farklıysa duyuru geçerli.</p></div>`;
  }

  function blockItem(day, it) {
    const b = it.b, lane = LANE[b.kind] || 'ders', open = state.open.has(it.key);
    const steps = (b.steps && b.steps.length ? b.steps : [b.text]);
    const subParts = [b.minutes ? b.minutes + ' dk' : '', ROLE[b.role] || '', b.overdue ? `${fmtLong(b.date)} gününden kaldı` : '', b.clock_user && !b.overdue ? 'saatini değiştirdin' : '']
      .filter(Boolean).join(' · ');
    const links = (b.links || []).map(l => `<a href="${safeUrl(l[1])}" target="_blank" rel="noopener"><span>${esc(l[0])}${l[2] ? `<small>${esc(l[2])}</small>` : ''}</span></a>`).join('');
    const mats = (b.materials || []).map(matCard).join('');
    const isWR = b.role === 'wr';
    return `<article class="item ${lane} ${b.done ? 'done' : ''} ${b.overdue ? 'late' : ''}" id="${it.key}" data-block="${b.id}">
      <button type="button" class="head" aria-expanded="${open}" aria-controls="${it.key}-b">
        <span class="tag ${lane}">${TAG[b.kind] || esc(b.kind)}</span>
        <span class="ttl">${esc(shortTitle(b.text))}<small>${esc(subParts)}</small></span>${CHEV}</button>
      <div class="body" id="${it.key}-b" ${open ? '' : 'hidden'}>
        ${steps.length > 1 ? `<ol>${steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol>` : `<p>${esc(steps[0])}</p>`}
        ${(day.lab_today || []).length && b.lab_note ? `<p class="note-lab"><b>Bugün lab var:</b> ${esc(b.lab_note)}</p>` : ''}
        ${isWR && day.week_n ? `<a class="btn" href="#/week/${day.week_n}/review">Haftalık değerlendirme formunu aç</a>` : ''}
        ${b.summary ? `<details><summary>Konu özeti</summary><div class="summ">${esc(b.summary)}</div></details>` : ''}
        ${examBox(b)}
        ${mats ? `<div><p class="k2">Hocanın dosyaları (LMS)</p><div class="links">${mats}</div></div>` : ''}
        ${links ? `<div><p class="k2">${b.kind === 'uni_study' ? 'Videolar' : 'Kaynaklar'}</p><div class="links">${links}</div></div>` : ''}
        ${b.how && b.how.length ? `<div class="how"><p class="k2">Nasıl çalışılır</p>${b.how.map(h => `<p>${esc(h)}</p>`).join('')}</div>` : ''}
        ${b.kind === 'holiday' ? '' : `<div class="clockrow"><label class="f">Başlangıç saati<input type="time" class="blk-clock" value="${esc(b.start || '')}" step="300"></label>
          ${b.clock_user ? `<button type="button" class="btn small" data-clockreset="${b.id}">Planın saatine dön${b.clock && !b.overdue ? ' (' + esc(b.clock) + ')' : ''}</button>` : ''}</div>`}
        <label class="f">Not / takıldığım yer<textarea class="blk-note" rows="2">${esc(b.note || '')}</textarea></label>
        ${b.kind === 'holiday' ? '' : `<label class="check"><input type="checkbox" class="blk-done" ${b.done ? 'checked' : ''}> Bitti</label>`}
      </div></article>`;
  }

  // Ölçerler + "Sıradaki" kartı: ✓ işaretlenince sayfayı baştan çizmeden yalnızca bunları güncelle.
  function updateDayChrome() {
    const day = state.day;
    $('#meters').innerHTML = meters(totals(day.blocks));
    const box = $('#next');
    if (day.date !== todayISO()) { box.innerHTML = ''; return; }
    // Şu an süren ders/görev; yoksa sıradaki; saatleri geçmiş ama bitmemiş görev varsa onu söyle.
    const now = nowMin(), tl = timeline(day).filter(it => it.type === 'class' || (isTask(it.b) && !it.b.done));
    const untimed = tl.find(it => it.type === 'block' && it.s < 0);
    const nx = untimed || tl.find(it => it.s >= 0 && it.e > now);
    if (!nx) {
      const left = tl.filter(it => it.type === 'block').length;
      const any = day.blocks.some(isTask);
      box.innerHTML = !any ? '' : `<div class="next"><span class="t">${left ? `Planlı saatler geçti; ${left} görev bitmedi. Saatini değiştirip yarına bırakma.` : 'Bugünün görevleri tamam. Günün geri kalanı serbest.'}</span></div>`;
      return;
    }
    const title = nx.type === 'class' ? className(nx.c) : shortTitle(nx.b.text);
    const kicker = nx.s < 0 ? 'Saat ver' : nx.s <= now ? (nx.type === 'class' ? 'Şimdi derstesin' : 'Şimdi') : 'Sıradaki';
    const tm = nx.type === 'class' ? `${nx.c.start}–${nx.c.end}` : nx.s >= 0 ? `${hhmm(nx.s)}–${hhmm(nx.e)}` : 'önceki günden kalan telafi';
    box.innerHTML = `<button type="button" class="next" data-jump="${nx.key}"><span class="k">${kicker}</span><span class="t">${esc(title)}</span><span class="tm">${esc(tm)}</span></button>`;
  }

  function toggleItem(head, force) {
    const art = head.closest('.item'), body = $('#' + head.getAttribute('aria-controls'));
    const open = force ?? head.getAttribute('aria-expanded') !== 'true';
    head.setAttribute('aria-expanded', open); body.hidden = !open;
    if (open) state.open.add(art.id); else state.open.delete(art.id);
  }

  function bindToday() {
    main.onclick = async e => {
      const go = e.target.closest('[data-go]');
      if (go) { location.hash = '#/today/' + go.dataset.go; return; }
      const head = e.target.closest('.item .head');
      if (head) { toggleItem(head); return; }
      const jump = e.target.closest('[data-jump]');
      if (jump) {
        const art = $('#' + jump.dataset.jump); toggleItem($('.head', art), true);
        art.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
        art.classList.remove('flash'); void art.offsetWidth; art.classList.add('flash'); $('.head', art).focus({ preventScroll: true });
        return;
      }
      const att = e.target.closest('.att .btn');
      if (att) {
        const box = att.parentElement, yes = att.classList.contains('yes');
        const val = att.getAttribute('aria-pressed') === 'true' ? null : yes;     // aynı düğmeye tekrar basınca geri al
        let r;
        try { r = await api('/api/attendance', { slot_id: +box.dataset.slot, date: box.dataset.date, attended: val }); }
        catch (err) { toast('Kaydedilemedi: ' + err.message); return; }
        // Katılmadım → sunucu o ders için telafi görevi açar (katıldım/geri al → bitmemişse siler); liste yeniden çizilir.
        const msg = { added: 'Telafi görevi eklendi', removed: 'Telafi görevi kaldırıldı', planned: 'Bu ders zaten telafi planında' }[r && r.catchup];
        if (msg) { toast(msg); renderToday(state.day.date); return; }
        $('.yes', box).setAttribute('aria-pressed', val === true); $('.no', box).setAttribute('aria-pressed', val === false);
        const c = state.day.classes.find(x => x.slot_id === +box.dataset.slot); if (c) c.attended = val;
        return;
      }
      const hwd = e.target.closest('[data-hwdone]');
      if (hwd) {
        if (await save('/api/assignments/' + hwd.dataset.hwdone, { status: 'done' })) { hwd.closest('.hwi').remove(); toast('Ödev teslim edildi olarak işaretlendi'); refreshStatus(); }
        return;
      }
      const cr = e.target.closest('[data-clockreset]');
      if (cr) {
        if (await save('/api/block/' + cr.dataset.clockreset, { clock: '' })) { toast('Planın saatine dönüldü'); renderToday(state.day.date); }
        return;
      }
      const seen = e.target.closest('[data-seen]');
      if (seen && await save(`/api/lms/${seen.dataset.seen}/seen`, {})) { seen.closest('.task').remove(); refreshStatus(); }
    };
    main.onchange = async e => {
      const t = e.target, art = t.closest('[data-block]');
      if (t.classList.contains('blk-done') && art) {
        const b = state.day.blocks.find(x => x.id === +art.dataset.block);
        if (await save('/api/block/' + b.id, { done: t.checked })) { b.done = t.checked; art.classList.toggle('done', b.done); updateDayChrome(); }
        else t.checked = !t.checked;
      } else if (t.classList.contains('blk-clock') && art) {
        if (await save('/api/block/' + art.dataset.block, { clock: t.value })) { toast(t.value ? `Saat ${t.value} olarak kaydedildi` : 'Planın saatine dönüldü'); renderToday(state.day.date); }
      } else if (t.classList.contains('blk-note') && art) {
        const b = state.day.blocks.find(x => x.id === +art.dataset.block);
        if (await save('/api/block/' + b.id, { note: t.value })) { b.note = t.value; toast('Not kaydedildi'); }
      } else if (t.classList.contains('topic-edit')) {
        if (await save('/api/topic', { code: t.dataset.code, week: +t.dataset.week, topic: t.value })) { toast('Konu kaydedildi'); renderToday(state.day.date); }
      } else if (t.classList.contains('att-note')) {
        if (await save('/api/attendance', { slot_id: +t.dataset.slot, date: t.dataset.date, note: t.value })) toast('Not kaydedildi');
      }
    };
  }

  function dueInfo(a) {
    if (!a.due) return { cls: 'ok', txt: 'tarih yok' };
    const d = new Date(a.due), left = d - Date.now();
    const txt = d.toLocaleString('tr-TR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    return { cls: left < 0 ? 'crit' : left < 3 * 864e5 ? 'warn' : 'ok', txt: left < 0 ? 'geçti · ' + txt : txt };
  }
  const SRC = { lms_homework: 'LMS dosyası', lms_assign: 'LMS ödevi', lms_calendar: 'LMS takvimi', mail: 'mail', manual: 'elle eklendi' };
  // Ödevin "ne isteniyor" açıklaması (worker dosyadan/maildan çıkarır; çözüm içermez). Kısa cümle hep görünür, ayrıntı açılır.
  function detailsHtml(d) {
    if (!d || !d.what) return '';
    const li = a => (a && a.length ? `<ul>${a.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '');
    const more = [
      d.parts && d.parts.length ? `<p class="k2">İstenenler</p>${li(d.parts)}` : '',
      d.topics && d.topics.length ? `<p><b>Konular:</b> ${esc(d.topics.join(', '))}</p>` : '',
      d.prep ? `<p><b>Başlamadan önce tekrar et:</b> ${esc(d.prep)}</p>` : '',
      d.deliver ? `<p><b>Teslim:</b> ${esc(d.deliver)}</p>` : ''].join('');
    return `<p class="what">${esc(d.what)}</p>${more ? `<details class="adet"><summary>Ayrıntılar</summary>${more}</details>` : ''}`;
  }
  function sortOpen(list) {
    return list.filter(a => a.status === 'open').sort((x, y) => (x.due ? Date.parse(x.due) : Infinity) - (y.due ? Date.parse(y.due) : Infinity));
  }
  function assignPanel(list) {
    const open = sortOpen(list);
    const rows = open.slice(0, 6).map(a => { const d = dueInfo(a); return `<div class="task"><span class="due ${d.cls}">${esc(d.txt)}</span>
      <span>${a.url ? `<a href="${safeUrl(a.url)}" target="_blank" rel="noopener">${esc(a.title)}</a>` : esc(a.title)}</span><span class="src">${[a.course, SRC[a.source] || a.source].filter(Boolean).map(esc).join(' · ')}</span>${a.details && a.details.what ? `<span class="src">${esc(a.details.what)}</span>` : ''}</div>`; }).join('');
    return `<section class="panel" aria-labelledby="ap"><h3 id="ap">Yaklaşan ödevler <a class="btn small" href="#/assignments">Tümü${open.length > 6 ? ` (${open.length})` : ''}</a></h3>
      ${rows || '<p class="muted">Açık ödev yok.</p>'}</section>`;
  }
  function lmsPanel(lms) {
    const unseen = lms.filter(i => !i.seen).slice(0, 6);
    const rows = unseen.map(i => `<div class="task"><span class="due ok">${esc(i.course)}</span>
      <span><a href="${safeUrl(i.url)}" target="_blank" rel="noopener">${esc(i.name)}</a>${i.explainer_url ? ` · <a href="${safeUrl(i.explainer_url)}" target="_blank" rel="noopener">PDF anlatım</a>` : ''}</span>
      <span class="src"><button type="button" class="btn small" data-seen="${i.id}">Gördüm</button></span></div>`).join('');
    return `<section class="panel" aria-labelledby="lp"><h3 id="lp">LMS'te yeni <a class="btn small" href="#/notes">Tümü</a></h3>
      ${rows || '<p class="muted">Yeni dosya yok.</p>'}</section>`;
  }

  // =====================================================================
  // HAFTA
  // =====================================================================
  async function renderWeek(n, section) {
    if (!state.weeks) state.weeks = await api('/api/weeks');
    const wk = await api('/api/week' + (n ? '?n=' + n : '?date=' + todayISO()));
    state.week = wk;
    const today = todayISO();
    const cur = state.weeks.filter(w => w.start <= today).pop() || state.weeks[0];
    const cls = w => w.kind === 'camp' ? 'k' : (w.semester === 'fall' || w.semester === 'spring') ? 'b' : 'c';
    const cells = state.weeks.map((w, i) => `<button type="button" class="cell ${cls(w)}${w.n === cur.n ? ' now' : ''}${w.n === wk.n ? ' sel' : ''}${w.start < cur.start ? ' past' : ''}"
      data-week="${w.n}" aria-label="Takvim haftası ${i + 1}, ${esc(w.dates)}: ${w.kind === 'camp' ? 'sınav kampı' : 'bootcamp hafta ' + w.n}" ${w.n === wk.n ? 'aria-current="true"' : ''} title="${i + 1}. hafta · ${esc(w.dates)}"></button>`).join('');
    const calIdx = state.weeks.findIndex(w => w.n === wk.n) + 1;
    const allBlocks = wk.days.flatMap(d => d.blocks);
    const dayCards = wk.days.map(d => {
      const t = totals(d.blocks);
      const rows = classList(d).map(it => `<li class="ders"><span class="dot"></span><span><b>${esc(it.c.start)}</b>${esc(it.c.code)}</span></li>`)
        .concat(taskList(d).map(it => `<li class="${it.b.done ? 'done' : ''}"><span class="dot ${LANE[it.b.kind] === 'ders' ? '' : LANE[it.b.kind]}"></span><span>${it.s >= 0 ? `<b>${hhmm(it.s)}</b>` : ''}${esc(shortTitle(it.b.text))}</span></li>`))
        .sort((a, b) => (a.match(/<b>(\d\d:\d\d)/) || [, ''])[1].localeCompare((b.match(/<b>(\d\d:\d\d)/) || [, ''])[1])).join('');
      return `<button type="button" class="dcard ${d.date === today ? 'today' : ''}" data-go="${d.date}" aria-label="${esc(d.dayname)} ${fmtLong(d.date)}: bootcamp ${t.bootDone}/${t.boot} görev, ders çalışması ${t.okulDone}/${t.okul} görev. Güne git.">
        <span class="dh"><span class="dn">${esc(d.dayname)}</span><span class="dd">${fmtShort(d.date)}</span></span>
        <span class="tot"><span class="pill boot">B ${t.bootDone}/${t.boot}</span><span class="pill okul">D ${t.okulDone}/${t.okul}</span>${d.classes.length >= 4 ? '<span class="lab">uzun ders günü</span>' : ''}</span>
        <ul class="mini">${rows}</ul></button>`;
    }).join('');
    const rv = wk.review || {}, sc = rv.scores || {};
    const scoreSel = (k, l) => `<label class="f">${l}<select data-score="${k}"><option value="">–</option>${[1, 2, 3, 4, 5].map(v => `<option ${String(sc[k]) === String(v) ? 'selected' : ''}>${v}</option>`).join('')}</select></label>`;
    const ul = a => (a && a.length ? `<ul>${a.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<p class="muted">—</p>');
    const label = wk.kind === 'camp' ? 'Sınav kampı' : `Bootcamp hafta ${wk.n}/40`;

    main.innerHTML = `<div class="wk">
      <div class="wkhead">
        <div class="row">
          <button type="button" class="btn navbtn" data-week="${wk.prev_n || ''}" ${wk.prev_n ? '' : 'disabled'} aria-label="Önceki hafta">‹</button>
          <button type="button" class="btn navbtn" data-week="${wk.next_n || ''}" ${wk.next_n ? '' : 'disabled'} aria-label="Sonraki hafta">›</button>
          ${wk.n !== cur.n ? `<button type="button" class="btn small" data-week="${cur.n}">Bu haftaya dön</button>` : ''}
          <span class="muted mono">${calIdx}. hafta / ${state.weeks.length} · ${esc(wk.dates)}</span>
        </div>
        <h1>${esc(label)}: ${esc(shortTitle(wk.title))}</h1>
        <p class="sub"><span>${esc(wk.badge || '')}</span></p>
      </div>
      <section class="yearmap" aria-labelledby="ym"><h2 id="ym">Yıl haritası</h2>
        <div class="cells">${cells}</div>
        <div class="legend"><span><i style="background:var(--line)"></i>Okul + bootcamp</span><span><i style="background:var(--okul)"></i>Sınav kampı</span><span><i style="background:var(--boot-soft);box-shadow:inset 0 0 0 1px var(--boot)"></i>Okul yok, tam bootcamp</span><span><i style="outline:2px solid var(--ink)"></i>Bu hafta</span></div>
      </section>
      <div class="meters">${meters(totals(allBlocks), ' bu hafta')}</div>
      <section aria-labelledby="dh"><h2 id="dh">Günler</h2><div class="days">${dayCards}</div></section>
      ${wk.plain ? `<p>${esc(wk.plain)}</p>` : ''}
      <details class="sec" id="sec-topic"><summary>Haftanın konusu ve kaynakları</summary><div class="inner">
        ${wk.goal ? `<h4>Ana hedef</h4><p>${esc(wk.goal)}</p>` : ''}${wk.why ? `<p class="muted"><b>Neden bu hafta:</b> ${esc(wk.why)}</p>` : ''}
        <h4>Konular</h4>${ul(wk.topics)}
        <h4>Kaynaklar</h4>${(wk.resources || []).length ? `<div class="links">${wk.resources.map(r => `<a href="${safeUrl(r[3])}" target="_blank" rel="noopener"><span>${esc(r[2])}${r[1] ? `<small>${esc(r[1])}</small>` : ''}</span></a>`).join('')}</div>` : '<p class="muted">—</p>'}
        <h4>Practice</h4>${ul(wk.practice)}
        ${wk.assignment ? `<h4>Assignment</h4><p>${esc(wk.assignment)}</p>` : ''}${wk.project ? `<h4>Project</h4><p>${esc(wk.project)}</p>` : ''}
        ${wk.uni ? `<h4>Okul ile bağ</h4><p>${esc(wk.uni)}</p>` : ''}
        <label class="check"><input type="checkbox" class="labsw" data-k="lab_week" ${wk.lab_week ? 'checked' : ''}> Bu hafta Fizik I Lab var (Pazartesi)</label>
        <label class="check"><input type="checkbox" class="labsw" data-k="lab2_week" ${wk.lab2_week ? 'checked' : ''}> Bu hafta Fizik II Lab var (Perşembe)</label>
        <p class="muted">İki lab dönüşümlü, ikisi de iki haftada bir. Bir hafta kaydıysa buradan düzelt.</p>
      </div></details>
      ${(wk.kind || 'content') === 'content' ? `<a class="btn" href="#/questions/week/${wk.n}">Bu haftanın soruları (kendini test et)</a>` : ''}
      ${(wk.gate || []).length ? `<details class="sec gate" id="sec-gate"><summary>Mastery Gate (${wk.gate.filter(g => g.checked).length}/${wk.gate.length})</summary><div class="inner">
        <p class="muted">Bir sonraki haftaya geçmeden bunları bakmadan yapabilmelisin.</p>
        ${wk.gate.map(g => `<label><input type="checkbox" data-gate="${g.idx}" ${g.checked ? 'checked' : ''}><span>${esc(g.text)}</span></label>`).join('')}</div></details>` : ''}
      <details class="sec" id="sec-review" ${section === 'review' ? 'open' : ''}><summary>Haftalık değerlendirme</summary><div class="inner" id="review">
        <div class="grid"><label class="f">Gerçek deep-work saati<input data-rv="hours" type="number" step="0.5" min="0" inputmode="decimal" value="${esc(rv.hours ?? '')}"></label>
          <label class="f">Çözülen problem/egzersiz<input data-rv="problems" type="number" min="0" inputmode="numeric" value="${esc(rv.problems ?? '')}"></label>
          <label class="f">Mastery Gate geçiyor mu?<select data-rv="gate"><option value="">—</option>${['Evet', 'Kısmen', 'Hayır'].map(v => `<option ${rv.gate === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label></div>
        <label class="f">En zorlandığım 3 konu<textarea data-rv="hard" rows="2">${esc(rv.hard || '')}</textarea></label>
        <label class="f">Açıklayamadığım konu<textarea data-rv="cannot" rows="2">${esc(rv.cannot || '')}</textarea></label>
        <label class="f">Sürekli yaptığım hatalar<textarea data-rv="errors" rows="2">${esc(rv.errors || '')}</textarea></label>
        <div class="grid">${scoreSel('concept', 'Concept understanding')}${scoreSel('coding', 'Coding independently')}${scoreSel('debugging', 'Debugging')}${scoreSel('problem', 'Problem solving')}${scoreSel('consistency', 'Consistency')}</div>
        <div class="row"><button type="button" class="btn primary" id="rvsave">Kaydet</button></div></div></details>
      <details class="sec" id="sec-past"><summary>Geçmiş değerlendirmeler</summary><div class="inner" id="past"><p class="muted">Yükleniyor…</p></div></details>
    </div>`;
    if (section === 'review') setTimeout(() => $('#sec-review').scrollIntoView({ block: 'start' }), 0);
    bindWeek(wk);
  }

  function bindWeek(wk) {
    main.onclick = async e => {
      const w = e.target.closest('[data-week]');
      if (w && w.dataset.week) { location.hash = '#/week/' + w.dataset.week; return; }
      const go = e.target.closest('[data-go]');
      if (go) { location.hash = '#/today/' + go.dataset.go; return; }
      if (e.target.id === 'rvsave') {
        const body = { scores: {} };
        $$('[data-rv]').forEach(i => { body[i.dataset.rv] = i.value; });
        $$('[data-score]').forEach(i => { body.scores[i.dataset.score] = i.value; });
        if (await save('/api/review/' + wk.n, body)) toast('Değerlendirme kaydedildi');
      }
    };
    main.onchange = async e => {
      const t = e.target;
      if (t.classList.contains('labsw')) { if (await save(`/api/week/${wk.n}/lab`, { [t.dataset.k]: t.checked })) renderWeek(wk.n); else t.checked = !t.checked; }
      else if (t.dataset.gate !== undefined) {
        if (await save('/api/gate', { week_n: wk.n, idx: +t.dataset.gate, checked: t.checked })) {
          const g = wk.gate.find(x => x.idx === +t.dataset.gate); g.checked = t.checked;
          $('#sec-gate summary').textContent = `Mastery Gate (${wk.gate.filter(x => x.checked).length}/${wk.gate.length})`;
        } else t.checked = !t.checked;
      }
    };
    $('#sec-past').addEventListener('toggle', async ev => {
      const det = ev.currentTarget;
      if (!det.open || det.dataset.loaded) return;
      det.dataset.loaded = '1';
      try {
        const list = await api('/api/reviews');
        $('#past').innerHTML = list.length ? `<div class="tblwrap"><table class="tbl"><thead><tr><th>Hafta</th><th>Saat</th><th>Problem</th><th>Blok</th><th>Gate</th><th>Concept</th><th>Coding</th><th>Debug</th><th>Problem s.</th><th>Consist.</th><th>Zor konular</th><th>Hatalar</th></tr></thead><tbody>
          ${list.map(r => `<tr><td>${r.week_n > 100 ? 'Kamp' : 'H' + r.week_n}<br><span class="muted mono">${esc(r.dates)}</span></td><td>${esc(r.hours ?? '')}</td><td>${esc(r.problems ?? '')}</td><td>${r.blocks_done}/${r.blocks_total}</td><td>${esc(r.gate || '')}</td>${['concept', 'coding', 'debugging', 'problem', 'consistency'].map(k => `<td>${esc(r.scores[k] || '')}</td>`).join('')}<td>${esc(r.hard || '')}</td><td>${esc(r.errors || '')}</td></tr>`).join('')}</tbody></table></div>`
          : '<p class="muted">Henüz değerlendirme yok.</p>';
      } catch (err) { delete det.dataset.loaded; $('#past').innerHTML = `<p class="muted">Yüklenemedi: ${esc(err.message)}</p>`; }
    });
  }

  // =====================================================================
  // ÖDEVLER
  // =====================================================================
  async function renderAssignments() {
    const [list, courses] = await Promise.all([api('/api/assignments'), api('/api/courses')]);
    const open = sortOpen(list);
    const shown = state.assignFilter === 'open' ? open : list;
    const row = a => { const d = dueInfo(a); return `<article class="card assign ${a.status !== 'open' ? 'done' : ''}" data-id="${a.id}">
      <span class="due ${a.status === 'open' ? d.cls : 'ok'}">${esc(d.txt)}</span>
      <div><div><b>${esc(a.course || '')}</b> ${a.url ? `<a href="${safeUrl(a.url)}" target="_blank" rel="noopener">${esc(a.title)}</a>` : esc(a.title)}</div>
        <div class="muted">${esc(SRC[a.source] || a.source)}${a.status !== 'open' ? ' · ' + (a.status === 'done' ? 'yapıldı' : 'yok sayıldı') : ''}${a.description && !(a.source === 'lms_homework' && a.due) && !(a.source === 'mail' && a.details) ? ' · ' + esc(a.description) : ''}</div>
        ${detailsHtml(a.details)}</div>
      <div class="acts">${a.status === 'open' ? `<label class="setdue">Teslim<input type="datetime-local" class="a-setdue" value="${esc((a.due || '').slice(0, 16))}"></label><button type="button" class="btn small" data-st="done">Yapıldı</button><button type="button" class="btn small" data-st="ignored">Yok say</button>` : '<button type="button" class="btn small" data-st="open">Geri al</button>'}</div></article>`; };
    main.innerHTML = `<div class="page">
      <h1>Ödevler</h1>
      <p class="muted">LMS ödevleri, LMS takvimi, maillerden çıkan işler ve elle eklediklerin. Kırmızı: süresi geçti; turuncu: 3 günden az kaldı.</p>
      <div class="seg" role="group" aria-label="Filtre">
        <button type="button" class="btn small" data-filter="open" aria-pressed="${state.assignFilter === 'open'}">Açık (${open.length})</button>
        <button type="button" class="btn small" data-filter="all" aria-pressed="${state.assignFilter === 'all'}">Tümü (${list.length})</button></div>
      ${shown.map(row).join('') || '<div class="empty">Kayıt yok.</div>'}
      <details class="sec"><summary>Elle ödev ekle</summary><div class="inner">
        <div class="grid"><label class="f">Ders<select id="a-course"><option value="">Ders yok</option>${courses.map(c => `<option value="${esc(c.code)}">${esc(c.code)} · ${esc(c.name)}</option>`).join('')}</select></label>
          <label class="f">Başlık<input id="a-title" placeholder="Ödev 1 teslim"></label><label class="f">Teslim<input id="a-due" type="datetime-local"></label></div>
        <div class="row"><button type="button" class="btn primary" id="a-add">Ekle</button></div></div></details>
    </div>`;
    main.onclick = async e => {
      const f = e.target.closest('[data-filter]');
      if (f) { state.assignFilter = f.dataset.filter; renderAssignments(); return; }
      const st = e.target.closest('[data-st]');
      if (st) { if (await save('/api/assignments/' + st.closest('[data-id]').dataset.id, { status: st.dataset.st })) { refreshStatus(); renderAssignments(); } return; }
      if (e.target.id === 'a-add') {
        const title = $('#a-title').value.trim();
        if (!title) { toast('Ödev başlığı gerekli'); $('#a-title').focus(); return; }
        if (await save('/api/assignments', { course: $('#a-course').value, title, due: $('#a-due').value || null })) { toast('Ödev eklendi'); refreshStatus(); renderAssignments(); }
      }
    };
    // LMS'te tarihi olmayan ödevler (ör. dosya olarak konan "Homework") için teslim tarihini elle gir.
    main.onchange = async e => {
      if (!e.target.classList.contains('a-setdue')) return;
      if (await save('/api/assignments/' + e.target.closest('[data-id]').dataset.id, { due: e.target.value })) { toast('Teslim tarihi kaydedildi'); renderAssignments(); }
    };
  }

  // =====================================================================
  // NOTLAR (kendi notların + son mailler + LMS'e eklenenler)
  // =====================================================================
  async function renderNotes() {
    const [notes, mails, lms] = await Promise.all([api('/api/notes'), api('/api/mails?limit=30'), api('/api/lms?limit=30')]);
    const dt = s => (s ? utc(s).toLocaleString('tr-TR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');
    main.innerHTML = `<div class="page">
      <h1>Notlar</h1>
      <details class="sec"><summary>Yeni not</summary><div class="inner">
        <label class="f">Başlık<input id="n-title"></label>
        <label class="f">Not<textarea id="n-body" rows="3"></textarea></label>
        <div class="row"><button type="button" class="btn primary" id="n-add">Ekle</button></div></div></details>
      ${notes.map(n => `<article class="card" data-note="${n.id}"><div class="row"><span class="badge">${n.kind === 'system' ? 'sistem' : 'ben'}</span>${n.course ? `<b>${esc(n.course)}</b>` : ''}<b>${esc(n.title)}</b><span class="muted mono">${dt(n.created_at)}</span></div>
        <div style="white-space:pre-wrap">${esc(n.body)}</div>
        <div class="row"><button type="button" class="btn small n-pin" aria-pressed="${n.pinned}">${n.pinned ? 'Sabit' : 'Sabitle'}</button><button type="button" class="btn small n-del">Sil</button></div></article>`).join('') || '<div class="empty">Not yok.</div>'}
      <h2>Son mailler</h2>
      ${mails.map(m => `<article class="card" data-mail="${m.id}" style="${m.read ? 'opacity:.7' : ''}"><div class="row">${m.importance === 'high' ? '<span class="badge high">önemli</span>' : ''}${m.category ? `<span class="badge">${esc(m.category)}</span>` : ''}<b>${esc(m.subject)}</b><span class="muted mono">${dt(m.received)}</span></div>
        <div class="muted">${esc(m.sender)}</div><div>${esc(m.summary || m.preview || '')}</div>${m.action ? `<div><b>Yapılacak:</b> ${esc(m.action)}${m.action_due ? ' · ' + esc(m.action_due.slice(0, 10)) : ''}</div>` : ''}
        ${m.read ? '' : '<div class="row"><button type="button" class="btn small m-read">Okundu</button></div>'}</article>`).join('') || '<div class="empty">Mail senkronu henüz yok (Outlook bağlantısı bekleniyor).</div>'}
      <h2>LMS'e son eklenenler</h2>
      ${lms.map(i => `<article class="card" data-lms="${i.id}">${matCard(i)}<div class="row"><span class="muted mono">${dt(i.first_seen)}</span>${i.seen ? '' : '<button type="button" class="btn small l-seen">Gördüm</button>'}</div></article>`).join('') || '<div class="empty">LMS senkronu henüz çalışmadı.</div>'}
    </div>`;
    main.onclick = async e => {
      const t = e.target.closest('button'); if (!t) return;
      if (t.id === 'n-add') {
        if (!$('#n-body').value.trim() && !$('#n-title').value.trim()) { toast('Not boş'); return; }
        if (await save('/api/notes', { title: $('#n-title').value || 'Not', body: $('#n-body').value })) renderNotes();
        return;
      }
      const note = t.closest('[data-note]');
      if (note && t.classList.contains('n-pin')) { if (await save('/api/notes/' + note.dataset.note, { pinned: t.getAttribute('aria-pressed') !== 'true' })) renderNotes(); return; }
      if (note && t.classList.contains('n-del')) { if (confirm('Bu not silinsin mi?') && await save('/api/notes/' + note.dataset.note, { delete: true })) renderNotes(); return; }
      if (t.classList.contains('m-read')) { if (await save(`/api/mails/${t.closest('[data-mail]').dataset.mail}/read`, {})) { refreshStatus(); renderNotes(); } return; }
      if (t.classList.contains('l-seen')) { if (await save(`/api/lms/${t.closest('[data-lms]').dataset.lms}/seen`, {})) { refreshStatus(); renderNotes(); } }
    };
  }

  // =====================================================================
  // SORULAR (pekiştirme: hoca PDF'i başına 15 soru + bootcamp haftası soruları)
  // =====================================================================
  const KIND = { recall: 'Hatırla', mcq: 'Çoktan seçmeli', problem: 'Uygula', explain: 'Bakmadan anlat' };
  const scoreTxt = x => (x.total ? `${x.correct}/${x.total} doğru${x.answered < x.total ? ` · ${x.total - x.answered} cevaplanmadı` : ''}` : '');

  async function renderQuestions(kind, id) {
    if (kind === 'item' && /^\d+$/.test(id || '')) return renderQuiz(`/api/questions/item/${id}`, { item: +id });
    if (kind === 'week' && /^\d+$/.test(id || '')) return renderQuiz(`/api/questions/week/${id}`, { week: +id });
    const d = await api('/api/questions');
    // Listede kısa durum: başlanmadıysa soru sayısı, başlandıysa doğru/toplam.
    const st = x => `<span class="qst ${x.total && x.answered === x.total ? 'done' : ''}">${!x.total ? (x.quiz === 'none' ? 'üretilemedi' : 'soru yok') : x.answered ? `${x.correct}/${x.total} doğru` : `${x.total} soru`}</span>`;
    main.innerHTML = `<div class="page">
      <h1>Sorular</h1>
      <p class="muted">Bir PDF'i ya da bootcamp haftasını bitirince buradan kendini test et. Önce bakmadan cevapla, sonra kontrol et. Yanlışların, tekrar etmen gereken yerler.</p>
      ${d.ai ? '' : '<p class="note-lab">Model anahtarı (GEMINI_API_KEY) yok: ders PDF\'leri için soru üretilemez. Bootcamp soruları çalışır.</p>'}
      <h2>Ders PDF'leri</h2>
      ${d.courses.map(c => `<details class="sec"><summary>${esc(c.code)} · ${esc(c.name)} <span class="muted">(${c.items.length} dosya)</span></summary><div class="inner qlist">
        ${c.items.map(i => `<a class="qrow" href="#/questions/item/${i.id}"><span>${esc(i.name)}</span>${st(i)}</a>`).join('')}</div></details>`).join('') || '<div class="empty">LMS\'ten henüz dosya gelmedi.</div>'}
      <h2>Bootcamp haftaları</h2>
      <p class="muted">Bootcamp soruları planından gelir (konular + Mastery Gate); yapay zekâ kullanılmaz. Cevabı haftanın resmi kaynağında kontrol edersin.</p>
      <div class="qlist">${d.weeks.map(w => `<a class="qrow" href="#/questions/week/${w.n}"><span>Hafta ${w.n} · ${esc(w.title)}</span>${w.total ? st(w) : '<span class="qst">başla</span>'}</a>`).join('') || '<div class="empty">Bootcamp henüz başlamadı.</div>'}</div>
    </div>`;
  }

  function qCard(q) {
    const answered = q.result !== null && q.result !== undefined;
    const shown = answered || state.revealed.has(q.id);
    const res = answered ? `<span class="tag ${q.result ? 'ok' : 'bad'}">${q.result ? 'doğru' : 'yanlış'}</span>` : '';
    let body;
    if (q.kind === 'mcq') {
      body = `<div class="choices" role="group" aria-label="Şıklar">${q.choices.map((c, i) => {
        const cls = !answered ? '' : String(i) === q.answer ? 'right' : String(i) === q.user_answer ? 'wrong' : '';
        return `<button type="button" class="choice ${cls}" data-pick="${i}" ${answered ? 'disabled' : ''}><b>${'ABCD'[i]}</b> ${esc(c)}</button>`; }).join('')}</div>
        ${answered && q.explanation ? `<p class="why">${esc(q.explanation)}</p>` : ''}`;
    } else {
      body = `<label class="f">Cevabın (önce bakmadan yaz; kağıda da yazabilirsin)<textarea class="q-ans" rows="2">${esc(q.user_answer || '')}</textarea></label>
        ${shown ? `<div class="ansbox"><p class="k2">${q.kind === 'explain' ? 'Nasıl kontrol edersin' : 'Örnek cevap'}</p><p class="pre">${esc(q.answer)}</p>${q.explanation ? `<p class="why">${esc(q.explanation)}</p>` : ''}</div>
          <div class="row"><button type="button" class="btn small yes" data-grade="1" aria-pressed="${q.result === true}">Bildim</button><button type="button" class="btn small no" data-grade="0" aria-pressed="${q.result === false}">Bilemedim</button></div>`
        : '<div class="row"><button type="button" class="btn small" data-reveal>Cevabı göster</button></div>'}`;
    }
    return `<article class="card q ${answered ? (q.result ? 'good' : 'miss') : ''}" data-q="${q.id}">
      <div class="row"><span class="badge">${q.idx}</span><span class="muted">${esc(KIND[q.kind] || q.kind)}${q.topic ? ' · ' + esc(q.topic) : ''}</span>${res}</div>
      <p class="pre qtext">${esc(q.question)}</p>${body}</article>`;
  }

  async function renderQuiz(path, ref) {
    const d = await api(path);
    const qs = d.questions;
    const stats = { total: qs.length, answered: qs.filter(q => q.result !== null).length, correct: qs.filter(q => q.result === true).length };
    const head = d.item
      ? `<h1>${esc(d.item.course)} · ${esc(d.item.name)}</h1><div class="row"><a class="btn small" href="${safeUrl(d.item.url)}" target="_blank" rel="noopener">Hocanın dosyası (LMS)</a>${d.item.explainer_url ? `<a class="btn small" href="${safeUrl(d.item.explainer_url)}" target="_blank" rel="noopener">Konu anlatımı (PDF)</a>` : ''}</div>`
      : `<h1>Hafta ${d.week.n} · ${esc(d.week.title)}</h1><p class="muted">Bootcamp soruları planından gelir, yapay zekâ yok. Bakmadan cevapla, sonra kaynaktan kontrol et: ${(d.week.resources || []).slice(0, 3).map(r => `<a href="${safeUrl(r[1])}" target="_blank" rel="noopener">${esc(r[0])}</a>`).join(', ')}</p>`;
    const empty = d.item ? (d.ai
      ? `<div class="empty"><p>Bu dosyanın soruları henüz yok. Worker zamanla kendisi üretir; hemen istersen:</p><button type="button" class="btn primary" id="q-gen">15 soruyu şimdi üret (yaklaşık 1 dakika)</button></div>`
      : '<div class="empty">Model anahtarı yok; soru üretilemiyor.</div>') : '<div class="empty">Bu hafta için planda konu yok.</div>';
    main.innerHTML = `<div class="page quiz"><a class="btn small back" href="#/questions">← Sorular</a>${head}
      ${qs.length ? `<div class="row score"><b>${esc(scoreTxt(stats))}</b><button type="button" class="btn small" id="q-reset">Baştan çöz</button></div>` : ''}
      ${qs.map(qCard).join('') || empty}</div>`;
    const byId = id => qs.find(q => q.id === +id);
    const redraw = q => { const el = $(`[data-q="${q.id}"]`); el.outerHTML = qCard(q);
      const st = { total: qs.length, answered: qs.filter(x => x.result !== null).length, correct: qs.filter(x => x.result === true).length };
      const sc = $('.score b'); if (sc) sc.textContent = scoreTxt(st); };
    const post = async (q, body) => { try { Object.assign(q, await api('/api/question/' + q.id, body)); redraw(q); } catch (e) { toast('Kaydedilemedi: ' + e.message); } };
    main.onclick = async e => {
      const gen = e.target.closest('#q-gen');
      if (gen) {
        gen.disabled = true; gen.textContent = 'Üretiliyor… (sayfadan çıkma)';
        try { await api(`/api/questions/item/${ref.item}/generate`, {}); renderQuiz(path, ref); }
        catch (err) { gen.disabled = false; gen.textContent = '15 soruyu şimdi üret'; toast('Üretilemedi: ' + err.message); }
        return;
      }
      if (e.target.closest('#q-reset')) {
        if (confirm('Cevapların silinip baştan çözülsün mü?') && await save('/api/questions/reset', ref)) { qs.forEach(q => state.revealed.delete(q.id)); renderQuiz(path, ref); }
        return;
      }
      const card = e.target.closest('[data-q]'); if (!card) return;
      const q = byId(card.dataset.q);
      const pick = e.target.closest('[data-pick]');
      if (pick && !pick.disabled) { await post(q, { user_answer: pick.dataset.pick }); return; }
      if (e.target.closest('[data-reveal]')) {
        state.revealed.add(q.id); const ta = $('.q-ans', card); q.user_answer = ta ? ta.value : q.user_answer;
        if (q.user_answer) await save('/api/question/' + q.id, { user_answer: q.user_answer });
        redraw(q); return;
      }
      const g = e.target.closest('[data-grade]');
      if (g) { const ta = $('.q-ans', card); await post(q, { user_answer: ta ? ta.value : null, result: g.dataset.grade === '1' }); }
    };
    main.onchange = e => {
      if (!e.target.classList.contains('q-ans')) return;
      const q = byId(e.target.closest('[data-q]').dataset.q); q.user_answer = e.target.value;
      save('/api/question/' + q.id, { user_answer: e.target.value });
    };
  }

  // =====================================================================
  // yönlendirme
  // =====================================================================
  function parseHash() {
    const p = location.hash.replace(/^#\/?/, '').split('/');
    const tab = ['today', 'week', 'assignments', 'notes', 'questions'].includes(p[0]) ? p[0] : 'today';
    return { tab, arg: p[1] || null, sub: p[2] || null };
  }
  let lastTab = null;
  async function render() {
    const { tab, arg, sub } = parseHash();
    $$('#tabs button').forEach(b => { if (b.dataset.tab === tab) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); });
    const titles = { today: 'Bugün', week: 'Hafta', assignments: 'Ödevler', notes: 'Notlar', questions: 'Sorular' };
    document.title = `${titles[tab]} · studyhub`;
    main.onclick = null; main.onchange = null;
    try {
      if (tab === 'today') await renderToday(/^\d{4}-\d\d-\d\d$/.test(arg || '') ? arg : todayISO());
      else if (tab === 'week') await renderWeek(arg && /^\d+$/.test(arg) ? +arg : null, sub);
      else if (tab === 'assignments') await renderAssignments();
      else if (tab === 'questions') await renderQuestions(arg, sub);
      else await renderNotes();
    } catch (e) {
      main.innerHTML = `<div class="empty" role="alert">Yüklenemedi: ${esc(e.message)} <button type="button" class="btn small" id="retry">Tekrar dene</button></div>`;
      $('#retry').onclick = render;
    }
    if (tab !== lastTab) { if (lastTab !== null) { main.focus({ preventScroll: true }); window.scrollTo(0, 0); } lastTab = tab; }
  }
  $('#tabs').addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    location.hash = '#/' + b.dataset.tab;
  });
  window.addEventListener('hashchange', render);
  render(); refreshStatus(); setInterval(refreshStatus, 60000);
})();
