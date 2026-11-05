const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { loadServer, okOutput } = require('./helpers');

// 파일 수정시각(mtime)은 시계보다 몇 ms 뒤처질 수 있어, 파일을 쓰기 전에 잠깐 기다린다
const settle = () => new Promise((r) => setTimeout(r, 30));

test('needsApproval: 결재 종류별 트리거와 force', async (t) => {
  const { mod, cleanup } = loadServer();
  t.after(cleanup);
  const { needsApproval } = mod;
  await t.test('approval 이 없는 직원은 force 여도 결재 없음', () => {
    assert.equal(needsApproval({}, '결재 올려줘', true), false);
  });
  await t.test('content: 대본/영상 등 키워드에 반응, 잡담은 아님', () => {
    const a = { approval: 'content' };
    assert.equal(needsApproval(a, '오늘 대본 써줘'), true);
    assert.equal(needsApproval(a, '안녕'), false);
    assert.equal(needsApproval(a, '안녕', true), true);
  });
  await t.test('video: 릴스·영상만 결재, 카드뉴스·기획은 결재 없음', () => {
    const a = { approval: 'video' };
    assert.equal(needsApproval(a, '릴스 만들어줘'), true);
    assert.equal(needsApproval(a, 'REEL 아이디어'), true);
    assert.equal(needsApproval(a, '카드뉴스 기획해줘'), false);
  });
  await t.test('report: 보고서/결재만', () => {
    const a = { approval: 'report' };
    assert.equal(needsApproval(a, '보고서 써줘'), true);
    assert.equal(needsApproval(a, '대본 써줘'), false);
  });
  await t.test('[인아] insta: 기획·새 주제·깃허브 후보·캐러셀은 결재, 게시 점검·원인 분석은 결재 없음', () => {
    const a = { approval: 'insta' };
    assert.equal(needsApproval(a, 'c계정(다이어트) 새 주제 5개 만들어 줘'), true);
    assert.equal(needsApproval(a, '깃허브 후보 #3 확인하고 기획서 써 줘'), true);
    assert.equal(needsApproval(a, 'GitHub 저장소 소개 캐러셀 원고'), true);
    assert.equal(needsApproval(a, '오늘 인스타 3계정 게시 점검해 줘'), false);
    assert.equal(needsApproval(a, '실패한 계정 원인 찾고 고칠 방법 제안해 줘'), false);
  });
  await t.test('[인아] 예시 설정의 인아(insta)에 approval 이 들어 있다', () => {
    assert.equal(mod.agentById('insta').approval, 'insta');
  });
  await t.test('[세나] "결재 없이" 같은 말은 결재 낱말로 세지 않는다', () => {
    const a = { approval: 'video' };
    assert.equal(needsApproval(a, '이번 주 카드뉴스 원고 만들어 줘 (결재 없이)'), false);
    assert.equal(needsApproval(a, '카드뉴스는 결재 없이 바로 써 줘'), false);
    assert.equal(needsApproval(a, '카드뉴스 3개, 결재는 필요 없어'), false);
    assert.equal(needsApproval(a, '카드뉴스 써 줘. 결재 안 받아도 돼'), false);
    assert.equal(needsApproval(a, '릴스 대본 써서 결재 올려 줘'), true);
    assert.equal(needsApproval(a, '카드뉴스는 결재 없이, 릴스는 기획까지만'), true); // 릴스(영상) 기획은 결재 대상
    assert.equal(needsApproval(a, '카드뉴스는 결재 없이', true), true); // force(직접 결재 지시)는 그대로
  });
  await t.test('shouldPublish: 결재 없음(null)·승인만 전달', () => {
    assert.equal(mod.shouldPublish(null), true);
    assert.equal(mod.shouldPublish('승인'), true);
    assert.equal(mod.shouldPublish('반려'), false);
    assert.equal(mod.shouldPublish('보류'), false);
  });
});

test('extractJson: 코드블록·앞뒤 설명이 섞여도 JSON 을 뽑는다', () => {
  const { mod, cleanup } = loadServer();
  try {
    assert.deepEqual(mod.extractJson('```json\n{"a":1}\n```'), { a: 1 });
    assert.deepEqual(mod.extractJson('결과: {"a":2} 끝'), { a: 2 });
    assert.throws(() => mod.extractJson('JSON 없음'));
  } finally { cleanup(); }
});

// 팀장 호출(결재 검토)은 프롬프트에 '[결재 요청]' 이 있다. 순서대로 decisions 를 돌려준다.
function approvalScript(decisions, onWorker) {
  let i = 0;
  return (call) => {
    if (call.prompt.includes('[결재 요청]')) return okOutput(JSON.stringify(decisions[Math.min(i++, decisions.length - 1)]));
    return onWorker ? onWorker(call) : okOutput('작업 끝');
  };
}
const approvalFiles = (mod, ws) => {
  const dir = path.join(ws, '결재');
  return fs.existsSync(dir) ? fs.readdirSync(dir) : [];
};

test('승인: 결재 기록이 남고 자동화 폴더로 업데이트가 전달된다', async (t) => {
  let pubDir;
  const ctx = loadServer({
    patchConfig: (c, tmp) => {
      pubDir = path.join(tmp, '출력', '비서_업데이트');
      c.agents.find((a) => a.id === 'politics').publishTo = pubDir;
    },
    script: approvalScript([{ decision: '승인', comment: '좋음', fix: '' }], async (call) => {
      await settle();
      const ws = call.opts.cwd;
      fs.mkdirSync(path.join(ws, '업데이트'), { recursive: true });
      fs.writeFileSync(path.join(ws, '업데이트', 'latest.md'), '# 새 소식', 'utf8');
      fs.mkdirSync(path.join(ws, '대본'), { recursive: true });
      fs.writeFileSync(path.join(ws, '대본', '2026-11-02_a.md'), '대본 본문', 'utf8');
      return okOutput('작업 끝');
    }),
  });
  t.after(ctx.cleanup);
  const { mod } = ctx;
  const agent = mod.agentById('politics');
  await mod.runWithApproval(agent, '오늘 대본 써줘');
  const files = approvalFiles(mod, ctx.workspace(agent));
  assert.equal(files.length, 1);
  assert.match(files[0], /_승인\.json$/);
  assert.equal(fs.readFileSync(path.join(pubDir, 'latest.md'), 'utf8'), '# 새 소식');
  assert.equal(fs.readdirSync(path.join(pubDir, '기록')).length, 1);
  const rec = JSON.parse(fs.readFileSync(path.join(ctx.workspace(agent), '결재', files[0]), 'utf8'));
  assert.ok(rec.files.map((f) => f.path).includes('대본/2026-11-02_a.md'));
});

test('반려 → 1회 보완 → 재결재(승인) 흐름', async (t) => {
  const ctx = loadServer({
    script: approvalScript([
      { decision: '반려', comment: '훅 약함', fix: '1. 훅 고치기' },
      { decision: '승인', comment: '이제 좋음', fix: '' },
    ]),
  });
  t.after(ctx.cleanup);
  const { mod, fake } = ctx;
  const agent = mod.agentById('politics');
  await mod.runWithApproval(agent, '오늘 대본 써줘');
  const prompts = fake.calls.map((c) => c.prompt);
  assert.equal(prompts.filter((p) => p.includes('[결재 요청]')).length, 2);
  assert.ok(prompts.some((p) => p.includes('팀장 반려') && p.includes('1. 훅 고치기')));
  assert.match(approvalFiles(mod, ctx.workspace(agent)).join(), /_승인\.json/);
  const texts = mod.getHistory('politics').map((h) => h.text).join('\n');
  assert.match(texts, /\[결재 승인\]/);
});

test('반려가 두 번 나와도 더 보완하지 않고 반려로 기록, 업데이트는 전달 안 함', async (t) => {
  let pubDir;
  const ctx = loadServer({
    patchConfig: (c, tmp) => {
      pubDir = path.join(tmp, '출력', '비서_업데이트');
      c.agents.find((a) => a.id === 'politics').publishTo = pubDir;
    },
    script: approvalScript([{ decision: '반려', comment: 'x', fix: '고쳐' }], async (call) => {
      await settle();
      fs.mkdirSync(path.join(call.opts.cwd, '업데이트'), { recursive: true });
      fs.writeFileSync(path.join(call.opts.cwd, '업데이트', 'latest.md'), 'u', 'utf8');
      return okOutput('작업 끝');
    }),
  });
  t.after(ctx.cleanup);
  const { mod, fake } = ctx;
  await mod.runWithApproval(mod.agentById('politics'), '대본 써줘');
  assert.equal(fake.calls.filter((c) => c.prompt.includes('[결재 요청]')).length, 2);
  assert.equal(fs.existsSync(pubDir), false);
  assert.match(approvalFiles(mod, ctx.workspace(mod.agentById('politics'))).join(), /_반려\.json/);
});

test('팀장 응답이 JSON 이 아니면 보류로 기록하고 업데이트 전달도 안 한다', async (t) => {
  const ctx = loadServer({ script: (call) => okOutput(call.prompt.includes('[결재 요청]') ? '모르겠음' : '끝') });
  t.after(ctx.cleanup);
  const { mod } = ctx;
  const agent = mod.agentById('politics');
  await mod.runWithApproval(agent, '대본 써줘');
  assert.match(approvalFiles(mod, ctx.workspace(agent)).join(), /_보류\.json/);
});

test('결재 대상이 아닌 메시지는 팀장 호출 없이 끝나고, 업데이트는 바로 전달된다', async (t) => {
  let pubDir;
  const ctx = loadServer({
    patchConfig: (c, tmp) => {
      pubDir = path.join(tmp, '출력', '비서_업데이트');
      c.agents.find((a) => a.id === 'politics').publishTo = pubDir;
    },
    script: async (call) => {
      await settle();
      fs.mkdirSync(path.join(call.opts.cwd, '업데이트'), { recursive: true });
      fs.writeFileSync(path.join(call.opts.cwd, '업데이트', 'latest.md'), '점검 결과', 'utf8');
      return okOutput('점검 끝');
    },
  });
  t.after(ctx.cleanup);
  const { mod, fake } = ctx;
  await mod.runWithApproval(mod.agentById('politics'), '안녕');
  assert.equal(fake.calls.length, 1);
  assert.equal(fs.readFileSync(path.join(pubDir, 'latest.md'), 'utf8'), '점검 결과');
});

test('publishUpdate: 이전에 만든 오래된 latest.md 와 엉뚱한 경로는 전달하지 않는다', async (t) => {
  const ctx = loadServer();
  t.after(ctx.cleanup);
  const { mod, tmp } = ctx;
  const agent = { ...mod.agentById('politics') };
  const ws = ctx.workspace(agent);
  fs.mkdirSync(path.join(ws, '업데이트'), { recursive: true });
  fs.writeFileSync(path.join(ws, '업데이트', 'latest.md'), 'old', 'utf8');
  // since 가 파일 수정시각보다 미래 → 이번 작업에서 만든 게 아님
  agent.publishTo = path.join(tmp, 'a', '비서_업데이트');
  mod.publishUpdate(agent, Date.now() + 60_000);
  assert.equal(fs.existsSync(agent.publishTo), false);
  // 폴더 이름이 비서_업데이트 가 아니면 쓰지 않는다
  agent.publishTo = path.join(tmp, 'elsewhere');
  mod.publishUpdate(agent, 0);
  assert.equal(fs.existsSync(agent.publishTo), false);
  // 하위 폴더(.../비서_업데이트/a_b_c) 는 허용
  agent.publishTo = path.join(tmp, 'b', '비서_업데이트', 'a_b_c');
  mod.publishUpdate(agent, 0);
  assert.equal(fs.readFileSync(path.join(agent.publishTo, 'latest.md'), 'utf8'), 'old');
});

test('보고서(report) 결재 요청에는 분석 신뢰도 검토 기준이 들어간다 / 영상 기획(content) 결재에는 들어가지 않는다', async (t) => {
  const ctx = loadServer({ script: approvalScript([{ decision: '승인', comment: 'ok', fix: '' }]) });
  t.after(ctx.cleanup);
  await ctx.mod.runWithApproval(ctx.mod.agentById('analyst'), '오늘 보고서 써 줘'); // 데이: approval=report
  await ctx.mod.runWithApproval(ctx.mod.agentById('politics'), '대본 써 줘');       // 정민: approval=content
  const asks = ctx.fake.calls.map((c) => c.prompt).filter((p) => p.includes('[결재 요청]'));
  assert.equal(asks.length, 2);
  const [report, content] = asks;
  for (const must of ['분석의 신뢰도도 본다', "'표본 부족'·'참고용'이라 한 숫자로 결론을 냈으면 반려", '평균만 근거로', "'전일 대비'인데 실제 간격이 다르면 반려", '다시 계산']) {
    assert.ok(report.includes(must), must);
  }
  assert.ok(!content.includes('분석의 신뢰도도 본다'));
});
