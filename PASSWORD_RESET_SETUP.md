# Account recovery (no SMTP required)

Recovery codes are the default. Sign up with your email and a password (8–128
characters). Eight random 128-bit codes appear once. Download or copy them and
store them offline or in your password manager. Do not share or commit them.
A code + registered email can reset the account, so treat codes as passwords.

## Existing account

Sign in with the current password → Food profile → Account security →
Generate recovery codes. Save the new set. Previously issued codes become invalid.
Demo evaluator accounts do not have passwords; sign up for a normal account.

## Forgot password

Sign in → Forgot password? → registered email → one saved code → new password →
confirm new password → Reset password. Sign in again. The used code is consumed
atomically. All previous browser sessions, MCP tokens and checkout confirmations
are revoked. Other unused codes remain until regenerated. An old account with no
saved code and no configured email recovery cannot be recovered by email alone.

## Change password

Sign in → Food profile → Account security → Change password. Supply the current
password and new password twice. All sessions are revoked; log in again.

## Optional email recovery (real SMTP)

The recovery dialog shows an email option only when configuration is complete.
Copy .env.example to .env; set RESET_EMAIL_MODE=smtp, PUBLIC_URL to the deployed
HTTPS origin, SMTP_HOST, SMTP_PORT, SMTP_SECURITY=starttls (or ssl), SMTP_FROM,
SMTP_USERNAME and SMTP_PASSWORD if required. Keep the credentials private.
Restart and test real delivery. Email links expire in 15 minutes and are single
use. An email reset also invalidates old recovery codes; sign in to issue new ones.
Some hosting providers block outbound SMTP; the default recovery-code flow is
unaffected. Local file delivery is development-only, never recommended for a
public deployment. SMTP delivery was not tested against a live mail provider.

## Security

scrypt password hashing, SHA-256 digests of high-entropy codes/tokens, constant-time
password comparison, account/IP throttles, parameterized SQL, transaction-bound
single-use code redemption, and generic invalid-code responses. The deployment
must use HTTPS. Recovery codes are bearer secrets, not phishing-resistant.
This is challenge-scale auth, not a formal security certification; production
rollout should add verified email, security notifications, distributed abuse
controls and account recovery auditing.
