const test = require('node:test');
const assert = require('node:assert/strict');
const { loadServer, okOutput, at } = require('./helpers');

const S = (over) => ({ id: 's1', time: '08:00', agent: 'politics', message: 'm', ...over });
const hasAgent = () => true;

test('findDueSchedules / checkSchedules', async (t) => {
  const { mod, cleanup } = loadServer();
  t.after(cleanup);
  const { findDueSchedules, CATCH_UP_MIN } = mod;
  const ids = (list, now, runs = {}, ha = hasAgent) => findDueSchedules(list, now, runs, ha).map((d) => d.schedule.id);
  const MON = (h, m) => at(2026, 11, 2, h, m); // 2026-11-02 월요일

  await t.test('정시(분이 같을 때)에 실행되고 늦게 따라잡기가 아니다', () => {
    const due = findDueSchedules([S()], MON(8, 0), {}, hasAgent);
    assert.equal(due.length, 1);
    assert.equal(due[0].catchUp, false);
    assert.equal(due[0].today, '2026-11-02');
  });

  await t.test('시각 전에는 실행하지 않는다', () => {
    assert.deepEqual(ids([S()], MON(7, 59)), []);
  });

  await t.test('늦게 켜져도 CATCH_UP_MIN 안이면 한 번 따라잡는다 (catchUp=true)', () => {
    const due = findDueSchedules([S()], MON(9, 30), {}, hasAgent);
    assert.equal(due.length, 1);
    assert.equal(due[0].catchUp, true);
  });

  await t.test('CATCH_UP_MIN 경계: 직전 분은 실행, 정확히 경과하면 건너뜀', () => {
    assert.equal(CATCH_UP_MIN, 180);
    assert.deepEqual(ids([S()], MON(10, 59)), ['s1']);
    assert.deepEqual(ids([S()], MON(11, 0)), []);
  });

  await t.test('오늘 이미 실행한 예약은 다시 안 돈다, 어제 기록이면 돈다', () => {
    assert.deepEqual(ids([S()], MON(8, 5), { s1: '2026-11-02' }), []);
    assert.deepEqual(ids([S()], MON(8, 5), { s1: '2026-11-01' }), ['s1']);
  });

  await t.test('enabled:false 는 무시, enabled 생략·true 는 실행', () => {
    assert.deepEqual(ids([S({ enabled: false })], MON(8, 0)), []);
    assert.deepEqual(ids([S({ enabled: true })], MON(8, 0)), ['s1']);
    assert.deepEqual(ids([S()], MON(8, 0)), ['s1']);
  });

  await t.test('days 요일 필터: 월요일(1)만 지정하면 월요일에만 실행', () => {
    const list = [S({ days: [1] })];
    assert.deepEqual(ids(list, MON(8, 0)), ['s1']);
    assert.deepEqual(ids(list, at(2026, 11, 3, 8, 0)), []); // 화
    assert.deepEqual(ids(list, at(2026, 11, 1, 8, 0)), []); // 일(0)
  });

  await t.test('days 가 빈 배열이면 어느 요일에도 실행하지 않는다', () => {
    assert.deepEqual(ids([S({ days: [] })], MON(8, 0)), []);
  });

  await t.test('없는 직원의 예약은 건너뛴다', () => {
    assert.deepEqual(ids([S({ agent: 'ghost' })], MON(8, 0), {}, (id) => id !== 'ghost'), []);
  });

  await t.test('시각이 한 자리여도("8:5") 해석한다', () => {
    assert.deepEqual(ids([S({ time: '8:5' })], MON(8, 5)), ['s1']);
  });

  await t.test('schedules 가 없으면 빈 목록', () => {
    assert.deepEqual(findDueSchedules(undefined, MON(8, 0), {}, hasAgent), []);
  });

  // ↓ 버그 재현: time 이 비었거나 형식이 틀리면 NaN 비교가 모두 false 라서 '필터를 통과'해 아무 때나 돈다.
  await t.test('[버그] time 이 비었거나 "HH:MM" 형식이 아니면 실행하지 않는다', () => {
    for (const time of [undefined, '', 'abc', '25:99x', '8시']) {
      assert.deepEqual(ids([S({ time })], MON(3, 33)), [], `time=${JSON.stringify(time)}`);
    }
  });
});

test('checkSchedules 는 한 번만 실행하고 기록한다', async (t) => {
  const { mod, fake, cleanup } = loadServer({
    script: () => okOutput('done'),
    patchConfig: (c) => {
      c.scheduler = true;
      c.schedules = [
        { id: 'daily', time: '08:00', agent: 'sangtta', message: '점검', enabled: true },
        { id: 'off', time: '08:00', agent: 'sangtta', message: 'x', enabled: false },
      ];
    },
  });
  t.after(cleanup);
  mod.checkSchedules(at(2026, 11, 2, 8, 0));
  assert.equal(mod.state.scheduleRuns.daily, '2026-11-02');
  assert.equal(mod.state.scheduleRuns.off, undefined);
  mod.checkSchedules(at(2026, 11, 2, 8, 0)); // 같은 날 두 번째 점검 → 추가 실행 없음
  await mod.queues.get('sangtta');
  assert.equal(fake.calls.length, 1);
  const h = mod.getHistory('sangtta');
  assert.match(h[0].text, /^\[08:00 자동\] 점검/);
});

test('늦게 따라잡아 실행하면 기록 라벨이 달라진다', async (t) => {
  const { mod, cleanup } = loadServer({
    patchConfig: (c) => { c.scheduler = true; c.schedules = [{ id: 'late', time: '08:00', agent: 'sangtta', message: '점검' }]; },
  });
  t.after(cleanup);
  mod.checkSchedules(at(2026, 11, 2, 9, 0));
  await mod.queues.get('sangtta');
  assert.match(mod.getHistory('sangtta')[0].text, /늦게 따라잡아 실행/);
});

test('[2026-11-03 사용자 결정] scheduler 가 true 가 아니면 예약을 전혀 실행하지 않는다', async (t) => {
  for (const scheduler of [undefined, false, 'true', 1]) {
    const { mod, fake, cleanup } = loadServer({
      patchConfig: (c) => {
        if (scheduler === undefined) delete c.scheduler; else c.scheduler = scheduler;
        c.schedules = [{ id: 'daily', time: '08:00', agent: 'sangtta', message: '점검', enabled: true, approve: true }];
      },
    });
    try {
      assert.equal(mod.schedulerOn(), false, `scheduler=${JSON.stringify(scheduler)}`);
      mod.checkSchedules(at(2026, 11, 2, 8, 0));
      assert.equal(fake.calls.length, 0);
      assert.equal((mod.state.scheduleRuns || {}).daily, undefined);
      assert.deepEqual(mod.getHistory('sangtta'), []);
    } finally { cleanup(); }
  }
});

test('예시 설정(config.example.json)은 예약이 꺼져 있고 예약 목록도 비어 있다', () => {
  const ex = require('../../config.example.json');
  assert.equal(ex.scheduler, false);
  assert.deepEqual(ex.schedules, []);
});
