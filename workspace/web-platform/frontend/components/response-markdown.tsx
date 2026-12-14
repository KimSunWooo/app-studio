import { Fragment, type ReactNode } from 'react';

const LIST_ITEM = /^\s*(?:([-*+])|(\d+)\.)\s+(.*)$/;
const HEADING = /^\s*(#{1,6})\s+(.+)$/;
const FENCE = /^\s*(```+|~~~+)/;

function inline(text: string): ReactNode {
  return text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/g).map((part, index) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return <code key={index}>{part.slice(1, -1)}</code>;
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    }
    return <Fragment key={index}>{part}</Fragment>;
  });
}

function cells(line: string): string[] {
  return line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim());
}

function tableColumns(row: string, divider: string | undefined) {
  if (!row.includes('|') || !divider?.includes('|')) return null;
  const headings = cells(row);
  const borders = cells(divider);
  return headings.length === borders.length && borders.every(cell => /^:?-{3,}:?$/.test(cell)) ? headings : null;
}

export function ResponseMarkdown({ source }: { source: string }) {
  const lines = source.replace(/\r\n?/g, '\n').split('\n');
  const blocks: ReactNode[] = [];
  let lineNumber = 0;
  while (lineNumber < lines.length) {
    const start = lineNumber;
    const line = lines[lineNumber++];
    if (!line.trim()) continue;
    const fence = line.match(FENCE);
    if (fence) {
      const close = new RegExp(`^\\s*${fence[1][0]}{${fence[1].length},}\\s*$`);
      while (lineNumber < lines.length && !close.test(lines[lineNumber])) lineNumber++;
      if (lineNumber < lines.length) lineNumber++;
      continue;
    }
    const heading = line.match(HEADING);
    if (heading) {
      const Tag = heading[1].length <= 2 ? 'h4' : 'h5';
      blocks.push(<Tag key={start}>{inline(heading[2])}</Tag>);
      continue;
    }
    const columns = tableColumns(line, lines[lineNumber]);
    if (columns) {
      lineNumber++;
      const rows: string[][] = [];
      while (lineNumber < lines.length && lines[lineNumber].includes('|')) {
        const row = cells(lines[lineNumber]);
        if (row.length !== columns.length) break;
        rows.push(row);
        lineNumber++;
      }
      blocks.push(<div className="response-table-scroll" role="region" aria-label="에이전트 응답 표" tabIndex={0} key={start}><table>
        <thead><tr>{columns.map((cell, index) => <th scope="col" key={index}>{inline(cell)}</th>)}</tr></thead>
        <tbody>{rows.map((row, index) => <tr key={index}>{row.map((cell, at) => <td key={at}>{inline(cell)}</td>)}</tr>)}</tbody>
      </table></div>);
      continue;
    }
    const item = line.match(LIST_ITEM);
    if (item) {
      const ordered = Boolean(item[2]);
      const items = [item[3]];
      while (lineNumber < lines.length) {
        const next = lines[lineNumber].match(LIST_ITEM);
        if (!next || Boolean(next[2]) !== ordered) break;
        items.push(next[3]);
        lineNumber++;
      }
      const Tag = ordered ? 'ol' : 'ul';
      blocks.push(<Tag key={start} start={ordered ? Number(item[2]) : undefined}>
        {items.map((value, index) => <li key={index}>{inline(value)}</li>)}
      </Tag>);
      continue;
    }
    const parts = [line.trim()];
    while (lineNumber < lines.length) {
      const next = lines[lineNumber];
      if (!next.trim() || HEADING.test(next) || LIST_ITEM.test(next) || FENCE.test(next)
          || tableColumns(next, lines[lineNumber + 1])) break;
      parts.push(next.trim());
      lineNumber++;
    }
    blocks.push(<p key={start}>{inline(parts.join(' '))}</p>);
  }
  return <div className="response-prose">{blocks}</div>;
}
