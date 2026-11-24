from pathlib import Path
from uuid import uuid4
import hashlib
import os
from pypdf import PdfReader
from starlette.exceptions import HTTPException

class FileStorage:
    def __init__(self, root, max_bytes=100_000_000):
        self.root = Path(root).resolve()
        self.max_bytes = max_bytes

    def path(self, key):
        if not key or ":" in key or any(ord(c) < 32 for c in key) or Path(key).name != key or "/" in key or "\\" in key or key in (".", ".."):
            raise ValueError("Invalid storage key")
        p = self.root / key
        if p.is_symlink() or p.resolve().parent != self.root:
            raise ValueError("Invalid storage path")
        return p

    def stage(self, stream):
        self.root.mkdir(parents=True, exist_ok=True)
        key = uuid4().hex + ".part"
        path = self.path(key)
        digest = hashlib.sha256()
        size = 0
        try:
            with path.open("xb") as out:
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise HTTPException(413, "PDF vượt giới hạn dung lượng.")
                    digest.update(chunk)
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            try:
                with path.open("rb") as source:
                    if source.read(5) != b"%PDF-":
                        raise ValueError()
                    source.seek(0)
                    reader = PdfReader(source, strict=True)
                    if reader.is_encrypted:
                        raise HTTPException(422, "Không hỗ trợ PDF mã hóa.")
                    count = len(reader.pages)
                    if count < 1:
                        raise ValueError()
                    for page in reader.pages:
                        _ = page.mediabox
            except HTTPException:
                raise
            except Exception:
                raise HTTPException(422, "PDF rỗng, hỏng hoặc không đọc được.") from None
            return key, size, digest.hexdigest(), count
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def publish(self, key):
        final = uuid4().hex + ".pdf"
        self.path(key).rename(self.path(final))
        return final

    def remove(self, key):
        self.path(key).unlink(missing_ok=True)


def move_no_replace(source, target):
    """Never overwrite recovery evidence. Both paths must already be validated."""
    if os.name == "nt":
        # Windows rename fails when target exists, including an open destination.
        source.rename(target)
    else:
        # POSIX rename replaces targets; reserve an exclusive hard link instead.
        os.link(source, target, follow_symlinks=False)
        try:
            source.unlink()
        except OSError:
            target.unlink()
            raise
