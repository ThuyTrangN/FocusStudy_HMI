"""Bounded bulk lookup of current-source reviews; never return stale revisions."""
import hashlib
import json
from sqlalchemy import select, func, tuple_
from . import reviews

def current_many(db, entries):
    result={}
    for kind in ('session','final'):
        selected={str(target):payload for k,target,payload in entries if k==kind}
        _,revision_model,review_model,key=reviews.mappings(kind)
        ids=list(selected)
        for start in range(0,len(ids),400):
            chunk=ids[start:start+400]
            revision_column=getattr(revision_model,key)
            versions=dict(db.execute(select(revision_column,func.max(revision_model.revision)).where(
                revision_column.in_(chunk)).group_by(revision_column)).all())
            sources={target:(versions.get(target,0),hashlib.sha256(json.dumps(selected[target],sort_keys=True,
                ensure_ascii=False,separators=(',',':')).encode()).hexdigest()) for target in chunk}
            review_column=getattr(review_model,key)
            rows=db.scalars(select(review_model).where(tuple_(review_column,review_model.source_revision,review_model.source_hash).in_(
                [(target,*sources[target]) for target in chunk])))
            rows_by_id={getattr(row,key):row for row in rows}
            for target in chunk:
                revision,digest=sources[target]
                result[kind,target]=reviews.view(kind,target,selected[target],revision,digest,rows_by_id.get(target))
    return result
