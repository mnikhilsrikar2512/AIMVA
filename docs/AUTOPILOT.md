# Campaign Autopilot

Design: the "AIMVA Ads Autopilot – Design" doc (owner-approved 2026-11-30). One loop per project: watch, decide, ask, log.

## Phase 0 (this code)

- **Fresh numbers.** `agents/watch.py` pulls spend, impressions and clicks for every live Meta campaign every 3 hours
  (scheduler tick). The time of the last good pull is kept in `campaign.lead_form["meta"]["pulled_at"]`. In auto
  mode, Autopilot won't move money on a Meta campaign whose numbers are over 6 hours old; it suggests instead.
- **Real leads only.** Cost per lead in Results and Autopilot leaves out junk leads (`lead_quality.grades`).
  Each campaign and product now also reports `junk`.
- **Action log and Undo.** `autopilot_actions` (migration 0023) records every money move (pause, scale, move, trim),
  proposed or done, by Autopilot or by the owner's tap in Results, with campaign budget and status before and after.
  `GET /api/agents/autopilot/actions`, `POST /api/agents/autopilot/actions/{id}/undo` (7 days; 409 if the campaign
  changed since, `{"force": true}` to undo anyway).
- **Spend guard, log-only.** After each pull, a project whose spend today passes its daily ceiling gets one
  `would_pause` row a day. Nothing is paused yet. Ceiling: autopilot config `daily_ceiling` (rupees) or 1.5× the
  project's live daily budgets.

## Later phases

1. Suggest only: 9 am digest by phone notification and email, confirm screen, log and Undo in Results.
2. Safety pause on by default (owner decision 2026-11-30); "Let it act" opt-in for pause and trim.
3. One-tap approval on WhatsApp, after Meta business verification and an approved template.
