# Optional private synchronization and one-click discovery

1. Apply `personal_sync.sql` in the existing project's SQL Editor. The migration enables owner-only RLS and does not change the public opportunities table.
2. Create or select an existing authorized Supabase Auth user with password login. The portal deliberately does not enable public signups or require sign-in for browsing.
3. Deploy `functions/portal-refresh/index.ts` as the `portal-refresh` Edge Function with JWT verification enabled.
4. Set `PORTAL_ADMIN_USER_IDS` to the authorized Auth user UUID(s), comma-separated, and `PORTAL_GITHUB_TOKEN` to a repository-scoped fine-grained token with Actions write permission. Never put either credential in config.js.
5. Check private row access as two separate authenticated test users; verify anonymous read/write requests are denied. Test the refresh function with unauthorized users, an allowed user and repeated calls. A rate limit of 30 minutes applies per authorized user.
6. Open the portal's Optional private cloud sync and discovery panel. Sign in, explicitly sync local records, or request a new collection. Sign-in is held only in page memory; it expires or is cleared on reload. GitHub Actions remains an authenticated alternative.

Do not consider this feature deployed until the SQL and function have been applied and tested in Supabase. No service-role or GitHub token should ever be published in the repository.