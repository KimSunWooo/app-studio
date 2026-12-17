export const MAX_ENV_FILE_BYTES = 1024 * 1024;

const RESERVED_NAMES = new Set([
  'PATH', 'HOME', 'USER', 'PYTHONPATH', 'PYTHONHOME', 'LD_PRELOAD',
  'LD_LIBRARY_PATH', 'BASH_ENV', 'ENV', 'NODE_OPTIONS',
]);

export function parseEnvironmentFile(source: string) {
  const content = source.replace(/^\uFEFF/, '');
  const lines = content.split(/\r\n|\n|\r/);
  const seen = new Set<string>();
  const entries: { key: string; value: string }[] = [];

  for (let index = 0; index < lines.length; index++) {
    const lineNumber = index + 1;
    const line = lines[index].trimStart();
    if (!line || line.startsWith('#')) continue;

    const assignment = /^(?:export[ \t]+)?([A-Z][A-Z0-9_]{0,100})[ \t]*=[ \t]*/.exec(line);
    if (!assignment) throw new Error(`${lineNumber}번째 줄을 변수명=값 형식으로 입력하세요.`);
    const key = assignment[1];
    if (RESERVED_NAMES.has(key) || key.startsWith('GIT_')) {
      throw new Error(`${lineNumber}번째 줄의 변수명은 프로젝트 환경변수로 사용할 수 없습니다.`);
    }
    if (seen.has(key)) throw new Error(`${lineNumber}번째 줄에 앞서 입력한 변수명이 중복됩니다.`);

    let value = line.slice(assignment[0].length);
    const quote = value[0];
    if (quote === '"' || quote === "'" || quote === '`') {
      const parts: string[] = [];
      let segment = value.slice(1);
      while (true) {
        const end = segment.indexOf(quote);
        if (end >= 0) {
          if (!/^[ \t]*(?:#.*)?$/.test(segment.slice(end + 1))) {
            throw new Error(`${lineNumber}번째 줄의 따옴표 뒤에는 주석만 입력할 수 있습니다.`);
          }
          parts.push(segment.slice(0, end));
          break;
        }
        parts.push(segment);
        index++;
        if (index >= lines.length) throw new Error(`${lineNumber}번째 줄에서 시작한 따옴표를 닫으세요.`);
        segment = lines[index];
      }
      value = parts.join('\n');
    } else {
      value = value.replace(/(^|[ \t]+)#.*$/, '').trimEnd();
    }

    if (value.includes('\0') || Array.from(value).length > 20_000) {
      throw new Error(`${lineNumber}번째 줄의 값은 20,000자 이하여야 하며 널 문자를 포함할 수 없습니다.`);
    }
    seen.add(key);
    entries.push({ key, value });
    if (entries.length > 100) throw new Error('환경변수는 최대 100개까지 등록할 수 있습니다.');
  }

  if (!entries.length) throw new Error('파일에서 불러올 환경변수가 없습니다.');
  return entries;
}
