"""Record runtime identity when actually used, never retrofit old sessions."""
import json
from sqlalchemy import select
from .audit import ReportAuditRow,transition,stamp
from ..calibration.models import CalibrationRunRow
from ..evaluation.models import EvaluationRecord

def capture_config(db,study,at):
    return transition(db,study.id,'configuration',{'config_version':study.config_version,
        'activity_mode':study.activity_mode,'condition':study.condition,
        'planned_duration_ms':study.planned_duration_ms,'support_policy_version':'2',
        'policy':{'cooldown_ms':60000,'prompt_ttl_ms':15000,'notes_delay_ms':180000}},at)

def capture_runtime(db,study,at,calibration_versions=None):
    from ..vision.service import runtime_identity
    identity=runtime_identity()
    if identity:
        identity["calibration_versions"]=calibration_versions or {"head":None,"gaze":None}
        # Keep completed runs separate from the runtime identity; completion
        # alone does not prove a baseline was used by every subsequent frame.
        transition(db,study.id,'model_context',identity,at)

def metadata(db,study):
    result={'activity_mode':study.activity_mode,'session_kind':'evaluation' if study.evaluation_id else 'self_study',
        'evaluation_id':study.evaluation_id,'condition':study.condition if study.evaluation_id else None,
        'turn':None,'document_code':None}
    if study.evaluation_id:
        e=db.get(EvaluationRecord,study.evaluation_id)
        if e and e.owner_id==study.owner_id:
            payload=json.loads(e.payload);order=['B','A'] if payload.get('order')=='B_FIRST' else ['A','B'];index=order.index(study.condition)
            result.update(turn=index+1,document_code=(payload.get('document_codes') or [None,None])[index])
    return result

def history(db,study,cutoff):
    contexts=[{'id':v.id,'kind':v.kind,'applied_at':stamp(v.at).isoformat(),
        'until':stamp(v.ended_at).isoformat() if v.ended_at and stamp(v.ended_at)<=cutoff else None,
        'values':v.payload} for v in db.scalars(select(ReportAuditRow).where(
            ReportAuditRow.session_id==study.id,ReportAuditRow.at<=cutoff,
            ReportAuditRow.kind.in_(['configuration','model_context'])).order_by(ReportAuditRow.at))]
    calibrations=[{'id':v.id,'branch':v.branch,'version':v.version,'status':v.status,
        'started_at':stamp(v.started_at).isoformat(),'completed_at':stamp(v.ended_at).isoformat()}
        for v in db.scalars(select(CalibrationRunRow).where(CalibrationRunRow.session_id==study.id,
            CalibrationRunRow.ended_at<=cutoff).order_by(CalibrationRunRow.ended_at))]
    return {'scope':'recorded_history_only','contexts':contexts,'calibrations':calibrations}
