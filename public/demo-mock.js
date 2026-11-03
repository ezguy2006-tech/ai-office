// 서버 없이 화면을 확인하기 위한 가짜 데이터. index.html?demo 로 열 때만 불러온다 (평소에는 로드되지 않음).
//   ?demo            가짜 직원 11명 + 대화 기록 + 진행 상황 스트림
//   ?demo&flood=2000  열려 있는 직원에게 도구 로그를 2000줄 쏟아 부어 표시 개수 제한을 확인
//   ?demo&3d          3D 사무실(꺼진 상태) + 아래 직원 목록 버튼 화면
//   ?demo&xss         이름·파일명·답변에 HTML 을 섞어 화면에 글자 그대로 나오는지 확인
(() => {
  const q = new URLSearchParams(location.search);
  const XSS = q.has('xss') ? '<img src=x onerror="alert(\'xss\')">' : '';
  const ids = ['leader', 'jisik', 'politics', 'japan', 'hotissue', 'sangtta', 'analyst', 'insta', 'fortune', 'rougo', 'sgiiin'];
  const names = ['한결', '지우', '정민', '하루', '소라', '도담', '데이', '인아', '복희', '유키', '세나'];
  const colors = ['#3b5bdb', '#f59f00', '#e03131', '#1098ad', '#f76707', '#2f9e44', '#7048e8', '#d6336c', '#9c36b5', '#0ca678', '#495057'];
  const agents = ids.map((id, i) => ({
    id, name: names[i] + XSS, title: i === 0 ? '팀장 (총괄 PD)' : `${names[i]} 담당 아주 긴 직책 이름 테스트`, role: '데모용 역할 설명입니다.',
    color: colors[i], hotspot: { x: 3 + (i % 6) * 16, y: 10 + Math.floor(i / 6) * 45, w: 12, h: 30 },
    presets: ['오늘 할 일 정리해 줘', '아주아주 긴 예시 문구가 휴대폰 화면 폭을 넘어가도 가로 스크롤이 생기지 않는지 확인합니다'],
  }));
  const history = {};
  for (const id of ids) {
    history[id] = Array.from({ length: id === 'leader' ? 260 : 3 }, (_, i) => (
      i % 3 === 0 ? { role: 'user', text: `요청 ${i}` }
        : i % 3 === 1 ? { role: 'tool', text: `🔍 검색: 키워드 ${i}` }
          : { role: 'assistant', text: `**답변 ${i}** ${XSS}\n- 항목 https://example.com/아주/긴/주소/${'x'.repeat(80)}\n| 표 | 열 | 열 | 열 |\n|---|---|---|---|\n| 아주긴셀내용아주긴셀내용 | b | c | d |\n[링크](https://example.com/"onmouseover="alert(1))` }
    ));
  }
  const json = (body) => new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } });
  const realFetch = window.fetch.bind(window);
  window.fetch = async (url, opts = {}) => {
    const u = new URL(url, location.href);
    if (!u.pathname.startsWith('/api/')) return realFetch(url, opts);
    const p = u.pathname.split('/').filter(Boolean).map(decodeURIComponent);
    if (u.pathname === '/api/config') return json({ agents, leaderId: 'leader', notify: { ntfyTopic: '' }, busy: ['japan'] });
    if (u.pathname === '/api/office3d/status') return json(q.has('3d') ? { enabled: true, running: false, url: '' } : { enabled: false });
    if (p[1] === 'agents') {
      const id = p[2], action = p[3];
      if (action === 'history') return json(history[id] || []);
      if (action === 'guide') return json({ text: `# ${id} 작업 가이드 (데모)` });
      if (action === 'files') return json([{ path: `대본/2026-11-03_${XSS}아주_긴_파일_이름_${'가'.repeat(40)}.md`, size: 10, mtime: Date.now() }]);
      if (action === 'file') return new Response(`파일 내용 (데모): ${u.searchParams.get('path')}`, { headers: { 'content-type': 'text/plain' } });
      if (action === 'chat') {
        const msg = JSON.parse(opts.body || '{}').message;
        (history[id] = history[id] || []).push({ role: 'user', text: msg });
        setTimeout(() => emit({ type: 'status', agentId: id, status: 'busy', label: '데모 작업 중' }), 200);
        setTimeout(() => emit({ type: 'tool', agentId: id, text: '🔍 검색: 데모' }), 500);
        setTimeout(() => emit({ type: 'text', agentId: id, text: '찾는 중…' }), 800);
        setTimeout(() => { emit({ type: 'done', agentId: id, text: `"${msg}" 처리 끝 (데모)` }); emit({ type: 'status', agentId: id, status: 'idle' }); }, 1500);
      }
      return json({ ok: true });
    }
    return json({ ok: true });
  };

  let source = null;
  const emit = (ev) => source && source.onmessage && source.onmessage({ data: JSON.stringify(ev) });
  window.EventSource = class {
    constructor() {
      source = this;
      setTimeout(() => {
        emit({ type: 'hello', busy: ['japan'] });
        emit({ type: 'status', agentId: 'japan', status: 'busy', label: '대본 작성 중' });
        const n = Number(q.get('flood')) || 0;
        if (n) {
          let i = 0;
          const tick = () => {
            for (let k = 0; k < 100 && i < n; k++, i++) emit({ type: 'tool', agentId: 'leader', text: `⚙️ 실행: 로그 ${i}` });
            if (i < n) setTimeout(tick, 10);
            else console.log('[demo] flood 끝: 대화창 메시지 수 =', document.querySelectorAll('#messages > .msg').length);
          };
          setTimeout(tick, 300);
        }
      }, 50);
    }
    close() {}
  };
})();
