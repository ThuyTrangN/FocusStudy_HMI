from sqlalchemy import select,func
from .models import DocumentRecord

class Repository:
    def __init__(self, session):
        self.session = session

    def owned(self, user_id, document_id):
        return self.session.scalar(select(DocumentRecord).where(DocumentRecord.id == str(document_id), DocumentRecord.owner_id == str(user_id)))

    def duplicate(self, user_id, digest):
        return self.session.scalar(select(DocumentRecord).where(DocumentRecord.owner_id == str(user_id), DocumentRecord.sha256 == digest))

    def list(self, user_id, offset, limit, query):
        stmt = select(DocumentRecord).where(DocumentRecord.owner_id == str(user_id))
        if query:
            stmt = stmt.where(DocumentRecord.filename.contains(query, autoescape=True))
        return list(self.session.scalars(stmt.order_by(DocumentRecord.created_at.desc(), DocumentRecord.id.desc()).offset(offset).limit(limit)))

    def add(self, record):
        self.session.add(record)
        self.session.flush()

    def delete(self, record):
        self.session.delete(record)
        self.session.flush()


    def count(self,user_id,query):
        stmt=select(func.count()).select_from(DocumentRecord).where(DocumentRecord.owner_id==str(user_id))
        if query:stmt=stmt.where(DocumentRecord.filename.contains(query,autoescape=True))
        return self.session.scalar(stmt)
