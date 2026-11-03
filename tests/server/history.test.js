const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { loadServer } = require('./helpers');

test('trimHistory: 300건을 넘으면 최근 300건만 남긴다', () => {
  const { mod, cleanup } = loadServer();
  try {
    const list = Array.from({ length: 350 }, (_, i) => i);
    const out = mod.trimHistory(list);
    assert.equal(out.length, 300);
    assert.equal(out[0], 50);
    assert.equal(out.at(-1), 349);
    assert.deepEqual(mod.trimHistory([1, 2, 3]), [1, 2, 3]);
    assert.equal(mod.trimHistory(Array.from({ length: 300 }, (_, i) => i)).length, 300);
  } finally { cleanup(); }
});

test('pushHistory: 디스크에 쌓이고 301번째부터 오래된 것이 밀려난다', () => {
  const { mod, cleanup } = loadServer();
  try {
    for (let i = 0; i < 305; i++) mod.pushHistory('sangtta', { role: 'user', text: `m${i}` });
    const h = mod.getHistory('sangtta');
    assert.equal(h.length, 300);
    assert.equal(h[0].text, 'm5');
    assert.equal(h.at(-1).text, 'm304');
    assert.equal(typeof h[0].time, 'number');
  } finally { cleanup(); }
});

test('[버그] 기록 파일이 배열이 아닌 JSON(예: {})이어도 pushHistory 가 죽지 않는다', () => {
  const { mod, tmp, cleanup } = loadServer();
  try {
    const p = path.join(tmp, 'data', 'history', 'sangtta.json');
    fs.writeFileSync(p, '{}', 'utf8');
    assert.deepEqual(mod.getHistory('sangtta'), []);
    mod.pushHistory('sangtta', { role: 'user', text: 'hi' });
    assert.equal(mod.getHistory('sangtta').length, 1);
    fs.writeFileSync(p, 'null', 'utf8');
    mod.pushHistory('sangtta', { role: 'user', text: 'hi2' });
    assert.equal(mod.getHistory('sangtta').length, 1);
  } finally { cleanup(); }
});

test('기록 파일이 깨진 JSON 이면 빈 기록에서 다시 시작한다', () => {
  const { mod, tmp, cleanup } = loadServer();
  try {
    fs.writeFileSync(path.join(tmp, 'data', 'history', 'sangtta.json'), '{깨짐', 'utf8');
    mod.pushHistory('sangtta', { role: 'user', text: 'a' });
    assert.equal(mod.getHistory('sangtta').length, 1);
  } finally { cleanup(); }
});
