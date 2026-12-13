"""First-sheet decision support: descriptive results, completeness and review work."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean, median
from .questionnaires import CATALOG

QUESTIONS=CATALOG['session_questions']
EMPTY={'','Chưa trả lời','Chưa diễn giải','Không có lựa chọn'}

def numbers(rows,key):
    return [r[key] for r in rows if type(r.get(key)) in (int,float)]

def analysis(data):
    tables={t['key']:t['rows'] for t in data['tables']}
    overview=tables.get('overview',[])
    responses=[r for r in tables.get('session_surveys',[]) if r['state']=='Đã có câu trả lời']
    finals=[r for r in tables.get('sus',[]) if type(r.get('sus_score')) in (int,float)]
    comparisons=[]
    for version in sorted({r['version'] for r in responses}):
        rows=[r for r in responses if r['version']==version]
        by_eval=defaultdict(lambda:defaultdict(list))
        for r in rows: by_eval[r['evaluation_id']][r['condition']].append(r)
        for key,label in QUESTIONS:
            a=numbers([r for r in rows if r['condition']=='A'],key)
            b=numbers([r for r in rows if r['condition']=='B'],key)
            paired=[]
            for parts in by_eval.values():
                if len(parts['A'])==len(parts['B'])==1:
                    av,bv=parts['A'][0].get(key),parts['B'][0].get(key)
                    if type(av) in (int,float) and type(bv) in (int,float):paired.append(bv-av)
            comparisons.append(dict(version=version,key=key,label=label,a_n=len(a),a_mean=mean(a) if a else None,
                b_n=len(b),b_mean=mean(b) if b else None,pair_n=len(paired),pair_difference=mean(paired) if paired else None,
                a_unknown=sum(r['condition']=='A' and type(r.get(key)) not in (int,float) for r in rows),
                b_unknown=sum(r['condition']=='B' and type(r.get(key)) not in (int,float) for r in rows)))
    sus=[]
    for version in sorted({r['version'] for r in finals}):
        scores=[r['sus_score'] for r in finals if r['version']==version]
        sus.append(dict(version=version,n=len(scores),mean=mean(scores),median=median(scores),minimum=min(scores),maximum=max(scores)))
    checks=[]
    if 'surveys' in data['groups']:
        for e in overview:
            own=[r for r in responses if r['evaluation_id']==e['evaluation_id']]
            a=sum(r['condition']=='A' for r in own);b=sum(r['condition']=='B' for r in own)
            final=any(r['evaluation_id']==e['evaluation_id'] for r in finals)
            missing=[]
            if not a:missing.append('Khảo sát A')
            if not b:missing.append('Khảo sát B')
            if not final:missing.append('SUS hợp lệ')
            if a>1 or b>1:missing.append('Nhiều lượt cùng điều kiện: cần đối chiếu')
            versions={r['version'] for r in own}
            if len(versions)>1:missing.append('A/B khác phiên bản: không ghép so sánh')
            checks.append(dict(participant=e['participant'],evaluation_id=e['evaluation_id'],a=a,b=b,sus=final,
                note='; '.join(missing) if missing else 'Đủ khảo sát A + B + SUS'))
    pending=[]
    for r in tables.get('feedback',[]):
        fields=('difficulty_steps','actual_experience','expected_experience','prompt_exposure','prompt_timeliness','prompt_clarity','comments','improvement_priority')
        filled=[(k,r.get(k)) for k in fields if r.get(k) is not None and str(r.get(k)) not in EMPTY]
        if filled and r.get('handled')!='Đã xử lý':pending.append({**r,'filled':filled})
    return dict(statuses=dict(Counter(e['state'] for e in overview)),comparisons=comparisons,sus=sus,checks=checks,
        a_count=sum(r['condition']=='A' for r in responses),b_count=sum(r['condition']=='B' for r in responses),sus_count=len(finals),pending=pending)

def create(wb,data):
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.chart import BarChart,Reference
    from openpyxl.utils import get_column_letter
    report=analysis(data)
    sheet=wb.create_sheet('Tổng quan kết quả',0)
    sheet.sheet_view.showGridLines=False
    for col,width in [('A',44),('B',20),('C',20),('D',20),('E',20),('F',20),('G',20),('H',24)]:sheet.column_dimensions[col].width=width
    def band(row,title):
        sheet.merge_cells(start_row=row,start_column=1,end_row=row,end_column=8)
        cell=sheet.cell(row,1,title);cell.fill=PatternFill('solid',fgColor='086B60');cell.font=Font(color='FFFFFF',bold=True,size=12)
        sheet.row_dimensions[row].height=28
    def line(row,value):
        sheet.merge_cells(start_row=row,start_column=1,end_row=row,end_column=8)
        sheet.cell(row,1,value);sheet.row_dimensions[row].height=32
    def header(row,values):
        for n,value in enumerate(values,1):
            c=sheet.cell(row,n,value);c.fill=PatternFill('solid',fgColor='DDF0E6');c.font=Font(bold=True,color='123F38')
        sheet.row_dimensions[row].height=38
    band(1,'FOCUSSTUDY — TỔNG QUAN KẾT QUẢ')
    captured=data['captured_at']
    if isinstance(captured,str):captured=datetime.fromisoformat(captured.replace('Z','+00:00'))
    line(2,'Chụp dữ liệu: '+captured.astimezone(timezone(timedelta(hours=7))).strftime('%d/%m/%Y %H:%M')+' (giờ Việt Nam). Các bảng dưới chỉ dùng phạm vi và nhóm dữ liệu đã chọn.')
    band(4,'1. ĐÃ THU ĐƯỢC BAO NHIÊU DỮ LIỆU?')
    header(5,['Số buổi','Hoàn thành','Chưa hoàn thành','Khảo sát A hợp lệ','Khảo sát B hợp lệ','SUS hợp lệ','Chưa nộp (đã có nguồn)','Cần kiểm tra phiên bản'])
    complete=report['statuses'].get('Hoàn thành',0)
    for n,value in enumerate([data['total_evaluations'],complete,data['total_evaluations']-complete,
            report['a_count'],report['b_count'],report['sus_count'],data['missing_surveys'],data['unsupported_surveys']],1):
        sheet.cell(6,n,value).font=Font(size=22,bold=True,color='086B60')
    sheet.row_dimensions[6].height=38
    line(7,'Số buổi không phải số người duy nhất. Các lượt A, B và SUS là phản hồi riêng. '+('Chưa chọn nhóm Khảo sát: không có số liệu để so sánh.' if 'surveys' not in data['groups'] else 'Đối chiếu bảng “Cần bổ sung” để biết cụ thể buổi nào còn thiếu.'))
    band(9,'2. KẾT QUẢ KHẢO SÁT A/B — SO SÁNH MÔ TẢ, THANG 1–5')
    line(10,'Mức phiền: điểm thấp hơn = ít phiền hơn. Hữu ích / kiểm soát: điểm cao hơn = nhiều hơn. “Tập trung” là tự đánh giá, không phải phép đo khách quan.')
    header(11,['Câu hỏi / phiên bản','A: số đáp án số','A: trung bình','B: số đáp án số','B: trung bình','Cặp A/B hợp lệ','B − A trong cặp','Chưa đủ / thiếu A | B'])
    row=12;chart_blocks=[]
    for version in sorted({r['version'] for r in report['comparisons']}):
        start=row
        for c in [r for r in report['comparisons'] if r['version']==version]:
            values=[c['label']+'\n'+version,c['a_n'],c['a_mean'] if c['a_mean'] is not None else 'Chưa có',c['b_n'],
                c['b_mean'] if c['b_mean'] is not None else 'Chưa có',c['pair_n'],c['pair_difference'] if c['pair_difference'] is not None else 'Chưa có cặp',f"{c['a_unknown']} | {c['b_unknown']}"]
            for n,value in enumerate(values,1):sheet.cell(row,n,value)
            sheet.row_dimensions[row].height=58;row+=1
        chart_blocks.append((version,start,row-1))
    if row==12:line(row,'Chưa có dữ liệu khảo sát hợp lệ để so sánh A/B.');row+=1
    line(row,'Trung bình chỉ tính đáp án số; không đổi “chưa đủ trải nghiệm” thành 0. Cặp = cùng buổi, cùng phiên bản, duy nhất một khảo sát A và một B có đáp án số.');row+=1
    line(row,'B − A là chênh lệch mô tả trong các cặp hợp lệ, không chứng minh B tốt hơn A hoặc hiệu quả nhân quả. Cỡ mẫu nhỏ phải xem từng phản hồi.');row+=2
    band(row,'3. ĐIỂM SUS VỀ KHẢ NĂNG SỬ DỤNG — 0 ĐẾN 100');row+=1
    header(row,['Phiên bản SUS','Số bản hợp lệ','Trung bình','Trung vị','Thấp nhất','Cao nhất']);row+=1
    for s in report['sus']:
        for n,value in enumerate([s['version'],s['n'],s['mean'],s['median'],s['minimum'],s['maximum']],1):sheet.cell(row,n,value)
        row+=1
    if not report['sus']:line(row,'Chưa có khảo sát SUS hợp lệ trong nhóm dữ liệu đã chọn.');row+=1
    line(row,'SUS phản ánh khả năng sử dụng của hệ thống; không phải phần trăm hài lòng, điểm tập trung hoặc thước đo hiệu quả AI. Không gộp khác phiên bản.');row+=2
    band(row,'4. BUỔI NÀO CÒN THIẾU DỮ LIỆU?');row+=1
    header(row,['Mã người tham gia','Mã buổi (đầu ID)','Khảo sát A hợp lệ','Khảo sát B hợp lệ','SUS hợp lệ','Cần bổ sung / kiểm tra']);row+=1
    needs=[c for c in report['checks'] if c['note']!='Đủ khảo sát A + B + SUS']
    for c in needs[:15]:
        for n,value in enumerate([c['participant'],c['evaluation_id'][:8],c['a'],c['b'],'Có' if c['sus'] else 'Chưa có',c['note']],1):sheet.cell(row,n,value)
        sheet.merge_cells(start_row=row,start_column=6,end_row=row,end_column=8);sheet.row_dimensions[row].height=38;row+=1
    if not needs:line(row,'Không có buổi thiếu khảo sát trong dữ liệu đã chọn.' if 'surveys' in data['groups'] else 'Chưa chọn nhóm Khảo sát; chưa thể xác định buổi thiếu.');row+=1
    elif len(needs)>15:line(row,f'Hiển thị 15/{len(needs)} buổi cần kiểm tra; danh sách đầy đủ ở trang “Cần bổ sung”.');row+=1
    row+=1;band(row,f'5. GÓP Ý CHƯA XỬ LÝ: {len(report["pending"])} NGUỒN');row+=1
    header(row,['Người tham gia','Lượt / loại','Phiên bản','Nội dung cần xem']);row+=1
    for item in report['pending'][:8]:
        value=' | '.join(f"{CATALOG.get('feedback_labels',{}).get(k,'Nhận xét' if k=='comments' else k)}: {v}" for k,v in item['filled'])
        sheet.cell(row,1,item['participant']);sheet.cell(row,2,item.get('condition') or item['kind']);sheet.cell(row,3,item['version'])
        sheet.merge_cells(start_row=row,start_column=4,end_row=row,end_column=8);sheet.cell(row,4,value[:500]+('…' if len(value)>500 else ''));sheet.row_dimensions[row].height=72;row+=1
    if not report['pending']:line(row,'Không có góp ý chưa xử lý trong nhóm đã chọn.' if 'feedback' in data['groups'] else 'Chưa chọn nhóm Góp ý; chưa có dữ liệu để đánh giá việc xử lý.');row+=1
    line(row,'Góp ý hiển thị tối đa 8 nguồn đầu tiên, không tự xếp mức nghiêm trọng. Nội dung đầy đủ và ghi chú quản trị nằm ở “Góp ý và xử lý”.');row+=2
    for version,start,end in chart_blocks:
        band(row,'BIỂU ĐỒ ĐIỂM TRUNG BÌNH A/B — '+version);row+=1
        chart=BarChart();chart.type='bar';chart.title='Điểm trung bình từng câu hỏi';chart.x_axis.title='Điểm (1–5)';chart.x_axis.scaling.min=0;chart.x_axis.scaling.max=5
        chart.add_data(Reference(sheet,min_col=3,max_col=3,min_row=start,max_row=end),titles_from_data=False)
        chart.add_data(Reference(sheet,min_col=5,max_col=5,min_row=start,max_row=end),titles_from_data=False)
        from openpyxl.chart.series import SeriesLabel
        chart.series[0].tx=SeriesLabel(v='Lượt A');chart.series[1].tx=SeriesLabel(v='Lượt B')
        chart.set_categories(Reference(sheet,min_col=1,min_row=start,max_row=end));chart.width=32;chart.height=12
        sheet.add_chart(chart,f'A{row}');row+=25
    if report['checks']:
        checks=wb.create_sheet('Cần bổ sung');checks.append(['Mã người tham gia','Mã buổi hệ thống','Số khảo sát A hợp lệ','Số khảo sát B hợp lệ','SUS hợp lệ','Tình trạng dữ liệu'])
        for c in report['checks']:checks.append([c['participant'],c['evaluation_id'],c['a'],c['b'],'Có' if c['sus'] else 'Chưa có',c['note']])
        checks.freeze_panes='A2'
        checks.auto_filter.ref=checks.dimensions
        for col,width in [('A',24),('B',40),('C',24),('D',24),('E',20),('F',80)]:checks.column_dimensions[col].width=width
        for cells in checks:
            for cell in cells:
                if isinstance(cell.value,str):cell.data_type='s'
                cell.alignment=Alignment(vertical='top',wrap_text=True)
                if cell.row==1:
                    cell.font=Font(bold=True,color='FFFFFF')
                    cell.fill=PatternFill('solid',fgColor='086B60')
            checks.row_dimensions[cells[0].row].height=42
    for cells in sheet:
        for c in cells:
            if isinstance(c.value,str):c.data_type='s'
            c.alignment=Alignment(vertical='center',wrap_text=True)
            if isinstance(c.value,float):c.number_format='0.00'
    sheet.freeze_panes='B12';sheet.sheet_properties.pageSetUpPr.fitToPage=True
    sheet.page_setup.orientation='landscape';sheet.page_setup.paperSize=sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth=1;sheet.page_setup.fitToHeight=0
    sheet.print_options.horizontalCentered=True;sheet.print_area=f'A1:H{row}'
    wb.active=0
    return report
