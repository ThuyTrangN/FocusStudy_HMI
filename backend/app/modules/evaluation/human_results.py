"""Readable survey results and Excel exports from the exact guarded CSV snapshot."""
from collections import Counter, defaultdict
import csv
from datetime import datetime
from io import BytesIO, StringIO
import json
from . import admin_views
from .calculations import sus_score
from .questionnaires import CATALOG

STATUS={'not_started':'Chưa bắt đầu','in_progress':'Đang thực hiện','incomplete':'Thiếu dữ liệu',
        'awaiting_final':'Chờ khảo sát cuối buổi','complete':'Hoàn thành', 'ready':'Chờ bắt đầu',
        'running':'Đang học','paused':'Tạm dừng','break':'Đang nghỉ','completed':'Hoàn tất','cancelled':'Đã hủy',
        'not_submitted':'Chưa nộp','available':'Đã có câu trả lời','unsupported_version':'Chưa hỗ trợ phiên bản','invalid_payload':'Dữ liệu cần kiểm tra'}
BASE=[('participant','Mã người tham gia'),('order','Thứ tự lượt'),('version','Phiên bản khảo sát'),('state','Trạng thái'),('submitted','Nộp lần đầu (UTC)')]

def text(value):
    if value is None: return 'Chưa trả lời'
    if isinstance(value,list): return '; '.join(map(str,value)) or 'Chưa trả lời'
    if isinstance(value,dict): return json.dumps(value,ensure_ascii=False)
    return value

def translated(key,value):
    options=dict(CATALOG.get(key,[])) if isinstance(CATALOG.get(key),list) else {}
    if value is None: return 'Chưa trả lời'
    if isinstance(value,list): return '; '.join(options.get(v,str(v)) for v in value)
    return options.get(value,text(value)) if isinstance(value,(str,int)) else text(value)

def table(key,title,columns,rows):
    return dict(key=key,title=title,columns=[dict(key=k,label=label) for k,label in columns],rows=rows)

def known(survey,kind):
    return survey.get('status')=='available' and survey.get('questionnaire_version') in CATALOG['session_versions' if kind=='session' else 'final_versions']

def build(db,query):
    content,as_of,captured,token=admin_views.export_content(db,query)
    records=list(csv.DictReader(StringIO(content.decode('utf-8-sig'))))
    groups=query.groups
    condition_by_id={}
    if 'feedback' in groups:
        from sqlalchemy import select
        from ..sessions.models import StudySessionModel
        ids=[f['target_id'] for item in records for f in json.loads(item.get('participant_feedback_json','[]')) if f['kind']=='session']
        if ids: condition_by_id=dict(db.execute(select(StudySessionModel.id,StudySessionModel.condition).where(StudySessionModel.id.in_(ids))).all())
    overview=[];sessions=[];answers=[];finals=[];feedback=[];buckets=defaultdict(list)
    missing=0; unsupported=0
    session_questions=CATALOG['session_questions']
    for item in records:
        context=dict(participant=item['participant_code'],order='A rồi B' if item['order']=='A_FIRST' else 'B rồi A',evaluation_id=item['evaluation_id'])
        overview.append({**context,'state':STATUS.get(item['status'],item['status']),'protocol':item['protocol_version'],'created':item['created_at_utc']})
        for s in json.loads(item.get('sessions_json','[]')):
            sessions.append({**context,'condition':s['condition'],'session_id':s['session_id'], 'state':STATUS.get(s['status'],s['status']),
                'active':round(s['active_ms']/60000,2) if s['active_ms'] is not None else 'Chưa có dữ liệu',
                'paused':round(s['paused_ms']/60000,2) if s['paused_ms'] is not None else 'Chưa có dữ liệu',
                'break':round(s['break_ms']/60000,2) if s['break_ms'] is not None else 'Chưa có dữ liệu',
                'planned':round(s['planned_duration_ms']/60000,2),'started':s['started_at'] or 'Chưa bắt đầu','ended':s['ended_at'] or 'Chưa kết thúc'})
        sources=[('session',s) for s in json.loads(item.get('current_session_surveys_json','[]'))]
        if 'surveys' in groups:
            sources.append(('final',json.loads(item['current_final_survey_json'])))
        for kind,s in sources:
            valid=known(s,kind);version=s.get('questionnaire_version')
            row={**context,'version':version or 'Chưa có','state':STATUS.get(s['status'],s['status']),
                 'submitted':s.get('submitted_at') or 'Chưa nộp','condition':s.get('condition'), 'session_id':s.get('session_id')}
            if kind=='session':
                for key,_ in session_questions:
                    value=(s.get('answers') or {}).get(key)
                    row[key]=('Chưa đủ trải nghiệm' if key=='helpfulness' and value is None else text(value)) if valid else ('Chưa trả lời' if s['status']=='not_submitted' else 'Chưa diễn giải')
                answers.append(row)
            else:
                values=s.get('sus_answers') or []
                for n in range(10): row['sus_'+str(n+1)]=text(values[n] if len(values)>n else None) if valid else ('Chưa trả lời' if s['status']=='not_submitted' else 'Chưa diễn giải')
                row['sus_score']=sus_score(version,values)['score'] if valid else None
                if row['sus_score'] is None: row['sus_score']='Chưa tính được'
                finals.append(row)
            if valid: buckets[(kind,version,s.get('condition') if kind=='session' else None)].append(s)
            elif s['status']=='not_submitted': missing+=1
            else: unsupported+=1
        reviews={(r['kind'],r['target_id']):r.get('admin_review') for r in json.loads(item.get('admin_feedback_reviews_json','[]'))}
        for f in json.loads(item.get('participant_feedback_json','[]')):
            values=f.get('participant_feedback') or {}; review=reviews.get((f['kind'],f['target_id'])) or {}
            row={**context,'condition':condition_by_id.get(f['target_id'],'Cuối buổi' if f['kind']=='final' else 'Chưa có'), 'kind':'Sau phiên' if f['kind']=='session' else 'Cuối buổi (SUS)', 'version':f['questionnaire_version'] or 'Chưa có',
                'state':STATUS.get(f['status'],f['status']),'target_id':f['target_id'], 'note':review.get('internal_note') or '',
                'viewed':'Đã xem' if review.get('viewed') else 'Chưa đánh dấu', 'handled':'Đã xử lý' if review.get('handled') else 'Chưa đánh dấu'}
            for key in ('difficulty_steps','actual_experience','expected_experience','prompt_exposure','prompt_timeliness','prompt_clarity','comments','improvement_priority'):
                row[key]=translated(key,values.get(key)) if f['status']=='available' else ('Chưa trả lời' if f['status']=='not_submitted' else 'Chưa diễn giải')
            feedback.append(row)
    tables=[table('overview','Buổi đánh giá',[('participant','Mã người tham gia'),('order','Thứ tự lượt'),('state','Trạng thái'),('protocol','Phiên bản quy trình'),('created','Ngày tạo (UTC)'),('evaluation_id','Mã buổi hệ thống')],overview)]
    if 'sessions' in groups:
        tables.append(table('sessions','Phiên học',[('participant','Mã người tham gia'),('condition','Lượt'),('state','Trạng thái'),('active','Học thực tế (phút)'),('paused','Tạm dừng (phút)'),('break','Nghỉ (phút)'),('planned','Dự kiến (phút)'),('started','Bắt đầu (UTC)'),('ended','Kết thúc (UTC)'),('session_id','Mã phiên hệ thống')],sessions))
    if 'surveys' in groups:
        tables.append(table('session_surveys','Khảo sát sau phiên',BASE[:2]+[('condition','Lượt')]+BASE[2:]+session_questions+[('session_id','Mã phiên hệ thống')],answers))
        tables.append(table('sus','Khảo sát SUS',BASE+[(f'sus_{n+1}',f'{n+1}. {label}') for n,label in enumerate(CATALOG['sus_questions'])]+[('sus_score','Điểm SUS (0–100)'),('evaluation_id','Mã buổi hệ thống')],finals))
    if 'feedback' in groups:
        fields=[(key,CATALOG.get('feedback_labels',{}).get(key,'Nhận xét' if key=='comments' else key)) for key in ('difficulty_steps','actual_experience','expected_experience','prompt_exposure','prompt_timeliness','prompt_clarity','comments','improvement_priority')]
        tables.append(table('feedback','Góp ý và xử lý',[('participant','Mã người tham gia'),('kind','Loại khảo sát'),('condition','Lượt'),('version','Phiên bản khảo sát'),('state','Trạng thái')]+fields+[('note','Ghi chú quản trị'),('viewed','Đã xem'),('handled','Đã xử lý'),('target_id','Mã nguồn khảo sát')],feedback))
    summaries=[]
    for (kind,version,condition),submitted in sorted(buckets.items(),key=lambda entry:(0 if entry[0][0]=='session' else 1,entry[0][1],entry[0][2] or '')):
        questions=[]
        labels=session_questions if kind=='session' else [(f'sus_{n+1}',f'{n+1}. {label}') for n,label in enumerate(CATALOG['sus_questions'])]
        for index,(key,label) in enumerate(labels):
            values=[(s.get('answers') or {}).get(key) if kind=='session' else (s.get('sus_answers') or [None]*10)[index] for s in submitted]
            counts=Counter(str(value) for value in values if type(value) is int and 1<=value<=5)
            absent=sum(v is None for v in values)
            questions.append(dict(key=key,label=label,count=len(submitted),choices=[dict(label=str(n),count=counts[str(n)]) for n in range(1,6)],
                missing=absent,missing_label='Chưa đủ trải nghiệm' if key=='helpfulness' else 'Chưa trả lời'))
        summaries.append(dict(kind=kind,version=version,condition=condition,responses=len(submitted),questions=questions))
    return dict(total_evaluations=len(records),total_responses=sum(v['responses'] for v in summaries),missing_surveys=missing,
        unsupported_surveys=unsupported,as_of=as_of,captured_at=captured,preview_token=token,groups=groups,tables=tables,summaries=summaries)

def excel(data):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb=Workbook();info=wb.active;info.title='Hướng dẫn'
    for row in [ ['FocusStudy — Kết quả đánh giá'],['Số buổi',data['total_evaluations']],['Số phản hồi hợp lệ',data['total_responses']],
        ['Thời điểm chụp dữ liệu (UTC)',str(data['captured_at'])],['Quy tắc','Mỗi dòng là một buổi/phiên/khảo sát hiện tại; không đếm revision như phản hồi mới.'],
        ['Thang điểm','Câu khảo sát 1–5 là đáp án gốc; SUS 0–100 là điểm khả dụng, không phải điểm tập trung.'],
        ['Dữ liệu thiếu','Chưa trả lời, chưa đủ trải nghiệm và chưa diễn giải được giữ riêng, không thay bằng 0.'],
        ['Phạm vi','Chỉ nhóm đã chọn; không chứa PDF cá nhân hoặc ảnh/video camera.'],['Múi giờ','Các cột thời gian trong tệp dùng UTC.'] ]:
        info.append(row)
    for source in data['tables']:
        sheet=wb.create_sheet(source['title'][:31]);sheet.append([c['label'] for c in source['columns']])
        for row in source['rows']:
            values=[]
            for col in source['columns']:
                value=row.get(col['key'],'')
                if col['key'] in ('submitted','created','started','ended') and isinstance(value,str):
                    try: value=datetime.fromisoformat(value.replace('Z','+00:00')).replace(tzinfo=None)
                    except ValueError: pass
                values.append(value)
            sheet.append(values)
    stats=wb.create_sheet('Tổng hợp câu hỏi');stats.append(['Loại khảo sát','Lượt','Phiên bản','Câu hỏi','Phản hồi','Điểm 1','Điểm 2','Điểm 3','Điểm 4','Điểm 5','Thiếu / chưa đủ trải nghiệm'])
    for group in data['summaries']:
        for q in group['questions']:stats.append(['Sau phiên' if group['kind']=='session' else 'SUS',group['condition'] or 'Cuối buổi',group['version'],q['label'],q['count']]+[c['count'] for c in q['choices']]+[q['missing']])
    if data['summaries']:
        from openpyxl.chart import BarChart, Reference
        from openpyxl.chart.label import DataLabelList
        charts=wb.create_sheet('Biểu đồ')
        for n,values in enumerate(list(stats.values)[1:]):
            chart=BarChart();chart.type='col';chart.style=10;chart.title=f"{values[1]} · {values[2]}: {values[3]}"
            chart.y_axis.title='Số phản hồi';chart.x_axis.title='Đáp án (1–5)';chart.legend=None
            chart.add_data(Reference(stats,min_col=6,max_col=10,min_row=n+2,max_row=n+2),from_rows=True)
            chart.set_categories(Reference(stats,min_col=6,max_col=10,min_row=1,max_row=1))
            chart.dataLabels=DataLabelList();chart.dataLabels.showVal=True
            chart.width=22;chart.height=10;charts.add_chart(chart,f'A{n*21+1}')
    for sheet in wb:
        sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
        for cell in sheet[1]: cell.fill=PatternFill('solid',fgColor='086B60');cell.font=Font(color='FFFFFF',bold=True)
        for row in sheet:
            for cell in row:
                if isinstance(cell.value,str): cell.data_type='s' # Never execute participant text as Excel formula.
                cell.alignment=Alignment(vertical='top',wrap_text=True)
                if isinstance(cell.value,datetime): cell.number_format='dd/mm/yyyy hh:mm:ss'
        for n in range(1,sheet.max_column+1):sheet.column_dimensions[get_column_letter(n)].width=42 if n>4 else 25
        sheet.row_dimensions[1].height=58
    # The workbook must open on actual results, not on instructions.
    from .excel_overview import create
    create(wb, data)
    info.auto_filter.ref = None
    info.freeze_panes = None
    info.merge_cells('A1:B1')
    info.column_dimensions['A'].width = 32
    info.column_dimensions['B'].width = 100
    info.row_dimensions[1].height = 32
    for row in range(2, info.max_row + 1): info.row_dimensions[row].height = 45
    wb.move_sheet(info, offset=len(wb.worksheets)-1-wb.worksheets.index(info))
    wb.active = 0
    out=BytesIO();wb.save(out);return out.getvalue()
