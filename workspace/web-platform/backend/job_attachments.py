"""Bound and sanitize user-provided job reference material."""
import base64
import binascii
import json
import re
import unicodedata
from pathlib import PurePath

from pydantic import BaseModel, ConfigDict, Field

from .images import normalize_image
from .job_pdf import MAX_PDF_IMAGE_PAGES, PDF_MEDIA_TYPE, extract_pdf
from .security import fail, sensitive


ATTACHMENT_JOB_KINDS = {'ai', 'orchestrate', 'review'}
MAX_ATTACHMENTS = 5
MAX_ATTACHMENT_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 3 * 1024 * 1024
MAX_TEXT_BYTES = 128 * 1024
MAX_NORMALIZED_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp'}
UNSUPPORTED_SUFFIXES = {
    '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.odt', '.ods', '.odp',
    '.zip', '.rar', '.7z', '.tar', '.gz', '.gif', '.bmp', '.tif', '.tiff', '.heic', '.avif',
    '.pfx', '.pkcs12', '.ppk',
}
_BINARY_TEXT = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]')
_PRIVATE_KEY = re.compile(r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----', re.IGNORECASE)
_ENV_FILENAME = re.compile(r'(?:^|\.)env(?:\.|$)')
_BROKER_KEY_PATTERN = r'(?:kis(?:[_-][a-z0-9]+)*[_-])?app[_-]?(?:key|secret)'
_BROKER_KEY = re.compile(_BROKER_KEY_PATTERN, re.I)
_BROKER_VALUE = re.compile(
    rf'''(?<![\w-])((?P<quote>["']?){_BROKER_KEY_PATTERN}(?P=quote)[ \t]*[:=][ \t]*)'''
    r'''(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,}#]+)''', re.I,
)


class AttachmentInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=160)
    content_base64: str = Field(min_length=1, max_length=((MAX_ATTACHMENT_BYTES + 2) // 3) * 4)


def validate_attachment_job(kind, retry_of):
    if retry_of:
        fail('재시도는 원래 작업의 첨부 파일을 사용합니다.', 422)
    if kind not in ATTACHMENT_JOB_KINDS:
        fail('첨부 파일은 AI 개발·자동 역할 배분·독립 검수 작업에서 사용할 수 있습니다.', 422)


def _mask_broker_fields(value):
    if isinstance(value, dict):
        return {key: '[REDACTED]' if _BROKER_KEY.fullmatch(key) else _mask_broker_fields(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [_mask_broker_fields(item) for item in value]
    return value


def _redact_text(text, clean):
    if text.lstrip().startswith(('{', '[')):
        try:
            value = json.loads(text)
            redacted = clean(_mask_broker_fields(value))
        except (ValueError, RecursionError):
            pass
        else:
            if redacted != value:
                return json.dumps(redacted, ensure_ascii=False)
    return clean(_BROKER_VALUE.sub(r'\1[REDACTED]', text))


def _text_content(text, clean):
    if _BINARY_TEXT.search(text):
        fail('바이너리 파일은 텍스트로 첨부할 수 없습니다.', 415)
    if _PRIVATE_KEY.search(text):
        fail('개인 키가 포함된 파일은 첨부할 수 없습니다.', 422)
    return _redact_text(text, clean).encode('utf-8', errors='backslashreplace')


def prepare_attachments(uploads, clean):
    attachments = []
    total_bytes = text_bytes = stored_image_bytes = pdf_image_pages = 0
    for upload in uploads:
        name = upload.name
        comparable = unicodedata.normalize('NFKC', name).casefold().strip()
        if (not name.strip() or comparable in {'.', '..'} or any(c in comparable for c in '/\\:')
                or any(unicodedata.category(c).startswith('C') for c in name)
                or sensitive(comparable) or _ENV_FILENAME.search(comparable) or clean(name) != name):
            fail('첨부 파일 이름이 유효하지 않거나 민감한 파일입니다.', 422)
        suffix = PurePath(comparable).suffix
        if suffix in UNSUPPORTED_SUFFIXES:
            fail('UTF-8 텍스트, PDF 또는 PNG·JPEG·WebP 이미지를 첨부하세요.', 415)
        try:
            data = base64.b64decode(upload.content_base64, validate=True)
        except (ValueError, binascii.Error):
            fail('첨부 파일의 전송 형식이 올바르지 않습니다.', 422)
        size = len(data)
        total_bytes += size
        if not size or size > MAX_ATTACHMENT_BYTES or total_bytes > MAX_TOTAL_BYTES:
            fail('첨부 파일은 각 2 MiB, 합계 3 MiB 이하여야 합니다.', 413)

        if suffix in IMAGE_SUFFIXES:
            data = normalize_image(data)[0]
            stored_image_bytes += len(data)
            if stored_image_bytes > MAX_NORMALIZED_IMAGE_BYTES:
                fail('변환한 이미지가 너무 큽니다. 해상도를 줄인 뒤 다시 첨부하세요.', 413)
            media_type = 'image/png'
        elif suffix == '.pdf':
            entries = extract_pdf(data, text_budget=MAX_TEXT_BYTES - text_bytes,
                                  image_page_budget=MAX_PDF_IMAGE_PAGES - pdf_image_pages,
                                  image_byte_budget=MAX_NORMALIZED_IMAGE_BYTES - stored_image_bytes)
            pages = []
            for number, text, image in entries:
                if image is not None:
                    pdf_image_pages += 1
                    stored_image_bytes += len(image)
                    pages.append({'page': number, 'image_base64': base64.b64encode(image).decode('ascii')})
                else:
                    # Layout extraction can emit control characters even for valid PDF text.
                    text = _BINARY_TEXT.sub(' ', text)
                    sanitized = _text_content(text, clean)
                    text_bytes += max(len(text.encode('utf-8')), len(sanitized))
                    pages.append({'page': number, 'text': sanitized.decode('utf-8')})
            data = json.dumps({'pages': pages}, ensure_ascii=False).encode('utf-8')
            media_type = PDF_MEDIA_TYPE
        else:
            if text_bytes + size > MAX_TEXT_BYTES:
                fail('텍스트 첨부와 PDF에서 추출한 텍스트는 합계 128 KiB 이하여야 합니다.', 413)
            try:
                text = data.decode('utf-8-sig')
            except UnicodeDecodeError:
                fail('텍스트 첨부는 UTF-8 형식이어야 합니다.', 415)
            data = _text_content(text, clean)
            text_bytes += max(size, len(data))
            media_type = 'text/plain'
        if text_bytes > MAX_TEXT_BYTES:
            fail('텍스트 첨부와 PDF에서 추출한 텍스트는 합계 128 KiB 이하여야 합니다.', 413)
        attachments.append(dict(name=name, media_type=media_type, size_bytes=size, content=data))
    return attachments
