// AI 오피스 로컬 서버 — 외부 패키지 없이 Node 내장 모듈만 사용
const http = require('http');
const fs = require('fs');
const path = require('path');
const { spawn, execFile } = require('child_process');

const ROOT = __dirname;
const PUBLIC = path.join(ROOT, 'public');
// 테스트에서는 환경변수로 설정·데이터·직원 폴더 위치를 임시 폴더로 바꿀 수 있다 (평소엔 기본값 그대로)
const WORKSPACES = process.env.AI_OFFICE_WORKSPACES || path.join(ROOT, 'workspaces');
const DATA = process.env.AI_OFFICE_DATA || path.join(ROOT, 'data');
const CONFIG_PATH = process.env.AI_OFFICE_CONFIG || path.join(ROOT, 'config.json');
const STATE_PATH = path.join(DATA, 'state.json');

fs.mkdirSync(path.join(DATA, 'history'), { recursive: true });

// 파일을 임시 이름으로 먼저 다 쓴 뒤 이름을 바꿔 덮어쓴다. 쓰는 도중 꺼져도 원래 파일(config.json 의 키 등)이 반쪽으로 깨지지 않는다.
function writeFileAtomic(file, text) {
  const tmp = `${file}.tmp-${process.pid}`;
  try {
    fs.writeFileSync(tmp, text, 'utf8');
    fs.renameSync(tmp, file);
  } catch (e) {
    try { fs.rmSync(tmp, { force: true }); } catch { /* 임시 파일 정리 실패는 무시 */ }
    throw e;
  }
}

function loadConfig() {
  let raw;
  try { raw = fs.readFileSync(CONFIG_PATH, 'utf8'); }
  catch (e) {
    throw new Error(e.code === 'ENOENT'
      ? `설정 파일이 없습니다: ${CONFIG_PATH}\n→ config.example.json 을 config.json 으로 복사한 뒤 경로·키를 고치세요 (docs/설치.md 4단계).`
      : `설정 파일을 읽지 못했습니다: ${e.message}`);
  }
  let c;
  try { c = JSON.parse(raw.replace(/^\uFEFF/, '')); } // 메모장이 붙인 BOM 은 무시한다
  catch (e) { throw new Error(`config.json 이 올바른 JSON 이 아닙니다: ${e.message}\n→ 쉼표·따옴표를 확인하세요. 백업(config.json.bak*)이 있으면 그것으로 되돌릴 수 있습니다.`); }
  if (!c || !Array.isArray(c.agents) || !c.agents.length) throw new Error('config.json 에 agents(직원 목록)가 없습니다.');
  return c;
}
const saveConfig = (c) => writeFileAtomic(CONFIG_PATH, JSON.stringify(c, null, 2));
let config;
try { config = loadConfig(); } catch (e) {
  if (require.main === module) { console.error(`\n[AI 오피스] ${e.message}\n`); process.exit(1); }
  throw e;
}

const readJson = (p, fallback) => {
  try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch { return fallback; }
};
const state = readJson(STATE_PATH, { sessions: {} });
const saveState = () => writeFileAtomic(STATE_PATH, JSON.stringify(state, null, 2));

const agentById = (id) => config.agents.find((a) => a.id === id);
const workspaceOf = (agent) => path.join(WORKSPACES, agent.folder);

// ---------- 작업 가이드 (각 직원 폴더의 CLAUDE.md) ----------

function defaultGuide(agent) {
  if (agent.id === config.leaderId) {
    return `# ${agent.name} — ${agent.title}

## 맡은 일
${agent.role}

## 일하는 방식
- 사용자의 요청을 팀원 중 가장 알맞은 사람에게 나눠 준다. 한 사람에게 몰지 않는다.
- 검수할 때는 각 팀원 폴더의 CLAUDE.md(작업 가이드)를 기준으로 본다.
- 지어낸 숫자·출처, 빠진 근거, 가이드와 다른 형식은 반드시 수정 요청한다.
- 최종 보고는 짧게: 누가 무엇을 했는지, 저장된 파일, 남은 일.
`;
  }
  return `# ${agent.name} — ${agent.title}

## 맡은 일
${agent.role}

## 작업 규칙
- 결과물은 이 폴더 안에 저장한다.
  - 주제 후보: \`주제후보/YYYY-MM-DD_제목.md\`
  - 대본·완성본: \`대본/YYYY-MM-DD_제목.md\`
- 숫자·사실·출처를 지어내지 않는다. 주제와 사실에는 근거 링크를 붙인다.
- 유튜브 작업은 설치된 스킬을 쓴다: 잘 된 영상 찾기 yt-viral, 대본 yt-script, 제목·썸네일 yt-package, 설명·태그 yt-seo.
- 한국어로 답하고, 마지막에 "저장한 파일" 목록을 적는다.

## 채널 정보 (직접 채워 주세요)
- 채널 링크:
- 시청자:
- 말투:
- 영상 길이:
- 다루지 않는 주제·금지 표현:

## 대본 출력 형식 (기존 자동화가 받는 형식에 맞게 고쳐 주세요)
1. 제목
2. 썸네일 문구
3. 대본 (장면별로 [장면 n] 나레이션 / 화면 설명)
4. 설명·태그
`;
}

function ensureWorkspace(agent) {
  const dir = workspaceOf(agent);
  fs.mkdirSync(dir, { recursive: true });
  const guide = path.join(dir, 'CLAUDE.md');
  if (!fs.existsSync(guide)) fs.writeFileSync(guide, defaultGuide(agent), 'utf8');
  return dir;
}
config.agents.forEach(ensureWorkspace);

// ---------- 대화 기록 ----------

const historyPath = (id) => path.join(DATA, 'history', `${id}.json`);
// 기록 파일이 배열이 아니면(손상·수동 편집) 빈 기록으로 본다 — 아니면 push 에서 서버 작업이 죽는다
const getHistory = (id) => {
  const h = readJson(historyPath(id), []);
  return Array.isArray(h) ? h : [];
};
const HISTORY_MAX = 300;
// 기록은 최근 HISTORY_MAX 건만 남긴다
const trimHistory = (list, max = HISTORY_MAX) => list.slice(-max);
function pushHistory(id, entry) {
  const h = getHistory(id);
  h.push({ time: Date.now(), ...entry });
  writeFileAtomic(historyPath(id), JSON.stringify(trimHistory(h), null, 2));
}

// ---------- 실시간 이벤트 (SSE) ----------

const clients = new Set();
function broadcast(event) {
  const data = `data: ${JSON.stringify(event)}\n\n`;
  for (const res of [...clients]) {
    try { res.write(data); } catch { clients.delete(res); } // 이미 닫힌 화면은 목록에서 뺀다
  }
}

// 대화 기록에 남기고 화면에도 보낸다 (여러 곳에서 복붙되던 두 줄을 하나로)
function announce(agentId, text, { type = 'done', partial = false } = {}) {
  pushHistory(agentId, { role: type === 'user' ? 'user' : 'assistant', text });
  broadcast({ type, agentId, text, ...(partial ? { partial: true } : {}) });
}

// ---------- 모바일 알림 (ntfy) ----------

async function notify(title, message) {
  const { ntfyServer, ntfyTopic } = config.notify || {};
  if (!ntfyTopic) return;
  try {
    await fetch(ntfyServer || 'https://ntfy.sh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic: ntfyTopic, title, message: String(message ?? '').slice(0, 500) }),
      signal: AbortSignal.timeout(10000), // 알림 서버가 응답하지 않아도 작업이 매달려 있지 않게
    });
  } catch (e) {
    console.error('알림 전송 실패:', e.message);
  }
}

// ---------- Claude 실행 ----------

function claudeCommand() {
  if (config.claudePath) return config.claudePath;
  if (process.platform === 'win32' && process.env.APPDATA) {
    const exe = path.join(process.env.APPDATA, 'npm', 'node_modules', '@anthropic-ai', 'claude-code', 'bin', 'claude.exe');
    if (fs.existsSync(exe)) return exe;
  }
  return 'claude';
}

// Claude 데스크톱 앱 안에서 서버를 띄웠을 때 따라오는 내부 환경변수를 지워, 직원들이 독립된 CLI로 돌게 한다
function childEnv(agent) {
  const env = { ...process.env };
  const inHost = 'CLAUDECODE' in env;
  for (const k of Object.keys(env)) {
    if (k === 'CLAUDECODE' || k.startsWith('CLAUDE_CODE_') || k.startsWith('CLAUDE_AGENT_SDK') || k === 'CLAUDE_PID') delete env[k];
  }
  if (inHost) delete env.ANTHROPIC_BASE_URL;
  // 외부 모델 연결(Zro 등): 직원에게 provider 가 지정돼 있으면 그 직원만 해당 서버로 보낸다. config.providers 참고
  const prov = agent && agent.provider && config.providers && config.providers[agent.provider];
  if (prov && prov.apiKey && !prov.disabled) {
    env.ANTHROPIC_BASE_URL = prov.baseUrl;
    env.ANTHROPIC_AUTH_TOKEN = prov.apiKey;
    delete env.ANTHROPIC_API_KEY;
    const m = agent.model;
    if (m) {
      env.ANTHROPIC_MODEL = m;
      for (const slot of ['OPUS', 'SONNET', 'FABLE', 'HAIKU']) env['ANTHROPIC_DEFAULT_' + slot + '_MODEL'] = m;
      env.CLAUDE_CODE_SUBAGENT_MODEL = m;
    }
  }
  return env;
}

const running = new Map(); // agentId -> child process
const queues = new Map(); // agentId -> Promise (한 직원은 한 번에 한 작업)

function describeTool(name, input = {}) {
  const short = (s) => String(s || '').slice(0, 80);
  switch (name) {
    case 'WebSearch': return `🔍 검색: ${short(input.query)}`;
    case 'WebFetch': return `🌐 페이지 읽기: ${short(input.url)}`;
    case 'Write': return `💾 파일 저장: ${short(path.basename(input.file_path || ''))}`;
    case 'Edit': return `✏️ 파일 수정: ${short(path.basename(input.file_path || ''))}`;
    case 'Read': return `📖 파일 읽기: ${short(path.basename(input.file_path || ''))}`;
    case 'Skill': return `🧩 스킬 사용: ${short(input.skill)}`;
    case 'Bash': return `⚙️ 실행: ${short(input.command)}`;
    default: return `🔧 ${name}`;
  }
}

// 한 직원에게 프롬프트 하나를 실행. 진행 상황을 broadcast하고 최종 답변 텍스트를 돌려준다.
// quiet: 팀장의 분배·검수처럼 사용자에게 날것(JSON)을 보여주지 않을 때
function runClaude(agent, prompt, { label = '', newSession = false, quiet = false } = {}) {
  const prev = queues.get(agent.id) || Promise.resolve();
  const job = prev.catch(() => {}).then(() => new Promise((resolve, reject) => {
    const args = ['-p', '--output-format', 'stream-json', '--verbose',
      '--permission-mode', 'acceptEdits',
      '--allowedTools', agent.tools || config.defaultTools];
    const sessionId = !newSession && state.sessions[agent.id];
    if (sessionId) args.push('--resume', sessionId);
    if (agent.model) args.push('--model', agent.model);
    // 자기 폴더 밖에서 함께 볼 폴더 (config 의 addDirs, ai-office 폴더 기준 상대경로 가능)
    for (const d of agent.addDirs || []) args.push('--add-dir', path.resolve(ROOT, d));

    const cmd = claudeCommand();
    // claudePath 가 .js 파일이면 node 로 실행
    const [exe, argv] = cmd.endsWith('.js') ? [process.execPath, [cmd, ...args]] : [cmd, args];
    const child = spawn(exe, argv, { cwd: ensureWorkspace(agent), windowsHide: true, env: childEnv(agent) });
    running.set(agent.id, child);
    broadcast({ type: 'status', agentId: agent.id, status: 'busy', label });

    let buffer = '';
    let finalText = '';
    let collected = '';
    let stderr = '';

    child.stdout.on('data', (chunk) => {
      buffer += chunk.toString('utf8');
      let idx;
      while ((idx = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, idx).trim();
        buffer = buffer.slice(idx + 1);
        if (!line) continue;
        let msg;
        try { msg = JSON.parse(line); } catch { continue; }
        if (msg.session_id && msg.session_id !== state.sessions[agent.id]) {
          state.sessions[agent.id] = msg.session_id;
          saveState();
        }
        if (msg.type === 'assistant' && msg.message && Array.isArray(msg.message.content)) {
          for (const part of msg.message.content) {
            if (part.type === 'text' && part.text) {
              collected += (collected ? '\n\n' : '') + part.text;
              if (!quiet) broadcast({ type: 'text', agentId: agent.id, text: part.text });
            } else if (part.type === 'tool_use') {
              const line = describeTool(part.name, part.input);
              pushHistory(agent.id, { role: 'tool', text: line });
              broadcast({ type: 'tool', agentId: agent.id, text: line });
            }
          }
        } else if (msg.type === 'result') {
          finalText = msg.result || collected;
        }
      }
    });
    child.stderr.on('data', (c) => { stderr += c.toString('utf8'); });
    child.on('error', (e) => { stderr += e.message; });
    // claude 가 없거나 바로 종료되면 stdin 쓰기에서 EPIPE 가 난다 — 처리하지 않으면 서버 전체가 죽는다
    child.stdin.on('error', (e) => { if (e.code !== 'EPIPE') stderr += e.message; });
    child.on('close', (code) => {
      running.delete(agent.id);
      const text = finalText || collected;
      if (code === 0 && text) {
        if (!quiet) {
          announce(agent.id, text);
        }
        resolve(text);
      } else {
        let err = text || stderr.trim().slice(-800) || `작업이 중단되었습니다 (코드 ${code})`;
        if (/Not logged in|\/login/i.test(err)) {
          err += '\n\n👉 Claude CLI 로그인이 필요합니다. 명령 프롬프트에서 `claude` 를 실행하고 /login 으로 한 번만 로그인한 뒤 다시 시도하세요.';
        }
        pushHistory(agent.id, { role: 'error', text: err });
        broadcast({ type: 'error', agentId: agent.id, text: err });
        reject(new Error(err));
      }
      broadcast({ type: 'status', agentId: agent.id, status: 'idle' });
    });

    child.stdin.end(prompt, 'utf8');
  }));
  queues.set(agent.id, job);
  return job;
}

function stopAgent(id) {
  const child = running.get(id);
  if (!child) return false;
  if (process.platform === 'win32') execFile('taskkill', ['/pid', String(child.pid), '/T', '/F'], () => {});
  else child.kill('SIGTERM');
  return true;
}

// ---------- 팀장: 분배 → 실행 → 검수 ----------

function extractJson(text) {
  const src = String(text ?? '');
  const fenced = src.match(/```(?:json)?\s*([\s\S]*?)```/);
  const raw = fenced ? fenced[1] : src.slice(src.indexOf('{'), src.lastIndexOf('}') + 1);
  const value = JSON.parse(raw);
  // null·배열·글자 같은 값이 오면 이후 코드가 value.xxx 에서 멈추므로 여기서 걸러 낸다
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('JSON 객체가 아닙니다');
  return value;
}
const asList = (x) => (Array.isArray(x) ? x.filter((v) => v && typeof v === 'object') : []);

function roster() {
  return config.agents
    .filter((a) => a.id !== config.leaderId)
    .map((a) => `- ${a.id} | ${a.name} (${a.title}): ${a.role}`)
    .join('\n');
}

async function leaderRun(request) {
  const leader = agentById(config.leaderId);
  const say = (text) => announce(leader.id, text, { partial: true });

  // 1) 분배
  const planText = await runClaude(leader, `사용자 요청:
"""${request}"""

팀원 명단 (id | 이름 (직책): 맡은 일):
${roster()}

이 요청을 팀원에게 나눠 줘. 팀원에게 시킬 일이 없고 네가 바로 답할 수 있는 질문이면 assignments를 비워 두고 reply에 답을 써.
도구는 쓰지 말고, 아래 JSON 하나만 출력해:
{"reply": "사용자에게 할 한두 문장", "assignments": [{"agent": "팀원 id", "task": "그 팀원이 할 일을 구체적으로"}]}`, { label: '업무 분배 중', quiet: true });

  let plan;
  try { plan = extractJson(planText); } catch { return planText; }
  const assignments = asList(plan.assignments).filter((a) => agentById(a.agent) && a.agent !== leader.id && typeof a.task === 'string');
  if (!assignments.length) return plan.reply || planText;

  say(`📋 ${plan.reply || '업무를 나눴습니다.'}\n\n` +
    assignments.map((a) => `- **${agentById(a.agent).name}**: ${a.task}`).join('\n'));

  // 2) 팀원 실행 (동시에)
  const runOne = async (a, task) => {
    const member = agentById(a.agent);
    announce(member.id, `[${leader.name} 팀장 지시] ${task}`, { type: 'user' });
    try { return await runClaude(member, `[${leader.name} 팀장 지시]\n${task}`, { label: '팀장 지시 작업 중' }); }
    catch (e) { return `(실패) ${e.message}`; }
  };
  const results = await Promise.all(assignments.map((a) => runOne(a, a.task)));

  // 3) 검수 (수정 요청은 1회까지)
  const guideOf = (a) => { try { return fs.readFileSync(path.join(workspaceOf(a), 'CLAUDE.md'), 'utf8'); } catch { return ''; } };
  const reviewPrompt = (items) => `팀원 결과물을 검수해 줘. 기준은 각 팀원의 작업 가이드와 원래 요청이야. 도구는 쓰지 마.
원래 요청: """${request}"""

${items.map((it, i) => `### ${i + 1}. ${agentById(it.agent).name} (${it.agent})
작업 가이드:
${guideOf(agentById(it.agent)).slice(0, 3000)}
지시: ${it.task}
결과:
${it.result.slice(0, 6000)}`).join('\n\n')}

JSON 하나만 출력해:
{"reviews": [{"agent": "id", "pass": true 또는 false, "feedback": "수정할 점 (통과면 빈 문자열)"}], "report": "사용자에게 할 최종 보고 (마크다운, 누가 무엇을 했는지·저장 파일·남은 일)"}`;

  let items = assignments.map((a, i) => ({ ...a, result: results[i] }));
  let review;
  try { review = extractJson(await runClaude(leader, reviewPrompt(items), { label: '검수 중', quiet: true })); }
  catch { return '검수 결과를 읽지 못했습니다. 각 팀원 대화창에서 결과를 확인해 주세요.'; }

  const fails = asList(review.reviews).filter((r) => !r.pass && agentById(r.agent));
  if (fails.length) {
    say(`🔁 수정 요청: ${fails.map((f) => `${agentById(f.agent).name} — ${f.feedback}`).join(' / ')}`);
    await Promise.all(fails.map(async (f) => {
      const item = items.find((it) => it.agent === f.agent);
      if (!item) return;
      item.result = await runOne(item, `검수 결과 수정이 필요해: ${f.feedback}\n수정해서 다시 저장하고 결과를 알려줘.`);
    }));
    try { review = extractJson(await runClaude(leader, reviewPrompt(items), { label: '재검수 중', quiet: true })); }
    catch { /* 첫 검수 보고를 그대로 쓴다 */ }
  }
  return (typeof review.report === 'string' && review.report) || '검수를 마쳤습니다.';
}

// ---------- 결재: 직원 보고서 → 팀장 검토 (반려되면 1회 보완 후 재결재) ----------

// 결재 종류별 검토 기준. 직원 config 의 approval 값("report" | "content")으로 고른다.
const REVIEW_CRITERIA = {
  report: `숫자가 근거(수집 데이터)와 맞는지, 추정치를 사실처럼 쓰지 않았는지,
채널별 수익화 방향이 구체적이고 실행 가능한지, 오늘 할 일이 분명한지.
분석의 신뢰도도 본다: 1) 숫자마다 근거 등급(확인/추정/모름)과 출처(도구·시각)가 있는가. 2) 도구가 '표본 부족'·'참고용'이라 한 숫자로 결론을 냈으면 반려.
3) 평균만 근거로 쓰지 않았는가(치우침 경고가 있으면 중앙값). 4) 비교 기준(기간·형식·간격)이 같은가 — '전일 대비'인데 실제 간격이 다르면 반려.
5) 원인을 단정했다면 다른 설명을 검토했는가, 반대 증거를 숨기지 않았는가. 6) 합계·증감·배수를 다시 계산해 맞는가.`,
  content: `영상·게시물을 만들기 전 기획 검토다. 조회수가 실제로 나올지 냉정하게 본다.
1) 훅: 첫 3초(첫 화면·첫 문장)에 넘기던 손을 멈출 이유(손해·의외성·구체적 숫자·문제 장면)가 있는가. 흔한 목록형 시작이면 반려.
2) 사실: 모든 사실·숫자에 확인된 출처가 있는가. 틀렸을 때 댓글로 지적받을 내용이 있는가. 출처 없는 단정은 반려.
3) 시각: 정지 화면 슬라이드쇼가 아닌가. 컷 길이와 움직임 계획이 있는가.
4) 소리: 나레이션·원음·배경음 계획이 있는가.
5) 차별화: 어디서나 보는 흔한 정보가 아닌가. 이 채널만의 각도가 있는가.
6) 채널 규칙: 그 직원의 작업 가이드(CLAUDE.md) 규칙을 지켰는가.
7) 예상 성과: 솔직하게 한 줄로. 낙관하지 않는다.`,
};

const DELIVERABLE_SKIP = /^(data|tools|결재|목소리샘플|images|audio)$/;

// since 이후에 직원이 저장한 결과물(.md/.json)을 최신순으로 최대 3개
function newestDeliverables(agent, since) {
  const root = workspaceOf(agent);
  const found = [];
  const walk = (dir) => {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      if (e.name.startsWith('.') || e.name.startsWith('_')) continue;
      const full = path.join(dir, e.name);
      if (e.isDirectory()) { if (!DELIVERABLE_SKIP.test(e.name)) walk(full); continue; }
      if (!/\.(md|json)$/.test(e.name) || ['CLAUDE.md', 'voice.md'].includes(e.name)) continue;
      const t = fs.statSync(full).mtimeMs;
      if (t >= since) found.push({ rel: path.relative(root, full).replace(/\\/g, '/'), t });
    }
  };
  walk(root);
  return found.sort((a, b) => b.t - a.t).slice(0, 3);
}

function readDeliverables(agent, files) {
  const root = workspaceOf(agent);
  return {
    name: files.map((f) => f.rel).join(', '),
    files: files.map((f) => ({ path: f.rel, mtime: fs.statSync(path.join(root, f.rel)).mtimeMs })),
    text: files.map((f) => `### ${f.rel}\n${fs.readFileSync(path.join(root, f.rel), 'utf8').slice(0, 7000)}`).join('\n\n'),
  };
}

// 결재 결과를 직원 폴더 결재/ 에 남긴다. 영상 제작기는 이 기록(승인 + 파일이 그 뒤로 안 바뀜)을 확인한다.
// 팀장 답의 decision 이 "승인"/"반려" 가 아니면 '보류'. 결재 기록 파일 이름에 그대로 들어가므로 / 같은 글자가 오면 저장이 실패한다.
const normalizeDecision = (d) => (d === '승인' || d === '반려' ? d : '보류');

function recordApproval(agent, report, r) {
  const dir = path.join(workspaceOf(agent), '결재');
  fs.mkdirSync(dir, { recursive: true });
  const now = new Date();
  const stamp = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}_${String(now.getHours()).padStart(2, '0')}${String(now.getMinutes()).padStart(2, '0')}${String(now.getSeconds()).padStart(2, '0')}`;
  fs.writeFileSync(path.join(dir, `${stamp}_${r.decision}.json`), JSON.stringify({
    decision: r.decision, by: (agentById(config.leaderId) || {}).name || '', at: now.toISOString(),
    files: report.files || [], comment: r.comment, fix: r.fix,
  }, null, 2), 'utf8');
}

async function requestApproval(agent, answer, since) {
  const leader = agentById(config.leaderId);
  const kind = agent.approval === 'report' ? 'report' : 'content';
  const guide = (() => { try { return fs.readFileSync(path.join(workspaceOf(agent), 'CLAUDE.md'), 'utf8').slice(0, 4000); } catch { return ''; } })();
  const ask = async (report) => {
    const text = await runClaude(leader, `[결재 요청] ${agent.name}(${agent.title})가 ${kind === 'content' ? '제작 전 기획·대본' : '보고서'}을 올렸습니다.
파일: ${report.name}

${report.text.slice(0, 14000)}
${kind === 'content' ? `\n--- ${agent.name}의 작업 가이드 (규칙 확인용) ---\n${guide}\n` : ''}
팀장으로서 검토해 줘. 기준:
${REVIEW_CRITERIA[kind]}
도구는 쓰지 마.
JSON 하나만 출력: {"decision": "승인" 또는 "반려", "comment": "결재 의견 2~4문장 (예상 성과 포함)", "fix": "반려면 고칠 점을 번호로, 승인이면 빈 문자열"}`,
    { label: '결재 검토 중', quiet: true });
    const j = extractJson(text);
    return { decision: normalizeDecision(j.decision), comment: String(j.comment ?? ''), fix: String(j.fix ?? '') };
  };

  const first = newestDeliverables(agent, since);
  let report = first.length ? readDeliverables(agent, first) : { name: '(파일 없음 — 답변 본문)', text: answer, files: [] };
  let r;
  try { r = await ask(report); } catch (e) { r = { decision: '보류', comment: `결재 검토 실패: ${e.message}`, fix: '' }; }

  if (r.decision === '반려' && r.fix) {
    announce(agent.id, `[${leader.name} 팀장 반려] ${r.fix}`, { type: 'user' });
    const start = Date.now();
    try {
      const fixed = await runClaude(agent, `[${leader.name} 팀장 반려] ${r.comment}\n고칠 점: ${r.fix}\n보완해서 같은 파일에 다시 저장해 줘.`,
        { label: '반려 보완 중' });
      const again = newestDeliverables(agent, start);
      report = again.length ? readDeliverables(agent, again)
        : (report.files && report.files.length ? readDeliverables(agent, report.files.map((f) => ({ rel: f.path }))) : { name: report.name, text: fixed, files: [] });
      r = await ask(report);
    } catch (e) { r = { decision: '보류', comment: `보완 중 실패: ${e.message}`, fix: '' }; }
  }
  recordApproval(agent, report, r);

  const icon = { 승인: '✅', 반려: '❌' }[r.decision] || '⏸️';
  const msg = `${icon} **[결재 ${r.decision}] ${agent.name} — ${report.name}**\n\n${r.comment}${r.fix ? `\n\n고칠 점: ${r.fix}` : ''}`;
  for (const id of [leader.id, agent.id]) announce(id, msg);
  notify(`결재 ${r.decision}: ${agent.name}`, r.comment || '');
  return r;
}

// content: 영상 채널(정민·소라·하루·유키) — 영상 재료가 되는 기획·대본은 모두 결재
// video:   카드뉴스와 영상을 함께 하는 직원(세나) — 영상(릴스) 작업만 결재, 카드뉴스는 결재 없이 (2026-10-25 사용자 규칙)
// insta:   인스타 캐러셀 운영(인아) — 게시물이 될 기획·새 주제·깃허브 후보는 결재, 게시 점검·원인 분석은 결재 없이
const APPROVAL_TRIGGERS = {
  content: /결재|보고|대본|원고|기획|배치|릴스|쇼츠|영상|에피소드|소재/,
  video: /결재|릴스|영상|쇼츠|reel/i,
  report: /결재|보고서/,
  insta: /결재|기획|주제|깃허브|github|후보|캐러셀|카드뉴스|게시물/i,
};
// "결재 없이", "결재는 필요 없어" 처럼 결재를 하지 말라는 말은 결재 낱말로 세지 않는다
const NO_APPROVAL = /결재\s*(?:는|은|를)?\s*(?:없이|없음|없어|안\s*(?:받|올리|해)|필요\s*없|하지\s*마|빼)/g;
// 이 메시지 작업을 끝낸 뒤 팀장 결재를 받아야 하는가
function needsApproval(agent, message, force = false) {
  if (!agent.approval) return false;
  const trigger = APPROVAL_TRIGGERS[agent.approval] || /결재/;
  return !!(force || trigger.test(String(message).replace(NO_APPROVAL, ' ')));
}
// 결재가 없었던 일(null)이거나 '승인'일 때만 자동화 폴더로 전달한다
const shouldPublish = (decision) => decision === null || decision === '승인';

// 직원에게 일을 시키고, 결재 대상 직원의 보고서 작업이면 끝난 뒤 팀장 결재까지
async function runWithApproval(agent, message, force = false) {
  const since = Date.now();
  const answer = await runClaude(agent, message);
  let decision = null;
  if (needsApproval(agent, message, force)) {
    const r = await requestApproval(agent, answer, since);
    decision = r && r.decision;
  }
  // 결재가 있었던 일은 '승인'일 때만, 점검처럼 결재가 없는 일은 바로 자동화 폴더에 업데이트를 전달한다
  if (shouldPublish(decision)) publishUpdate(agent, since);
  return answer;
}

// ---------- 자동화 폴더로 업데이트 전달 (2026-10-27 사용자 요청) ----------
// 직원이 작업 끝에 자기 폴더의 업데이트/latest.md 를 갱신하면, 서버가 그 파일을 직원의 자동화 폴더(agent.publishTo)로 복사한다.
// 직원 본인에게는 자동화 폴더 쓰기 권한을 주지 않는다 — 서버가 '비서_업데이트' 폴더 한 곳에만 복사한다.
// 예약 작업(파이썬)이 이 파일을 읽어 스스로 바뀌지는 않는다. 안티그래비티·Claude 가 그 폴더에서 작업할 때
// 규칙 문서(GEMINI.md 등) 맨 위 안내를 따라 latest.md 를 읽고 반영한다.
function publishUpdate(agent, since) {
  if (!agent.publishTo) return;
  try {
    if (path.basename(agent.publishTo.replace(/[\\/]+$/, '')) !== '비서_업데이트' && !/비서_업데이트[\\/][^\\/]+$/.test(agent.publishTo)) return;
    const src = path.join(workspaceOf(agent), '업데이트', 'latest.md');
    if (!fs.existsSync(src) || fs.statSync(src).mtimeMs < since) return;
    fs.mkdirSync(agent.publishTo, { recursive: true });
    const now = new Date();
    const p2 = (n) => String(n).padStart(2, '0');
    const stamp = `${now.getFullYear()}-${p2(now.getMonth() + 1)}-${p2(now.getDate())}_${p2(now.getHours())}${p2(now.getMinutes())}`;
    const text = fs.readFileSync(src, 'utf8');
    fs.writeFileSync(path.join(agent.publishTo, 'latest.md'), text, 'utf8');
    fs.mkdirSync(path.join(agent.publishTo, '기록'), { recursive: true });
    fs.writeFileSync(path.join(agent.publishTo, '기록', `${stamp}.md`), text, 'utf8');
    const msg = `📤 자동화 폴더에 업데이트를 전달했어요: ${path.join(agent.publishTo, 'latest.md')}`;
    announce(agent.id, msg, { partial: true });
  } catch (e) {
    console.error('업데이트 전달 실패:', e.message);
    pushHistory(agent.id, { role: 'error', text: `자동화 폴더 업데이트 전달 실패: ${e.message}` });
  }
}

// ---------- 매일 예약 실행 (config.schedules, 서버가 켜져 있을 때만) ----------
// 2026-11-03 사용자 결정: 예약 실행은 쓰지 않는다 — 일은 사용자가 직접 지시한다.
// config.json 에 "scheduler": true 를 직접 넣었을 때만 schedules 를 실행한다 (기본 꺼짐).

// s.days: 요일 배열(0=일 … 6=토), 없으면 매일. s.approve: true 면 끝난 뒤 팀장 결재.
// PC 가 그 시각에 꺼져 있었어도 CATCH_UP_MIN 분 안에 켜지면 한 번 따라잡아 실행한다.
const CATCH_UP_MIN = 180;
const pad2 = (n) => String(n).padStart(2, '0');
const localDateKey = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;

// 지금(now) 실행해야 할 예약 목록을 계산한다 (부수효과 없음).
// runs: { 예약id: 'YYYY-MM-DD' } — 오늘 이미 돌렸는지. hasAgent: 직원 id 가 실재하는지 확인하는 함수.
function findDueSchedules(schedules, now, runs, hasAgent) {
  const nowMin = now.getHours() * 60 + now.getMinutes();
  const today = localDateKey(now);
  const due = [];
  for (const s of schedules || []) {
    if (s.enabled === false || runs[s.id] === today) continue;
    if (Array.isArray(s.days) && !s.days.includes(now.getDay())) continue;
    // time 이 "HH:MM" 이 아니면 NaN 비교가 전부 false 가 되어 아무 때나 실행되므로 건너뛴다
    if (!/^\d{1,2}:\d{1,2}$/.test(String(s.time))) continue;
    const [h, m] = String(s.time).split(':').map(Number);
    const at = h * 60 + m;
    if (nowMin < at || nowMin >= at + CATCH_UP_MIN) continue;
    if (!hasAgent(s.agent)) continue;
    due.push({ schedule: s, today, catchUp: nowMin !== at });
  }
  return due;
}

const schedulerOn = () => config.scheduler === true;

function checkSchedules(now = new Date()) {
  if (!schedulerOn()) return;
  state.scheduleRuns = state.scheduleRuns || {};
  for (const { schedule: s, today, catchUp } of findDueSchedules(config.schedules, now, state.scheduleRuns, (id) => !!agentById(id))) {
    const agent = agentById(s.agent);
    state.scheduleRuns[s.id] = today;
    saveState();
    const label = !catchUp ? `[${s.time} 자동]` : `[${s.time} 예약 · 늦게 따라잡아 실행]`;
    announce(agent.id, `${label} ${s.message}`, { type: 'user' });
    runWithApproval(agent, s.message, !!s.approve).catch((e) => notify(`${agent.name} 예약 작업 실패`, e.message));
  }
}
const isMain = require.main === module;
if (isMain) setInterval(checkSchedules, 20 * 1000);

// ---------- HTTP ----------

const MIME = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.json': 'application/json',
};

function send(res, status, body, type = 'application/json; charset=utf-8') {
  res.writeHead(status, { 'Content-Type': type });
  res.end(typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body));
}

const MAX_BODY = 2 * 1024 * 1024; // 2MB — 작업 가이드(CLAUDE.md)보다 훨씬 크다
function readBody(req) {
  return new Promise((resolve) => {
    let data = '';
    req.on('data', (c) => {
      data += c;
      if (data.length > MAX_BODY) { data = ''; resolve({}); req.destroy(); } // 너무 큰 요청은 버린다
    });
    req.on('end', () => { try { resolve(JSON.parse(data || '{}')); } catch { resolve({}); } });
  });
}

function listFiles(dir, base = dir) {
  let out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name.startsWith('.')) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out = out.concat(listFiles(full, base));
    else if (entry.name !== 'CLAUDE.md') {
      const st = fs.statSync(full);
      out.push({ path: path.relative(base, full).replace(/\\/g, '/'), size: st.size, mtime: st.mtimeMs });
    }
  }
  return out.sort((a, b) => b.mtime - a.mtime);
}

// 그림 사무실의 직원 영역 {x,y,w,h}(%) — 유한한 숫자만 받고 0~100 안으로 맞춘다. 잘못된 값이면 null.
function sanitizeHotspot(h) {
  if (!h || typeof h !== 'object') return null;
  const n = {};
  for (const k of ['x', 'y', 'w', 'h']) {
    const v = typeof h[k] === 'string' && h[k].trim() !== '' ? Number(h[k]) : h[k];
    if (typeof v !== 'number' || !Number.isFinite(v)) return null;
    n[k] = v;
  }
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  n.w = clamp(n.w, 1, 100); n.h = clamp(n.h, 1, 100);
  n.x = clamp(n.x, 0, 100 - n.w); n.y = clamp(n.y, 0, 100 - n.h);
  for (const k of ['x', 'y', 'w', 'h']) n[k] = Math.round(n[k] * 10) / 10;
  return n;
}

// 내 PC 의 이 화면에서 온 요청만 받는다.
// 127.0.0.1 로만 열려 있어도, 브라우저로 다른 사이트를 보는 중에 그 사이트가 몰래 이 주소로 요청을 보내 직원에게 일을 시킬 수 있다.
// Host 가 이 서버 주소가 아니거나(주소 바꿔치기), Origin 이 다른 사이트면 거절한다. config.allowedHosts 에 "이름:포트" 를 넣으면 추가로 허용.
function isLocalRequest(headers, port, extraHosts = []) {
  const allowed = new Set([`localhost:${port}`, `127.0.0.1:${port}`, ...extraHosts].map((h) => String(h).toLowerCase()));
  if (!allowed.has(String(headers.host || '').toLowerCase())) return false;
  if (!headers.origin) return true; // 주소창에서 직접 연 화면·같은 주소 GET 은 Origin 을 보내지 않는다
  try { return allowed.has(new URL(headers.origin).host.toLowerCase()); } catch { return false; }
}

// 화면에 보내는 설정: 외부 모델 키(providers)는 화면이 쓰지 않으므로 뺀다
const publicConfig = () => {
  const { providers, ...rest } = config;
  return { ...rest, busy: [...running.keys()] };
};

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost');

  try {
    if (!isLocalRequest(req.headers, config.port, config.allowedHosts || [])) return send(res, 403, { error: '이 PC 의 AI 오피스 화면에서 온 요청만 받습니다' });
    const parts = url.pathname.split('/').filter(Boolean).map(decodeURIComponent);

    if (url.pathname === '/api/events') {
      res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache', Connection: 'keep-alive' });
      res.write(`data: ${JSON.stringify({ type: 'hello', busy: [...running.keys()] })}\n\n`);
      clients.add(res);
      req.on('close', () => clients.delete(res));
      return;
    }

    if (url.pathname === '/api/config' && req.method === 'GET') {
      return send(res, 200, publicConfig());
    }

    if (url.pathname === '/api/layout' && req.method === 'POST') {
      const body = await readBody(req);
      for (const a of config.agents) {
        const h = sanitizeHotspot(body[a.id]);
        if (h) a.hotspot = h; // 숫자가 아닌 값이 config.json 에 저장돼 화면이 깨지는 것을 막는다
      }
      saveConfig(config);
      return send(res, 200, { ok: true });
    }

    // 3D 사무실 (claude-3d-frog-office) 상태 확인·켜기
    if (url.pathname === '/api/office3d/status') {
      const target = config.office3d?.url;
      if (!target) return send(res, 200, { enabled: false });
      try {
        const r = await fetch(target, { signal: AbortSignal.timeout(1500) });
        return send(res, 200, { enabled: true, running: r.ok, url: target });
      } catch {
        return send(res, 200, { enabled: true, running: false, url: target });
      }
    }
    if (url.pathname === '/api/office3d/start' && req.method === 'POST') {
      const dir = path.resolve(ROOT, config.office3d?.dir || '');
      const script = path.join(dir, 'scripts', 'start.mjs');
      if (!fs.existsSync(script)) return send(res, 404, { error: '3D 사무실 폴더를 찾지 못했습니다' });
      execFile(process.execPath, [script], { cwd: dir, windowsHide: true }, () => {});
      return send(res, 200, { ok: true });
    }

    if (url.pathname === '/api/notify' && req.method === 'POST') {
      const body = await readBody(req);
      config.notify = { ...config.notify, ntfyTopic: String(body.ntfyTopic || '').trim() };
      saveConfig(config);
      if (body.test) await notify('AI 오피스', '알림 연결 테스트입니다 ✅');
      return send(res, 200, { ok: true });
    }

    if (parts[0] === 'api' && parts[1] === 'agents' && parts[2]) {
      const agent = agentById(parts[2]);
      if (!agent) return send(res, 404, { error: '없는 직원' });
      const action = parts[3];
      const dir = ensureWorkspace(agent);

      if (action === 'history') return send(res, 200, getHistory(agent.id));

      if (action === 'chat' && req.method === 'POST') {
        const { message } = await readBody(req);
        if (typeof message !== 'string' || !message.trim()) return send(res, 400, { error: '메시지가 비었습니다' });
        pushHistory(agent.id, { role: 'user', text: message });
        send(res, 200, { ok: true });

        const isLeader = agent.id === config.leaderId;
        const task = isLeader ? leaderRun(message) : runWithApproval(agent, message);
        task.then((text) => {
          if (isLeader) {
            announce(agent.id, text);
          }
          notify(`${agent.name} 작업 완료`, text);
        }).catch((e) => {
          if (isLeader) {
            pushHistory(agent.id, { role: 'error', text: e.message });
            broadcast({ type: 'error', agentId: agent.id, text: e.message });
          }
          notify(`${agent.name} 작업 실패`, e.message);
        });
        return;
      }

      if (action === 'stop' && req.method === 'POST') return send(res, 200, { stopped: stopAgent(agent.id) });

      if (action === 'reset' && req.method === 'POST') {
        delete state.sessions[agent.id];
        saveState();
        writeFileAtomic(historyPath(agent.id), '[]');
        return send(res, 200, { ok: true });
      }

      if (action === 'guide') {
        const guide = path.join(dir, 'CLAUDE.md');
        if (req.method === 'PUT') {
          const { text } = await readBody(req);
          writeFileAtomic(guide, String(text ?? ''));
          return send(res, 200, { ok: true });
        }
        return send(res, 200, { text: fs.readFileSync(guide, 'utf8') });
      }

      if (action === 'files') return send(res, 200, listFiles(dir));

      if (action === 'file') {
        const target = path.resolve(dir, url.searchParams.get('path') || '');
        if (!target.startsWith(dir + path.sep) || !fs.existsSync(target)) return send(res, 404, { error: '파일 없음' });
        return send(res, 200, fs.readFileSync(target), MIME[path.extname(target)] || 'text/plain; charset=utf-8');
      }
    }

    // 정적 파일
    const file = path.resolve(PUBLIC, '.' + (url.pathname === '/' ? '/index.html' : url.pathname));
    if (file.startsWith(PUBLIC + path.sep) && fs.existsSync(file) && fs.statSync(file).isFile()) {
      res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-cache' });
      return fs.createReadStream(file).pipe(res);
    }
    send(res, 404, { error: 'not found' });
  } catch (e) {
    console.error(e);
    send(res, 500, { error: e.message });
  }
});

if (isMain) {
  // 이미 켜져 있으면(로그인 자동 실행 등) 조용히 끝낸다
  server.on('error', (e) => {
    if (e.code === 'EADDRINUSE') {
      console.log(`AI 오피스가 이미 실행 중입니다 → http://localhost:${config.port}`);
      process.exit(0);
    }
    throw e;
  });

  // 내 PC에서만 접속 가능 (127.0.0.1)
  server.listen(config.port, '127.0.0.1', () => {
    console.log(`AI 오피스 실행 중 → http://localhost:${config.port}`);
  });
} else {
  // require() 로 불러온 경우(테스트): 서버·타이머를 켜지 않고 로직만 내보낸다
  module.exports = {
    CATCH_UP_MIN, HISTORY_MAX, APPROVAL_TRIGGERS, schedulerOn, trimHistory, pushHistory, getHistory, localDateKey, findDueSchedules, checkSchedules,
    needsApproval, shouldPublish, runClaude, runWithApproval, requestApproval, publishUpdate, extractJson,
    leaderRun, writeFileAtomic, loadConfig, sanitizeHotspot, normalizeDecision, announce, notify, isLocalRequest, publicConfig,
    config, state, agentById, queues, running,
  };
}
