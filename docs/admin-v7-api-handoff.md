# Backend for admin screens (image 07), 13 December 2026

Additive APIs; no migration, no change to user routes, PDF access, survey payloads,
consent, SUS, or existing review PATCH semantics. Admin authorization is checked on
every request; GETs have private/no-store. Existing scope limits stay 1,000
evaluations / 5,000 sessions and 100,000 intervals for session exports. Limits are
applied before computed status/inbox text filters; narrow base date/metadata filters
if the underlying scope is too large. No silent truncation. Counts are evaluations,
not unique people. Preview and inbox use existing shared SQLite read snapshots.

## Overview/list

`GET /api/v1/admin/evaluations`

All AdminFilters remain supported. Optional additions:
- `page` >=1 switches to arbitrary numbered pages, `limit` 1..100 (default20).
- `sort_by`: created_at / participant_code / status / order / protocol_version.
- `sort_order`: asc / desc. Defaults remain created_at ascending, ID tie-breaker.
  Participant codes sort case-insensitively. No participant sequence is fabricated.
- `snapshot_token`: reuse the initial numbered response token on subsequent jumps.

Numbered response retains items, next_cursor(null), as_of, total_evaluations and
adds page, limit, total_pages, has_previous, has_next, snapshot_token. Empty scope
has total_pages=0; out-of-range pages return empty items and actual totals.
Do not combine page/cursor. snapshot_token requires page. If no page or explicit
sorting is supplied, the old cursor path, schema, fingerprint and query count are
unchanged. Explicit sorting also supports cursor mode; keep its sorting/filter
parameters on every request. Do not mix tokens from the two cursor protocols.

## Feedback inbox

`GET /api/v1/admin/feedback`

One row per CURRENT survey with nonempty supported feedback fields. Not one row
per comment or revision. Includes final v1 comments, v2 text/choices/exposure/ratings;
null/missing/empty feedback is not manufactured. No-feedback surveys remain
accessible through evaluation detail. Recognized fields come from selected export.

Filters: existing AdminFilters plus kind=session/final, condition=A/B (session
rows only), q (literal case-insensitive substring of participant code/feedback),
participant_query (substring of participant code), viewed, handled. Existing
participant_code is still exact. questionnaire_scope+questionnaire_version must
be paired; unlike overview this also restricts actual inbox rows to that kind/version.
created_from/to/as_of refer to EVALUATION creation, not feedback edit time.

page default1, limit default20/max100; sort_by=submitted_at/participant_code/updated_at,
sort_order defaultdesc. Missing timestamps sort last, kind/target ID breaks ties.
submitted_at remains FIRST submission, not last edit. updated_at is admin review time.
snapshot_token optional; changes to the filtered current feedback/reviews return409.

Response: items, page, limit, total_items, total_pages, as_of, has_previous/next,
snapshot_token. Item: kind, target_id, evaluation_id, participant_code, order,
protocol_version, condition, questionnaire_version, survey_status,
participant_feedback, submitted_at, can_review, review.
review has source_token/source_revision, internal_note, viewed, handled, updated_by,
updated_at; does not duplicate full participant answers in the list.

Send source_token unchanged to existing PATCH endpoints:
- session: /admin/sessions/{target_id}/survey/review
- final: /admin/evaluations/{target_id}/survey/review

Existing per-source revision/hash semantics remain: editing ANY survey answer
resets current handling for its new source. Old source token yields409 SURVEY_CHANGED.
GET never marks viewed. Viewed and handled are independent. Existing partial PATCH
preserves omitted fields; admin edits on the same source remain per-field last-write-wins,
not a new multi-admin optimistic-lock protocol. Unsupported/invalid surveys with
recognized feedback are listed read-only with can_review=false and review=null;
they are excluded from viewed/handled filters. No unknown-version interpretation.
Foreign-owner session links are excluded, as in existing admin scope.

Current reviews are loaded in bounded bulk queries, not queries per row. Current
revision/hash are matched; stale handling snapshots never become current flags.
Selected-feedback CSV uses the same bulk reader with its existing output format.

## Export preview and download

`GET /api/v1/admin/evaluations/export-preview`

Same AdminFilters and repeated groups=sessions/surveys/feedback as CSV. Omit groups
for the existing 18-column legacy format. Same validation: no empty/unknown/duplicate
groups. Columns follow canonical group order, regardless of query order.
page default1, limit default10/max100, preview_token optional for subsequent pages.

Returns columns:string[], rows:string[][], total_rows, page, limit, total_pages,
has_previous/next, as_of, captured_at, groups, preview_token. These are the actual
CSV cell values, including safe formula prefixes and JSON cells, parsed with a real
CSV reader. Use columns to label cells; parse a *_json cell only for an auxiliary
display. Do not flatten/summarize it and present that as the exact exported data.
No-result preview returns real headers and no rows. Pagination samples the complete
bounded export; it does not limit the eventual CSV to the preview page.

Download with the SAME filters/groups and:
`GET /api/v1/admin/evaluations/export.csv?...&preview_token=<token>`.
The same exporter and fixed as_of/captured_at build both preview and download,
including duration calculations for running sessions. If selected export contents
changed, return409 EXPORT_CHANGED; FE must refresh preview. Without token, the old
live export behavior is preserved. UTF-8 BOM, quoting and formula protection remain.
Changing group order is harmless; changing groups/filter invalidates the token.

## Consistency and errors

Snapshot/preview tokens carry a kind, filter fingerprint, as_of, content digest and
cursor/capture metadata. They are consistency markers, NOT credentials or persisted
snapshots. Access still requires admin. Invalid/mismatched tokens:422
INVALID_SNAPSHOT_TOKEN. Relevant list/inbox content changes:409 ADMIN_DATA_CHANGED.
Old cursor errors and behavior remain unchanged. Delete/edit/role changes are
checked on the next request; FE should clear stale data on401/403 and refresh from
page1 on409. Refresh after changing filters/sort/page size rather than reusing tokens.
Cutoff excludes newly created evaluations; it does not reconstruct historical answers.
Numbered reads without a token are live and may move after edits/deletions.

## Integration and scope

No frontend files changed. No running services restarted, no original/demo database
migrated or edited for this task. Other uncommitted Auth/FE work was preserved.
No new tables or Alembic revision. Existing CSV/default cursor output stays compatible.
No email/auth tokens/passwords, private PDF content/storage paths, or camera media
are added to these admin responses. No public grant-role API.

Tests: existing admin/selected-export/review regression plus new admin_v7 tests cover
sorting/ties/arbitrary pages/empty/out-of-range/old cursors, review revision reset,
literal search/version/handled filters, bounded queries, foreign-owner exclusion,
unknown read-only feedback, all CSV group combinations, preview parity/pinned live
durations, source edits/notes, permissions, input validation and scope caps.

Verified results for this change:
- Existing admin / selected export / review tests: 67 passed.
- Complete Evaluation suite (including 21 new cases): 118 passed.
- Complete backend suite: 350 passed, 1 skipped; 3 existing deprecation warnings.
- git diff --check passed. No frontend/browser test required for BE-only changes.
- No commit or push performed.
