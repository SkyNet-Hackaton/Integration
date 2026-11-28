'use strict';

const $ = (sel) => document.querySelector(sel);
const num = (n) => String(n ?? 0).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
const plural = (n, one, few, many) => {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
};
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[c]));

const state = { knowledge: null, cards: null, filter: 'all', lastQuery: '' };

const KIND_LABELS = {
  guide: 'инструкция',
  case_reference: 'пример · справка',
  case_guidance: 'пример · подсказка',
  synthetic: 'демо-документ',
};

const CATEGORY_LABELS = {
  billing: 'оплата',
  connection: 'подключение',
  equipment: 'оборудование',
  technical: 'техника',
  other: 'другое',
};

const PROBE_TITLES = {
  guide_internet_one_device: 'инструкция · интернет на одном устройстве',
  guide_internet_all_devices: 'инструкция · интернет на всех устройствах',
  guide_slow_wifi: 'инструкция · медленный вай-фай',
  payment_methods: 'справка · способы оплаты',
};

const categoryLabel = (value) => CATEGORY_LABELS[value] || value;
const kindLabel = (value) => KIND_LABELS[value] || value;

async function getJSON(url) {
  const response = await fetch(url, { headers: { Accept: 'application/json' } });
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return response.json();
}

async function postJSON(url, payload) {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return response.json();
}

function bytes(value) {
  if (value < 1024) return `${value} Б`;
  return `${(value / 1024).toFixed(1).replace('.', ',')} КБ`;
}

function kindTag(kind) {
  return `<span class="tag ${esc(kind)}">${esc(kindLabel(kind))}</span>`;
}

function statusTags(doc) {
  const tags = [];
  if (doc.approved) tags.push('<span class="tag approved">проверено</span>');
  if (doc.kind === 'guide' && doc.synthetic) tags.push('<span class="tag synthetic">демо-инструкция</span>');
  else if (doc.synthetic) tags.push('<span class="tag synthetic-doc">демо</span>');
  if (!tags.length) tags.push('<span class="tag demo">пример</span>');
  return tags.join('');
}

function renderKpis() {
  const s = state.knowledge.stats;
  $('#kpis').innerHTML = `
    <article class="kpi accent">
      <div class="label">Документов в базе</div>
      <div class="value">${num(s.documents)}</div>
      <div class="foot"><span>файл knowledge.json</span><code>${bytes(s.bytes)}</code></div>
    </article>
    <article class="kpi">
      <div class="label">Фрагментов слов</div>
      <div class="value">${num(s.features)}</div>
      <div class="foot"><span>в таблице сравнения</span><code>${s.matrix[0]} × ${num(s.matrix[1])}</code></div>
    </article>
    <article class="kpi">
      <div class="label">Учебных инструкций</div>
      <div class="value">${s.synthetic_guides}<small> ${plural(s.synthetic_guides, 'инструкция', 'инструкции', 'инструкций')}</small></div>
      <div class="foot"><span>помечены как демо</span><code>3 в доступе</code></div>
    </article>
    <article class="kpi">
      <div class="label">Проверенных ответов</div>
      <div class="value">${s.approved}</div>
      <div class="foot"><span>остальное — примеры</span><code>${s.by_kind.case_guidance || 0} подсказки</code></div>
    </article>`;
}

function renderIntegrity() {
  const k = state.knowledge;
  const s = k.stats;
  const i = k.integrity;
  const short = (hash) => `${hash.slice(0, 12)}…${hash.slice(-8)}`;
  const analyzer = k.index.analyzer === 'char_wb' ? 'по фрагментам слов' : k.index.analyzer;
  $('#heroHash').textContent = s.sha256;
  $('#stampFile').textContent = 'data/knowledge.json';
  const match = $('#hashMatch');
  if (i.match) {
    match.className = 'check ok';
    match.textContent = 'совпадает';
  } else {
    match.className = 'check bad';
    match.textContent = 'не совпадает';
  }
  $('#integrityBody').innerHTML = `
    <div class="irow"><span class="k">Файл базы</span><span class="v"><code>${esc(i.file)}</code></span></div>
    <div class="irow"><span class="k">Отпечаток на диске</span><span class="v" title="${esc(i.local_sha256)}"><code>${esc(short(i.local_sha256))}</code></span></div>
    <div class="irow"><span class="k">Отпечаток в сервисе</span><span class="v" title="${esc(i.container_sha256)}"><code>${esc(short(i.container_sha256))}</code></span></div>
    <div class="irow"><span class="k">Сравнение</span><span class="v">${i.match ? '<span class="badge-ok">файлы одинаковые</span>' : '<b style="color:var(--danger)">файлы различаются</b>'}</span></div>
    <div class="irow"><span class="k">Как сравнивает</span><span class="v"><b>${esc(k.index.type)}</b> · ${esc(analyzer)} ${esc(k.index.ngram_range.join('–'))} символа</span></div>
    <p class="panel-note">SHA-256 — отпечаток файла: если он совпал, база не подменена. TF-IDF сравнивает вопрос с документами по словам и фрагментам, а не по смыслу.</p>`;
  $('#stamp').textContent = `снимок ${i.checked_at}`;
}

function renderPipeline() {
  const s = state.knowledge.stats;
  const nodes = document.querySelectorAll('#pipeline li small');
  if (nodes[0]) nodes[0].textContent = `${s.documents} документов`;
  if (nodes[1]) nodes[1].textContent = `${s.matrix[0]} × ${num(s.features)}`;
  if (nodes[2]) nodes[2].textContent = 'похожесть ≥ 0.08';
  if (nodes[3]) nodes[3].textContent = 'одна инструкция';
  if (nodes[4]) nodes[4].textContent = 'только 3 разрешённых';
  if (nodes[5] && state.cards) {
    const n = state.cards.linked.length;
    nodes[5].textContent = `${n} ${plural(n, 'карточка', 'карточки', 'карточек')}`;
  }
}

function renderCards() {
  if (!state.cards) {
    $('#cardBody').innerHTML = '<div class="empty">CRM недоступна — список карточек не загружен.</div>';
    $('#cardCount').textContent = 'нет связи';
    return;
  }
  const { total, linked } = state.cards;
  $('#cardCount').textContent = `${linked.length} из ${total}`;
  if (!linked.length) {
    $('#cardBody').innerHTML = '<div class="empty">В CRM пока нет карточек со ссылкой на базу знаний.</div>';
    return;
  }
  const rows = linked.map((card) => {
    const refs = card.knowledge_refs.length
      ? card.knowledge_refs.map((id) => `<code title="ID документа в базе">${esc(id)}</code>`).join('')
      : (card.guide_id ? `<code title="ID инструкции">${esc(card.guide_id)}</code>` : '<span class="tag muted">без ссылки</span>');
    const outcome = card.outcome === 'resolved' ? 'решено'
      : card.outcome === 'unresolved' ? 'не решено'
      : card.guide_id ? esc(card.outcome || 'ответ по инструкции') : '';
    return `<div class="card-row">
      <span class="cid" title="ID карточки">${esc(card.id.slice(0, 8))}</span>
      <span class="cat">${esc(categoryLabel(card.category))}</span>
      <span class="refs">${refs}</span>
      <span class="out">${outcome}</span>
    </div>`;
  }).join('');
  $('#cardBody').innerHTML = `
    <div class="cards-summary">В <b>${linked.length}</b> из ${total} карточек есть ссылка на документ или инструкцию — по ней видно, откуда взялся ответ.</div>
    ${rows}
    <p class="panel-note">Названия в зелёных рамках — ID документов из базы знаний. Это технический след: он показывает, что ответ не выдуман, а связан с конкретным документом.</p>`;
}

function renderTable() {
  const docs = state.knowledge.documents.filter((doc) => {
    if (state.filter === 'all') return true;
    if (state.filter === 'approved') return doc.approved;
    if (state.filter === 'synthetic') return doc.synthetic;
    return doc.kind === state.filter;
  });
  $('#tableBody').innerHTML = docs.map((doc) => {
    const steps = doc.steps.length
      ? `<div class="st"><b>Что сделать · ${doc.steps.length} ${plural(doc.steps.length, 'шаг', 'шага', 'шагов')}</b><ol>${doc.steps.map((s) => `<li>${esc(s)}</li>`).join('')}</ol></div>`
      : '';
    return `<div class="doc">
      <div class="trow" role="button" tabindex="0" aria-expanded="false" data-id="${esc(doc.id)}">
        <span class="id">${esc(doc.id)}</span>
        <span class="title">${esc(doc.title)}</span>
        <span class="cat">${esc(categoryLabel(doc.category))}</span>
        <span class="kind">${esc(kindLabel(doc.kind))}</span>
        <span class="status">${statusTags(doc)}</span>
        <span class="chev">›</span>
      </div>
      <div class="detail" hidden>
        <div class="detail-inner">
          <div>
            <p>${esc(doc.text)}</p>
            <div class="kw"><b>Слова для поиска</b>${esc(doc.keywords)}</div>
          </div>
          ${steps}
        </div>
      </div>
    </div>`;
  }).join('');
  const totals = state.knowledge.stats.by_kind;
  const examples = (totals.case_guidance || 0) + (totals.case_reference || 0);
  const total = state.knowledge.stats.documents;
  $('#tableCount').textContent = docs.length === total
    ? `Показаны все ${total} документов · инструкций ${totals.guide || 0} · примеров ${examples}`
    : `Показано ${docs.length} из ${total} документов`;
}

function bindTable() {
  const body = $('#tableBody');
  const toggle = (row) => {
    const detail = row.nextElementSibling;
    const open = !detail.hidden;
    detail.hidden = open;
    row.classList.toggle('open', !open);
    row.setAttribute('aria-expanded', String(!open));
  };
  body.addEventListener('click', (event) => {
    const row = event.target.closest('.trow');
    if (row) toggle(row);
  });
  body.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    const row = event.target.closest('.trow');
    if (!row) return;
    event.preventDefault();
    toggle(row);
  });
}

function renderResults(retrieved) {
  if (!retrieved.length) {
    $('#results').innerHTML = '<div class="empty">Ни один документ не набрал похожесть 0.08. Это честный ответ «не знаю»: AI не выдумывает инструкцию, если подходящей темы нет.</div>';
    return;
  }
  const top = retrieved[0].score || 1;
  $('#results').innerHTML = retrieved.map((doc, index) => {
    const tags = [];
    tags.push(kindTag(doc.kind));
    if (doc.approved) tags.push('<span class="tag approved">проверено</span>');
    if (doc.kind === 'guide' && doc.synthetic) tags.push('<span class="tag synthetic">демо</span>');
    const width = Math.max(4, Math.round((doc.score / top) * 100));
    return `<article class="result ${index === 0 ? 'top' : ''}" style="animation-delay:${index * 45}ms">
      <span class="rank">${index + 1}</span>
      <div class="result-main">
        <div class="result-title"><b>${esc(doc.title)}</b></div>
        <div class="result-id"><span>${esc(doc.id)}</span>${tags.join('')}</div>
      </div>
      <div class="score-wrap" title="Похожесть вопроса на документ: от 0 до 1">
        <div class="score">${doc.score.toFixed(4)}</div>
        <div class="bar"><i data-w="${width}"></i></div>
      </div>
    </article>`;
  }).join('');
  requestAnimationFrame(() => {
    document.querySelectorAll('.bar i').forEach((bar) => { bar.style.width = `${bar.dataset.w}%`; });
  });
}

function renderGuide(guide, query) {
  const tag = $('#guideTag');
  if (!guide) {
    tag.className = 'tag muted';
    tag.textContent = 'не выбрана';
    $('#guideBody').innerHTML = `<div class="null-state">
      <b>нет инструкции</b>
      <span><em>Вопрос «${esc(query)}» не про диагностику.</em> AI не выбрал сценарий, и Core продолжит обычный разговор. Это честный отказ, а не заранее заготовленный ответ.</span>
      <span class="tag muted">guide_id: null</span>
    </div>`;
    return;
  }
  tag.className = 'tag synthetic';
  tag.textContent = 'демо-инструкция';
  $('#guideBody').innerHTML = `
    <div class="guide-title">${esc(guide.title)}</div>
    <div class="guide-intro">${esc(guide.intro)}</div>
    <div class="steps">${guide.steps.map((step) => `<div class="step">${esc(step)}</div>`).join('')}</div>
    <div class="guide-meta"><span>ID инструкции</span><code>${esc(guide.guide_id)}</code><span class="tag synthetic">только эти шаги</span></div>
    <p class="guide-note">AI выбрал эту инструкцию, потому что она ближе всего к вопросу. Core произнесёт шаги по порядку и не будет придумывать свои.</p>`;
}

const PROBES = [
  'нет интернета на телефоне',
  'медленно грузит видео',
  'какие способы оплаты',
];

async function loadProbes() {
  try {
    const data = await Promise.all(PROBES.map((text) => postJSON('/api/search', { text })));
    $('#probesBody').innerHTML = data.map((item) => {
      const top = (item.retrieved || [])[0];
      const hasGuide = Boolean(item.guide);
      const title = top ? (PROBE_TITLES[top.id] || top.id) : '—';
      return `<div class="probe">
        <span class="pq" title="${esc(item.query)}">${esc(item.query)}</span>
        <span class="parrow">→</span>
        <code class="pid" title="${top ? esc(top.id) : ''}">${esc(title)}</code>
        <span class="pscore" title="Похожесть вопроса на документ">${top ? top.score.toFixed(4) : '—'}</span>
        <span class="pguide ${hasGuide ? 'ok' : 'none'}">${hasGuide ? 'инструкция' : 'нет'}</span>
      </div>`;
    }).join('');
  } catch (error) {
    $('#probesBody').innerHTML = `<div class="probes-loading">Не получилось загрузить контрольные вопросы: ${esc(error.message)}</div>`;
  }
}

async function runSearch(text) {
  const query = String(text || '').trim();
  if (!query) return;
  state.lastQuery = query;
  $('#query').value = query;
  const total = state.knowledge ? state.knowledge.stats.documents : 14;
  $('#results').innerHTML = `<div class="empty">Сравниваем вопрос с ${total} документами…</div>`;
  try {
    const data = await postJSON('/api/search', { text: query });
    $('#latency').innerHTML = `<b>${data.latency_ms}</b><span>мс</span>`;
    $('#searchAt').textContent = `запрос в ${data.at}`;
    renderResults(data.retrieved || []);
    renderGuide(data.guide, data.query || query);
  } catch (error) {
    $('#results').innerHTML = `<div class="empty">Поиск не работает: ${esc(error.message)}</div>`;
  }
}

async function load() {
  const results = await Promise.allSettled([getJSON('/api/knowledge'), getJSON('/api/cards')]);
  if (results[0].status === 'fulfilled') {
    state.knowledge = results[0].value;
    renderKpis();
    renderIntegrity();
    renderPipeline();
    renderTable();
  } else {
    $('#kpis').innerHTML = `<div class="empty" style="grid-column:1/-1">Не получилось получить данные о базе. Проверьте, что AI-сервис запущен на 127.0.0.1:8001.</div>`;
    $('#integrityBody').innerHTML = '<div class="empty">Нет данных о файле базы.</div>';
  }
  if (results[1].status === 'fulfilled') state.cards = results[1].value;
  renderCards();
  renderPipeline();
  loadProbes();
  if (state.knowledge) await runSearch(state.lastQuery || 'нет интернета на телефоне');
}

function boot() {
  const clock = () => { $('#clock').textContent = new Date().toLocaleTimeString('ru-RU'); };
  clock();
  setInterval(clock, 1000);

  $('#searchForm').addEventListener('submit', (event) => {
    event.preventDefault();
    runSearch($('#query').value);
  });
  $('#chips').addEventListener('click', (event) => {
    const chip = event.target.closest('[data-q]');
    if (chip) runSearch(chip.dataset.q);
  });
  $('#refresh').addEventListener('click', load);
  $('#filters').addEventListener('click', (event) => {
    const button = event.target.closest('[data-filter]');
    if (!button) return;
    state.filter = button.dataset.filter;
    document.querySelectorAll('#filters button').forEach((b) => b.classList.toggle('on', b === button));
    renderTable();
  });
  bindTable();
  load();
}

boot();
