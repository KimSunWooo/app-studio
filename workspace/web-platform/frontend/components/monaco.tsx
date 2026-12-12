'use client';
import Editor, { loader } from '@monaco-editor/react';
import * as monaco from 'monaco-editor';

// Bundle the ESM entry and its workers locally. The packaged AMD distribution shares
// generated helper globals across language contributions in this installed version.
// ESM gives each contribution its own module scope and avoids loading remote assets.
(globalThis as typeof globalThis & { MonacoEnvironment?: monaco.Environment }).MonacoEnvironment = {
  getWorker(_moduleId, label) {
    if (label === 'json') return new Worker(new URL('monaco-editor/esm/vs/language/json/json.worker.js', import.meta.url));
    if (['css', 'scss', 'less'].includes(label)) return new Worker(new URL('monaco-editor/esm/vs/language/css/css.worker.js', import.meta.url));
    if (['html', 'handlebars', 'razor'].includes(label)) return new Worker(new URL('monaco-editor/esm/vs/language/html/html.worker.js', import.meta.url));
    if (['typescript', 'javascript'].includes(label)) return new Worker(new URL('monaco-editor/esm/vs/language/typescript/ts.worker.js', import.meta.url));
    return new Worker(new URL('monaco-editor/esm/vs/editor/editor.worker.js', import.meta.url));
  }
};
loader.config({ monaco });
export default function LocalMonaco({ value, language, readOnly, onChange }: { value: string; language: string; readOnly: boolean; onChange: (value: string) => void }) {
  const dark = typeof document !== 'undefined' && document.documentElement.dataset.theme === 'dark';
  return <Editor height="100%" value={value} language={language} theme={dark ? 'vs-dark' : 'light'} onChange={value => onChange(value || '')} loading={<div className="loading">로컬 Monaco 편집기 로딩 중…</div>} options={{ readOnly, minimap: { enabled: false }, fontSize: 13, lineHeight: 22, scrollBeyondLastLine: false, padding: { top: 16 }, automaticLayout: true, tabSize: 2, wordWrap: 'on' }} />;
}
