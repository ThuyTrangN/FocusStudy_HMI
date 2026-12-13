"""Consistency markers, not credentials; authorization stays on the router."""
import base64
import json
from datetime import datetime, timezone
from .admin_service import signature
from ...core.errors import AppError, ConflictError

def pack(kind, fingerprint, as_of, digest, extra=None):
    payload=dict(v=1, kind=kind, filter=fingerprint, as_of=as_of.isoformat(), digest=digest, extra=extra or {})
    return base64.urlsafe_b64encode(json.dumps(payload,separators=(',', ':')).encode()).decode()

def unpack(value, kind, fingerprint, requested_as_of=None):
    if value is None:
        return None
    try:
        if len(value)>4096:
            raise ValueError()
        data=json.loads(base64.b64decode(value.encode('ascii'),altchars=b'-_',validate=True))
        if set(data)!={'v','kind','filter','as_of','digest','extra'} or data['v']!=1 or data['kind']!=kind or data['filter']!=fingerprint:
            raise ValueError()
        at=datetime.fromisoformat(data['as_of'])
        if at.tzinfo is None or at>datetime.now(timezone.utc) or (requested_as_of is not None and requested_as_of!=at):
            raise ValueError()
        if not isinstance(data['digest'],str) or len(data['digest'])!=64 or any(c not in '0123456789abcdef' for c in data['digest']):
            raise ValueError()
        if not isinstance(data['extra'],dict):
            raise ValueError()
        data['as_of']=at
        return data
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise AppError('INVALID_SNAPSHOT_TOKEN','Mã phân trang/xem trước không hợp lệ hoặc bộ lọc đã đổi. Hãy tải lại.',422) from None

def check(token, digest, code='ADMIN_DATA_CHANGED'):
    if token and token['digest']!=digest:
        raise ConflictError(code=code,message='Dữ liệu đã thay đổi. Hãy tải lại danh sách hoặc xem trước trước khi tiếp tục.')

def query_fingerprint(query, exclude):
    return signature(query.model_dump(mode='json',exclude=set(exclude)|{'as_of'}))
