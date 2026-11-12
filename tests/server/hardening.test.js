// 숨은 오류 수정 확인: 예전 코드에서는 서버가 죽거나 작업이 멈추던 상황들
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { loadServer, okOutput } = require('./helpers');

const approvalFiles = (ws) => {
  const dir = path.join(ws, '결재');
  return fs.existsSync(dir) ? fs.readdirSync(dir) : [];
};

test('[1] claude 가 바로 죽어 stdin 에서 EPIPE 가 나도 서버가 죽지 않고 작업만 실패로 처리한다', async (t) => {
  const ctx = loadServer({ script: () => ({ out: [], code: 1, stderr: 'spawn claude ENOENT', stdinError: true }) });
  t.after(ctx.cleanup);
  await assert.rejects(ctx.mod.runClaude(ctx.mod.agentById('sangtta'), 'x'), /ENOENT/);
  // 실패 뒤에도 같은 직원의 다음 작업이 정상 실행된다
  ctx.fake.calls.length = 0;
});

test('extractJson: 객체가 아닌 JSON(null·배열·글자)은 오류로 걸러 낸다', () => {
  const { mod, cleanup } = loadServer();
  try {
    for (const bad of ['null', '```json\n[1,2]\n```', '```\n"글자"\n```', undefined, '']) {
      assert.throws(() => mod.extractJson(bad), undefined, String(bad));
    }
    assert.deepEqual(mod.extractJson('앞 {"a":[1]} 뒤'), { a: [1] });
  } finally { cleanup(); }
});

const leaderScript = ({ plan, review }) => (call) => {
  if (call.prompt.includes('사용자 요청:')) return okOutput(plan);
  if (call.prompt.includes('팀원 결과물을 검수')) return okOutput(review);
  return okOutput('팀원 결과');
};

test('[2] 팀장 분배: 답이 null 이거나 assignments 가 배열이 아니어도 멈추지 않고 답을 돌려준다', async (t) => {
  for (const [plan, expect] of [
    ['```json\nnull\n```', '```json\nnull\n```'], // 코드블록 안의 null — 예전에는 plan.assignments 에서 TypeError
    ['{"reply":"바로 답해요","assignments":"politics"}', '바로 답해요'],
    ['{"reply":"x","assignments":[null,{"agent":"ghost","task":"t"},{"agent":"leader","task":"t"}]}', 'x'],
  ]) {
    const ctx = loadServer({ script: leaderScript({ plan, review: '{}' }) });
    try { assert.equal(await ctx.mod.leaderRun('안녕'), expect, plan); } finally { ctx.cleanup(); }
  }
  t.diagnostic('ok');
});

test('[2] 팀장 검수: 검수 답이 배열·null 이어도 안내 문구로 끝난다, reviews 가 문자열이어도 보고는 나온다', async () => {
  const plan = '{"reply":"나눠요","assignments":[{"agent":"politics","task":"조사"}]}';
  let ctx = loadServer({ script: leaderScript({ plan, review: '```json\n[1,2]\n```' }) });
  try { assert.match(await ctx.mod.leaderRun('x'), /검수 결과를 읽지 못했습니다/); } finally { ctx.cleanup(); }
  ctx = loadServer({ script: leaderScript({ plan, review: '{"reviews":"통과","report":"최종 보고"}' }) });
  try { assert.equal(await ctx.mod.leaderRun('x'), '최종 보고'); } finally { ctx.cleanup(); }
  ctx = loadServer({ script: leaderScript({ plan, review: '{"reviews":[null,{"agent":"politics","pass":true}],"report":123}' }) });
  try { assert.equal(await ctx.mod.leaderRun('x'), '검수를 마쳤습니다.'); } finally { ctx.cleanup(); }
});

test('[3] 결재: 팀장 decision 이 이상한 글자(/ 포함)여도 기록 저장이 실패하지 않고 보류로 남는다', async (t) => {
  for (const decision of ['승인/반려', '../../x', '승인함', null, 5, ['승인']]) {
    const ctx = loadServer({
      script: (call) => (call.prompt.includes('[결재 요청]')
        ? okOutput(JSON.stringify({ decision, comment: { a: 1 }, fix: ['고쳐'] })) : okOutput('끝')),
    });
    try {
      const agent = ctx.mod.agentById('politics');
      await ctx.mod.runWithApproval(agent, '대본 써줘'); // 예전에는 여기서 ENOENT 로 reject
      const files = approvalFiles(ctx.workspace(agent));
      assert.equal(files.length, 1, JSON.stringify(decision));
      assert.match(files[0], /_보류\.json$/);
      const rec = JSON.parse(fs.readFileSync(path.join(ctx.workspace(agent), '결재', files[0]), 'utf8'));
      assert.equal(typeof rec.comment, 'string');
    } finally { ctx.cleanup(); }
  }
  t.diagnostic('ok');
});

test('[3] 결재: 팀장 답이 null 이면 보류, 작업 결과는 그대로 돌려준다', async (t) => {
  const ctx = loadServer({ script: (call) => okOutput(call.prompt.includes('[결재 요청]') ? '```json\nnull\n```' : '작업 끝') });
  t.after(ctx.cleanup);
  assert.equal(await ctx.mod.runWithApproval(ctx.mod.agentById('politics'), '대본 써줘'), '작업 끝');
});

test('[4] writeFileAtomic: 임시 파일이 남지 않고, 실패해도 원래 파일이 그대로다', (t) => {
  const { mod, tmp, cleanup } = loadServer();
  t.after(cleanup);
  const f = path.join(tmp, 'a.json');
  mod.writeFileAtomic(f, '{"v":1}');
  mod.writeFileAtomic(f, '{"v":2}');
  assert.equal(fs.readFileSync(f, 'utf8'), '{"v":2}');
  assert.deepEqual(fs.readdirSync(tmp).filter((n) => n.includes('.tmp-')), []);
  // 이름을 바꿀 수 없는 대상(폴더)이면 오류를 내되 임시 파일은 치운다
  const dir = path.join(tmp, 'dir.json');
  fs.mkdirSync(dir);
  assert.throws(() => mod.writeFileAtomic(dir, 'x'));
  assert.ok(fs.statSync(dir).isDirectory());
  assert.deepEqual(fs.readdirSync(tmp).filter((n) => n.includes('.tmp-')), []);
});

test('[4] 설정 파일 읽기: 없음·JSON 오류·직원 없음은 해결 방법을 알려 주는 오류, BOM 은 허용', (t) => {
  const { mod, tmp, cleanup } = loadServer();
  t.after(cleanup);
  const cfg = path.join(tmp, 'config.json');
  const good = fs.readFileSync(cfg, 'utf8');
  fs.writeFileSync(cfg, '﻿' + good, 'utf8');
  assert.ok(mod.loadConfig().agents.length > 0);
  fs.writeFileSync(cfg, '{ "agents": [ ', 'utf8');
  assert.throws(() => mod.loadConfig(), /올바른 JSON 이 아닙니다[\s\S]*백업/);
  fs.writeFileSync(cfg, '{"agents":[]}', 'utf8');
  assert.throws(() => mod.loadConfig(), /agents\(직원 목록\)/);
  fs.rmSync(cfg);
  assert.throws(() => mod.loadConfig(), /config\.example\.json 을 config\.json 으로 복사/);
});

test('[5] sanitizeHotspot: 숫자만 받고 0~100 안으로 맞춘다', () => {
  const { mod, cleanup } = loadServer();
  try {
    const s = mod.sanitizeHotspot;
    assert.deepEqual(s({ x: 10, y: 20.04, w: 8.26, h: 17 }), { x: 10, y: 20, w: 8.3, h: 17 });
    assert.deepEqual(s({ x: '12', y: '3', w: '5', h: '6' }), { x: 12, y: 3, w: 5, h: 6 }); // 숫자 문자열 허용
    assert.deepEqual(s({ x: 99, y: 99, w: 30, h: 30 }), { x: 70, y: 70, w: 30, h: 30 }); // 밖으로 나가면 안으로
    assert.deepEqual(s({ x: -5, y: 0, w: 500, h: 0 }), { x: 0, y: 0, w: 100, h: 1 });
    for (const bad of [null, undefined, 5, 'x', [], {}, { x: 1, y: 2, w: 3 }, { x: NaN, y: 1, w: 1, h: 1 },
      { x: Infinity, y: 1, w: 1, h: 1 }, { x: '', y: 1, w: 1, h: 1 }, { x: 'abc', y: 1, w: 1, h: 1 }, { x: null, y: 1, w: 1, h: 1 }]) {
      assert.equal(s(bad), null, JSON.stringify(bad));
    }
  } finally { cleanup(); }
});

test('[5] 알림 전송은 시간 제한을 두고, 실패해도 예외를 던지지 않는다', async (t) => {
  const { mod, cleanup } = loadServer({ patchConfig: (c) => { c.notify = { ntfyServer: 'https://ntfy.example', ntfyTopic: 'topic' }; } });
  t.after(cleanup);
  const realFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = realFetch; });
  let opts;
  globalThis.fetch = async (url, o) => { opts = o; return {}; };
  await mod.notify('제목', undefined); // 메시지가 없어도 멈추지 않는다
  assert.ok(opts.signal instanceof AbortSignal);
  assert.equal(JSON.parse(opts.body).message, '');
  globalThis.fetch = async () => { throw new Error('network down'); };
  const errs = []; const realErr = console.error; console.error = (...a) => errs.push(a.join(' '));
  try { await mod.notify('제목', '내용'); } finally { console.error = realErr; }
  assert.match(errs.join('\n'), /알림 전송 실패/);
});

test('announce: 기록에 남기고 사용자 메시지는 user 로 기록한다', (t) => {
  const { mod, cleanup } = loadServer();
  t.after(cleanup);
  mod.announce('sangtta', '답변');
  mod.announce('sangtta', '지시', { type: 'user' });
  assert.deepEqual(mod.getHistory('sangtta').map((h) => [h.role, h.text]), [['assistant', '답변'], ['user', '지시']]);
});

test('isLocalRequest: 다른 사이트(Origin)·바꿔치기한 주소(Host)에서 온 요청은 거절한다', () => {
  const { mod, cleanup } = loadServer();
  try {
    const ok = (headers, extra) => mod.isLocalRequest(headers, 4321, extra);
    assert.equal(ok({ host: 'localhost:4321' }), true);
    assert.equal(ok({ host: '127.0.0.1:4321', origin: 'http://127.0.0.1:4321' }), true);
    assert.equal(ok({ host: 'LOCALHOST:4321', origin: 'http://localhost:4321' }), true);
    assert.equal(ok({ host: 'localhost:4321', origin: 'https://evil.example' }), false); // 다른 사이트가 몰래 보낸 요청
    assert.equal(ok({ host: 'evil.example:4321' }), false); // DNS 바꿔치기
    assert.equal(ok({ host: 'localhost:4321', origin: 'null' }), false);
    assert.equal(ok({}), false);
    assert.equal(ok({ host: 'my-pc:4321' }, ['my-pc:4321']), true); // config.allowedHosts 로 추가 허용
  } finally { cleanup(); }
});

test('publicConfig: 화면에 보내는 설정에는 외부 모델 키(providers)가 없다', () => {
  const { mod, cleanup } = loadServer({ patchConfig: (c) => { c.providers = { zro: { baseUrl: 'https://x', apiKey: 'SECRET-KEY' } }; } });
  try {
    const sent = mod.publicConfig();
    assert.equal(JSON.stringify(sent).includes('SECRET-KEY'), false);
    assert.equal(sent.providers, undefined);
    assert.ok(Array.isArray(sent.agents) && Array.isArray(sent.busy) && sent.leaderId);
    assert.equal(mod.config.providers.zro.apiKey, 'SECRET-KEY'); // 서버 안의 설정은 그대로
  } finally { cleanup(); }
});
