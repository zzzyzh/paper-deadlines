'use strict';
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const safeUrl = v => { try { const u = new URL(v); return ['https:', 'http:'].includes(u.protocol) ? esc(u.href) : '#'; } catch { return '#'; } };

const KINDS = {abstract: '摘要截止', paper: '论文截止', supplementary: '补充材料截止', rebuttal: 'Rebuttal', review: '审稿意见',
  notification: '录用通知', camera: '终稿截止', conference: '会议', special: '特刊截止', other: '其他'};
const DEADLINES = ['abstract', 'paper', 'supplementary', 'rebuttal', 'camera', 'special'];
const SOURCES = {official: '官网', aideadlines: '补充来源', manual: '手动补充'};
const METHODS = {'dates-page': '官网 Dates 页面', 'pages': '官网页面', 'manual': '手动补充页面', 'links': '仅链接'};
const SUBS = ['ML', 'CV', 'NLP', 'RO'];
const RANKS = {A: 'CCF-A', B: 'CCF-B', C: 'CCF-C', N: '未收录'};
const TITLES = {deadlines: '会议截止', journals: '期刊投稿', submissions: '投稿记录', calendar: '日历导入', catalog: '会议与期刊目录', settings: '偏好与设置'};
const RESULT_NAMES = {pending: '等待', created: '已添加', updated: '已更新', existing: '已存在', unchanged: '无变化', failed: '失败', uncertain: '待核对'};
const SUB_STATUS = {
  planned: {label: '计划投稿', cls: 'planned'},
  submitted: {label: '已投稿', cls: 'submitted'},
  accepted: {label: '已录用', cls: 'accepted'},
  rejected: {label: '被拒', cls: 'rejected'},
};

const saved = JSON.parse(localStorage.getItem('pd-filters') || '{}');
const state = {
  view: 'deadlines',
  overview: [],
  catalog: [],
  submissions: [],
  preferences: {subs: [], ranks: [], past: false, starred_only: false, starred: [], notes: ''},
  status: null,
  catalogKind: 'conference',
  showAddVenue: false,
  subFilter: 'all',
  editingSubId: null,
  events: [],
  picked: null,
  filters: {
    subs: new Set(saved.subs || []),
    ranks: new Set(saved.ranks || []),
    past: !!saved.past,
    starredOnly: !!saved.starredOnly,
    q: '',
  },
};

async function api(path, options = {}) {
  const init = {...options};
  if (init.body !== undefined) { init.headers = {'Content-Type': 'application/json'}; init.body = JSON.stringify(init.body); }
  const r = await fetch('/api' + path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data));
  return data;
}

function toast(text) {
  const t = $('#toast'); t.textContent = text; t.classList.add('show');
  clearTimeout(toast.timer); toast.timer = setTimeout(() => t.classList.remove('show'), 3200);
}

function saveFiltersLocal() {
  const f = state.filters;
  localStorage.setItem('pd-filters', JSON.stringify({subs: [...f.subs], ranks: [...f.ranks], past: f.past, starredOnly: f.starredOnly}));
}

async function savePreferencesToServer(extra = {}) {
  const f = state.filters;
  const payload = {
    subs: [...f.subs],
    ranks: [...f.ranks],
    past: f.past,
    starred_only: f.starredOnly,
    starred: state.preferences.starred || [],
    notes: extra.notes !== undefined ? extra.notes : (state.preferences.notes || ''),
  };
  state.preferences = await api('/preferences', {method: 'PUT', body: payload});
  saveFiltersLocal();
}

const rankOf = v => (v.ccf && v.ccf.rank) || 'N';
const ccfBadge = v => `<span class="ccf ccf-${rankOf(v)}" title="${esc(v.ccf ? v.ccf.category + ' · ' + v.ccf.name : '不在 CCF 推荐目录中')}">${RANKS[rankOf(v)]}</span>`;
const subBadges = v => (v.subs || []).map(s => `<span class="sub">${esc(s)}</span>`).join('');
const moment = m => Date.parse(m.at || `${m.date}T23:59:59+08:00`);
const bj = m => m.at ? m.at.slice(0, 16).replace('T', ' ') : (m.end && m.end !== m.date ? `${m.date} 至 ${m.end}` : `${m.date} 全天`);
const pad = n => String(n).padStart(2, '0');
const label = (m, list) => (['other', 'special'].includes(m.kind) || list.filter(x => x.kind === m.kind && x.track === 'main').length > 1) ? m.label : KINDS[m.kind];
const isStarred = id => (state.preferences.starred || []).includes(id);

function countdown(target) {
  const ms = target - Date.now();
  if (ms <= 0) return '已截止';
  const d = Math.floor(ms / 86400000), h = Math.floor(ms / 3600000) % 24, m = Math.floor(ms / 60000) % 60, s = Math.floor(ms / 1000) % 60;
  return `${d} 天 ${pad(h)}:${pad(m)}:${pad(s)}`;
}

function tick() {
  document.querySelectorAll('[data-deadline]').forEach(el => {
    const target = Number(el.dataset.deadline), days = (target - Date.now()) / 86400000;
    el.textContent = countdown(target);
    el.classList.toggle('soon', days < 7);
    el.classList.toggle('calm', days > 60);
  });
}

function allSubTags() {
  const tags = new Set(SUBS);
  state.catalog.forEach(v => (v.subs || []).forEach(s => tags.add(s)));
  return [...tags];
}

function matches(v) {
  const f = state.filters, q = f.q.trim().toLowerCase();
  if (f.starredOnly && !isStarred(v.id)) return false;
  if (f.subs.size && !(v.subs || []).some(s => f.subs.has(s))) return false;
  if (f.ranks.size && !f.ranks.has(rankOf(v))) return false;
  return !q || `${v.abbr} ${v.name}`.toLowerCase().includes(q);
}

function filterBar(withPast, withSavePref = true) {
  const f = state.filters;
  const tags = allSubTags();
  return `<div class="toolbar">
    <input class="search" id="search" placeholder="搜索会议或期刊简称 / 全称…" value="${esc(f.q)}">
    <div class="chips">${tags.map(s => `<button class="chip ${f.subs.has(s) ? 'on' : ''}" data-sub="${esc(s)}">${esc(s)}</button>`).join('')}</div>
    <div class="chips">${Object.entries(RANKS).map(([k, n]) => `<button class="chip ${f.ranks.has(k) ? 'on' : ''}" data-rank="${k}">${n}</button>`).join('')}</div>
    <button class="chip ${f.starredOnly ? 'on' : ''}" data-starred-only>★ 只看星标</button>
    ${withPast ? `<button class="chip ${f.past ? 'on' : ''}" data-past>显示已截止</button>` : ''}
    ${withSavePref ? `<button class="button small" id="save-pref-filter" title="将当前筛选条件保存为默认偏好">存为偏好</button>` : ''}
  </div>`;
}

function bindFilters(renderFn) {
  const f = state.filters;
  $('#search').addEventListener('input', e => { f.q = e.target.value; renderFn(true); });
  document.querySelectorAll('[data-sub]').forEach(b => b.onclick = () => {
    const s = b.dataset.sub;
    f.subs.has(s) ? f.subs.delete(s) : f.subs.add(s);
    saveFiltersLocal(); renderFn();
  });
  document.querySelectorAll('[data-rank]').forEach(b => b.onclick = () => {
    const r = b.dataset.rank;
    f.ranks.has(r) ? f.ranks.delete(r) : f.ranks.add(r);
    saveFiltersLocal(); renderFn();
  });
  document.querySelectorAll('[data-starred-only]').forEach(b => b.onclick = () => {
    f.starredOnly = !f.starredOnly;
    saveFiltersLocal(); renderFn();
  });
  document.querySelectorAll('[data-past]').forEach(b => b.onclick = () => {
    f.past = !f.past;
    saveFiltersLocal(); renderFn();
  });
  const saveBtn = $('#save-pref-filter');
  if (saveBtn) {
    saveBtn.onclick = async () => {
      try { await savePreferencesToServer(); toast('当前筛选已保存为默认偏好'); }
      catch (e) { toast(e.message); }
    };
  }
}

function keepSearchFocus(fn) {
  return keep => {
    const pos = keep && $('#search') ? $('#search').selectionStart : null;
    fn();
    if (pos !== null && $('#search')) { const s = $('#search'); s.focus(); s.setSelectionRange(pos, pos); }
  };
}

function showEdition(v) {
  if (!v.editions.length) return null;
  if (v.next) return v.editions.find(e => e.milestones.some(m => m.key === v.next.key && m.date === v.next.date)) || v.editions.at(-1);
  return v.editions.at(-1);
}

async function toggleStar(vid) {
  const next = !isStarred(vid);
  try {
    const res = await api(`/venues/${encodeURIComponent(vid)}/star`, {method: 'PUT', body: {starred: next}});
    state.preferences.starred = res.starred_ids;
    toast(next ? '已设为星标重点' : '已取消星标');
    render();
    if ($('#venue-dialog').open) openVenue(vid).catch(() => {});
  } catch (e) { toast(e.message); }
}

function submissionPills(subs) {
  if (!subs || !subs.length) return '';
  return `<div class="sub-pills">${subs.slice(0, 3).map(s => {
    const meta = SUB_STATUS[s.status] || {label: s.status, cls: 'planned'};
    return `<span class="sub-pill ${meta.cls}" title="${esc(s.note || '')}">${esc(s.paper_title)} · ${s.year} ${meta.label}</span>`;
  }).join('')}</div>`;
}

function conferenceCard(v) {
  const e = showEdition(v);
  const star = isStarred(v.id);
  const subs = state.submissions.filter(s => s.venue_id === v.id);
  const starBtn = `<button class="star-btn ${star ? 'on' : ''}" data-star="${esc(v.id)}" title="${star ? '取消星标' : '设为星标重点'}">${star ? '★' : '☆'}</button>`;
  if (!e) {
    return `<article class="card ${star ? 'starred' : ''}">
      <div class="card-head">
        <div class="card-title-wrap">${starBtn}<h3><button data-open="${esc(v.id)}">${esc(v.abbr)}</button></h3></div>
        <div class="badges">${v.custom ? '<span class="sub custom-tag">自定义</span>' : ''}${ccfBadge(v)}${subBadges(v)}</div>
      </div>
      <div class="full">${esc(v.name)}</div>
      ${submissionPills(subs)}
      <div class="meta">尚未抓取官网，点击「同步官网」或打开详情补充链接。</div>
      <div class="card-actions">
        <button class="button small" data-open="${esc(v.id)}">详情</button>
        <button class="button small" data-quick-sub="${esc(v.id)}">+ 投稿记录</button>
      </div>
    </article>`;
  }
  const main = e.milestones.filter(m => m.track === 'main');
  const conf = main.find(m => m.kind === 'conference');
  const next = v.next;
  const daysLeft = next ? (moment(next) - Date.now()) / 86400000 : 999;
  const urgency = !next ? 'past' : daysLeft < 7 ? 'urgent' : daysLeft < 30 ? 'soon' : '';
  const upcoming = main.filter(m => m.kind !== 'conference' && moment(m) >= Date.now() && !(next && m.key === next.key && m.date === next.date)).slice(0, 5);
  return `<article class="card ${urgency} ${star ? 'starred' : ''}">
    <div class="card-head">
      <div class="card-title-wrap">${starBtn}<h3><button data-open="${esc(v.id)}">${esc(v.abbr)} ${e.year}</button></h3></div>
      <div class="badges">${v.custom ? '<span class="sub custom-tag">自定义</span>' : ''}${ccfBadge(v)}${subBadges(v)}</div>
    </div>
    <div class="full">${esc(v.name)}</div>
    ${submissionPills(subs)}
    <div class="meta">${conf ? '会议 ' + esc(bj(conf)) : esc(e.date || '会议日期未公布')}${e.place ? ' · ' + esc(e.place) : ''}</div>
    ${next ? `<div class="next"><div class="label">下一个截止 · ${esc(label(next, main))} <span class="source">${esc(SOURCES[next.source] || next.source)}</span></div>
      <div class="time">${esc(bj(next))} 北京时间</div><div class="countdown" data-deadline="${moment(next)}"></div>
      ${next.check ? `<div class="warn">⚠ ${esc(next.check)}</div>` : ''}</div>` : '<div class="next empty-next"><div class="label">本届截止日期已过或未公布</div></div>'}
    ${upcoming.length ? `<ul class="mini">${upcoming.map(m => `<li><span>${esc(label(m, main))}</span><span>${esc(bj(m))}</span></li>`).join('')}</ul>` : ''}
    <div class="card-actions">
      <button class="button small" data-open="${esc(v.id)}">日期与须知</button>
      ${e.link ? `<a class="button small" href="${safeUrl(e.link)}" target="_blank" rel="noreferrer">官网</a>` : ''}
      <a class="button small" href="/api/calendar/deadlines.ics?venue=${encodeURIComponent(v.id)}">.ics</a>
      <button class="button small" data-quick-sub="${esc(v.id)}" data-year="${e.year}">+ 记录</button>
    </div>
  </article>`;
}

function statsStrip() {
  const confs = state.overview.filter(v => v.kind === 'conference');
  const upcoming = confs.filter(v => v.next).sort((a, b) => moment(a.next) - moment(b.next));
  const nearest = upcoming[0];
  const nearestDays = nearest ? Math.max(0, Math.ceil((moment(nearest.next) - Date.now()) / 86400000)) : null;
  const within30 = upcoming.filter(v => (moment(v.next) - Date.now()) <= 30 * 86400000).length;
  const trackedTotal = state.overview.length;
  const starredTotal = (state.preferences.starred || []).length;
  const accCount = state.submissions.filter(s => s.status === 'accepted').length;
  const subCount = state.submissions.filter(s => s.status === 'submitted').length;
  return `<section class="stats">
    <div class="stat"><div class="stat-label">最近截止</div><strong>${nearest ? `${nearestDays}<small>天后</small>` : '—'}</strong><div class="stat-sub">${nearest ? `${esc(nearest.abbr)} · ${esc(bj(nearest.next))}` : '暂无即将截止会议'}</div></div>
    <div class="stat"><div class="stat-label">30 天内截止</div><strong>${within30}<small>场</small></strong><div class="stat-sub">共 ${upcoming.length} 场会议有未来节点</div></div>
    <div class="stat"><div class="stat-label">已关注 · 星标</div><strong>${trackedTotal}<small>个</small></strong><div class="stat-sub">★ 已星标重点 ${starredTotal} 个</div></div>
    <div class="stat"><div class="stat-label">投稿记录</div><strong>${state.submissions.length}<small>条</small></strong><div class="stat-sub">已录用 ${accCount} · 在投 ${subCount}</div></div>
  </section>`;
}

function renderDeadlines() {
  const rows = state.overview.filter(v => v.kind === 'conference' && matches(v));
  const upcoming = rows.filter(v => v.next).sort((a, b) => moment(a.next) - moment(b.next));
  const rest = rows.filter(v => !v.next).sort((a, b) => (isStarred(b.id) - isStarred(a.id)) || a.abbr.localeCompare(b.abbr));
  const header = `<div class="page-heading"><div><p class="eyebrow">CONFERENCE DEADLINES</p><h1>会议投稿日历</h1>
    <p>追踪已关注的顶会官方日期与倒计时，统一换算为北京时间，支持星标重点与个人投稿记录。</p></div>
    <div class="heading-actions"><button class="button" data-go="catalog">+ 扩充 / 选择会议</button><button class="button primary" data-go="calendar">导入日历</button></div></div>`;
  $('#main').innerHTML = header + statsStrip() + filterBar(true, true)
    + (rows.length ? '' : `<div class="empty">没有匹配的会议。可以调整筛选，或前往 <button class="link-button" data-go="catalog">会议与期刊目录</button> 关注或扩充新会议。</div>`)
    + (upcoming.length ? `<div class="cards">${upcoming.map(conferenceCard).join('')}</div>` : '')
    + (rest.length && state.filters.past ? `<div class="section-title">已截止或未公布 · ${rest.length}</div><div class="cards">${rest.map(conferenceCard).join('')}</div>` : '')
    + (rest.length && !state.filters.past ? `<div class="section-title">另有 ${rest.length} 个会议本届已截止或未公布，点「显示已截止」查看</div>` : '');
  bindFilters(keepSearchFocus(renderDeadlines));
  tick();
}

function linkList(items) {
  return items && items.length ? `<div class="links">${items.map(x => `<a href="${safeUrl(x.url)}" target="_blank" rel="noreferrer" title="${esc(x.url)}">${esc(x.text || x.url)}</a>`).join('')}</div>` : '<p class="meta">未找到</p>';
}

const JOURNAL_LINKS = {home: '主页', guide: '投稿须知', template: '论文模板', submit: '投稿系统', cfp: '特刊征稿'};

function journalCard(v) {
  const e = v.editions[0] || {milestones: [], guidelines: []};
  const issues = e.milestones.filter(m => moment(m) >= Date.now());
  const star = isStarred(v.id);
  const subs = state.submissions.filter(s => s.venue_id === v.id);
  return `<article class="card ${star ? 'starred' : ''}">
    <div class="card-head">
      <div class="card-title-wrap"><button class="star-btn ${star ? 'on' : ''}" data-star="${esc(v.id)}">${star ? '★' : '☆'}</button><h3><button data-open="${esc(v.id)}">${esc(v.abbr)}</button></h3></div>
      <div class="badges">${v.custom ? '<span class="sub custom-tag">自定义</span>' : ''}${ccfBadge(v)}${subBadges(v)}</div>
    </div>
    <div class="full">${esc(v.name)}</div>
    ${submissionPills(subs)}
    <div class="links">${Object.entries(JOURNAL_LINKS).filter(([k]) => (v.links || {})[k]).map(([k, n]) => `<a href="${safeUrl(v.links[k])}" target="_blank" rel="noreferrer">${n}</a>`).join('')}</div>
    ${e.guidelines.length ? `<ul class="mini">${e.guidelines.slice(0, 4).map(g => `<li><span>· ${esc(g)}</span></li>`).join('')}</ul>` : `<div class="meta">${v.editions.length ? '官网页面未提供可解析的投稿须知，可在详情中补充页面' : '尚未抓取'}</div>`}
    ${issues.length ? `<div class="next"><div class="label">最近特刊截止 · ${esc(issues[0].label)}</div><div class="time">${esc(issues[0].date)}</div><div class="countdown" data-deadline="${moment(issues[0])}"></div></div>` : ''}
    <div class="card-actions"><button class="button small" data-open="${esc(v.id)}">详情与补充页面</button><button class="button small" data-quick-sub="${esc(v.id)}">+ 记录</button></div>
  </article>`;
}

function renderJournals() {
  const rows = state.overview.filter(v => v.kind === 'journal' && matches(v));
  const header = `<div class="page-heading"><div><p class="eyebrow">JOURNAL SUBMISSIONS</p><h1>期刊投稿指南</h1>
    <p>汇总已关注期刊的官方主页、投稿须知、论文模板与投稿系统入口。</p></div>
    <div class="heading-actions"><button class="button" data-go="catalog">+ 扩充 / 选择期刊</button></div></div>`;
  $('#main').innerHTML = header + filterBar(false, true) + (rows.length ? `<div class="cards">${rows.map(journalCard).join('')}</div>`
    : `<div class="empty">还没有匹配的期刊，去 <button class="link-button" data-go="catalog">会议与期刊目录</button> 选择或扩充。</div>`);
  bindFilters(keepSearchFocus(renderJournals));
  tick();
}

function renderSubmissions() {
  const counts = {all: state.submissions.length, planned: 0, submitted: 0, accepted: 0, rejected: 0};
  state.submissions.forEach(s => { if (counts[s.status] !== undefined) counts[s.status]++; });
  const rows = state.subFilter === 'all' ? state.submissions : state.submissions.filter(s => s.status === state.subFilter);
  const editing = state.editingSubId ? state.submissions.find(s => s.id === state.editingSubId) : null;
  const venueOptions = state.catalog.map(v => `<option value="${esc(v.id)}" ${editing && editing.venue_id === v.id ? 'selected' : ''}>${esc(v.abbr)} · ${esc(v.name)}</option>`).join('');

  $('#main').innerHTML = `<div class="page-heading"><div><p class="eyebrow">SUBMISSION TRACKER</p><h1>个人投稿记录</h1>
    <p>集中记录每篇论文的投稿历程（计划中、已投稿、已录用、被拒）与个人备注，便于跨届复盘与日历管理。</p></div></div>
    <div class="panel"><h2>${editing ? '编辑投稿记录' : '新增投稿记录'}</h2>
      <div class="grid-form">
        <label>论文标题<input id="sub-title" placeholder="例如：ManiVid" value="${esc(editing ? editing.paper_title : '')}"></label>
        <label>会议 / 期刊<select id="sub-venue">${venueOptions}</select></label>
        <label>届次年份<input id="sub-year" type="number" min="2000" max="2100" value="${editing ? editing.year : new Date().getFullYear() + 1}"></label>
        <label>投稿状态<select id="sub-status">${Object.entries(SUB_STATUS).map(([k, v]) => `<option value="${k}" ${editing && editing.status === k ? 'selected' : ''}>${v.label}</option>`).join('')}</select></label>
        <label>相关链接（可选）<input id="sub-url" placeholder="https://… 论文或会议官网" value="${esc(editing ? editing.url : '')}"></label>
        <label>备注<input id="sub-note" placeholder="例如：ICLR27 被拒后转投 CVPR27" value="${esc(editing ? editing.note : '')}"></label>
      </div>
      <div class="card-actions" style="margin-top:14px">
        <button class="button primary" id="sub-save">${editing ? '保存修改' : '添加记录'}</button>
        ${editing ? '<button class="button" id="sub-cancel">取消编辑</button>' : ''}
      </div>
    </div>
    <div class="toolbar">
      <div class="chips">
        <button class="chip ${state.subFilter === 'all' ? 'on' : ''}" data-sf="all">全部 (${counts.all})</button>
        ${Object.entries(SUB_STATUS).map(([k, v]) => `<button class="chip ${state.subFilter === k ? 'on' : ''}" data-sf="${k}">${v.label} (${counts[k]})</button>`).join('')}
      </div>
    </div>
    ${rows.length ? `<div class="table-wrap"><table><thead><tr><th>论文</th><th>会议 / 期刊</th><th>状态</th><th>备注</th><th>操作</th></tr></thead><tbody>
      ${rows.map(s => {
        const meta = SUB_STATUS[s.status] || {label: s.status, cls: 'planned'};
        return `<tr>
          <td><strong>${esc(s.paper_title)}</strong>${s.url ? `<div><a class="meta" href="${safeUrl(s.url)}" target="_blank" rel="noreferrer">${esc(s.url)}</a></div>` : ''}</td>
          <td><button class="link-button" data-open="${esc(s.venue_id)}">${esc(s.venue_abbr)} ${s.year}</button></td>
          <td><span class="sub-pill ${meta.cls}">${meta.label}</span></td>
          <td class="meta">${esc(s.note || '—')}</td>
          <td><div class="card-actions"><button class="button small" data-edit-sub="${esc(s.id)}">编辑</button><button class="button small danger" data-del-sub="${esc(s.id)}">删除</button></div></td>
        </tr>`;
      }).join('')}
    </tbody></table></div>` : '<div class="empty">当前筛选下还没有投稿记录，可在上方添加。</div>'}`;

  document.querySelectorAll('[data-sf]').forEach(b => b.onclick = () => { state.subFilter = b.dataset.sf; renderSubmissions(); });
  if ($('#sub-cancel')) $('#sub-cancel').onclick = () => { state.editingSubId = null; renderSubmissions(); };
  $('#sub-save').onclick = async () => {
    const body = {
      paper_title: $('#sub-title').value.trim(),
      venue_id: $('#sub-venue').value,
      year: Number($('#sub-year').value),
      status: $('#sub-status').value,
      url: $('#sub-url').value.trim(),
      note: $('#sub-note').value.trim(),
    };
    if (!body.paper_title) return toast('请填写论文标题');
    try {
      if (state.editingSubId) {
        await api(`/submissions/${encodeURIComponent(state.editingSubId)}`, {method: 'PUT', body});
        toast('投稿记录已更新');
      } else {
        await api('/submissions', {method: 'POST', body});
        toast('投稿记录已添加');
      }
      state.editingSubId = null;
      await refresh();
    } catch (e) { toast(e.message); }
  };
  document.querySelectorAll('[data-edit-sub]').forEach(b => b.onclick = () => { state.editingSubId = b.dataset.editSub; renderSubmissions(); });
  document.querySelectorAll('[data-del-sub]').forEach(b => b.onclick = async () => {
    try { await api(`/submissions/${encodeURIComponent(b.dataset.delSub)}`, {method: 'DELETE'}); toast('已删除记录'); await refresh(); }
    catch (e) { toast(e.message); }
  });
}

function renderCatalog() {
  const rows = state.catalog.filter(v => v.kind === state.catalogKind && matches(v));
  const tracked = state.catalog.filter(v => v.kind === state.catalogKind && v.tracked).length;
  const header = `<div class="page-heading"><div><p class="eyebrow">VENUE DIRECTORY</p><h1>会议与期刊目录</h1>
    <p>开关「关注」或点击「★」设置重点；支持随时扩充自定义会议与期刊，CCF 等级自动匹配 ccf.org.cn 官方目录。</p></div>
    <div class="heading-actions"><button class="button primary" id="toggle-add-venue">${state.showAddVenue ? '收起扩充表单' : '+ 扩充会议 / 期刊'}</button></div></div>`;

  const addPanel = state.showAddVenue ? `<div class="panel"><h2>扩充自定义会议 / 期刊</h2>
    <p>添加目录中尚未收录的会议或期刊（如 ISBI、CHI 等），系统会自动匹配 CCF 等级并抓取官网日期。</p>
    <div class="grid-form">
      <label>类型<select id="new-kind"><option value="conference" ${state.catalogKind === 'conference' ? 'selected' : ''}>会议</option><option value="journal" ${state.catalogKind === 'journal' ? 'selected' : ''}>期刊</option></select></label>
      <label>简称 *<input id="new-abbr" placeholder="例如：ISBI / CHI / KDD"></label>
      <label>全称<input id="new-name" placeholder="例如：IEEE International Symposium on Biomedical Imaging"></label>
      <label>届次年份（会议必填）<input id="new-year" type="number" min="2000" max="2100" value="${new Date().getFullYear() + 1}"></label>
      <label>领域标签（逗号分隔）<input id="new-subs" placeholder="例如：CV, ML" value="CV"></label>
      <label>官网 URL *<input id="new-url" type="url" placeholder="https://… 会议或期刊官网链接"></label>
    </div>
    <div class="card-actions" style="margin-top:14px">
      <label class="meta" style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="new-tracked" checked> 添加后立即关注并抓取官网</label>
      <button class="button primary" id="create-venue-btn">确认添加</button>
    </div>
  </div>` : '';

  $('#main').innerHTML = header + addPanel
    + `<div class="panel"><div class="card-actions" style="justify-content:space-between;align-items:center">
      <div class="chips"><button class="chip ${state.catalogKind === 'conference' ? 'on' : ''}" data-kind="conference">会议</button>
      <button class="chip ${state.catalogKind === 'journal' ? 'on' : ''}" data-kind="journal">期刊</button></div>
      <span class="meta">当前已关注 ${tracked} 个${state.catalogKind === 'conference' ? '会议' : '期刊'}</span>
    </div></div>`
    + filterBar(false, false)
    + `<div class="table-wrap"><table><thead><tr><th>关注</th><th>星标</th><th>简称</th><th>全称</th><th>领域</th><th>CCF</th><th>${state.catalogKind === 'conference' ? '届次' : '出版方'}</th><th></th></tr></thead><tbody>
    ${rows.map(v => {
      const star = isStarred(v.id);
      return `<tr>
        <td><label class="switch"><input type="checkbox" data-track="${esc(v.id)}" ${v.tracked ? 'checked' : ''}><i></i></label></td>
        <td><button class="star-btn ${star ? 'on' : ''}" data-star="${esc(v.id)}">${star ? '★' : '☆'}</button></td>
        <td><button class="link-button" data-open="${esc(v.id)}"><strong>${esc(v.abbr)}</strong></button>${v.custom ? ' <span class="sub custom-tag">自定义</span>' : ''}</td>
        <td>${esc(v.name)}</td>
        <td>${subBadges(v)}</td>
        <td>${ccfBadge(v)} <span class="meta">${esc(v.ccf ? v.ccf.category : '')}</span></td>
        <td class="meta">${v.kind === 'conference' ? esc((v.years || []).join(' / ')) : `<a href="${safeUrl((v.links || {}).home)}" target="_blank" rel="noreferrer">主页</a>`}</td>
        <td>${v.custom ? `<button class="button small danger" data-del-venue="${esc(v.id)}">删除</button>` : ''}</td>
      </tr>`;
    }).join('')}
    </tbody></table></div>`;

  $('#toggle-add-venue').onclick = () => { state.showAddVenue = !state.showAddVenue; renderCatalog(); };
  if ($('#create-venue-btn')) {
    $('#create-venue-btn').onclick = async () => {
      const kind = $('#new-kind').value;
      const abbr = $('#new-abbr').value.trim();
      const name = $('#new-name').value.trim();
      const year = kind === 'conference' ? Number($('#new-year').value) : null;
      const subs = $('#new-subs').value.split(/[,，\s]+/).map(s => s.trim()).filter(Boolean);
      const url = $('#new-url').value.trim();
      const tracked = $('#new-tracked').checked;
      if (!abbr) return toast('请填写会议或期刊简称');
      try {
        const res = await api('/venues', {method: 'POST', body: {kind, abbr, name, subs, year, url, tracked}});
        toast(res.crawling ? `已添加 ${abbr}，正在抓取官网` : `已添加 ${abbr}`);
        state.catalogKind = kind;
        state.showAddVenue = false;
        if (res.crawling) watchJob();
        await refresh();
      } catch (e) { toast(e.message); }
    };
  }
  document.querySelectorAll('[data-del-venue]').forEach(b => b.onclick = async () => {
    try { await api(`/venues/${encodeURIComponent(b.dataset.delVenue)}`, {method: 'DELETE'}); toast('已删除自定义条目'); await refresh(); }
    catch (e) { toast(e.message); }
  });
  document.querySelectorAll('[data-kind]').forEach(b => b.onclick = () => { state.catalogKind = b.dataset.kind; renderCatalog(); });
  document.querySelectorAll('[data-track]').forEach(input => input.onchange = () => setTracked(input.dataset.track, input.checked));
  bindFilters(keepSearchFocus(renderCatalog));
}

async function setTracked(id, tracked) {
  try {
    const r = await api(`/venues/${encodeURIComponent(id)}/tracked`, {method: 'PUT', body: {tracked}});
    const v = state.catalog.find(x => x.id === id); if (v) v.tracked = tracked;
    toast(tracked ? (r.crawling ? '已关注，正在抓取官网' : '已关注') : '已取消关注');
    if (r.crawling) watchJob();
    await loadOverview();
    renderCatalog();
  } catch (e) { toast(e.message); renderCatalog(); }
}

async function renderCalendar() {
  $('#main').innerHTML = '<div class="loading">正在整理日历事件…</div>';
  const [status, events, job] = await Promise.all([api('/calendar/status'), api('/calendar/events'), api('/calendar/import')]);
  if (state.view !== 'calendar') return;
  state.events = events;
  if (!state.picked) state.picked = new Set(events.filter(e => e.kind !== 'other').map(e => e.key));
  const results = Object.fromEntries((job.results || []).map(r => [r.key, r]));
  const header = `<div class="page-heading"><div><p class="eyebrow">CALENDAR SYNC</p><h1>一键导入系统日历</h1>
    <p>通过 macOS 快捷指令「${esc(status.shortcut)}」将未来日程写入系统日历的「${esc(status.calendar)}」分组，自动附带会议/期刊官网链接与提前 1 天提醒。</p></div></div>`;
  $('#main').innerHTML = header + `<div class="panel">
    <p class="${status.installed ? 'status-ok' : 'status-bad'}">${status.installed ? '✓ ' : '● '}${esc(status.message)}</p>
    <div class="card-actions" style="margin-top:12px">
      <button class="button primary" id="calendar-import" ${status.installed && !job.running ? '' : 'disabled'}>一键写入所选 ${state.picked.size} 项</button>
      ${status.available ? `<button class="button" id="install-shortcut">${status.installed ? '更新写入快捷指令' : '安装写入快捷指令'}</button>
      <button class="button" id="install-open-page">${status.open_page_installed ? '更新打开网页指令' : '安装打开网页指令'}</button>
      <button class="button" id="move-research">${status.in_research ? '已归入 Research 分组' : '移入 Research 分组'}</button>
      <a class="button" href="/api/calendar/shortcut?kind=add-event">下载写入 .shortcut</a>
      <a class="button" href="/api/calendar/shortcut?kind=open-page">下载打开网页 .shortcut</a>` : ''}
      <a class="button" id="calendar-ics" href="#">下载所选 .ics</a>
      <button class="button" id="pick-all">全选</button><button class="button" id="pick-none">全不选</button>
    </div>
    ${job.status && job.status !== 'idle' ? `<p style="margin-top:10px">${esc(job.message || '')}${job.running ? `（${job.processed}/${job.total}）` : ''}</p>` : ''}
  </div>
  ${events.length ? `<div class="table-wrap"><table><thead><tr><th></th><th>事件</th><th>开始（北京时间）</th><th>结束</th><th>官网链接</th><th>结果</th></tr></thead><tbody>
  ${events.map(e => {
    const res = results[e.key];
    return `<tr>
      <td><input type="checkbox" data-pick="${esc(e.key)}" ${state.picked.has(e.key) ? 'checked' : ''}></td>
      <td><strong>${esc(e.title)}</strong>${e.all_day ? ' <span class="source">全天</span>' : ''}</td>
      <td style="font-variant-numeric:tabular-nums">${esc(e.start)}</td>
      <td style="font-variant-numeric:tabular-nums">${esc(e.end)}</td>
      <td class="meta">${e.url ? `<a href="${safeUrl(e.url)}" target="_blank" rel="noreferrer">${esc(e.url)}</a>` : '—'}</td>
      <td>${res ? `<span class="result-pill ${esc(res.status)}">${esc(RESULT_NAMES[res.status] || res.status)}</span> <span class="meta">${esc(res.message)}</span>` : '<span class="meta">—</span>'}</td>
    </tr>`;
  }).join('')}
  </tbody></table></div>` : '<div class="empty">关注列表中没有未来日期。</div>'}`;

  const refreshCount = () => { $('#calendar-import').textContent = `一键写入所选 ${state.picked.size} 项`; };
  document.querySelectorAll('[data-pick]').forEach(c => c.onchange = () => { c.checked ? state.picked.add(c.dataset.pick) : state.picked.delete(c.dataset.pick); refreshCount(); });
  $('#pick-all').onclick = () => { state.picked = new Set(events.map(e => e.key)); renderCalendar(); };
  $('#pick-none').onclick = () => { state.picked = new Set(); renderCalendar(); };
  if ($('#install-shortcut')) {
    $('#install-shortcut').onclick = async () => {
      try { const res = await api('/calendar/shortcut/install?kind=add-event', {method: 'POST'}); toast(res.message); }
      catch (e) { toast(e.message); }
    };
  }
  if ($('#install-open-page')) {
    $('#install-open-page').onclick = async () => {
      try { const res = await api('/calendar/shortcut/install?kind=open-page', {method: 'POST'}); toast(res.message); }
      catch (e) { toast(e.message); }
    };
  }
  if ($('#move-research')) {
    $('#move-research').onclick = async () => {
      try { const res = await api('/calendar/shortcuts/research', {method: 'POST'}); toast(res.message); renderCalendar(); }
      catch (e) { toast(e.message); }
    };
  }
  $('#calendar-ics').onclick = ev => {
    ev.preventDefault();
    const venues = [...new Set(events.filter(e => state.picked.has(e.key)).map(e => e.venue))];
    if (!venues.length) return toast('请先勾选事件');
    location.href = '/api/calendar/deadlines.ics?' + venues.map(v => 'venue=' + encodeURIComponent(v)).join('&');
  };
  $('#calendar-import').onclick = async () => {
    try { await api('/calendar/import', {method: 'POST', body: {keys: [...state.picked]}}); toast('开始一键写入「投稿」日历'); pollCalendar(); }
    catch (e) { toast(e.message); }
  };
  if (job.running) pollCalendar();
}

function pollCalendar() {
  clearTimeout(pollCalendar.timer);
  pollCalendar.timer = setTimeout(async () => {
    const job = await api('/calendar/import').catch(() => null);
    if (state.view === 'calendar') await renderCalendar();
    if (job && !job.running) toast(job.message || '日历任务结束');
  }, 1500);
}

async function renderSettings() {
  const [s, prefs] = await Promise.all([api('/settings'), api('/preferences')]);
  state.preferences = prefs;
  if (state.view !== 'settings') return;
  const tags = allSubTags();
  const header = `<div class="page-heading"><div><p class="eyebrow">PREFERENCES & SETTINGS</p><h1>偏好与系统设置</h1>
    <p>记录默认研究领域、CCF 等级偏好与个人投稿备注，同时配置每日同步与页面解析模型。</p></div></div>`;
  $('#main').innerHTML = header + `<div class="panel"><h2>研究与筛选偏好</h2>
    <p>保存后，每次打开页面会自动套用这些默认筛选条件；星标会议可在卡片或目录中直接切换。</p>
    <div class="form" style="margin-top:14px">
      <label>默认领域</label><div class="chips">${tags.map(t => `<button type="button" class="chip ${(prefs.subs || []).includes(t) ? 'on' : ''}" data-pref-sub="${esc(t)}">${esc(t)}</button>`).join('')}</div>
      <label>默认 CCF 等级</label><div class="chips">${Object.entries(RANKS).map(([k, n]) => `<button type="button" class="chip ${(prefs.ranks || []).includes(k) ? 'on' : ''}" data-pref-rank="${k}">${n}</button>`).join('')}</div>
      <label for="pref-past">默认显示已截止</label><label class="switch"><input type="checkbox" id="pref-past" ${prefs.past ? 'checked' : ''}><i></i></label>
      <label for="pref-starred">默认只看星标</label><label class="switch"><input type="checkbox" id="pref-starred" ${prefs.starred_only ? 'checked' : ''}><i></i></label>
      <label for="pref-notes">研究偏好备注</label><textarea id="pref-notes" rows="3" placeholder="例如：重点关注 Embodied AI / MLLM 方向，2027 优先冲刺 CVPR / ICML / ACL">${esc(prefs.notes || '')}</textarea>
    </div>
    <div class="card-actions" style="margin-top:14px"><button class="button primary" id="save-prefs">保存偏好</button></div>
  </div>
  <div class="panel"><h2>同步与缓存持久化</h2>
    <p>已抓取并解析成功的官网数据会持久化到 SQLite；常规同步跳过缓存有效期内且无报错的届次，避免重复爬取。</p>
    <div class="form">
    <label for="auto">每日自动同步</label><label class="switch"><input type="checkbox" id="auto" ${s.auto_sync ? 'checked' : ''}><i></i></label>
    <label for="hour">同步时间（北京时间）</label><input type="number" id="hour" min="0" max="23" value="${s.sync_hour}">
    <label for="cache-hours">缓存有效期（小时）</label><input type="number" id="cache-hours" min="0" max="720" value="${s.sync_cache_hours ?? 24}">
  </div>
  <div class="card-actions" style="margin-top:12px"><button class="button small" id="force-sync-all">强制全量重新爬取</button></div>
  </div>
  <div class="panel"><h2>官网页面解析模型</h2>
    <p>CVPR / ICCV / ECCV / ICML / ICLR / NeurIPS 的官网 Dates 页面按结构直接解析；其余官网、投稿须知与模板链接由 OpenAI 兼容模型从官网文本中抽取，只能引用页面里出现的链接。模型不可用时退回已采集的候选截止日期。</p>
    <p class="${s.model_ready ? 'status-ok' : 'status-bad'}">${s.model_ready ? '模型网关可用' : (s.llm_enabled ? '模型网关暂不可用' : '已关闭模型解析')}</p>
    <div class="form">
    <label for="llm">启用模型解析</label><label class="switch"><input type="checkbox" id="llm" ${s.llm_enabled ? 'checked' : ''}><i></i></label>
    <label for="base">Base URL</label><input type="text" id="base" value="${esc(s.llm_base_url)}">
    <label for="model">模型</label><input type="text" id="model" value="${esc(s.llm_model)}">
    <label for="key">API Key</label><input type="password" id="key" placeholder="${s.has_key ? '已保存，留空则不修改' : '本机网关可留空'}">
  </div></div>
  <button class="button primary" id="save-settings">保存系统设置</button>`;

  const pSubs = new Set(prefs.subs || []), pRanks = new Set(prefs.ranks || []);
  document.querySelectorAll('[data-pref-sub]').forEach(b => b.onclick = () => {
    const v = b.dataset.prefSub;
    pSubs.has(v) ? pSubs.delete(v) : pSubs.add(v);
    b.classList.toggle('on');
  });
  document.querySelectorAll('[data-pref-rank]').forEach(b => b.onclick = () => {
    const v = b.dataset.prefRank;
    pRanks.has(v) ? pRanks.delete(v) : pRanks.add(v);
    b.classList.toggle('on');
  });
  $('#save-prefs').onclick = async () => {
    try {
      state.filters.subs = pSubs;
      state.filters.ranks = pRanks;
      state.filters.past = $('#pref-past').checked;
      state.filters.starredOnly = $('#pref-starred').checked;
      await savePreferencesToServer({notes: $('#pref-notes').value.trim()});
      toast('偏好设置已保存');
    } catch (e) { toast(e.message); }
  };
  $('#force-sync-all').onclick = async () => {
    try { await api('/sync', {method: 'POST', body: {catalog: true, force: true}}); toast('开始强制全量刷新所有已关注官网'); watchJob(); }
    catch (e) { toast(e.message); }
  };
  $('#save-settings').onclick = async () => {
    try {
      await api('/settings', {method: 'PUT', body: {auto_sync: $('#auto').checked, sync_hour: Number($('#hour').value),
        sync_cache_hours: Number($('#cache-hours').value), llm_enabled: $('#llm').checked,
        llm_base_url: $('#base').value.trim(), llm_model: $('#model').value.trim(), api_key: $('#key').value.trim()}});
      toast('系统设置已保存'); renderSettings();
    } catch (e) { toast(e.message); }
  };
}

function editionBlock(v, e) {
  const main = e.milestones.filter(m => m.track === 'main');
  const heading = v.kind === 'conference' ? `${esc(v.abbr)} ${e.year}` : '征稿与特刊';
  return `<section class="edition"><h3>${heading} <span class="meta">${esc(METHODS[(e.method || '').replace('+model', '')] || '')}${(e.method || '').includes('+model') ? ' + 模型解析' : ''} · 抓取于 ${esc((e.fetched || '').slice(0, 16).replace('T', ' '))}</span></h3>
    ${e.milestones.length ? `<div class="table-wrap"><table><thead><tr><th>事项</th><th>北京时间</th><th>官网原文</th><th>来源</th></tr></thead><tbody>
    ${e.milestones.map(m => `<tr class="${moment(m) < Date.now() ? 'meta' : ''}"><td>${esc(label(m, main))}${m.kind !== 'other' && label(m, main) !== m.label ? `<div class="meta">${esc(m.label)}</div>` : ''}${m.check ? `<div class="warn">⚠ ${esc(m.check)}</div>` : ''}</td>
      <td>${esc(bj(m))}</td><td class="meta">${esc(m.original)}</td><td><span class="source">${esc(SOURCES[m.source] || m.source)}</span></td></tr>`).join('')}
    </tbody></table></div>` : '<p class="meta">没有解析到日期。</p>'}
    <h3>投稿须知</h3>${e.guidelines && e.guidelines.length ? `<ul class="points">${e.guidelines.map(g => `<li>${esc(g)}</li>`).join('')}</ul>` : '<p class="meta">未解析到要点，可查看下方官方页面。</p>'}
    <h3>论文模板</h3>${linkList(e.templates)}
    <h3>投稿入口</h3>${linkList(e.submission)}
    <h3>官方页面</h3>${linkList([...(e.guides || []), ...(e.pages || []).filter(u => /^https?:/.test(u)).map(u => ({url: u, text: u}))])}
    ${e.errors && e.errors.length ? `<details><summary class="warn">抓取问题 ${e.errors.length} 项</summary><ul class="points meta">${e.errors.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}
  </section>`;
}

async function openVenue(id, quickSubYear = null) {
  const v = await api('/venues/' + encodeURIComponent(id));
  const extra = v.extra || [];
  const subs = v.submissions || [];
  const star = !!v.starred;
  const latestYear = quickSubYear || (v.years && v.years.at(-1)) || new Date().getFullYear() + 1;

  $('#venue-detail').innerHTML = `<div class="detail">
    <div class="detail-head">
      <div>
        <div class="card-title-wrap"><button class="star-btn ${star ? 'on' : ''}" data-star="${esc(v.id)}">${star ? '★' : '☆'}</button><h2>${esc(v.abbr)}</h2></div>
        <div class="full meta">${esc(v.name)}</div>
        <div class="badges" style="margin-top:8px;justify-content:flex-start">${v.custom ? '<span class="sub custom-tag">自定义</span>' : ''}${ccfBadge(v)}${subBadges(v)}</div>
      </div>
      <div class="card-actions"><button class="button small" id="recrawl">重新抓取</button><button class="button small" id="close-dialog">关闭</button></div>
    </div>
    ${v.kind === 'journal' ? `<h3>官方链接</h3><div class="links">${Object.entries(JOURNAL_LINKS).filter(([k]) => (v.links || {})[k]).map(([k, n]) => `<a href="${safeUrl(v.links[k])}" target="_blank" rel="noreferrer">${n}</a>`).join('')}</div>` : ''}
    <section class="edition"><h3>我的投稿记录</h3>
      ${submissionPills(subs)}
      <div class="grid-form" style="margin-top:10px">
        <label>论文标题<input id="d-sub-title" placeholder="例如：ManiVid"></label>
        <label>届次年份<input id="d-sub-year" type="number" min="2000" max="2100" value="${latestYear}"></label>
        <label>状态<select id="d-sub-status">${Object.entries(SUB_STATUS).map(([k, x]) => `<option value="${k}">${x.label}</option>`).join('')}</select></label>
        <label>备注<input id="d-sub-note" placeholder="可选：例如 ICLR27 被拒后转投"></label>
      </div>
      <div class="card-actions" style="margin-top:10px"><button class="button small primary" id="d-sub-add">保存投稿记录</button></div>
    </section>
    ${v.editions.length ? v.editions.slice().reverse().map(e => editionBlock(v, e)).join('') : '<p class="meta">尚未抓取。</p>'}
    <section class="edition extra"><h3>补充官网页面</h3>
      <p class="meta">官网拦截脚本或需要登录时：填写页面链接重新抓取，或在浏览器打开页面后全选复制正文粘贴到下面（粘贴内容需要模型解析）。补充页面用于最新一届，每次同步都会带上。</p>
      ${extra.map((x, i) => `<div class="extra-item"><span>${esc(x.url || '手动粘贴')}${x.text ? ` · 粘贴正文 ${x.text.length} 字` : ''}</span><button class="link-button" data-remove-extra="${i}">移除</button></div>`).join('')}
      <input id="extra-url" placeholder="https://… 官网页面链接"><textarea id="extra-text" placeholder="可选：粘贴页面正文"></textarea>
      <div class="card-actions"><button class="button small primary" id="add-extra">保存并重新抓取</button></div></section>
  </div>`;
  const dialog = $('#venue-dialog');
  if (!dialog.open) dialog.showModal();
  $('#close-dialog').onclick = () => dialog.close();
  $('#recrawl').onclick = () => crawl([v.id]);
  $('#d-sub-add').onclick = async () => {
    const paper_title = $('#d-sub-title').value.trim();
    if (!paper_title) return toast('请填写论文标题');
    try {
      await api('/submissions', {method: 'POST', body: {
        venue_id: v.id, venue_abbr: v.abbr, year: Number($('#d-sub-year').value),
        paper_title, status: $('#d-sub-status').value, note: $('#d-sub-note').value.trim(), url: ''
      }});
      toast('已保存投稿记录');
      await refresh();
      await openVenue(v.id);
    } catch (e) { toast(e.message); }
  };
  const saveExtra = async pages => {
    try { await api(`/venues/${encodeURIComponent(v.id)}/extra`, {method: 'PUT', body: pages}); await crawl([v.id]); }
    catch (e) { toast(e.message); }
  };
  $('#add-extra').onclick = () => {
    const url = $('#extra-url').value.trim(), text = $('#extra-text').value.trim();
    if (!url && !text) return toast('请填写链接或粘贴正文');
    saveExtra([...extra, {url, text}]);
  };
  document.querySelectorAll('[data-remove-extra]').forEach(b => b.onclick = () => saveExtra(extra.filter((_, i) => i !== Number(b.dataset.removeExtra))));
}

async function crawl(ids) {
  try { await api('/sync', {method: 'POST', body: {venues: ids, catalog: false, force: true}}); toast('开始强制重新抓取官网'); watchJob(ids); }
  catch (e) { toast(e.message); }
}

function jobPanel(job) {
  const panel = $('#job-panel');
  if (!job || job.status === 'idle') { panel.hidden = true; return; }
  const pct = job.total ? Math.round(100 * job.done / job.total) : 5;
  const names = {running: '同步中', completed: '同步完成', partial: '同步完成，部分来源有问题', error: '同步失败', interrupted: '上次同步被中断'};
  panel.hidden = !job.running && job.status === 'completed' && Date.now() - Date.parse(job.finished || 0) > 60000;
  panel.innerHTML = `<strong>${names[job.status] || job.status}</strong> <span class="meta">${job.running ? (job.stage === 'catalog' ? '正在刷新 CCF 与会议目录' : `正在抓取 ${esc([].concat(job.current || []).join('、'))}（${job.done}/${job.total}）`) : esc((job.finished || '').slice(0, 16).replace('T', ' '))}${job.model === false ? ' · 模型网关不可用，仅解析结构化页面' : ''}</span>
    ${job.running ? `<div class="bar"><i style="width:${pct}%"></i></div>` : ''}
    ${job.errors && job.errors.length ? `<details><summary>问题 ${job.errors.length} 项</summary><ul>${job.errors.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}`;
}

async function watchJob(reopen, initial) {
  clearTimeout(watchJob.timer);
  const job = await api('/sync').catch(() => null);
  jobPanel(job);
  $('#sync-button').disabled = !!(job && job.running);
  if (job && job.running) { watchJob.timer = setTimeout(() => watchJob(reopen), 1500); return; }
  if (initial) return;
  await refresh();
  if (reopen && reopen.length === 1 && $('#venue-dialog').open) openVenue(reopen[0]);
}

async function loadOverview() {
  state.overview = await api('/deadlines');
  $('#nav-conf').textContent = state.overview.filter(v => v.kind === 'conference').length;
  $('#nav-journal').textContent = state.overview.filter(v => v.kind === 'journal').length;
}

async function initPreferences() {
  const prefs = await api('/preferences');
  state.preferences = prefs;
  if (!localStorage.getItem('pd-filters')) {
    state.filters.subs = new Set(prefs.subs || []);
    state.filters.ranks = new Set(prefs.ranks || []);
    state.filters.past = !!prefs.past;
    state.filters.starredOnly = !!prefs.starred_only;
  }
}

async function refresh() {
  const [status, _, catalog, subs] = await Promise.all([api('/status'), loadOverview(), api('/venues'), api('/submissions')]);
  state.status = status;
  state.catalog = catalog;
  state.submissions = subs;
  $('#nav-sub').textContent = subs.length;
  $('#sidebar-sync').textContent = status.catalog_updated ? '目录更新于 ' + status.catalog_updated.slice(0, 16).replace('T', ' ') : '尚未同步';
  render();
}

function render() {
  document.querySelectorAll('.nav').forEach(b => b.classList.toggle('active', b.dataset.view === state.view));
  $('#breadcrumb-title').textContent = TITLES[state.view];
  ({
    deadlines: renderDeadlines,
    journals: renderJournals,
    submissions: renderSubmissions,
    catalog: renderCatalog,
    calendar: () => renderCalendar().catch(e => { $('#main').innerHTML = `<div class="empty">${esc(e.message)}</div>`; }),
    settings: () => renderSettings().catch(e => toast(e.message)),
  })[state.view]();
}

function go(view) {
  state.view = TITLES[view] ? view : 'deadlines';
  if (location.hash !== '#' + state.view) history.replaceState(null, '', '#' + state.view);
  render();
}

document.addEventListener('click', e => {
  const star = e.target.closest('[data-star]');
  if (star) { e.preventDefault(); toggleStar(star.dataset.star); return; }
  const quickSub = e.target.closest('[data-quick-sub]');
  if (quickSub) { e.preventDefault(); openVenue(quickSub.dataset.quickSub, quickSub.dataset.year).catch(err => toast(err.message)); return; }
  const open = e.target.closest('[data-open]');
  if (open) { e.preventDefault(); openVenue(open.dataset.open).catch(err => toast(err.message)); return; }
  const target = e.target.closest('[data-go]');
  if (target) go(target.dataset.go);
});
document.querySelectorAll('.nav').forEach(b => b.onclick = () => go(b.dataset.view));
$('#venue-dialog').addEventListener('click', e => { if (e.target.id === 'venue-dialog') e.target.close(); });
$('#sync-button').onclick = async () => {
  try { await api('/sync', {method: 'POST', body: {catalog: true}}); toast('开始同步目录与官网'); watchJob(); }
  catch (e) { toast(e.message); }
};
window.addEventListener('hashchange', () => go(location.hash.slice(1)));
setInterval(tick, 1000);
state.view = TITLES[location.hash.slice(1)] ? location.hash.slice(1) : 'deadlines';
initPreferences().then(refresh).then(() => watchJob(null, true)).catch(e => { $('#main').innerHTML = `<div class="empty">无法连接本地服务：${esc(e.message)}</div>`; });
