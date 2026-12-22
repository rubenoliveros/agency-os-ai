# Founder & Account Manager Playbook

This guide explains how non-technical agency leaders and account managers use **Agency OS AI** every week to protect retainer profitability and eliminate manual client reporting.

---

## 1. The Daily 2-Minute Check: Margin Guardian Alerts

Every weekday morning at 8:30 AM (triggered automatically by n8n, Make, or Zapier), the **Margin Guardian Agent** scans all active retainers and posts to `#agency-margin-alerts` in Slack only when a client crosses a risk threshold:

- **HIGH Risk (`CRITICAL`)**: More than **80% of contracted hours** are burned before day 20 of the month, contracted hours are already exceeded (100%+), or margin has dropped more than 15 points below target.
- **MEDIUM Risk (`WARNING`)**: Margin is below target, burn rate is above 75%, or unapproved out-of-scope tasks have been logged.
- **LOW Risk**: Healthy account — no noise in Slack.

### What to do when a Slack alert fires
1. **Verify the hours**: Click the client in the dashboard (`http://localhost:8000/`) to confirm whether the spike came from unplanned client requests (`out_of_scope_hours`) or internal delivery inefficiency.
2. **Review the pre-drafted Scope-Reset Email**: The agent automatically drafts a plain-English email addressed to the founder (CC'ing the Account Manager) with two clear options for the client:
   - **Option A**: Pause extra requests until next month's sprint so core revenue deliverables stay on track.
   - **Option B**: Approve a paid flex block covering the projected overage hours.
3. **Send within 48 hours**: Early, transparent scope conversations preserve both margin and client trust. Waiting until day 30 forces either an awkward surprise invoice or eating the loss.

---

## 2. The Friday Ritual: Weekly Client Digests

Instead of spending 45 minutes per client copying tasks from ClickUp and revenue numbers from Shopify and Klaviyo:

1. Every Thursday afternoon, your automation tool posts weekly Shopify + Klaviyo metrics to `POST /api/v1/webhooks/ecommerce`.
2. Every Friday at 9:00 AM, n8n calls `POST /api/v1/agents/weekly-digest/{client_id}` for each active client.
3. The agent returns:
   - `slack_summary`: ready to drop into the client's shared Slack Connect channel.
   - `markdown_report`: ready to paste into an email or client portal.
4. The Account Manager spends **2 minutes** reviewing and adding any personal note before hitting send.

---

## 3. Extending Workflows with n8n / Make / Zapier (No Engineer Needed)

You do not need to touch Python code to plug Agency OS AI into your existing stack. Use standard HTTP Request nodes pointing to your deployed API:

| Source Event | Destination Endpoint | Recommended Header |
|---|---|---|
| HubSpot Deal moves to *Closed Won* | `POST /api/v1/webhooks/hubspot` | `X-Idempotency-Key: {{deal_id}}` |
| ClickUp Task completed or Time Logged | `POST /api/v1/webhooks/clickup` | `X-Idempotency-Key: {{event_id}}` |
| Scheduled Shopify + Klaviyo Weekly Sync | `POST /api/v1/webhooks/ecommerce` | `X-Idempotency-Key: {{client_id}}-{{week}}` |
| Daily 8:30 AM Margin Scan | `POST /api/v1/agents/margin-guardian/run` | Post returned `slack_alert` to Slack |
| Friday 9:00 AM Client Report | `POST /api/v1/agents/weekly-digest/{id}` | Post `slack_summary` or send email draft |

> **Tip on Reliability:** Always pass an `X-Idempotency-Key` header from n8n/Make/Zapier. If a workflow retries after a temporary network hiccup, Agency OS AI safely skips duplicates instead of double-counting hours.

---

## 4. Switching from Demo Mode to Live AI

Out of the box, the system runs with `MOCK_LLM=true` so anyone can test it safely with zero API cost. When you are ready to connect Claude or OpenAI in production:

1. Open your `.env` file (or hosting environment variables).
2. Set `MOCK_LLM=false`.
3. Set `LLM_PROVIDER=anthropic` and add your `ANTHROPIC_API_KEY` (or `LLM_PROVIDER=openai` with `OPENAI_API_KEY`).
4. Restart the service — all metrics, webhooks, and Slack/email formats stay identical.
