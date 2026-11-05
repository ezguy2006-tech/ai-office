// 테스트 공통 도구: 임시 설정으로 server.js 를 불러오고, claude CLI(spawn)를 가짜로 바꿔 끼운다.
const fs = require('fs');
const os = require('os');
const path = require('path');
const childProcess = require('child_process');
const { EventEmitter } = require('events');

const ROOT = path.resolve(__dirname, '..', '..');
const SERVER = path.join(ROOT, 'server.js');

// 가짜 claude 프로세스. script(call) 이 { out: [JSON 줄...], code, stderr } 를 돌려준다.
function makeFakeSpawn(script) {
  const calls = [];
  const fake = (exe, argv, opts) => {
    const child = new EventEmitter();
    child.stdout = new EventEmitter();
    child.stderr = new EventEmitter();
    child.pid = 1234;
    child.kill = () => {};
    const call = { exe, argv, opts, prompt: '', started: Date.now(), finished: 0 };
    calls.push(call);
    child.stdin = Object.assign(new EventEmitter(), {
      end(prompt) {
        call.prompt = prompt;
        setImmediate(async () => {
          const r = await script(call, calls);
          // 프로그램이 바로 죽었을 때 stdin 에서 나는 EPIPE 를 흉내 낸다 (r.stdinError)
          if (r.stdinError) child.stdin.emit('error', Object.assign(new Error('write EPIPE'), { code: 'EPIPE' }));
          for (const line of r.out || []) child.stdout.emit('data', Buffer.from(JSON.stringify(line) + '\n'));
          if (r.stderr) child.stderr.emit('data', Buffer.from(r.stderr));
          call.finished = Date.now();
          child.emit('close', r.code === undefined ? 0 : r.code);
        });
      },
    });
    return child;
  };
  fake.calls = calls;
  return fake;
}

// claude 가 정상 답변 text 를 내는 출력
const okOutput = (text, sessionId = 'sess-1') => ({
  out: [
    { type: 'assistant', session_id: sessionId, message: { content: [{ type: 'text', text }] } },
    { type: 'result', session_id: sessionId, result: text },
  ],
  code: 0,
});

// 임시 폴더에 config.example.json 기반 설정을 만들고 server.js 를 새로 불러온다.
function loadServer({ script = () => okOutput('ok'), patchConfig } = {}) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ai-office-test-'));
  const config = JSON.parse(fs.readFileSync(path.join(ROOT, 'config.example.json'), 'utf8'));
  config.notify = { ntfyServer: '', ntfyTopic: '' }; // 알림(네트워크) 끄기
  config.agents.forEach((a) => { delete a.addDirs; });
  if (patchConfig) patchConfig(config, tmp);
  const configPath = path.join(tmp, 'config.json');
  fs.writeFileSync(configPath, JSON.stringify(config), 'utf8');
  process.env.AI_OFFICE_CONFIG = configPath;
  process.env.AI_OFFICE_DATA = path.join(tmp, 'data');
  process.env.AI_OFFICE_WORKSPACES = path.join(tmp, 'workspaces');

  const realSpawn = childProcess.spawn;
  const fake = makeFakeSpawn(script);
  childProcess.spawn = fake;
  delete require.cache[require.resolve(SERVER)];
  let mod;
  try { mod = require(SERVER); } finally { childProcess.spawn = realSpawn; }
  // server.js 는 spawn 을 불러올 때 붙잡아 두므로 위에서 바꿔 낀 가짜가 계속 쓰인다.
  return { mod, tmp, fake, workspace: (agent) => path.join(tmp, 'workspaces', agent.folder), cleanup: () => fs.rmSync(tmp, { recursive: true, force: true }) };
}

// 로컬 시각으로 Date 만들기: at(2026, 11, 2, 8, 30) → 2026-11-02 08:30 (월요일)
const at = (y, mo, d, h = 0, mi = 0) => new Date(y, mo - 1, d, h, mi, 0, 0);

module.exports = { loadServer, okOutput, at, ROOT };
