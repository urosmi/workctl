---
type: idea
status: draft
created: 2026-08-31
next-step: grill the design (/grill-me), then /to-prd
---

# Teams integration for workctl / workvault

## Goal

Pull Microsoft Teams AI meeting transcripts and Copilot recaps (summary,
action items, mentions) into the workvault as meeting notes + workctl tasks.
Teams already does the transcription and summarization — we only ingest and
render.

## The two gating questions (decide these first)

1. **Do meeting organizers have Teams Premium / Copilot license?**
   - Yes → `aiInsights` Graph endpoint gives structured meeting notes, action
     items (owner + text), mention events. Good path.
   - No → only raw transcript (VTT/text) available; run our own
     summarization/extraction pass (Claude API or local model).

2. **Can we get Azure AD admin consent + a Teams application access policy?**
   - Yes → application permissions; can access other users' meetings.
     Admin must grant consent AND run `New-CsApplicationAccessPolicy`.
   - No → delegated auth via **device-code flow** (ideal for a local CLI,
     no redirect URI, token cached in `~/.config/workctl/`). Only sees
     meetings the authed user attended — probably fine for a personal
     task substrate.

## Proposed architecture (local-first)

A `workctl sync teams` command, run on demand or via cron. No hosted webhook.

```
workctl sync teams  ──device-code auth (MSAL)──►  MS Graph
     │  1. GET /me/events  in a time window (last N days)
     │  2. resolve onlineMeeting id per event:
     │       GET /me/onlineMeetings?$filter=JoinWebUrl eq '{joinUrl}'
     │  3. GET .../onlineMeetings/{id}/aiInsights     (summary, action items, mentions)
     │     GET .../onlineMeetings/{id}/transcripts    (+ /content?$format=text/vtt)
     │  4. dedupe against sync_state table (meeting id + transcript id + hash)
     │  5. render markdown
     ▼
workvault/meetings/<date>-<slug>.md   +   task entries   →   SQLite index
```

**Why poll, not webhook:** Graph change notifications
(`communications/onlineMeetings/getAllTranscripts`) need a public HTTPS
endpoint + subscription renewal every few days — breaks local-first.
Revisit only for a shared hosted sync service.

## Mapping Graph data → vault

Meeting note `workvault/meetings/<date>-<slug>.md`:

```markdown
---
type: meeting
date: 2026-08-31
teams_meeting_id: MSo...
attendees: [alice@…, bob@…]
source: teams-graph
recording: <SharePoint/OneDrive URL>
---

## Summary
<aiInsights.meetingNotes>

## Action items
- [ ] <actionItem.text> — @<owner>  ^ai-1

## Transcript
[full VTT stored at meetings/transcripts/<id>.vtt]
```

workctl tasks: each `aiInsights` action item → a task with backlink to the
meeting note (`[[<date>-<slug>#^ai-1]]`). Map action-item `owner` email to a
workctl assignee; unowned → inbox or self. Store the Graph `actionItem` id so
re-sync updates instead of duplicating.

## Sharp edges

- **Meeting-id resolution:** calendar events give `onlineMeeting.joinUrl`, not
  the id. Filter `onlineMeetings` by `JoinWebUrl`. With application perms it's
  `/users/{organizerId}/onlineMeetings?$filter=...` and you need the organizer id.
- **Idempotency in SQLite:** `teams_sync_state` keyed by
  `(meeting_id, transcript_id)` + content hash. Recap can lag the meeting
  10–30 min, so re-running sync must safely pick up late transcripts.
- **AI insights API is beta** (`/beta` Graph) — wrap in an adapter, expect
  shape changes.
- **Scopes:** `OnlineMeetings.Read`, `OnlineMeetingTranscript.Read.All`,
  `OnlineMeetingArtifact.Read.All`, `OnlineMeetingAiInsight.Read.All`
  (or `.Read.Chosen`), `Calendars.Read`.
- **Stack:** Python `msal` (auth + token cache), `httpx` (Graph), reuse
  workctl's markdown renderer + indexer.

## Open questions for the grilling session

- Delegated device-code vs application auth — which do we commit to, and does
  the fallback matter or do we just pick one?
- No-Copilot-license fallback: is self-summarization in scope for v1, or do we
  declare Teams Premium a hard prerequisite?
- Where does `sync teams` get its time window / which calendars? All meetings
  or an opt-in list?
- Task lifecycle: if an action item disappears from a re-synced recap, do we
  close the task, orphan it, or leave it?
- Transcript storage: keep full VTT in the vault (bloat, privacy) or just link
  to SharePoint?
- Attendee/owner → workctl person mapping: manual alias file or Graph directory
  lookup?
- Does this become its own `workvault/areas/teams-integration` area, or a
  feature of workctl core?
