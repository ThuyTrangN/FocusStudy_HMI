"""Admin listing, feedback inbox and CSV preview over existing bounded scopes."""
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from . import admin_service, admin_tokens, review_batch, selected_export
from .schemas import AdminFilters
from ...core.errors import AppError

def base_filters(query, as_of=None):
    values={key:getattr(query,key) for key in AdminFilters.model_fields}
    if as_of is not None:
        values['as_of']=as_of
    return AdminFilters(**values)

def sorted_rows(items, value, identity, descending):
    # Missing values stay last in either direction; IDs resolve all ties.
    known=[item for item in items if value(item) is not None]
    missing=[item for item in items if value(item) is None]
    return sorted(known,key=lambda item:(value(item),identity(item)),reverse=descending)+sorted(missing,key=identity,reverse=descending)

def page_info(total,page,limit):
    pages=(total+limit-1)//limit
    return dict(page=page,limit=limit,total_pages=pages,has_previous=page>1 and pages>0,has_next=page<pages)

def listing(db, query):
    base=base_filters(query)
    # Preserve the old cursor schema, fingerprint and query count for old clients.
    if query.page is None and query.sort_by is None and query.sort_order is None:
        return admin_service.listing(db,base,query.cursor,query.limit)
    fingerprint=admin_tokens.query_fingerprint(query,{'page','limit','cursor','snapshot_token'})
    token=admin_tokens.unpack(query.snapshot_token or query.cursor,'evaluations',fingerprint,query.as_of)
    if token:
        base.as_of=token['as_of']
    items,as_of,*_=admin_service.scope(db,base)
    field=query.sort_by or 'created_at'
    def value(item):
        v=getattr(item,field)
        return v.casefold() if field=='participant_code' else v
    items=sorted_rows(items,value,lambda item:str(item.id),query.sort_order=='desc')
    digest=admin_service.signature([item.model_dump(mode='json') for item in items])
    admin_tokens.check(token,digest)
    total=len(items)
    if query.page is not None:
        if token and token['extra']:
            raise AppError('INVALID_SNAPSHOT_TOKEN','Không dùng cursor của chế độ khác để nhảy trang.',422)
        offset=(query.page-1)*query.limit
        return dict(items=items[offset:offset+query.limit],next_cursor=None,as_of=as_of,total_evaluations=total,
            snapshot_token=admin_tokens.pack('evaluations',fingerprint,as_of,digest),**page_info(total,query.page,query.limit))
    if token:
        after=token['extra'].get('after')
        ids=[str(item.id) for item in items]
        if not isinstance(after,str) or after not in ids or set(token['extra'])!={'after'}:
            raise AppError('INVALID_SNAPSHOT_TOKEN','Mốc phân trang không hợp lệ.',422)
        items=items[ids.index(after)+1:]
    page=items[:query.limit]
    cursor=(admin_tokens.pack('evaluations',fingerprint,as_of,digest,{'after':str(page[-1].id)})
        if len(items)>query.limit else None)
    return dict(items=page,next_cursor=cursor,as_of=as_of,total_evaluations=total)

def _feedback(payload):
    # Only explicitly submitted feedback; no inferred scores or invented values.
    return {key:payload[key] for key in selected_export.FEEDBACK
            if key in payload and payload[key] is not None and payload[key]!='' and payload[key]!=[]}

def _timestamp(value):
    try:
        return admin_service.stamp(value) if value else None
    except (ValueError,TypeError):
        return None

def feedback_listing(db, query):
    fingerprint=admin_tokens.query_fingerprint(query,{'page','limit','snapshot_token'})
    token=admin_tokens.unpack(query.snapshot_token,'feedback',fingerprint,query.as_of)
    base=base_filters(query,token['as_of'] if token else None)
    items,as_of,*_=admin_service.scope(db,base)
    candidates=[]
    for evaluation in items:
        sources=[('session',str(s.id),s.condition,s.survey) for s in evaluation.sessions]
        sources.append(('final',str(evaluation.id),None,evaluation.final_survey))
        for kind,target,condition,survey in sources:
            payload=survey.payload or {}
            feedback=_feedback(payload)
            if not feedback or (query.kind and query.kind!=kind) or (query.condition and query.condition!=condition):
                continue
            if query.questionnaire_version and (query.questionnaire_scope!=kind or query.questionnaire_version!=survey.questionnaire_version):
                continue
            if query.participant_query and query.participant_query.strip().casefold() not in evaluation.participant_code.casefold():
                continue
            if query.q and query.q.strip().casefold() not in (evaluation.participant_code+' '+json.dumps(feedback,ensure_ascii=False)).casefold():
                continue
            candidates.append((evaluation,kind,target,condition,survey,feedback))
    current=review_batch.current_many(db,[(kind,target,survey.payload) for _,kind,target,_,survey,_ in candidates if survey.status=='available'])
    rows=[]
    for evaluation,kind,target,condition,survey,feedback in candidates:
        view=current.get((kind,target))
        review=view.model_dump(mode='json',exclude={'source_payload','kind','target_id'}) if view else None
        if query.viewed is not None and (review is None or review['viewed']!=query.viewed):
            continue
        if query.handled is not None and (review is None or review['handled']!=query.handled):
            continue
        rows.append(dict(kind=kind,target_id=target,evaluation_id=str(evaluation.id),participant_code=evaluation.participant_code,
            order=evaluation.order,protocol_version=evaluation.protocol_version,condition=condition,
            questionnaire_version=survey.questionnaire_version,survey_status=survey.status,
            submitted_at=survey.submitted_at,participant_feedback=feedback,can_review=view is not None,review=review))
    def value(row):
        if query.sort_by=='participant_code':
            return row['participant_code'].casefold()
        return _timestamp(row['review']['updated_at'] if row['review'] and query.sort_by=='updated_at' else
                          row['submitted_at'] if query.sort_by=='submitted_at' else None)
    rows=sorted_rows(rows,value,lambda row:(row['kind'],row['target_id']),query.sort_order=='desc')
    digest=admin_service.signature(rows)
    admin_tokens.check(token,digest)
    total=len(rows); offset=(query.page-1)*query.limit
    return dict(items=rows[offset:offset+query.limit],total_items=total,as_of=as_of,
        snapshot_token=admin_tokens.pack('feedback',fingerprint,as_of,digest),**page_info(total,query.page,query.limit))

def export_content(db, query):
    # Both preview and download call the same exporters, including CSV sanitizing.
    fingerprint=admin_service.signature(dict(filters=base_filters(query).model_dump(mode='json',exclude={'as_of'}),
        groups=sorted(query.groups) if query.groups is not None else None))
    token=admin_tokens.unpack(query.preview_token,'export',fingerprint,query.as_of)
    captured=datetime.now(timezone.utc)
    as_of=query.as_of or captured
    if token:
        as_of=token['as_of']
        try:
            if set(token['extra'])!={'captured_at'}:
                raise ValueError()
            captured=datetime.fromisoformat(token['extra']['captured_at'])
            if captured.tzinfo is None or captured>datetime.now(timezone.utc) or captured<as_of:
                raise ValueError()
        except (TypeError,ValueError):
            raise AppError('INVALID_SNAPSHOT_TOKEN','Mốc xem trước không hợp lệ.',422) from None
    base=base_filters(query,as_of)
    content=(admin_service.export_csv(db,base) if query.groups is None else
             selected_export.export_csv(db,base,query.groups,captured_at=captured))
    digest=hashlib.sha256(content).hexdigest()
    admin_tokens.check(token,digest,code='EXPORT_CHANGED')
    marker=admin_tokens.pack('export',fingerprint,as_of,digest,{'captured_at':captured.isoformat()})
    return content,as_of,captured,marker

def export_preview(db, query):
    content,as_of,captured,marker=export_content(db,query)
    parsed=list(csv.reader(io.StringIO(content.decode('utf-8-sig'))))
    columns,rows=parsed[0],parsed[1:]
    offset=(query.page-1)*query.limit
    return dict(columns=columns,rows=rows[offset:offset+query.limit],total_rows=len(rows),as_of=as_of,
        captured_at=captured,groups=[g for g in selected_export.GROUPS if g in query.groups] if query.groups is not None else None,
        preview_token=marker,**page_info(len(rows),query.page,query.limit))
