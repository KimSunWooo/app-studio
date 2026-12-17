'use client';

import { useId, useRef, useState, type DragEvent } from 'react';
import { Paperclip, X } from 'lucide-react';

const MAX_FILES = 5;
const MAX_FILE_BYTES = 2 * 1024 * 1024;
const MAX_TOTAL_BYTES = 3 * 1024 * 1024;
const MAX_TEXT_BYTES = 128 * 1024;
const SUPPORTED_BINARY_NAME = /\.(pdf|png|jpe?g|webp)$/i;
const NON_TEXT_NAME = /\.(docx?|xlsx?|pptx?|zip|rar|7z|gz|gif|bmp|tiff?|avif|heic|ico)$/i;
const PRIVATE_NAME = /^(?:\.env|(?:credentials\.json|auth\.json|admin-token|\.npmrc|\.pypirc|id_rsa|id_ed25519)$)|(?:^|\.)env(?:\.|$)|\.(?:pem|key|p12|keystore|jks)$/i;

type AttachmentDraft = { appId: string; files: File[]; error?: string };

function comparableFilename(name: string) {
  return name.normalize('NFKC').trim();
}

function isTextFile(file: File) {
  return !SUPPORTED_BINARY_NAME.test(comparableFilename(file.name));
}

function isFileDrag(event: DragEvent) {
  return event.dataTransfer.types.includes('Files') || event.dataTransfer.files.length > 0;
}

function readBase64(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result;
      if (typeof result !== 'string') return reject(new Error('첨부 파일을 읽지 못했습니다.'));
      resolve(result.slice(result.indexOf(',') + 1));
    };
    reader.onerror = reader.onabort = () => reject(new Error('첨부 파일을 읽지 못했습니다.'));
    reader.readAsDataURL(file);
  });
}

export function useJobAttachments(appId: string) {
  const [draft, setDraft] = useState<AttachmentDraft>({ appId, files: [] });
  const [checking, setChecking] = useState(false);
  const checkingRef = useRef(false);
  const { files, error } = draft.appId === appId ? draft : { files: [], error: undefined };

  async function add(incoming: File[]) {
    if (!incoming.length || checkingRef.current) return;
    checkingRef.current = true;
    setChecking(true);
    const selection = [...files, ...incoming];
    try {
      if (selection.length > MAX_FILES) throw new Error('참고 파일은 최대 5개까지 첨부할 수 있습니다.');
      if (selection.reduce((total, file) => total + file.size, 0) > MAX_TOTAL_BYTES) {
        throw new Error('첨부 파일의 전체 용량은 3 MiB를 초과할 수 없습니다.');
      }
      const names = new Set<string>();
      const textFiles = selection.filter(isTextFile);
      for (const file of selection) {
        const name = file.name.normalize('NFC');
        if (!name || name.length > 160 || name === '.' || name === '..' || /[\\/:\p{C}]/u.test(name)) {
          throw new Error('지원하지 않는 이름의 파일입니다. 파일 이름을 확인하세요.');
        }
        if (PRIVATE_NAME.test(comparableFilename(name))) throw new Error('환경변수 파일과 인증 정보 파일은 첨부할 수 없습니다.');
        if (!file.size || file.size > MAX_FILE_BYTES) throw new Error('0바이트가 아닌 2 MiB 이하의 파일을 첨부하세요.');
        const key = name.toLowerCase();
        if (names.has(key)) throw new Error('같은 이름의 참고 파일이 이미 선택되어 있습니다.');
        names.add(key);
      }
      if (textFiles.some(file => NON_TEXT_NAME.test(comparableFilename(file.name)) || file.type.startsWith('image/') || file.type === 'application/pdf')) {
        throw new Error('PDF, UTF-8 텍스트 및 PNG, JPEG, WebP 이미지를 첨부할 수 있습니다.');
      }
      if (textFiles.reduce((total, file) => total + file.size, 0) > MAX_TEXT_BYTES) {
        throw new Error('텍스트 참고 파일의 전체 용량은 128 KiB를 초과할 수 없습니다.');
      }
      for (const file of incoming.filter(isTextFile)) {
        try {
          const decoded = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
          if (/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(decoded)) throw new Error();
        } catch {
          throw new Error('텍스트 파일을 읽지 못했습니다. UTF-8로 저장한 파일인지 확인하세요.');
        }
      }
      setDraft({ appId, files: selection });
    } catch (cause) {
      setDraft({ appId, files, error: cause instanceof Error ? cause.message : '첨부 파일을 확인하지 못했습니다.' });
    } finally {
      checkingRef.current = false;
      setChecking(false);
    }
  }

  function remove(file: File) {
    setDraft({ appId, files: files.filter(item => item !== file) });
  }

  async function payload() {
    if (!files.length) return {};
    try {
      return { attachments: await Promise.all(files.map(async file => ({ name: file.name, content_base64: await readBase64(file) }))) };
    } catch {
      const error = '첨부 파일을 읽지 못했습니다. 파일을 다시 선택한 뒤 전송하세요.';
      setDraft({ appId, files, error });
      throw new Error(error);
    }
  }

  return { files, error, checking, add, remove, payload, clear: () => setDraft({ appId, files: [] }) };
}

export function JobAttachmentPicker({ draft, disabled }: { draft: ReturnType<typeof useJobAttachments>; disabled: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const hint = useId();
  const busy = draft.checking || disabled;

  function onDragEnter(event: DragEvent<HTMLDivElement>) {
    if (!isFileDrag(event)) return;
    event.preventDefault();
    if (busy) return;
    dragDepth.current += 1;
    setDragging(true);
  }

  function onDragOver(event: DragEvent<HTMLDivElement>) {
    if (!isFileDrag(event)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = busy ? 'none' : 'copy';
  }

  function onDragLeave() {
    if (dragDepth.current > 0) dragDepth.current -= 1;
    if (dragDepth.current === 0) setDragging(false);
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    if (!isFileDrag(event)) return;
    event.preventDefault();
    dragDepth.current = 0;
    setDragging(false);
    if (!busy) void draft.add(Array.from(event.dataTransfer.files));
  }

  return <div className="job-attachment-picker">
    <div className="job-attachment-dropzone" data-dragging={dragging && !busy}
      role="group" aria-label="참고 파일 드롭 영역" aria-describedby={hint} aria-busy={busy}
      onDragEnter={onDragEnter} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop}>
      <button type="button" className="button small" onClick={() => input.current?.click()} disabled={busy} aria-describedby={hint}>
        <Paperclip size={14} aria-hidden="true" />참고 파일 첨부
      </button>
      <div id={hint} className="job-attachment-hint">
        <span>파일을 이곳에 끌어다 놓으세요.</span>
        <span className="muted">PDF · UTF-8 텍스트 · PNG · JPEG · WebP / 최대 5개, 총 3 MiB</span>
      </div>
      <input ref={input} type="file" multiple hidden disabled={busy} aria-label="참고 파일 선택" onChange={event => {
        const files = Array.from(event.currentTarget.files || []);
        event.currentTarget.value = '';
        void draft.add(files);
      }} />
    </div>
    {draft.checking && <p className="muted" role="status">첨부 파일을 확인하고 있습니다.</p>}
    {draft.files.length > 0 && <ul className="job-attachment-list" aria-label="첨부한 참고 파일">
      {draft.files.map(file => <li key={file.name}>
        <span title={file.name}>{file.name}</span>
        <button type="button" className="icon-button" aria-label={`${file.name} 첨부 제거`} disabled={busy} onClick={() => draft.remove(file)}>
          <X size={14} aria-hidden="true" />
        </button>
      </li>)}
    </ul>}
    {draft.error && <p className="danger-text" role="alert">{draft.error}</p>}
  </div>;
}
