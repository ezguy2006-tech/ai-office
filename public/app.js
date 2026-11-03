// AI 오피스 화면
// 전역 변수를 만들지 않도록 전체를 함수로 감싼다. 서버가 보내는 값(이름·파일명·답변)은 innerHTML 에 넣지 않고 textContent 로만 넣는다.
(() => {
'use strict';

const $ = (s) => document.querySelector(s);
const EMOJI = { leader: '📋', jisik: '📚', politics: '🗞️', japan: '🤖', hotissue: '🔥', sangtta: '📈', analyst: '🔎', insta: '📱',
  fortune: '🔮', rougo: '💴', sgiiin: '🎬' };

// 화면에 남기는 개수 상한: 로그가 아무리 길어도 DOM 이 이 이상 커지지 않는다
const MAX_MESSAGES = 200;   // 대화창에 그려 두는 메시지 수
const MAX_LIVE = 50;        // 열려 있지 않은 직원의 진행 중 메시지를 모아 두는 수

let config = null;
let current = null;              // 열려 있는 직원 id
const busy = new Map();          // id -> 작업 라벨
const unread = new Set();        // 끝났는데 아직 안 본 직원
const live = new Map();          // id -> 진행 중 중간 메시지들
let hasOfficeImage = true;
let omitted = 0;                 // 상한 때문에 화면에서 뺀 메시지 수
let lastFocus = null;            // 대화창·설정창을 닫을 때 포커스를 돌려줄 곳

const api = (url, opts = {}) =>
  fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts }).then((r) => {
    if (!r.ok) throw new Error(`요청 실패 (${r.status})`);
    return (r.headers.get('content-type') || '').includes('json') ? r.json() : r.text();
  });

// 버튼 동작 안에서 서버 요청이 실패해도 조용히 멈추지 않고 알려 준다
const guard = (fn) => async (...args) => {
  try { await fn(...args); } catch (err) { toast(err.message || '문제가 생겼어요'); }
};

// 요소 만들기: h('div', { class: 'a', 'aria-label': '…' }, '글자', 자식요소)  — 글자는 항상 textContent 로 들어간다
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v == null) continue;
    if (k === 'class') el.className = v; else el.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids) if (k != null && k !== false) el.append(k);
  return el;
}

let toastTimer = 0;
function toast(text, onClick) {
  const t = $('#toast');
  t.textContent = text;
  t.classList.remove('hidden');
  t.onclick = () => { t.classList.add('hidden'); onClick && onClick(); };
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add('hidden'), 5000);
}

// ---------- 간단한 마크다운 (모든 글자를 먼저 이스케이프한 뒤 안전한 태그만 만든다) ----------
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ESC[c]);

function md(src) {
  const inline = (s) => esc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
  const out = [];
  const lines = String(src).split('\n');
  let list = null, code = null, table = null;
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };
  const closeTable = () => { if (table) { out.push('</table>'); table = null; } };
  for (const line of lines) {
    if (line.startsWith('```')) {
      if (code !== null) { out.push(`<pre>${esc(code)}</pre>`); code = null; } else { closeList(); closeTable(); code = ''; }
      continue;
    }
    if (code !== null) { code += line + '\n'; continue; }
    if (/^\s*\|.*\|\s*$/.test(line)) {
      closeList();
      if (/^\s*\|[\s:|-]+\|\s*$/.test(line)) continue;
      if (!table) { out.push('<table>'); table = true; }
      out.push('<tr>' + line.trim().slice(1, -1).split('|').map((c) => `<td>${inline(c.trim())}</td>`).join('') + '</tr>');
      continue;
    }
    closeTable();
    let m;
    if ((m = line.match(/^(#{1,4})\s+(.*)/))) { closeList(); out.push(`<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`); }
    else if ((m = line.match(/^\s*[-*]\s+(.*)/))) { if (list !== 'ul') { closeList(); out.push('<ul>'); list = 'ul'; } out.push(`<li>${inline(m[1])}</li>`); }
    else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== 'ol') { closeList(); out.push('<ol>'); list = 'ol'; } out.push(`<li>${inline(m[1])}</li>`); }
    else if (!line.trim()) { closeList(); }
    else { closeList(); out.push(`<p>${inline(line)}</p>`); }
  }
  if (code !== null) out.push(`<pre>${esc(code)}</pre>`);
  closeList(); closeTable();
  return out.join('');
}

// ---------- 직원 / 아바타 ----------
const agent = (id) => config.agents.find((a) => a.id === id);
const stateText = (id) => (busy.has(id) ? `${busy.get(id) || '작업 중'}…` : unread.has(id) ? '✓ 완료' : '');

// 초상화 파일이 있는지는 직원마다 한 번만 확인해 둔다 (화면을 다시 그릴 때마다 요청하지 않도록)
const portraits = new Map(); // id -> Promise<url|null>
function setAvatar(el, a) {
  el.style.setProperty('--c', a.color);
  el.textContent = a.name[0];
  if (!portraits.has(a.id)) {
    portraits.set(a.id, new Promise((resolve) => {
      const img = new Image();
      img.onload = () => resolve(img.src);
      img.onerror = () => resolve(null);
      img.src = `images/portraits/${encodeURIComponent(a.id)}.png`;
    }));
  }
  portraits.get(a.id).then((src) => {
    if (!src) return;
    el.style.backgroundImage = `url("${src}")`;
    el.textContent = '';
  });
}

// ---------- 사무실 (그림) · 직원 명단 ----------
// 직원마다 요소를 한 번만 만들고, 상태가 바뀌면 글자·클래스만 갈아 끼운다.
// (이벤트마다 통째로 다시 그리면 키보드 포커스가 사라지고, 로그가 많을 때 느려진다)
const spotEls = new Map(); // id -> { el, badge, mock }
const dockEls = new Map(); // id -> { btn, state }

function buildOffice() {
  const box = $('#hotspots');
  const dock = $('#dock');
  box.replaceChildren();
  dock.replaceChildren();
  spotEls.clear();
  dockEls.clear();
  for (const a of config.agents) {
    const mock = h('div', { class: 'mock', 'aria-hidden': 'true' }, EMOJI[a.id] || '🧑‍💻');
    const tag = h('div', { class: 'tag' }, h('b', {}, a.name), ` · ${a.title}`);
    const badge = h('div', { class: 'badge hidden' });
    const el = h('div', { class: 'spot', role: 'button', tabindex: '0', 'data-id': a.id }, mock, tag, badge, h('div', { class: 'resize', 'aria-hidden': 'true' }));
    el.style.setProperty('--c', a.color);
    box.appendChild(el);
    spotEls.set(a.id, { el, badge, a });

    const avatar = h('div', { class: 'avatar', 'aria-hidden': 'true' });
    const state = h('span', { class: 'state hidden' });
    const btn = h('button', { type: 'button', class: a.id === config.leaderId ? 'leader' : '', 'data-id': a.id },
      avatar, h('div', { class: 'who' }, h('b', {}, a.name), h('small', {}, a.title)), state);
    btn.style.setProperty('--c', a.color);
    setAvatar(avatar, a);
    dock.appendChild(btn);
    dockEls.set(a.id, { btn, state, a });
  }
  updateOffice();
}

function updateOffice() {
  if (!config) return;
  for (const [id, s] of spotEls) {
    const a = s.a;
    const drawn = hasOfficeImage && !a.placeholder;
    // 사무실 그림에 이름표가 이미 그려진 캐릭터는 이름 태그를 마우스를 올렸을 때만 보인다
    s.el.classList.toggle('drawn', drawn);
    Object.assign(s.el.style, { left: a.hotspot.x + '%', top: a.hotspot.y + '%', width: a.hotspot.w + '%', height: a.hotspot.h + '%' });
    const st = stateText(id);
    s.badge.textContent = st;
    s.badge.classList.toggle('hidden', !st);
    s.badge.classList.toggle('done', !busy.has(id) && unread.has(id));
    s.el.setAttribute('aria-label', `${a.name}, ${a.title}${st ? ', ' + st : ''}. 눌러서 대화창 열기`);
  }
  for (const [id, d] of dockEls) {
    const st = stateText(id);
    d.state.textContent = st;
    d.state.classList.toggle('hidden', !st);
    d.state.classList.toggle('done', !busy.has(id) && unread.has(id));
    d.btn.setAttribute('aria-label', `${d.a.name}, ${d.a.title}${st ? ', ' + st : ''}`);
  }
}

// 짧은 시간에 이벤트가 몰려도 화면 갱신은 프레임당 한 번만
let updateQueued = false;
function scheduleUpdate() {
  if (updateQueued) return;
  updateQueued = true;
  requestAnimationFrame(() => { updateQueued = false; updateOffice(); updateWorking(); });
}

function setupOfficeEvents() {
  const open = (target) => {
    const node = target.closest('[data-id]');
    if (node && !document.body.classList.contains('editing')) openChat(node.dataset.id, node);
  };
  $('#hotspots').addEventListener('click', (e) => open(e.target));
  $('#hotspots').addEventListener('keydown', (e) => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.spot')) { e.preventDefault(); open(e.target); }
  });
  $('#dock').addEventListener('click', (e) => open(e.target));
}

// ---------- 3D 사무실 ----------
let view = (() => { try { return localStorage.getItem('view') || '3d'; } catch { return '3d'; } })();

async function check3d() {
  const s = await api('/api/office3d/status');
  if (!s.enabled) return false;
  $('#office3d-off').classList.toggle('hidden', s.running);
  const frame = $('#office3d-frame');
  if (s.running && frame.getAttribute('src') !== s.url) frame.src = s.url;
  return true;
}

async function applyView() {
  let is3d = false;
  try { is3d = view === '3d' && (await check3d()); } catch { /* 3D 상태를 못 읽으면 그림 사무실로 */ }
  $('#office3d').classList.toggle('hidden', !is3d);
  $('#dock').classList.toggle('hidden', !is3d);
  $('#stage').classList.toggle('hidden', is3d);
  $('#btn-layout').classList.toggle('hidden', is3d);
  $('#btn-view').textContent = is3d ? '🖼️ 그림 사무실' : '🐸 3D 사무실';
  $('.hint').textContent = is3d
    ? '아래 직원을 누르면 대화창이 열립니다. 일을 시키면 3D 사무실에 출근해서 일하는 모습이 보입니다.'
    : '캐릭터를 누르면 대화창이 열립니다. 팀장에게 시키면 팀원들에게 나눠 주고 검수까지 합니다.';
}

function setupView() {
  $('#btn-view').onclick = () => {
    view = view === '3d' ? '2d' : '3d';
    try { localStorage.setItem('view', view); } catch { /* 저장 못 해도 동작 */ }
    applyView();
  };
  $('#btn-office3d-start').onclick = guard(async () => {
    $('#btn-office3d-start').textContent = '켜는 중…';
    await api('/api/office3d/start', { method: 'POST' });
    setTimeout(() => { $('#btn-office3d-start').textContent = '3D 사무실 켜기'; applyView(); }, 3000);
  });
  applyView();
}

// ---------- 배치 편집 ----------
function setupLayoutEditor() {
  const stage = $('#stage');
  let drag = null;
  stage.addEventListener('pointerdown', (e) => {
    if (!document.body.classList.contains('editing')) return;
    const spot = e.target.closest('.spot');
    if (!spot) return;
    const a = config.agents.find((x) => x.id === spot.dataset.id);
    drag = { a, spot, mode: e.target.classList.contains('resize') ? 'resize' : 'move', sx: e.clientX, sy: e.clientY, h0: { ...a.hotspot } };
    spot.setPointerCapture(e.pointerId);
    e.preventDefault();
  });
  stage.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const r = stage.getBoundingClientRect();
    const dx = ((e.clientX - drag.sx) / r.width) * 100;
    const dy = ((e.clientY - drag.sy) / r.height) * 100;
    const hs = drag.a.hotspot;
    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    if (drag.mode === 'move') {
      hs.x = clamp(drag.h0.x + dx, 0, 100 - hs.w);
      hs.y = clamp(drag.h0.y + dy, 0, 100 - hs.h);
    } else {
      hs.w = clamp(drag.h0.w + dx, 4, 100 - hs.x);
      hs.h = clamp(drag.h0.h + dy, 4, 100 - hs.y);
    }
    for (const k of ['x', 'y', 'w', 'h']) hs[k] = Math.round(hs[k] * 10) / 10;
    Object.assign(drag.spot.style, { left: hs.x + '%', top: hs.y + '%', width: hs.w + '%', height: hs.h + '%' });
  });
  const endDrag = () => { drag = null; };
  stage.addEventListener('pointerup', endDrag);
  stage.addEventListener('pointercancel', endDrag);

  $('#btn-layout').onclick = guard(async () => {
    const on = document.body.classList.toggle('editing');
    $('#btn-layout').textContent = on ? '편집 취소' : '배치 편집';
    $('#btn-save-layout').classList.toggle('hidden', !on);
    if (!on) await loadConfig(); // 취소하면 저장된 배치로 되돌림
  });
  $('#btn-save-layout').onclick = guard(async () => {
    const body = Object.fromEntries(config.agents.map((a) => [a.id, a.hotspot]));
    await api('/api/layout', { method: 'POST', body: JSON.stringify(body) });
    document.body.classList.remove('editing');
    $('#btn-layout').textContent = '배치 편집';
    $('#btn-save-layout').classList.add('hidden');
    toast('배치를 저장했습니다');
  });
}

// ---------- 대화창 ----------
const TABS = ['talk', 'guide', 'files'];

async function openChat(id, opener) {
  if (!$('#chat').classList.contains('hidden') && opener === undefined) opener = lastFocus;
  if (opener) lastFocus = opener;
  current = id;
  unread.delete(id);
  const a = agent(id);
  $('#chat').classList.remove('hidden');
  $('#chat-name').textContent = a.name;
  $('#chat-title').textContent = `${a.title} — ${a.role}`;
  setAvatar($('#chat-avatar'), a);
  const presets = $('#presets');
  presets.replaceChildren(...(a.presets || []).map((p) => h('button', { type: 'button', title: p }, p)));
  $('#input').setAttribute('aria-label', `${a.name}에게 보낼 메시지`);
  showTab('talk');
  updateOffice();
  $('#input').focus();
  try { await renderMessages(); } catch (err) { toast(err.message); }
  updateWorking();
}

function closeChat() {
  $('#chat').classList.add('hidden');
  current = null;
  if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
}

async function renderMessages() {
  const id = current;
  const history = await api(`/api/agents/${encodeURIComponent(id)}/history`);
  if (id !== current) return;
  const box = $('#messages');
  box.replaceChildren();
  const shown = history.slice(-MAX_MESSAGES);
  omitted = history.length - shown.length;
  if (!history.length) box.append(h('div', { class: 'empty' }, `${agent(id).name}에게 할 일을 말해 보세요.`));
  const frag = document.createDocumentFragment();
  for (const m of shown) frag.append(messageEl(m.role, m.text));
  for (const t of live.get(id) || []) frag.append(messageEl('live', t));
  box.append(frag);
  trimMessages(box);
  box.scrollTop = box.scrollHeight;
}

function messageEl(role, text) {
  const el = h('div', { class: `msg ${role}` });
  if (role === 'assistant' || role === 'live') el.innerHTML = md(text); // md() 가 모든 글자를 이스케이프한다
  else el.textContent = text;
  return el;
}

// 메시지가 상한을 넘으면 오래된 것부터 지우고, 맨 위에 "n개 생략" 안내를 둔다
function trimMessages(box) {
  const msgs = box.querySelectorAll(':scope > .msg');
  for (let i = 0; i < msgs.length - MAX_MESSAGES; i++) { msgs[i].remove(); omitted++; }
  let note = box.querySelector(':scope > .omitted');
  if (omitted > 0) {
    if (!note) { note = h('div', { class: 'omitted' }); box.prepend(note); }
    note.textContent = `이전 메시지 ${omitted}개는 화면에서 생략했어요 (최근 ${MAX_MESSAGES}개만 표시)`;
  } else if (note) note.remove();
}

function addMessage(role, text, scroll = true) {
  const box = $('#messages');
  box.querySelector('.empty')?.remove();
  // 사용자가 위로 올려 읽는 중이면 새 메시지가 와도 아래로 끌어내리지 않는다 (직접 보낸 메시지는 예외)
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  box.appendChild(messageEl(role, text));
  trimMessages(box);
  if (scroll && (nearBottom || role === 'user')) box.scrollTop = box.scrollHeight;
}

function updateWorking() {
  const on = current && busy.has(current);
  $('#working').classList.toggle('hidden', !on);
  if (on) $('#working-label').textContent = `${busy.get(current) || '작업 중'}…`;
}

async function showTab(name) {
  document.querySelectorAll('.tabs button').forEach((b) => {
    const on = b.dataset.tab === name;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', String(on));
    b.tabIndex = on ? 0 : -1;
  });
  for (const t of TABS) $(`#tab-${t}`).classList.toggle('hidden', t !== name);
  const id = current;
  try {
    if (name === 'guide') {
      const g = await api(`/api/agents/${encodeURIComponent(id)}/guide`);
      if (id === current) $('#guide-text').value = g.text;
    }
    if (name === 'files') await loadFiles();
  } catch (err) { toast(err.message); }
}

async function loadFiles() {
  const id = current;
  const files = await api(`/api/agents/${encodeURIComponent(id)}/files`);
  if (id !== current) return;
  const list = $('#file-list');
  $('#file-view').classList.add('hidden');
  list.replaceChildren(...(files.length ? files.map((f) =>
    h('button', { type: 'button', 'data-path': f.path }, f.path, h('small', {}, new Date(f.mtime).toLocaleString('ko-KR'))))
    : [h('div', { class: 'empty' }, '아직 저장된 결과물이 없습니다.')]));
}

function setupChat() {
  $('#chat-close').onclick = closeChat;
  const tabs = [...document.querySelectorAll('.tabs button')];
  tabs.forEach((b, i) => {
    b.onclick = () => showTab(b.dataset.tab);
    b.onkeydown = (e) => { // 좌우 화살표로 탭 이동
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const next = tabs[(i + step + tabs.length) % tabs.length];
      next.focus();
      showTab(next.dataset.tab);
    };
  });
  // 예시 문구와 결과물 목록은 버튼을 다시 만들 때마다 리스너를 붙이지 않고 위임으로 처리한다
  $('#presets').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (b) { $('#input').value = b.textContent; $('#input').focus(); }
  });
  $('#file-list').addEventListener('click', guard(async (e) => {
    const b = e.target.closest('button[data-path]');
    if (!b || !current) return;
    const id = current;
    const text = await api(`/api/agents/${encodeURIComponent(id)}/file?path=${encodeURIComponent(b.dataset.path)}`);
    if (id !== current) return;
    const v = $('#file-view');
    v.textContent = text;
    v.classList.remove('hidden');
  }));
  $('#composer').onsubmit = async (e) => {
    e.preventDefault();
    const text = $('#input').value.trim();
    if (!text || !current) return;
    const id = current;
    $('#input').value = '';
    addMessage('user', text);
    try { await api(`/api/agents/${encodeURIComponent(id)}/chat`, { method: 'POST', body: JSON.stringify({ message: text }) }); }
    catch (err) { if (id === current) addMessage('error', err.message); }
  };
  $('#input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#composer').requestSubmit(); }
  });
  $('#btn-stop').onclick = guard(() => api(`/api/agents/${encodeURIComponent(current)}/stop`, { method: 'POST' }));
  $('#btn-reset').onclick = guard(async () => {
    if (!confirm(`${agent(current).name}와의 대화를 지우고 새로 시작할까요? (저장된 결과물 파일은 그대로 남습니다)`)) return;
    await api(`/api/agents/${encodeURIComponent(current)}/reset`, { method: 'POST' });
    live.delete(current);
    await renderMessages();
  });
  $('#btn-save-guide').onclick = guard(async () => {
    await api(`/api/agents/${encodeURIComponent(current)}/guide`, { method: 'PUT', body: JSON.stringify({ text: $('#guide-text').value }) });
    toast('작업 가이드를 저장했습니다');
  });
}

// ---------- 알림 설정 ----------
function openSettings() {
  lastFocus = document.activeElement;
  $('#ntfy-topic').value = config.notify?.ntfyTopic || `ai-office-${Math.random().toString(36).slice(2, 10)}`;
  $('#settings').classList.remove('hidden');
  $('#ntfy-topic').focus();
}
function closeSettings() {
  $('#settings').classList.add('hidden');
  if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
}

function setupSettings() {
  $('#btn-settings').onclick = openSettings;
  $('#btn-settings-close').onclick = closeSettings;
  $('#btn-notify-save').onclick = guard(async () => {
    const topic = $('#ntfy-topic').value.trim();
    await api('/api/notify', { method: 'POST', body: JSON.stringify({ ntfyTopic: topic, test: !!topic }) });
    config.notify = { ...config.notify, ntfyTopic: topic };
    toast(topic ? '저장했습니다. 휴대폰에 테스트 알림이 왔는지 확인하세요.' : '알림을 껐습니다');
    closeSettings();
  });
  // Esc: 설정창이 열려 있으면 그것부터, 아니면 대화창을 닫는다
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (!$('#settings').classList.contains('hidden')) closeSettings();
    else if (!$('#chat').classList.contains('hidden')) closeChat();
  });
}

// ---------- 실시간 이벤트 ----------
function handleEvent(ev) {
  const id = ev.agentId;
  const isOpen = id && id === current;
  switch (ev.type) {
    case 'hello':
      busy.clear();
      ev.busy.forEach((b) => busy.set(b, '작업 중'));
      break;
    case 'status':
      if (ev.status === 'busy') busy.set(id, ev.label);
      else busy.delete(id);
      break;
    case 'user':
      if (isOpen) addMessage('user', ev.text);
      break;
    case 'text': {
      const arr = live.get(id) || [];
      arr.push(ev.text);
      if (arr.length > MAX_LIVE) arr.splice(0, arr.length - MAX_LIVE);
      live.set(id, arr);
      if (isOpen) addMessage('live', ev.text);
      break;
    }
    case 'tool':
      if (isOpen) addMessage('tool', ev.text);
      break;
    case 'done':
    case 'error':
      if (!ev.partial) live.delete(id);
      if (isOpen) {
        if (!ev.partial) $('#messages').querySelectorAll('.msg.live').forEach((m) => m.remove());
        addMessage(ev.type === 'done' ? 'assistant' : 'error', ev.text);
      } else if (!ev.partial && agent(id)) {
        unread.add(id);
        toast(`${agent(id).name}: ${ev.type === 'done' ? '작업을 마쳤어요' : '문제가 생겼어요'} (눌러서 보기)`, () => openChat(id));
      }
      break;
  }
  scheduleUpdate();
}

function connectEvents() {
  const es = new EventSource('/api/events'); // 끊기면 브라우저가 알아서 다시 연결하고, 연결될 때마다 'hello' 로 상태를 맞춘다
  es.onmessage = (e) => {
    let ev;
    try { ev = JSON.parse(e.data); } catch { return; }
    handleEvent(ev);
  };
  window.addEventListener('pagehide', () => es.close(), { once: true });
}

// ---------- 시작 ----------
async function loadConfig() {
  config = await api('/api/config');
  config.busy.forEach((b) => busy.has(b) || busy.set(b, '작업 중'));
  buildOffice();
}

// 사무실 그림 비율에 맞춰 무대 크기를 바꾼다 (클릭 영역 %가 그림과 정확히 맞도록)
$('#office-img').onload = (e) => {
  const { naturalWidth: w, naturalHeight: ht } = e.target;
  if (w && ht) $('#stage').style.aspectRatio = `${w} / ${ht}`;
};
$('#office-img').onerror = () => {
  hasOfficeImage = false;
  $('#office-img').classList.add('hidden');
  $('#placeholder').classList.remove('hidden');
  updateOffice();
};

loadConfig().then(() => {
  setupOfficeEvents();
  setupLayoutEditor();
  setupChat();
  setupSettings();
  setupView();
  connectEvents();
}).catch((err) => toast(`서버에 연결하지 못했어요: ${err.message}`));
})();
