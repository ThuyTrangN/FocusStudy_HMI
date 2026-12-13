# Session history: direct page navigation

Use `GET /api/v1/sessions?page=3&limit=5` to jump directly to page 3.
`page` starts at 1; `limit` remains 1–100. Existing search, status, date,
timezone and sort filters apply to both rows and totals.

Response fields: `items`, `page`, `limit`, `total_items`, `total_pages`,
`as_of`, `has_previous`, `has_next`. Empty results have 0 total pages.
An out-of-range page returns empty items and the real totals (HTTP 200).

Without `page`, the existing `{items, next_cursor}` response is unchanged.
Do not send `cursor` with `page`. Optional UTC `as_of` is available only in
numbered mode; send the first response's value on subsequent page jumps to
exclude newly created sessions and keep duration calculations at the same time.
This is not an immutable history snapshot: deletions and state/filter changes
may still move rows or change totals. Refresh and reset the page when filters
or page size change; if the current page becomes empty, navigate to a valid page.

No database migration is required. The implementation shares the existing
filtered history query and deterministic sorting (including ID tie-breaker).
Like the existing cursor implementation it loads matching sessions for sorting;
SQL-level pagination/aggregation may be needed for very large histories.

Report PDF scope remains `currently_linked`; no PDF history behavior changes.
