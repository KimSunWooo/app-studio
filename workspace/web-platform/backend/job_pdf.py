"""Read PDF reference material with bounded, offline Poppler processes."""

import re
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from .security import fail


PDF_MEDIA_TYPE = 'application/pdf'
MAX_PDF_PAGES = 20
MAX_PDF_IMAGE_PAGES = 4
MAX_PDF_PAGE_IMAGE_BYTES = 4 * 1024 * 1024
PDF_SECONDS = 12

_SANDBOX = [
    '/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--clearenv',
    '--ro-bind', '/usr', '/usr', '--ro-bind-try', '/lib', '/lib',
    '--ro-bind-try', '/lib64', '/lib64', '--ro-bind-try', '/etc/fonts', '/etc/fonts',
    '--dev', '/dev', '--size', '8388608', '--tmpfs', '/tmp', '--chdir', '/tmp', '--setenv', 'HOME', '/tmp',
    '--setenv', 'LANG', 'C.UTF-8', '--', '/usr/bin/prlimit', '--as=536870912',
    '--cpu=4', '--nofile=48', '--core=0',
]
_PDF_HEADER = re.compile(rb'%PDF-[12]\.[0-9](?:\r|\n)')


def _poppler(name, args, data, deadline, output_limit):
    binary = Path('/usr/bin') / name
    if not all(path.is_file() for path in (Path(_SANDBOX[0]), Path('/usr/bin/prlimit'), binary)):
        fail('이 서버에서 PDF를 읽으려면 poppler-utils와 bubblewrap이 필요합니다.', 503)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        fail('PDF 처리 시간이 초과되었습니다. 페이지 수를 줄여 다시 첨부하세요.', 413)
    # File-backed output lets the kernel enforce a byte cap on both streams.
    # Only the uploaded bytes reach Poppler's stdin, and it cannot reach the
    # App Studio database, project, home directory or network.
    with tempfile.TemporaryFile(dir='/tmp') as output, tempfile.TemporaryFile(dir='/tmp') as diagnostic:
        try:
            result = subprocess.run(
                [*_SANDBOX, f'--fsize={output_limit + 1}', '--', str(binary), *args],
                input=data, stdout=output, stderr=diagnostic, env={}, cwd='/tmp',
                timeout=min(remaining, 6), check=False,
            )
        except subprocess.TimeoutExpired:
            fail('PDF 처리 시간이 초과되었습니다. 페이지 수를 줄여 다시 첨부하세요.', 413)
        except OSError:
            fail('서버에서 격리된 PDF 처리기를 실행하지 못했습니다.', 503)
        output.seek(0)
        value = output.read(output_limit + 1)
        diagnostic.seek(0)
        diagnostic_head = diagnostic.read(4096)
    if diagnostic_head.startswith((b'bwrap:', b'prlimit:')):
        fail('서버에서 격리된 PDF 처리기를 실행하지 못했습니다.', 503)
    limit_signals = {signal.SIGXFSZ, signal.SIGXCPU}
    if len(value) > output_limit or any(result.returncode in (-sig, 128 + sig) for sig in limit_signals):
        fail('PDF 변환 결과가 너무 큽니다. 문서를 나누어 첨부하세요.', 413)
    if result.returncode != 0:
        if b'password' in diagnostic_head.lower():
            fail('암호화된 PDF는 첨부할 수 없습니다. 보호를 해제한 사본을 첨부하세요.', 415)
        fail('PDF를 읽지 못했습니다. 파일을 다시 저장한 후 첨부하세요.', 415)
    return value


def extract_pdf(data, *, text_budget, image_page_budget, image_byte_budget):
    """Return ordered (page number, text or None, PNG or None) entries."""
    if not _PDF_HEADER.match(data):
        fail('유효한 PDF 파일을 첨부하세요.', 415)
    deadline = time.monotonic() + PDF_SECONDS
    info = _poppler('pdfinfo', ['-'], data, deadline, 32 * 1024)
    pages = re.findall(rb'^Pages:[ \t]+([0-9]{1,6})[ \t]*\r?$', info, re.MULTILINE)
    encryption = re.findall(rb'^Encrypted:[ \t]+(yes|no)\b[^\n]*$', info, re.MULTILINE)
    if encryption == [b'yes']:
        fail('암호화된 PDF는 첨부할 수 없습니다. 보호를 해제한 사본을 첨부하세요.', 415)
    if len(pages) != 1 or encryption != [b'no'] or not int(pages[0]):
        fail('PDF 페이지 정보를 확인할 수 없습니다.', 415)
    page_count = int(pages[0])
    if page_count > MAX_PDF_PAGES:
        fail(f'PDF는 파일당 최대 {MAX_PDF_PAGES}쪽까지 첨부할 수 있습니다.', 413)
    # Permit one page separator per page without charging it as user context.
    value = _poppler('pdftotext', ['-enc', 'UTF-8', '-layout', '-', '-'], data, deadline,
                     text_budget + page_count + 1024)
    try:
        page_texts = value.decode('utf-8').split('\f')
    except UnicodeDecodeError:
        fail('PDF 텍스트를 읽지 못했습니다.', 415)
    if page_texts[-1] == '':
        page_texts.pop()
    if len(page_texts) != page_count:
        fail('PDF의 텍스트와 페이지를 대조할 수 없습니다.', 415)
    page_texts = [text.strip() for text in page_texts]
    if sum(len(text.encode('utf-8')) for text in page_texts) > text_budget:
        fail('텍스트 첨부와 PDF에서 추출한 텍스트는 합계 128 KiB 이하여야 합니다.', 413)
    if sum(not text for text in page_texts) > image_page_budget:
        fail(f'텍스트가 없는 PDF 페이지는 요청당 최대 {MAX_PDF_IMAGE_PAGES}쪽까지 첨부할 수 있습니다.', 413)

    entries = []
    for page, text in enumerate(page_texts, 1):
        if text:
            entries.append((page, text, None))
            continue
        raster = _poppler('pdftoppm', [
            '-f', str(page), '-l', str(page), '-singlefile', '-scale-to', '1400', '-png', '-',
        ], data, deadline, min(image_byte_budget, MAX_PDF_PAGE_IMAGE_BYTES))
        if not raster.startswith(b'\x89PNG\r\n\x1a\n'):
            fail('스캔 PDF 페이지를 이미지로 읽지 못했습니다.', 415)
        image_byte_budget -= len(raster)
        entries.append((page, None, raster))
    return entries
