# Account settings backend (image 08)

- `GET /api/v1/auth/me`: id, name, email, role, avatar_url (null without avatar).
  Email is the sign-in email and is read-only. No email/role update accepted.
- `PATCH /api/v1/auth/me`: `{ "name": "Tên mới" }`. Existing validation trims
  whitespace, disallows empty/control characters and names over 100 characters.
- `PUT /api/v1/auth/me/avatar`: multipart `file`. Accept static JPEG/PNG/WebP,
  max 5 MiB / 16 million pixels. Decode actual content, correct EXIF orientation,
  resize to fit 512x512 (preserve aspect ratio), re-encode PNG without metadata.
  Return avatar_url + updated_at. Invalid files leave the previous avatar intact.
- `GET /api/v1/auth/me/avatar`: owner-only PNG, private/no-store. 404 without
  avatar. Use avatar_url from profile; refetch profile after upload/delete.
- `DELETE /api/v1/auth/me/avatar`: 204; repeated delete is safe.
- `POST /api/v1/auth/me/password`: JSON `current_password`, `new_password`,
  `confirm_password`. Confirmation means repeat the NEW password before saving.
  New password must be different, 8–128 characters, containing letters and digits.
  Existing registration policy is unchanged; settings enforces the new-password
  rule. FE should display this rule on the change-password form.
  Returns 204, keeps this login session, revokes all other sessions. Existing
  current CSRF token/cookies remain valid. Login verification and password change
  are serialized to avoid a login issuing a session based on an old password.

Errors: CURRENT_PASSWORD_INCORRECT (400), PASSWORD_CONFIRMATION_MISMATCH (422),
WEAK_PASSWORD (422), PASSWORD_UNCHANGED (422), AVATAR_TOO_LARGE (413),
INVALID_AVATAR (422). Normal 401/403 apply; all writes require CSRF. Never send
email or role in a profile/password payload. No passwords/hashes in responses.

Avatar bytes are stored transactionally in separate table user_avatars so
replacement/deletion does not orphan filesystem files. Migration 20261213_01
follows 20261212_04, adds no required columns to existing users and does not change
their email/name/password. Add Pillow==12.3.0 via backend/requirements.txt.
Run migration before using the updated application. The existing user database
has not been migrated during development. FE settings screen is not changed here.
