from io import BytesIO
import json
import sqlite3
import pytest
from openpyxl import load_workbook
from backend.tests.evaluation.test_versioned_surveys import ctx, V1, V2, FINAL
from backend.tests.evaluation.test_admin import admin, complete

def test_readable_answers_and_real_excel(ctx):
    eid,sid=complete(ctx);admin(ctx);api=ctx['api']
    r=api('GET','/admin/evaluations/results').json()
    assert r['total_evaluations']==1 and r['total_responses']==3
    assert len(r['summaries'])==3
    a=next(g for g in r['summaries'] if g['kind']=='session' and g['condition']=='A')
    helpful=next(q for q in a['questions'] if q['key']=='helpfulness')
    assert helpful['missing']==1 and sum(c['count'] for c in helpful['choices'])==0
    sus=next(t for t in r['tables'] if t['key']=='sus')
    assert sus['rows'][0]['sus_score']==100
    assert len([c for c in sus['columns'] if c['key'].startswith('sus_')])==11
    assert not any(c['label'].endswith('_json') for t in r['tables'] for c in t['columns'])
    x=api('GET','/admin/evaluations/export.xlsx?preview_token='+r['preview_token'])
    assert x.headers['content-type'].startswith('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    wb=load_workbook(BytesIO(x.content))
    assert set(wb.sheetnames)=={'Hướng dẫn','Buổi đánh giá','Phiên học','Khảo sát sau phiên','Khảo sát SUS','Góp ý và xử lý','Tổng hợp 1 dòng','Tổng hợp câu hỏi','Biểu đồ','Tổng quan kết quả','Cần bổ sung'}
    assert wb['Tổng hợp 1 dòng'].max_row==2
    wide_headers=[cell.value for cell in wb['Tổng hợp 1 dòng'][1]]
    assert '[Điều kiện A] Bạn cảm thấy phiền đến mức nào?' in wide_headers
    assert '[Cuối buổi] Điểm SUS (0–100)' in wide_headers
    assert 'Ngày tạo (giờ VN)' in wide_headers
    assert wb.active.title=='Tổng quan kết quả'
    assert wb.worksheets[-1].title=='Hướng dẫn'
    assert wb['Tổng quan kết quả']['A6'].value==1
    assert wb['Tổng quan kết quả']['D6'].value==1
    assert wb['Tổng quan kết quả']['E6'].value==1
    assert wb['Tổng quan kết quả']['F6'].value==1
    assert wb['Tổng quan kết quả'].auto_filter.ref is None
    assert wb['Khảo sát sau phiên'].freeze_panes=='A2'
    assert wb['Khảo sát sau phiên'].max_row==3
    assert 'Chưa đủ trải nghiệm' in [cell.value for row in wb['Khảo sát sau phiên'] for cell in row]
    assert wb['Khảo sát SUS'].cell(2,wb['Khảo sát SUS'].max_column-1).value==100

def test_selection_and_snapshot_invalidation(ctx):
    eid,sid=complete(ctx);admin(ctx);api=ctx['api']
    r=api('GET','/admin/evaluations/results?groups=surveys').json()
    assert {t['key'] for t in r['tables']}=={'overview','session_surveys','sus'}
    api('GET','/admin/evaluations/export.xlsx?groups=sessions&preview_token='+r['preview_token'],status=422)
    ctx['login']('owner',False)
    api('PUT',f'/sessions/{sid}/survey',dict(V2,answers=dict(V2['answers'],annoyance=5)))
    ctx['login']('admin',False)
    api('GET','/admin/evaluations/export.xlsx?groups=surveys&preview_token='+r['preview_token'],status=409)

def test_unknown_version_separate_from_missing_no_low_scores(ctx):
    eid,sid=complete(ctx);ctx['evaluation']()
    with sqlite3.connect(ctx['path']) as db:
        db.execute('UPDATE session_surveys SET payload=? WHERE session_id=?',(json.dumps(dict(V1,questionnaire_version='future-v99')),sid))
    admin(ctx)
    r=ctx['api']('GET','/admin/evaluations/results').json()
    assert r['unsupported_surveys']==1 and r['missing_surveys']==1
    assert r['total_responses']==2
    assert all(g['version']!='future-v99' for g in r['summaries'])
    row=next(row for t in r['tables'] if t['key']=='session_surveys' for row in t['rows'] if row['session_id']==sid)
    assert row['annoyance']=='Chưa diễn giải'

def test_text_never_becomes_excel_formula(ctx):
    eid,sid=complete(ctx);api=ctx['api'];attack='=HYPERLINK("https://example.test")'
    api('PUT',f'/sessions/{sid}/survey',dict(V2,actual_experience=attack))
    admin(ctx)
    result=api('GET','/admin/evaluations/export.xlsx?groups=feedback')
    wb=load_workbook(BytesIO(result.content))
    cells=[cell for row in wb['Góp ý và xử lý'] for cell in row if cell.value==attack]
    assert cells and all(cell.data_type=='s' for cell in cells)

@pytest.mark.parametrize('path',['/admin/evaluations/results','/admin/evaluations/export.xlsx'])
def test_permissions_empty_validation(ctx,path):
    ctx['api']('GET',path,status=403)
    ctx['c'].cookies.clear();ctx['api']('GET',path,status=401)
    admin(ctx)
    response=ctx['api']('GET',path+'?participant_code=MISSING')
    assert response.headers['cache-control']=='private, no-store'
    if path.endswith('results'):
        assert response.json()['total_responses']==0 and response.json()['total_evaluations']==0
    else:
        assert load_workbook(BytesIO(response.content))['Khảo sát SUS'].max_row==1
    ctx['api']('GET',path+'?groups=bad',status=422)

def test_dashboard_pair_denominators_and_missing_are_explicit(ctx):
    from backend.app.modules.evaluation.excel_overview import analysis
    eid,sid=complete(ctx);ctx['evaluation']();admin(ctx)
    data=ctx['api']('GET','/admin/evaluations/results').json()
    result=analysis(data)
    annoyance=next(r for r in result['comparisons'] if r['key']=='annoyance')
    assert annoyance['a_n']==annoyance['b_n']==annoyance['pair_n']==1
    assert annoyance['pair_difference']==0
    helpful=next(r for r in result['comparisons'] if r['key']=='helpfulness')
    assert helpful['a_n']==helpful['b_n']==helpful['pair_n']==0
    assert helpful['a_mean'] is None and helpful['pair_difference'] is None
    assert helpful['a_unknown']==helpful['b_unknown']==1
    assert result['sus'][0]['mean']==100 and result['sus'][0]['n']==1
    assert any('Khảo sát A' in row['note'] and 'Khảo sát B' in row['note'] for row in result['checks'])

def test_dashboard_no_cross_version_pairing(ctx):
    from backend.app.modules.evaluation.excel_overview import analysis
    eid,sid=complete(ctx)
    ctx['api']('PUT',f'/sessions/{sid}/survey',V1)
    admin(ctx)
    result=analysis(ctx['api']('GET','/admin/evaluations/results').json())
    assert all(row['pair_n']==0 for row in result['comparisons'])
    assert 'khác phiên bản' in result['checks'][0]['note']

def test_dashboard_numeric_ab_difference_and_single_group_selection(ctx):
    from backend.app.modules.evaluation.excel_overview import analysis
    eid,sid=complete(ctx)
    ctx['api']('PUT',f'/sessions/{sid}/survey',dict(V2,answers=dict(V2['answers'],annoyance=5)))
    admin(ctx)
    result=analysis(ctx['api']('GET','/admin/evaluations/results?groups=surveys').json())
    difference=next(row for row in result['comparisons'] if row['key']=='annoyance')
    assert difference['pair_difference']==-4
    assert result['pending']==[]
    wb=load_workbook(BytesIO(ctx['api']('GET','/admin/evaluations/export.xlsx?groups=sessions').content))
    assert wb.active.title=='Tổng quan kết quả'
    assert 'Chưa chọn nhóm Khảo sát' in wb.active['A7'].value
    assert 'Cần bổ sung' not in wb.sheetnames



def test_wide_sheet_does_not_silently_choose_duplicate_attempts(ctx):
    from copy import deepcopy
    from backend.app.modules.evaluation.human_results import excel
    eid,sid=complete(ctx);admin(ctx)
    data=ctx['api']('GET','/admin/evaluations/results').json()
    sessions=next(t for t in data['tables'] if t['key']=='sessions')
    duplicate=deepcopy(sessions['rows'][0]);duplicate['session_id']='another-attempt'
    duplicate['active']=999
    sessions['rows'].append(duplicate)
    wb=load_workbook(BytesIO(excel(data)))
    assert wb['Tổng hợp 1 dòng'].max_row==2
    assert wb['Phiên học'].max_row==4
    assert any('Nhiều bản ghi (2)' in str(c.value) for row in wb['Tổng hợp 1 dòng'] for c in row)


def test_excel_uses_actual_vietnam_local_time(ctx):
    from backend.app.modules.evaluation.human_results import excel
    from datetime import datetime
    complete(ctx);admin(ctx)
    data=ctx['api']('GET','/admin/evaluations/results').json()
    next(t for t in data['tables'] if t['key']=='overview')['rows'][0]['created']='2026-12-15T00:30:00+00:00'
    wb=load_workbook(BytesIO(excel(data)))
    assert wb['Tổng hợp 1 dòng'].cell(2,5).value==datetime(2026,12,15,7,30)
    assert wb['Buổi đánh giá'].cell(2,5).value==datetime(2026,12,15,7,30)
