const test = require('node:test');
const assert = require('node:assert/strict');
const { loadServer, okOutput } = require('./helpers');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

test('같은 직원의 작업은 요청 순서대로 한 번에 하나씩 실행된다', async (t) => {
  let active = 0, maxActive = 0;
  const order = [];
  const ctx = loadServer({
    script: async (call) => {
      active++; maxActive = Math.max(maxActive, active);
      order.push(call.prompt);
      await sleep(call.prompt === 'A' ? 40 : 5);
      active--;
      return okOutput('답:' + call.prompt);
    },
  });
  t.after(ctx.cleanup);
  const agent = ctx.mod.agentById('sangtta');
  const results = await Promise.all(['A', 'B', 'C'].map((p) => ctx.mod.runClaude(agent, p)));
  assert.deepEqual(order, ['A', 'B', 'C']);
  assert.deepEqual(results, ['답:A', '답:B', '답:C']);
  assert.equal(maxActive, 1);
});

test('앞 작업이 실패해도 다음 작업은 이어서 실행된다', async (t) => {
  const ctx = loadServer({
    script: (call) => (call.prompt === 'bad' ? { out: [], code: 1, stderr: '터짐' } : okOutput('ok:' + call.prompt)),
  });
  t.after(ctx.cleanup);
  const agent = ctx.mod.agentById('sangtta');
  const bad = ctx.mod.runClaude(agent, 'bad');
  const good = ctx.mod.runClaude(agent, 'good');
  await assert.rejects(bad, /터짐/);
  assert.equal(await good, 'ok:good');
  const roles = ctx.mod.getHistory('sangtta').map((h) => h.role);
  assert.ok(roles.includes('error') && roles.includes('assistant'));
});

test('서로 다른 직원의 작업은 동시에 돈다', async (t) => {
  let active = 0, maxActive = 0;
  const ctx = loadServer({
    script: async () => { active++; maxActive = Math.max(maxActive, active); await sleep(30); active--; return okOutput('ok'); },
  });
  t.after(ctx.cleanup);
  await Promise.all([ctx.mod.runClaude(ctx.mod.agentById('sangtta'), 'x'), ctx.mod.runClaude(ctx.mod.agentById('politics'), 'y')]);
  assert.equal(maxActive, 2);
});

test('세션: 응답의 session_id 를 저장해 다음 호출에 --resume 으로 넘기고, newSession 이면 안 넘긴다', async (t) => {
  const ctx = loadServer({ script: () => okOutput('ok', 'sess-xyz') });
  t.after(ctx.cleanup);
  const agent = ctx.mod.agentById('sangtta');
  await ctx.mod.runClaude(agent, '1');
  assert.equal(ctx.mod.state.sessions.sangtta, 'sess-xyz');
  await ctx.mod.runClaude(agent, '2');
  await ctx.mod.runClaude(agent, '3', { newSession: true });
  const [c1, c2, c3] = ctx.fake.calls.map((c) => c.argv);
  assert.ok(!c1.includes('--resume'));
  assert.equal(c2[c2.indexOf('--resume') + 1], 'sess-xyz');
  assert.ok(!c3.includes('--resume'));
});

test('로그인 안 된 오류에는 로그인 안내가 붙는다', async (t) => {
  const ctx = loadServer({ script: () => ({ out: [], code: 1, stderr: 'Not logged in' }) });
  t.after(ctx.cleanup);
  await assert.rejects(ctx.mod.runClaude(ctx.mod.agentById('sangtta'), 'x'), /로그인이 필요/);
});

test('quiet 작업은 대화 기록에 답변을 남기지 않는다', async (t) => {
  const ctx = loadServer();
  t.after(ctx.cleanup);
  await ctx.mod.runClaude(ctx.mod.agentById('sangtta'), 'x', { quiet: true });
  assert.deepEqual(ctx.mod.getHistory('sangtta'), []);
});
