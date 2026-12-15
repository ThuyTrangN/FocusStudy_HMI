"""Audit data for Reports/CSV. All queries share the owned report transaction."""
from datetime import datetime
from sqlalchemy import select
from .audit import ReportAuditRow, stamp
from .calculations import intersect, duration
from ..support.models import PromptRow,FeedbackRow,RatingRow

def support_history(db,session,cutoff,active):
    rows=list(db.scalars(select(ReportAuditRow).where(ReportAuditRow.session_id==session.id,ReportAuditRow.at<=cutoff).order_by(ReportAuditRow.at,ReportAuditRow.id)))
    decisions=[];delays=[];all_ranges=[];by_reason={}
    for row in rows:
        if row.kind=='support_decision':
            decisions.append({'id':row.id,'at':stamp(row.at).isoformat(),**row.payload})
        elif row.kind.startswith('delay_'):
            start=stamp(row.at);end=min([cutoff]+[stamp(v) for v in (row.until,row.ended_at) if v])
            spans=intersect([(start,max(start,end))],active)
            all_ranges.extend(spans);by_reason.setdefault(row.payload['reason'],[]).extend(spans)
            delays.append({'id':row.id,**row.payload,'started_at':start.isoformat(),
                'planned_until':stamp(row.until).isoformat() if row.until else None,
                'ended_at':stamp(row.ended_at).isoformat() if row.ended_at and stamp(row.ended_at)<=cutoff else None,
                'counted_until':end.isoformat(),'active_ms':duration(spans)})
    prompts=[]
    for p,f,r in db.execute(select(PromptRow,FeedbackRow,RatingRow).outerjoin(FeedbackRow,FeedbackRow.prompt_id==PromptRow.id).outerjoin(RatingRow,RatingRow.prompt_id==PromptRow.id).where(PromptRow.session_id==session.id)):
        if stamp(datetime.fromisoformat(p.eligible_at))>cutoff:continue
        def visible(value):return value if value and stamp(datetime.fromisoformat(value))<=cutoff else None
        prompts.append({'prompt_id':p.id,'policy_version':p.policy_version,'reason':p.reason,'status':p.status,
            'eligible_at':p.eligible_at,
            'sent_at':visible(p.sent_at),'shown_at':visible(p.shown_at),
            'feedback_id':f.id if f and visible(f.created_at) else None,
            'feedback':f.choice if f and visible(f.created_at) else None,
            'feedback_at':visible(f.created_at) if f else None,
            'rating_id':r.id if r and visible(r.created_at) else None,
            'helpful':r.helpful if r and visible(r.created_at) else None})
    return {'scope':'recorded_transitions_only','total_active_ms':duration(all_ranges) if delays or any(v.kind=='configuration' for v in rows) else None,
        'by_reason':[{'reason':k,'active_ms':duration(v)} for k,v in by_reason.items()],
        'decisions':decisions,'delays':delays,'links':prompts}
