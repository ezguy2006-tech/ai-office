// Node 22 이상에서는 'node --test tests/server' 가 폴더를 풀어 주지 않고 모듈 경로로 읽는다.
// 이 파일(index.js)이 같은 폴더의 *.test.js 를 모두 불러와, 어느 Node 버전에서든 같은 명령이 되게 한다.
const fs = require('fs');
const path = require('path');
for (const f of fs.readdirSync(__dirname).sort()) {
  if (f.endsWith('.test.js')) require(path.join(__dirname, f));
}
