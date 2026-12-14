# Camera demo reliability — 14 December 2026

- Send camera frames at native width capped at 640 px instead of reducing to 320;
  preserve aspect ratio, JPEG quality .85. One in-flight frame and 1 Hz ceiling
  remain; no parallel inference or frame queue is added.
- Screen calibration persists per-target gaze medians, signed edge margins,
  failed edge names and verification error/tolerance in existing quality JSON.
  No images or raw frame samples are persisted. No database migration required.
- Existing 5-degree minimum, stability checks and independent verification remain.
  This improves input detail and diagnosis; it does not establish hardware accuracy
  or guarantee acceptance. Existing failed runs do not gain missing diagnostics.
- FE names failed directions and explains how to retry while keeping head stable.
- Real webcam verification is required: use fixed camera position, clear eye view,
  even lighting, follow each target until it advances, then inspect new diagnostics.
  Do not represent a failed gaze calibration as valid during the presentation.
