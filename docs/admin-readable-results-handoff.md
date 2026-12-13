# Readable survey results and Excel (Google Forms style)

The admin export screen now defaults to readable results instead of a JSON table:
Tổng hợp (frequency charts), Theo câu hỏi, Từng phản hồi (individual answers and
a readable response table). Numeric distributions use current valid responses,
separated by questionnaire version and A/B condition. No revision double-counting,
no pooled interpretation across versions. Charts cover the four core post-session
questions and ten SUS questions. Optional feedback is translated in individual
records and the feedback worksheet; free text is not turned into numeric scores.

The workbook opens on Tổng quan kết quả: response counts, A/B means with valid
denominators and within-evaluation paired B-minus-A differences, SUS descriptive
statistics by version, missing surveys and pending feedback. No causal claims;
null answers are never converted to zero and versions are never pooled.
Cần bổ sung lists all evaluation completeness checks when surveys are selected.
Hướng dẫn is last, without an irrelevant auto-filter.

The user can download Excel with worksheets Buổi đánh giá, Phiên học,
Khảo sát sau phiên, Khảo sát SUS, Góp ý và xử lý, Tổng hợp câu hỏi, Biểu đồ.
Only selected data groups are included. Each current survey/attempt is one row,
each question is a separate Vietnamese column. Duplicate participant codes are
not merged; system IDs remain available for disambiguation. Excel preserves
numbers and native UTC dates, freezes headers, wraps text and enables filters.
Participant strings are explicitly written as text, never Excel formulas.
Feedback includes its session condition where applicable. No private PDF or
camera media, emails, credentials or role-grant behavior added.

Missing/helpfulness-null/invalid/unsupported are distinct. Unsupported data is
excluded from charts and marked as not interpreted in response tables. SUS
0–100 is computed on the backend using the existing helper, not a focus score.
Metric 'phản hồi hợp lệ' includes each post-session survey and SUS separately;
it does not claim to count unique people. Responses without submission are
identified explicitly. On-screen dates are Vietnamese time; Excel headers say UTC.

New admin-only APIs:
- GET /api/v1/admin/evaluations/results
- GET /api/v1/admin/evaluations/export.xlsx

Same AdminFilters, repeated groups and preview_token semantics as CSV. These new
routes default groups to sessions/surveys/feedback when omitted. Legacy CSV and
raw preview keep their original defaults and contracts. Static routes are before
the UUID detail route. The readable dataset is built from the same guarded CSV
snapshot. Reuse its preview_token for XLSX; 409 if selected data changed, 422 if
filters/groups mismatch. It is not a Google Forms/Sheets integration, and no
information is sent to Google. No migration. Added openpyxl==3.1.5 to requirements.

The FE still creates the raw preview token, then loads readable results with that
token before enabling downloads. Filter/group changes invalidate both views;
request abort/generation checks and permission loss behavior are retained.
The raw CSV table remains in a collapsed technical section. CSV download remains
available; Excel is the primary readable download. Existing scope caps remain.
All returned tables are bounded by the existing admin scope; client-side paging
is for display, not a limit on the exported workbook.

Files: backend evaluation/human_results.py, admin_queries.py, admin_router.py;
frontend AdminExport.jsx, AdminReadableResults.jsx, admin-results.css; tests
evaluation/test_human_results.py and image07.admin.js. Other dirty workspace work
was preserved. Original databases were not migrated; tests used isolated fixtures.

To use on an existing preview, restart
only its backend after installing backend/requirements.txt. The usual persistent
demo admin remains ui.admin.demo@example.test in the pinned UI preview database.

Verified results:
- 356 backend tests passed, 1 skipped; after final date/condition formatting, all
  6 focused readable-results tests passed again.
- 22 frontend unit tests passed; Vite build passed with existing bundle/Lucide warnings.
- 9/9 admin browser tests passed in one final run, including actual XLSX download
  and reading workbook sheets with openpyxl, charts, individual records, mobile,
  CSV regression, role loss and stale preview errors.
- Screenshots: data/ui-v7-image07/screenshots/09-readable-summary.png and
  10-readable-mobile.png. Checked desktop and mobile layout (no horizontal overflow).
- Canonical preview 8001/8083 restarted using .venv-vision/Scripts/python.exe;
  openpyxl installed into that venv. Do not invoke its base _python311 executable
  directly: it does not use the venv's SQLAlchemy/vision dependencies.
- Fixed demo admin login, results API and XLSX download verified through port8083
  (HTTP200). Same pinned DB and user/demo accounts preserved, no migration required.
