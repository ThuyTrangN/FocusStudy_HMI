"""Read-only, evidence-based breakdown of unobserved active time."""
from datetime import timedelta
from sqlalchemy import select
from ..calibration.models import SignalSummaryRow
from ..sessions.models import CameraIntervalModel
from .calculations import utc, union, intersect, duration

def subtract(ranges, removed):
    result=union(ranges)
    for c,d in union(removed):
        result=[piece for a,b in result for piece in ((a,min(b,c)),(max(a,d),b)) if piece[0]<piece[1]]
    return union(result)

def observation_details(db, session, cutoff, active, observed):
    unknown=subtract(active,observed)
    candidates={}
    previous=None
    for row in db.scalars(select(SignalSummaryRow).where(SignalSummaryRow.session_id==session.id,
                     SignalSummaryRow.bucket_start<=cutoff).order_by(SignalSummaryRow.bucket_start)):
        for offset,head,gaze,cut in row.samples_json:
            at=utc(row.bucket_start)+timedelta(milliseconds=offset)
            if at>cutoff:continue
            if previous and not cut and timedelta(0)<at-previous[0]<=timedelta(seconds=2):
                a,h,g=previous
                if h is not None and g is not None:
                    codes={h,g}
                    reason=next((key for key,values in [
                        ('calibrating',{'calibrating'}),('uncalibrated',{'uncalibrated'}),
                        ('no_face',{'no_face','multiple_faces'}),
                        ('model_error',{'model_error','model_unavailable'})] if codes&values),'unusable_signal')
                    candidates.setdefault(reason,[]).append((a,at))
            previous=(at,head,gaze)
    # Only an explicit off message establishes an off interval. Disconnects and
    # absence of frames are deliberately left unknown.
    cameras=list(db.scalars(select(CameraIntervalModel).where(CameraIntervalModel.session_id==session.id).order_by(CameraIntervalModel.started_at)))
    for index,row in enumerate(cameras):
        if row.ended_at and row.end_reason=='off':
            a=utc(row.ended_at);b=min(cutoff,utc(cameras[index+1].started_at)) if index+1<len(cameras) else cutoff
            if a<b:candidates.setdefault('camera_off',[]).append((a,b))
    remaining=unknown;items=[]
    for reason in ['camera_off','calibrating','uncalibrated','no_face','model_error','unusable_signal']:
        spans=intersect(remaining,candidates.get(reason,[]));value=duration(spans)
        if value:items.append({'reason':reason,'duration_ms':value});remaining=subtract(remaining,spans)
    items.append({'reason':'unknown','duration_ms':duration(remaining)})
    return {'scope':'unobserved_active_time','exclusive':True,'items':items,
            'unknown_ms':duration(unknown),'visibility_recorded':False}
