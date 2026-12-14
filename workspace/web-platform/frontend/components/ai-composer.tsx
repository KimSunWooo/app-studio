'use client';

import { ComponentProps, Dispatch, KeyboardEvent, SetStateAction, useLayoutEffect, useRef, useState } from 'react';

export const promptKeysHelp = 'Enter로 전송, Shift + Enter로 줄바꿈';

type PromptProps = Omit<ComponentProps<'textarea'>, 'value' | 'onChange' | 'onKeyDown'> & {
  value: string;
  onChange: (value: string) => void;
  canSubmit: boolean;
};

export function PromptComposer({ value, onChange, canSubmit, className, rows = 3, ...props }: PromptProps) {
  const input = useRef<HTMLTextAreaElement>(null);
  const composing = useRef(false);
  const composingEnded = useRef(0);

  useLayoutEffect(() => {
    const element = input.current;
    if (!element) return;
    const top = element.scrollTop;
    element.style.height = 'auto';
    const borderHeight = element.offsetHeight - element.clientHeight;
    element.style.height = `${element.scrollHeight + borderHeight}px`;
    element.scrollTop = top;
  }, [value]);

  function handleEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== 'Enter') return;
    if (composing.current || event.nativeEvent.isComposing || event.keyCode === 229) return;
    if (event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    // Some IMEs dispatch compositionend immediately before the confirming Enter.
    if (Date.now() - composingEnded.current < 50 || event.repeat || !canSubmit || !value.trim()) return;
    event.currentTarget.form?.requestSubmit();
  }

  return <textarea {...props} ref={input} rows={rows} className={['ai-composer', className].filter(Boolean).join(' ')}
    value={value} onChange={event => onChange(event.target.value)} onKeyDown={handleEnter}
    onCompositionStart={() => { composing.current = true; composingEnded.current = 0; }}
    onCompositionEnd={() => { composing.current = false; composingEnded.current = Date.now(); }}
    onKeyUp={event => { if (event.key === 'Enter') composingEnded.current = 0; }}
    onBlur={() => { composing.current = false; composingEnded.current = 0; }} />;
}

export function usePromptSubmission(prompt: string, setPrompt: Dispatch<SetStateAction<string>>) {
  const inFlight = useRef(false);
  const [submitting, setSubmitting] = useState(false);

  async function submit(action: (draft: string) => Promise<boolean>) {
    if (inFlight.current || !prompt.trim()) return;
    inFlight.current = true;
    setSubmitting(true);
    const draft = prompt;
    try {
      if (await action(draft)) setPrompt(current => current === draft ? '' : current);
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  }

  return { submit, submitting };
}
