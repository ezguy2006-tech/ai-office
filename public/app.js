// AI 오피스 화면
const $ = (s) => document.querySelector(s);
const EMOJI = { leader: '📋', jisik: '📚', politics: '🗞️', japan: '🤖', hotissue: '🔥', sangtta: '📈', analyst: '🔎', insta: '📱',
  fortune: '🔮', rougo: '💴', sgiiin: '🎬' };

let config = null;
let current = null;              // 열려 있는 직원 id
const busy = new Map();          // id -> 작업 라벨
const unread = new Set();        // 끝났는데 아직 안 본 직원
const live = new Map();          // id -> 진행 중 중간 메시지들
let hasOfficeImage = true;

const api = (url, opts = {}) =>
  fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts }).then((r) => {
    if (!r.ok) throw new Error(`요청 실패 (${r.status})`);
    return (r.headers.get('content-type') || '').includes('json') ? r.json() : r.text();
  });

function toast(text, onClick) {
  const t = $('#toast');
  t.textContent = text;
  t.classList.remove('hidden');
  t.onclick = () => { t.classList.add('hidden'); onClick && onClick(); };
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add('hidden'), 5000);
}

// ---------- 간단한 마크다운 ----------
function md(src) {
  const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const inline = (s) => esc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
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

// ---------- 사무실 ----------
function renderOffice() {
  const box = $('#hotspots');
  box.innerHTML = '';
  for (const a of config.agents) {
    const el = document.createElement('div');
    // 사무실 그림에 이름표가 이미 그려진 캐릭터는 이름 태그를 마우스를 올렸을 때만 보인다
    el.className = 'spot' + (hasOfficeImage && !a.placeholder ? ' drawn' : '');
    el.dataset.id = a.id;
    el.style.setProperty('--c', a.color);
    Object.assign(el.style, { left: a.hotspot.x + '%', top: a.hotspot.y + '%', width: a.hotspot.w + '%', height: a.hotspot.h + '%' });
    el.innerHTML = `
      ${hasOfficeImage && !a.placeholder ? '' : `<div class="mock">${EMOJI[a.id] || '🧑‍💻'}</div>`}
      <div class="tag"><b>${a.name}</b> · ${a.title}</div>
      ${busy.has(a.id) ? `<div class="badge">${busy.get(a.id) || '작업 중'}…</div>` : unread.has(a.id) ? '<div class="badge done">✓ 완료</div>' : ''}
      <div class="resize"></div>`;
    el.addEventListener('click', () => { if (!document.body.classList.contains('editing')) openChat(a.id); });
    box.appendChild(el);
  }
  renderDock();
}

// ---------- 3D 사무실 + 직원 명단 ----------
let view = (() => { try { return localStorage.getItem('view') || '3d'; } catch { return '3d'; } })();

function renderDock() {
  const dock = $('#dock');
  dock.innerHTML = '';
  for (const a of config.agents) {
    const b = document.createElement('button');
    b.style.setProperty('--c', a.color);
    if (a.id === config.leaderId) b.classList.add('leader');
    const state = busy.has(a.id) ? `<span class="state">${busy.get(a.id) || '작업 중'}…</span>`
      : unread.has(a.id) ? '<span class="state done">✓ 완료</span>' : '';
    b.innerHTML = `<div class="avatar"></div><div class="who"><b>${a.name}</b><small>${a.title}</small></div>${state}`;
    setAvatar(b.querySelector('.avatar'), a);
    b.onclick = () => openChat(a.id);
    dock.appendChild(b);
  }
}

async function check3d() {
  const s = await api('/api/office3d/status');
  if (!s.enabled) return false;
  $('#office3d-off').classList.toggle('hidden', s.running);
  const frame = $('#office3d-frame');
  if (s.running && frame.getAttribute('src') !== s.url) frame.src = s.url;
  return true;
}

async function applyView() {
  const is3d = view === '3d' && (await check3d());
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
  $('#btn-office3d-start').onclick = async () => {
    $('#btn-office3d-start').textContent = '켜는 중…';
    await api('/api/office3d/start', { method: 'POST' });
    setTimeout(() => { $('#btn-office3d-start').textContent = '3D 사무실 켜기'; applyView(); }, 3000);
  };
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
    const h = drag.a.hotspot;
    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    if (drag.mode === 'move') {
      h.x = clamp(drag.h0.x + dx, 0, 100 - h.w);
      h.y = clamp(drag.h0.y + dy, 0, 100 - h.h);
    } else {
      h.w = clamp(drag.h0.w + dx, 4, 100 - h.x);
      h.h = clamp(drag.h0.h + dy, 4, 100 - h.y);
    }
    for (const k of ['x', 'y', 'w', 'h']) h[k] = Math.round(h[k] * 10) / 10;
    Object.assign(drag.spot.style, { left: h.x + '%', top: h.y + '%', width: h.w + '%', height: h.h + '%' });
  });
  stage.addEventListener('pointerup', () => { drag = null; });

  $('#btn-layout').onclick = () => {
    const on = document.body.classList.toggle('editing');
    $('#btn-layout').textContent = on ? '편집 취소' : '배치 편집';
    $('#btn-save-layout').classList.toggle('hidden', !on);
    if (!on) loadConfig(); // 취소하면 저장된 배치로 되돌림
  };
  $('#btn-save-layout').onclick = async () => {
    const body = Object.fromEntries(config.agents.map((a) => [a.id, a.hotspot]));
    await api('/api/layout', { method: 'POST', body: JSON.stringify(body) });
    document.body.classList.remove('editing');
    $('#btn-layout').textContent = '배치 편집';
    $('#btn-save-layout').classList.add('hidden');
    toast('배치를 저장했습니다');
  };
}

// ---------- 대화창 ----------
const agent = (id) => config.agents.find((a) => a.id === id);

function setAvatar(el, a) {
  el.style.setProperty('--c', a.color);
  el.textContent = a.name[0];
  const img = new Image();
  img.onload = () => { el.style.backgroundImage = `url(${img.src})`; el.textContent = ''; };
  img.src = `images/portraits/${a.id}.png`;
}

async function openChat(id) {
  current = id;
  unread.delete(id);
  renderOffice();
  const a = agent(id);
  $('#chat').classList.remove('hidden');
  $('#chat-name').textContent = a.name;
  $('#chat-title').textContent = `${a.title} — ${a.role}`;
  setAvatar($('#chat-avatar'), a);
  $('#presets').innerHTML = '';
  for (const p of a.presets || []) {
    const b = document.createElement('button');
    b.textContent = p;
    b.title = p;
    b.onclick = () => { $('#input').value = p; $('#input').focus(); };
    $('#presets').appendChild(b);
  }
  showTab('talk');
  await renderMessages();
  updateWorking();
}

async function renderMessages() {
  const id = current;
  const history = await api(`/api/agents/${id}/history`);
  if (id !== current) return;
  const box = $('#messages');
  box.innerHTML = '';
  if (!history.length) box.innerHTML = `<div class="empty">${agent(id).name}에게 할 일을 말해 보세요.</div>`;
  for (const m of history) addMessage(m.role, m.text, false);
  for (const t of live.get(id) || []) addMessage('live', t, false);
  box.scrollTop = box.scrollHeight;
}

function addMessage(role, text, scroll = true) {
  const box = $('#messages');
  box.querySelector('.empty')?.remove();
  const el = document.createElement('div');
  el.className = `msg ${role}`;
  if (role === 'assistant' || role === 'live') el.innerHTML = md(text);
  else el.textContent = text;
  box.appendChild(el);
  if (scroll) box.scrollTop = box.scrollHeight;
}

function updateWorking() {
  const on = current && busy.has(current);
  $('#working').classList.toggle('hidden', !on);
  if (on) $('#working-label').textContent = `${busy.get(current) || '작업 중'}…`;
}

function showTab(name) {
  document.querySelectorAll('.tabs button').forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
  for (const t of ['talk', 'guide', 'files']) $(`#tab-${t}`).classList.toggle('hidden', t !== name);
  if (name === 'guide') api(`/api/agents/${current}/guide`).then((g) => { $('#guide-text').value = g.text; });
  if (name === 'files') loadFiles();
}

async function loadFiles() {
  const files = await api(`/api/agents/${current}/files`);
  const list = $('#file-list');
  $('#file-view').classList.add('hidden');
  list.innerHTML = files.length ? '' : '<div class="empty">아직 저장된 결과물이 없습니다.</div>';
  for (const f of files) {
    const b = document.createElement('button');
    b.innerHTML = `${f.path}<small>${new Date(f.mtime).toLocaleString('ko-KR')}</small>`;
    b.onclick = async () => {
      const text = await api(`/api/agents/${current}/file?path=${encodeURIComponent(f.path)}`);
      const v = $('#file-view');
      v.textContent = text;
      v.classList.remove('hidden');
    };
    list.appendChild(b);
  }
}

function setupChat() {
  $('#chat-close').onclick = () => { $('#chat').classList.add('hidden'); current = null; };
  document.querySelectorAll('.tabs button').forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  $('#composer').onsubmit = async (e) => {
    e.preventDefault();
    const text = $('#input').value.trim();
    if (!text || !current) return;
    $('#input').value = '';
    addMessage('user', text);
    try { await api(`/api/agents/${current}/chat`, { method: 'POST', body: JSON.stringify({ message: text }) }); }
    catch (err) { addMessage('error', err.message); }
  };
  $('#input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#composer').requestSubmit(); }
  });
  $('#btn-stop').onclick = () => api(`/api/agents/${current}/stop`, { method: 'POST' });
  $('#btn-reset').onclick = async () => {
    if (!confirm(`${agent(current).name}와의 대화를 지우고 새로 시작할까요? (저장된 결과물 파일은 그대로 남습니다)`)) return;
    await api(`/api/agents/${current}/reset`, { method: 'POST' });
    renderMessages();
  };
  $('#btn-save-guide').onclick = async () => {
    await api(`/api/agents/${current}/guide`, { method: 'PUT', body: JSON.stringify({ text: $('#guide-text').value }) });
    toast('작업 가이드를 저장했습니다');
  };
}

// ---------- 알림 설정 ----------
function setupSettings() {
  $('#btn-settings').onclick = () => {
    $('#ntfy-topic').value = config.notify?.ntfyTopic || `ai-office-${Math.random().toString(36).slice(2, 10)}`;
    $('#settings').classList.remove('hidden');
  };
  $('#btn-settings-close').onclick = () => $('#settings').classList.add('hidden');
  $('#btn-notify-save').onclick = async () => {
    const topic = $('#ntfy-topic').value.trim();
    await api('/api/notify', { method: 'POST', body: JSON.stringify({ ntfyTopic: topic, test: !!topic }) });
    config.notify = { ...config.notify, ntfyTopic: topic };
    toast(topic ? '저장했습니다. 휴대폰에 테스트 알림이 왔는지 확인하세요.' : '알림을 껐습니다');
    $('#settings').classList.add('hidden');
  };
}

// ---------- 실시간 이벤트 ----------
function connectEvents() {
  const es = new EventSource('/api/events');
  es.onmessage = (e) => {
    const ev = JSON.parse(e.data);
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
          $('#messages').querySelectorAll('.msg.live').forEach((m) => !ev.partial && m.remove());
          addMessage(ev.type === 'done' ? 'assistant' : 'error', ev.text);
        } else if (!ev.partial) {
          unread.add(id);
          toast(`${agent(id).name}: ${ev.type === 'done' ? '작업을 마쳤어요' : '문제가 생겼어요'} (눌러서 보기)`, () => openChat(id));
        }
        break;
    }
    renderOffice();
    updateWorking();
  };
}

// ---------- 시작 ----------
async function loadConfig() {
  config = await api('/api/config');
  config.busy.forEach((b) => busy.has(b) || busy.set(b, '작업 중'));
  renderOffice();
}

// 사무실 그림 비율에 맞춰 무대 크기를 바꾼다 (클릭 영역 %가 그림과 정확히 맞도록)
$('#office-img').onload = (e) => {
  const { naturalWidth: w, naturalHeight: h } = e.target;
  if (w && h) $('#stage').style.aspectRatio = `${w} / ${h}`;
};
$('#office-img').onerror = () => {
  hasOfficeImage = false;
  $('#office-img').classList.add('hidden');
  $('#placeholder').classList.remove('hidden');
  if (config) renderOffice();
};

loadConfig().then(() => {
  setupLayoutEditor();
  setupChat();
  setupSettings();
  setupView();
  connectEvents();
});
