# Deployment Runbook: 3LI Password Manager (vault.3li.global)

> Status: live setup from 18 Nov 2026 (Claude Code for Ali). This repo's old custom build (SSO auto-redirect image) is NOT
> what runs; the live service is the official image, deployed from the Coolify service definition below.

## Where it runs
| Item | Value |
|---|---|
| URL | https://vault.3li.global (renamed from pass.3li.global on 18 Nov 2026: Traefik holds an expired May 2026 cert for pass.3li.global that only a proxy restart clears; Cloudflare proxied A -> 34.197.52.46, record id ec2f3f0ea0a5e6e5a86ac0ea2444b42b, zone SSL strict) |
| Host | Coolify https://cloud.3li.global, EC2 i-0f93af685a64dc0e5 (us-east-1), server uuid oog4o0owkow4sswg8k8osok4 |
| Coolify project / service | "3LI Password Manager" vnoa5rs8fuhbhcuok9zvi5m6 / "vaultwarden" nfqn266nys9gl9cpea6j9eih (env production) |
| Images | vaultwarden/server:1.37.5, ttionya/vaultwarden-backup:1.27.3 (pinned; upgrade on purpose, never :latest) |
| Data | Docker volume vaultwarden-data mounted at /data (SQLite db.sqlite3, attachments/, rsa_key*, config.json) |
| Microsoft sign-in | Entra app "3LI Password Manager (vault.3li.global)" appId 33d46665-f965-49e0-b1f2-b8fdd99b86d8 (tenant ltd), secret expires 2028-11-17 |
| Email | Amazon SES SMTP (us-east-1), from passwords@3li.global (domain 3li.global verified); login reused from GlitchTip |
| Backups | sidecar reads a secret-free rclone.conf (Coolify inline file, env_auth) + AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY; 7z (password) nightly 21:00 UTC (02:00 PKT) to s3://3li-vaultwarden-backups/nightly/ ; bucket versioned, private, encrypted; keep 60 days; old versions expire after 90 days; writer = IAM user vaultwarden-backup (cannot delete versions) |
| Break-glass | Ali's 1Password Private: "3LI Password Manager (pass.3li.global) - break-glass" (item title still says pass; same item) (admin token, backup 7z password, backup S3 key) |

## Security settings and why
| Setting | Value | Why |
|---|---|---|
| SIGNUPS_ALLOWED | false | Nobody can create an account without an invitation |
| INVITATIONS_ALLOWED | true | Org owners/admins invite staff |
| ORG_CREATION_USERS | ali@3li.global | Only Ali can create organisations |
| ADMIN_TOKEN | argon2id hash (env VW_ADMIN_TOKEN_HASH) | /admin needs the token; the server never stores it in plain text |
| ADMIN_SESSION_LIFETIME / ADMIN_RATELIMIT | 20 min / 3 tries per 5 min | Short admin sessions, slow brute force |
| LOGIN_RATELIMIT | 10 per 60 s | Slow password guessing |
| SHOW_PASSWORD_HINT / PASSWORD_HINTS_ALLOWED | false | No hints that leak the master password |
| SENDS_ALLOWED | false | No "Send" links that carry data outside 3LI |
| EMERGENCY_ACCESS_ALLOWED | false | No personal emergency-access grants on company data |
| ORG_EVENTS_ENABLED / EVENTS_DAYS_RETAIN | true / 730 | Who opened or changed what, kept 2 years |
| IP_HEADER | CF-Connecting-IP | Real client IP behind Cloudflare (rate limits and logs) |
| SSO_ENABLED / SSO_ONLY | true / true (Ali 18 Nov) | Login only with Microsoft; email+password login refused. AI employees use the CLI API key (client_credentials), which SSO_ONLY does not block. Master password still unlocks the vault (end-to-end encryption) |
| SSO_SIGNUPS_MATCH_EMAIL / SSO_PKCE | true / true | Microsoft account must match the invited email |
| PUSH_ENABLED | false | No Bitwarden push relay (mobile apps sync on open) |
After setup, in the organisation (done by Ali in the web vault): policies "Require two-step login", "Master password
requirements" (length 14+, complexity), "Single organisation"; members invited per collection.

## Change the service
1. Edit the compose in Coolify (or PATCH /api/v1/services/{uuid} with docker_compose_raw base64) and keep this file in step.
2. Secrets: Coolify service envs (literal). Never in this repo.
3. Restart: POST /api/v1/services/{uuid}/restart. Check https://vault.3li.global/alive = 200.

## Backups: check and restore
- Check: `aws s3 ls s3://3li-vaultwarden-backups/nightly/` shows a new `backup.<date>.7z` each day.
- Restore test (do monthly): download the newest 7z, open with the break-glass 7z password, confirm db.sqlite3 opens
  (`sqlite3 db.sqlite3 "select count(*) from users"`) and attachments/ is present.
- Full restore: stop the service; replace the volume content with the archive content; start; log in.

## Admin page
https://vault.3li.global/admin with the break-glass admin token. Use it only for: inviting the first users, checking
users/orgs, diagnostics. Lock it again: nothing to do, sessions expire after 20 minutes.
