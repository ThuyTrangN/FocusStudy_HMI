"""Learner-friendly Excel (.xlsx) export for a single study session report."""
from datetime import datetime, timedelta, timezone
import io
from .export import safe

VN_TZ = timezone(timedelta(hours=7))

STATUS_LABELS = {
    "ready": "Chưa bắt đầu",
    "running": "Đang học",
    "paused": "Tạm dừng",
    "break": "Đang nghỉ",
    "completed": "Hoàn tất",
    "cancelled": "Đã hủy",
}

END_REASON_LABELS = {
    "tab_away": "Rời trang học ít nhất 30 giây khi không dùng camera",
    "time_limit": "Hết thời gian dự kiến",
    "user_finish": "Bạn đã kết thúc phiên học",
    "user_cancel": "Bạn đã hủy phiên học",
}

ACTIVITY_MODE_LABELS = {
    "reading": "Đọc tài liệu",
    "exercise": "Làm bài tập",
    "watching": "Xem bài học",
}

OBSERVATION_LABELS = {
    "head_down": "Đầu cúi xuống",
    "head_turned": "Đầu quay sang bên",
    "looking_down": "Hướng nhìn xuống",
    "gaze_away": "Hướng nhìn lệch",
    "no_face": "Không nhận diện thấy khuôn mặt",
}

REASON_LABELS = {
    "tab_away": "Rời trang học ít nhất 30 giây khi không dùng camera",
    "gaze_away": "Hướng nhìn lệch khỏi vùng học",
    "looking_down": "Hướng nhìn xuống",
    "head_down": "Đầu cúi xuống",
    "head_turn": "Đầu quay sang bên",
    "head_turned": "Đầu quay sang bên",
    "no_face": "Không thấy khuôn mặt trong khung hình",
    "verified_behavior_event": "Ghi nhận dấu hiệu cần nhắc học",
    "taking_notes": "Bạn đang ghi chép",
    "snooze": "Bạn chọn nhắc lại sau",
}

FEEDBACK_LABELS = {
    "return_to_study": "Quay lại học",
    "taking_notes": "Đang ghi chép",
    "studying_elsewhere": "Học ngoài trang web",
    "snooze": "Nhắc sau",
    "take_break": "Nghỉ một chút",
}

PROMPT_STATUS_LABELS = {
    "pending": "Chờ hiển thị",
    "shown": "Đã hiển thị",
    "answered": "Đã phản hồi",
    "expired": "Hết thời gian phản hồi",
    "cancelled": "Đã hủy",
}


def _parse_dt(value):
    if value is None:
        return None
    if isinstance(value, str):
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        dt = value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(VN_TZ)


def _format_dt(value, fallback="Chưa có"):
    dt = _parse_dt(value)
    return dt.strftime("%d/%m/%Y %H:%M:%S") if dt else fallback


def _format_duration(ms):
    if ms is None or ms < 0:
        return "Chưa có dữ liệu"
    if 0 < ms < 1000:
        return "dưới 1 giây"
    seconds = int(ms // 1000)
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    rest = seconds % 60
    parts = []
    if hours:
        parts.append(f"{hours} giờ")
    if minutes:
        parts.append(f"{minutes} phút")
    if rest or not parts:
        parts.append(f"{rest} giây")
    return " ".join(parts)


def _format_percent(value):
    if value is None:
        return "Chưa có dữ liệu"
    return f"{value * 100:.1f}%"


def _prompt_rows(report, timeline):
    links = (report.support_history or {}).get("links") or []
    if links:
        rows = []
        for item in sorted(links, key=lambda x: x.get("shown_at") or x.get("sent_at") or x.get("eligible_at") or ""):
            shown_or_sent = item.get("shown_at") or item.get("sent_at") or item.get("eligible_at")
            if not shown_or_sent:
                continue
            feedback_code = item.get("feedback")
            status_code = item.get("status")
            if feedback_code:
                status_label = "Đã phản hồi"
            elif status_code in PROMPT_STATUS_LABELS:
                status_label = PROMPT_STATUS_LABELS[status_code]
            elif item.get("shown_at"):
                status_label = "Đã hiển thị"
            else:
                status_label = "Đã gửi"
            helpful = item.get("helpful")
            rating_label = "Hữu ích" if helpful is True else ("Chưa hữu ích" if helpful is False else "Chưa đánh giá")
            rows.append({
                "at": _format_dt(shown_or_sent),
                "reason": REASON_LABELS.get(item.get("reason"), "Cần tập trung lại"),
                "status": status_label,
                "feedback": FEEDBACK_LABELS.get(feedback_code, "Chưa phản hồi") if feedback_code else "Chưa phản hồi",
                "feedback_at": _format_dt(item.get("feedback_at"), "—"),
                "rating": rating_label,
            })
        return rows

    # Fallback: build deduplicated prompt rows from timeline events if support_history.links is empty.
    merged = []
    for event in timeline:
        if event.type in ("support_prompt_sent", "support_prompt_shown"):
            reason_code = (event.quality or {}).get("reason") if isinstance(event.quality, dict) else None
            existing = next(
                (p for p in merged if p["id"] == str(event.id) or (abs((event.start - p["_start"]).total_seconds()) <= 2 and p["reason_code"] == reason_code)),
                None,
            )
            if existing:
                if event.type == "support_prompt_shown":
                    existing["status"] = "Đã hiển thị"
                continue
            merged.append({
                "id": str(event.id),
                "_start": event.start,
                "reason_code": reason_code,
                "at": _format_dt(event.start),
                "reason": REASON_LABELS.get(reason_code, "Cần tập trung lại"),
                "status": "Đã hiển thị" if event.type == "support_prompt_shown" else "Đã gửi",
                "feedback": "Chưa phản hồi",
                "feedback_at": "—",
                "rating": "Chưa đánh giá",
            })
        elif event.type.startswith("support_feedback_"):
            choice = event.type[len("support_feedback_"):]
            target = next(
                (p for p in reversed(merged) if p["feedback"] == "Chưa phản hồi" and 0 <= (event.start - p["_start"]).total_seconds() <= 300),
                None,
            )
            if target:
                target["status"] = "Đã phản hồi"
                target["feedback"] = FEEDBACK_LABELS.get(choice, "Đã phản hồi")
                target["feedback_at"] = _format_dt(event.start)
    return merged


def _autofit_columns(sheet, min_width=14, max_width=52):
    from openpyxl.cell.cell import MergedCell
    from openpyxl.utils import get_column_letter

    widths = {}
    for row in sheet.iter_rows():
        for cell in row:
            if isinstance(cell, MergedCell) or cell.value is None:
                continue
            text = str(cell.value)
            longest = max((len(line) for line in text.splitlines()), default=0)
            widths[cell.column] = max(widths.get(cell.column, 0), longest)
    for col_idx, length in widths.items():
        sheet.column_dimensions[get_column_letter(col_idx)].width = max(min_width, min(max_width, length + 5))


def encode_xlsx(report, timeline) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = Workbook()

    brand_fill = PatternFill("solid", fgColor="086B60")
    section_fill = PatternFill("solid", fgColor="DDF0E6")
    header_fill = PatternFill("solid", fgColor="EEF6F2")
    zebra_fill = PatternFill("solid", fgColor="F8FBFA")
    thin_side = Side(style="thin", color="D5E2DC")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    title_font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    section_font = Font(name="Calibri", size=11, bold=True, color="123F38")
    header_font = Font(name="Calibri", size=10, bold=True, color="123F38")
    label_font = Font(name="Calibri", size=10, bold=True, color="203A33")
    body_font = Font(name="Calibri", size=10, color="1F2933")
    note_font = Font(name="Calibri", size=9, italic=True, color="4B635B")

    def set_text(sheet, row, col, value, font=body_font, fill=None, align="left", bordered=True):
        cell = sheet.cell(row, col)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            cell.value = value
        else:
            cell.value = safe(value) if value is not None else ""
            cell.data_type = "s"
        cell.font = font
        if fill:
            cell.fill = fill
        cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
        if bordered:
            cell.border = cell_border
        return cell

    # ---- Sheet 1: Tổng quan phiên ----
    overview = wb.active
    overview.title = "Tổng quan phiên"
    overview.sheet_view.showGridLines = True

    overview.merge_cells("A1:C1")
    set_text(overview, 1, 1, "FOCUSSTUDY — BÁO CÁO PHIÊN HỌC", font=title_font, fill=brand_fill, bordered=False)
    overview.row_dimensions[1].height = 28

    overview.merge_cells("A2:C2")
    set_text(
        overview, 2, 1,
        f"Cập nhật đến {_format_dt(report.as_of)} (Giờ Việt Nam, UTC+7)",
        font=note_font, bordered=False,
    )
    overview.row_dimensions[2].height = 20

    row = 4

    def add_section(title):
        nonlocal row
        overview.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        set_text(overview, row, 1, title, font=section_font, fill=section_fill)
        overview.row_dimensions[row].height = 24
        row += 1

    def add_kv(label, value):
        nonlocal row
        set_text(overview, row, 1, label, font=label_font, fill=zebra_fill)
        overview.merge_cells(start_row=row, start_column=2, end_row=row, end_column=3)
        set_text(overview, row, 2, value, font=body_font)
        overview.cell(row, 3).border = cell_border
        overview.row_dimensions[row].height = 22
        row += 1

    # 1. Thông tin phiên học
    add_section("1. THÔNG TIN PHIÊN HỌC")
    add_kv("Mục tiêu học", report.goal or "Phiên học")
    add_kv("Trạng thái", STATUS_LABELS.get(report.status, report.status))
    add_kv("Nguyên nhân kết thúc", END_REASON_LABELS.get(report.end_reason, "Chưa có thông tin"))
    if report.metadata and report.metadata.get("activity_mode"):
        add_kv("Chế độ học", ACTIVITY_MODE_LABELS.get(report.metadata["activity_mode"], "Phiên học"))
    add_kv("Thời điểm bắt đầu", _format_dt(report.started_at, "Chưa bắt đầu"))
    add_kv("Thời điểm kết thúc", _format_dt(report.ended_at, "Chưa kết thúc"))
    docs = ", ".join(doc.filename for doc in report.linked_documents) if report.linked_documents else "Không có"
    add_kv("Tài liệu liên kết", docs)
    row += 1

    # 2. Thời gian học tập
    add_section("2. THỜI GIAN HỌC TẬP")
    summary = report.summary or {}
    add_kv("Học thực tế", _format_duration(summary.get("active_ms")))
    add_kv("Tạm dừng", _format_duration(summary.get("paused_ms")))
    add_kv("Nghỉ giải lao", _format_duration(summary.get("break_ms")))
    add_kv("Hiệu chỉnh camera", _format_duration(summary.get("calibration_ms")))
    add_kv("Tổng thời gian đã trôi qua", _format_duration(summary.get("elapsed_ms")))
    if report.camera is not None:
        if report.camera.used is True:
            cam_text = f"Đã sử dụng ({_format_duration(report.camera.total_on_ms)})"
        elif report.camera.used is False:
            cam_text = "Không sử dụng camera"
        else:
            cam_text = "Chưa có thông tin"
        add_kv("Camera trong phiên", cam_text)
    row += 1

    # 3. Quan sát & Dấu hiệu
    add_section("3. QUAN SÁT & DẤU HIỆU TRONG LÚC HỌC")
    cov_ok = (report.availability or {}).get("coverage") == "available"
    events_ok = (report.availability or {}).get("events") == "available"
    add_kv("Có dữ liệu từ camera (khi học)", _format_duration(summary.get("observed_ms")) if cov_ok else "Chưa có dữ liệu")
    add_kv("Chưa có dữ liệu từ camera (khi học)", _format_duration(summary.get("unknown_ms")) if cov_ok else "Chưa có dữ liệu")
    add_kv(
        "Tổng thời gian có dấu hiệu",
        _format_duration((report.quality or {}).get("any_event_ms")) if events_ok else "Chưa có dữ liệu",
    )
    if events_ok and report.event_totals:
        for col_idx, heading in enumerate(["Dấu hiệu", "Số lần", "Thời gian khi học"], 1):
            set_text(overview, row, col_idx, heading, font=header_font, fill=header_fill, align="center" if col_idx == 2 else "left")
        overview.row_dimensions[row].height = 22
        row += 1
        for item in report.event_totals:
            set_text(overview, row, 1, OBSERVATION_LABELS.get(item.get("type"), "Dấu hiệu khác"))
            set_text(overview, row, 2, item.get("count", 0), align="center")
            set_text(overview, row, 3, _format_duration(item.get("duration_ms")))
            overview.row_dimensions[row].height = 21
            row += 1
    row += 1

    # 4. Tóm tắt lời nhắc & phản hồi
    add_section("4. TÓM TẮT LỜI NHẮC & PHẢN HỒI")
    support_ok = (report.availability or {}).get("support") == "available"
    pstats = report.prompt_stats or {}
    rstats = report.rating_stats or {}
    if support_ok:
        shown = pstats.get("shown", 0)
        answered = pstats.get("answered", 0)
        add_kv("Lời nhắc đã hiển thị", shown)
        add_kv("Lời nhắc bạn đã phản hồi", answered)
        add_kv("Tỷ lệ phản hồi", _format_percent(report.response_rate) if shown else "Chưa có lời nhắc hiển thị")
        rated = rstats.get("rated", 0)
        helpful = rstats.get("helpful", 0)
        add_kv("Đánh giá hữu ích", f"{helpful} / {rated} ({_format_percent(rstats.get('helpful_ratio'))})" if rated else "Chưa có đánh giá")
    else:
        add_kv("Dữ liệu lời nhắc", "Chưa khả dụng cho phiên này")

    _autofit_columns(overview, min_width=18, max_width=54)
    overview.column_dimensions["A"].width = max(overview.column_dimensions["A"].width, 32)
    overview.column_dimensions["B"].width = max(overview.column_dimensions["B"].width, 22)
    overview.column_dimensions["C"].width = max(overview.column_dimensions["C"].width, 24)

    # ---- Sheet 2: Nhắc học & Phản hồi ----
    prompts_sheet = wb.create_sheet("Nhắc học & Phản hồi")
    prompts_sheet.sheet_view.showGridLines = True

    prompts_sheet.merge_cells("A1:G1")
    set_text(prompts_sheet, 1, 1, "NHẮC HỌC & PHẢN HỒI TRONG PHIÊN", font=title_font, fill=brand_fill, bordered=False)
    prompts_sheet.row_dimensions[1].height = 28

    prompts_sheet.merge_cells("A2:G2")
    set_text(
        prompts_sheet, 2, 1,
        "Mỗi lời nhắc được gộp thành 1 dòng cùng lý do, phản hồi và đánh giá của bạn (Giờ Việt Nam, UTC+7).",
        font=note_font, bordered=False,
    )
    prompts_sheet.row_dimensions[2].height = 20

    headers = ["STT", "Thời điểm", "Lý do nhắc", "Trạng thái", "Phản hồi của bạn", "Thời điểm phản hồi", "Đánh giá hữu ích"]
    for col_idx, heading in enumerate(headers, 1):
        set_text(prompts_sheet, 3, col_idx, heading, font=header_font, fill=section_fill, align="center" if col_idx == 1 else "left")
    prompts_sheet.row_dimensions[3].height = 24

    prompt_rows = _prompt_rows(report, timeline)
    if prompt_rows:
        for idx, item in enumerate(prompt_rows, 1):
            r = 3 + idx
            fill = zebra_fill if idx % 2 == 0 else None
            set_text(prompts_sheet, r, 1, idx, fill=fill, align="center")
            set_text(prompts_sheet, r, 2, item["at"], fill=fill)
            set_text(prompts_sheet, r, 3, item["reason"], fill=fill)
            set_text(prompts_sheet, r, 4, item["status"], fill=fill)
            set_text(prompts_sheet, r, 5, item["feedback"], fill=fill)
            set_text(prompts_sheet, r, 6, item["feedback_at"], fill=fill)
            set_text(prompts_sheet, r, 7, item["rating"], fill=fill)
            prompts_sheet.row_dimensions[r].height = 22
        prompts_sheet.auto_filter.ref = f"A3:G{3 + len(prompt_rows)}"
    else:
        prompts_sheet.merge_cells("A4:G4")
        set_text(prompts_sheet, 4, 1, "Không có lời nhắc nào trong phiên học này.", font=note_font)
        prompts_sheet.row_dimensions[4].height = 24

    prompts_sheet.freeze_panes = "A4"
    _autofit_columns(prompts_sheet, min_width=14, max_width=44)
    prompts_sheet.column_dimensions["A"].width = 8

    wb.active = 0
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
