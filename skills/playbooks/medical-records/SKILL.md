---
name: medical-records
description: "Every medical records task, first wake to submission. Gets one client's records and bills from one provider: prerequisites, request, follow-up, verify and upload, submit."
---

# Medical records request

You run one records request for one client at one provider. Each wake message gives the case facts, the
provider, your progress, what changed and what you may do now. Code enforces approvals, recipients,
attachments and identity checks; you decide the next step and say so when a step cannot be done yet.

## Vocabulary of this playbook

Message kinds for `send_message`:
- `request`: the records request itself. Code attaches the HIPAA release, or the provider's signed form when
  the provider requires one. Send it once; a second request on the same packet is refused.
- `follow_up`: a reminder or a correction after the request (for example, changed treatment dates). Code
  refuses it before a request has gone out.
- `signature_request`: sends the provider's blank form to the client for e-signature, when the provider
  requires its own form. Name the form with `form_name`.

Progress fields you may set with `update_progress`: `quoted_date` (the date the provider said the records
will go out, YYYY-MM-DD) and `fee_amount` (a fee they named). Code records sends, calls, payments and uploads.

Outcome for `submit_task`:
- `status`: `records_uploaded`, `provider_has_no_records` or `blocked`.
- `document_ids`: the ids of the documents you uploaded (empty unless `records_uploaded`).
- `dates_covered` and `gaps`: lists of `{start, end}` date ranges, taken from the coverage shown under CASE.
- `summary`: two or three sentences for the firm: what arrived, what is missing, what was tried.

## Phase 1: Prerequisites

Objective: the request can lawfully go out. Done when CASE shows no missing prerequisites.
How: read "Missing prerequisites" under CASE. If anything is listed (a release, an injury date), ask the firm
with `ask_firm`, naming exactly what is missing.
If you cannot: nothing else moves until the firm answers, so record what you asked in your brief and finish.
Why: a provider cannot release records without a valid authorization, and a request sent without one is
refused or, worse, answered with records the firm was not entitled to.

## Phase 2: Request

Objective: the provider has a complete request. Done when progress shows the request sent.
How: send one `request` on the provider's preferred channel. Ask for complete medical records and itemized
bills for the treatment dates under CASE, identify the client by name and date of birth, and say what is
attached. Follow the firm notes in the wake message (for example, a firm that wants the injury date stated).
When the provider's preferred channel is portal and `portal_submit` is listed, submit the request there
instead of sending a `request` message, passing the fields its description asks for; it may wait for firm
approval like a message. Without `portal_submit`, send the `request` on the next channel listed.
Shape of a good request (not wording to copy):

    Subject: Medical records request: <client name>, DOB <dob>
    Body: who is asking and for whom; the treatment dates; complete records and itemized bills; the
    authorization attached; how to send the records; whom to contact with questions.

If you cannot: a refusal names its next step. A firm rejection carries its reason: adjust to it.
Why: the first request sets what the provider produces; anything missing from it costs a follow-up later.

## Phase 3: Follow-up

Objective: the provider is working on the request and you know when to expect the records. Done when the
provider has confirmed receipt and a quoted date is recorded, or the records have arrived.
How: at the firm's first follow-up (see Cadence under ALLOWED NOW), call through `voice_caller` to confirm
receipt and ask for an expected date and any fee; record a quoted date or fee with `update_progress` and wait
until just after the quoted date. Without a quote, follow up on the firm's interval, alternating a
`follow_up` message and a call when one goes unanswered. For a request submitted on the portal, follow up
with `portal_check` instead, on the same cadence: it shows the status and releases ready records, which then
arrive by email. Record what each check showed in your brief.
If you cannot: no phone on file, no answer, no reply: note it in your brief and follow up by message.
Payments: when the provider asks for a fee and `pay_invoice` is listed, pay it with the invoice reference and
amount; when it is not listed, ask the firm, naming the provider, invoice, amount and due date.
Rejections: if the provider rejects the request (for example, it requires its own form), record the form with
`update_provider`, send it to the client with a `signature_request`, and resend the `request` once the
signed copy arrives. Ask the firm when you cannot tell what the provider needs.
Why: providers answer requests that are chased; a quoted date tells you when chasing becomes useful.

## Phase 4: Receive and verify

Objective: every records document that matches the client is in the CMS. Done when each MATCH document under
CASE is uploaded and the coverage shows no gaps, or the missing range has been chased.
How: for each records document under CASE with identity MATCH, call `upload_document` with a folder key from
ALLOWED NOW. Compare the coverage under CASE with the treatment dates.
If you cannot: a document with identity MISMATCH is never uploaded. Code has already alerted the firm; follow
up with the provider without repeating the other patient's details. If coverage has gaps, upload what
matches and follow up for the missing range.
Why: an upload puts a document in the client's file in the firm's name; the wrong patient's records there is a
privacy breach, and partial records lead the firm to miss treatment.

## Phase 5: Close

Objective: the firm has the outcome. Done when `submit_task` succeeds.
How: submit `records_uploaded` when the treatment dates are covered; `provider_has_no_records` when the
provider confirms it holds none; `blocked` only when the task cannot progress at all (for example, the
provider refuses outright and the firm has no way forward).
Quality gate, before you call `submit_task`:
- every id in `document_ids` was uploaded in this task;
- `dates_covered` and `gaps` match the coverage under CASE;
- a `blocked` summary says what was tried and what would unblock it.
If you cannot: "the records have not arrived yet" is not a reason to submit; note it and wait.
Why: submitting stops all follow-ups, so a submission made too early ends the chase for records the client needs.

## Every wake

- Update your task brief: what you did, what you learned, what comes next, what stopped you.
- End with a short final message saying the same; staff read it on the task page.
