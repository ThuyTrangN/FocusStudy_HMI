# Session and history separation

Sessions requests only ready/running/paused/break states, with per-state filters,
create/open/continue actions and a history link. History requests completed and
cancelled only, retaining numbered pagination, filters, reports and delete.
Direct provisional reports remain available from the active study workspace.

NumberedSessionPage.total_active_ms sums all matched snapshots at the same as_of,
not only the visible page. History uses this field and total_items for cards;
filters and cards have identical scope. Legacy cursor response shape is unchanged.
No data is copied, removed, or migrated. Existing PDF pagination and Excel work
are retained. Browser tests use isolated databases, never the demo learner data.
