# Long-running agents platform: note

## The design you chose and why

Each piece of work, such as "request records from City General Hospital for Maria Lopez", is a task with its own agent thread. A task wakes when something happens (a CMS change, a provider email, a staff reply, a timer), the agent decides the next step, and the task sleeps again. Requests take up to two months, so the thread and the schedule live in the database and survive restarts.

The model chooses the next step; code owns what must not go wrong. Recipients come only from the provider directory or the CMS, every side effect re-reads the CMS first, payments and gated sends wait for staff, and nothing goes out after a task ends. Firm differences are configuration, and staff work with the agent in the CMS thread they already use.

```mermaid
flowchart LR
  IN["CMS change, provider mail, staff reply, timer"] --> EV["Event log"]
  EV -->|arms| W["Wake: sync with CMS, plan"]
  W --> A["Case agent with playbook skill"]
  A -->|"guarded tools"| OUT["Email, fax, call, payment, upload"]
  A -->|"gated action"| P["Pause posted to CMS thread"]
  P -->|"staff reply"| W
  A -->|"wait or submit"| S["Scheduler"]
  S --> W
```

## What product/platform primitives you introduced

Everything here is shared by every firm and use case. What varies lives in a playbook (per use case) or a firm config (per firm), covered in the next sections.

| Primitive | What it does |
|---|---|
| Task | A unit of long-running work with status, progress, outcome and deadline |
| Wake and scheduler | One stored wake per task; events pull it forward; a pure planner picks the action |
| Event log | The work queue, the audit trail and the timeline in one table |
| Approval pause | A gated tool call posted to the CMS thread and resumed by the staff reply |
| Integration contracts | CMS, email, fax, voice, e-sign and payments, each behind one interface and a registry |
| Provider directory | Contacts and learned facts shared across firms, such as a required form |
| Briefs | Memory files per client and per task that the agent keeps |
| Sub-agents | Short jobs with structured results, such as a phone call |
| Code guards | CMS re-check, recipients by message kind, identity check, idempotency keys |

What one wake builds, and everything the agent can do in it:

```mermaid
flowchart TB
  subgraph INPUT["Read fresh at every wake"]
    SP["System prompt, same for every firm"]
    SK["Playbook skill"]
    WM["Wake message: case, provider, progress, briefs, new events, allowed now"]
  end
  subgraph AGENT["Case agent tools"]
    T1["Act: send_message, pay_invoice, upload_document"]
    T2["Ask and record: ask_firm, update_progress, update_provider"]
    T3["Pace and finish: wait, submit_task"]
    T4["Delegate: task to the voice caller, which has only place_call and returns a call summary"]
    T5["Remember: ls, read_file, write_file, edit_file, on this client's and task's briefs only"]
  end
  MW["Middleware: approval interrupts from firm rules, tool errors, retries, call limits, resume notice, brief check"]
  INPUT --> AGENT
  MW -.-> AGENT
  AGENT <--> TH["Checkpoint thread per task"]
  T1 --> SV["Services: CMS re-check, recipients, identity, idempotency keys"]
  T4 --> SV
  SV --> IG["Integrations: CMS, email, fax, voice, e-sign, payments"]
```

`pay_invoice` is offered only when the firm enables payments; a final wake after closure or the deadline gets only the brief tools.

## How one platform serves many firms

Firm differences live in one config entry per firm and one CMS adapter per kind of CMS. The system prompt is the same for every firm. At each wake, code reads the firm's config, enforces it (the tool list follows capabilities, approvals pause in code, folders are resolved by code) and shows the agent what it needs in the wake message.

| What varies | Where it lives | Firm A vs Firm B in the demo |
|---|---|---|
| CMS shape | Adapter per CMS kind, as field maps | Plain fields and etags vs own field names and timestamp versions |
| Which use case a task starts | CMS task type to playbook map | `records_request` vs `medical_records_request` |
| What needs approval | Rules per message kind; payments always | Every request approved vs requests sent directly |
| What the agent may do | Capabilities switch tools and sub-agents | Payments on vs off, where the agent asks the firm |
| Cadence and cap | Overrides of the playbook's defaults, including the task's day cap | First follow-up after 3 vs 5 business days |
| Where documents go | Folder templates | `Medical/{provider}/Records` vs `Records > Medical > {provider}` |
| How it writes | Identity, signature, notes for the agent | "Short and formal" vs "mention the injury date" |

```mermaid
flowchart LR
  PC["Platform code: wake loop, guards, tools, integrations"] --> B["Agent built for this wake"]
  PB["Playbook per use case: module, config, skill"] --> B
  FC["Firm config: approvals, capabilities, cadence, folders, notes, CMS adapter"] --> B
  B --> R["One prompt; tools filtered by playbook and capabilities; approvals from firm rules; wake message"]
```

Adding firm 26 is one config entry and its provider mappings, plus an adapter only if its CMS is a new kind.

## How a person stays in the loop

Staff never leave their CMS. The agent reaches them in the task's thread:

- **Approval.** A gated action pauses the run and is posted with its recipient, attachments and text. Staff reply in their own words; a classifier reads approve, edit or reject, and code applies it (an edit changes only the subject and body). An unclear reply gets one question back, reminders follow after 1, 3 and 5 business days, and a pause survives a restart.
- **Question.** When something is missing, such as a release, the agent asks, and the staff answer reaches it word for word.
- **Status.** One digest line after a wake that did something (sent, called, paid, uploaded), and nothing otherwise.
- **Alert.** A refused document, repeated failures or a model refusal. Mail that matches no task goes to a triage list.

At the end, the outcome is posted to the thread and noted on the matter.

## What you implemented vs. stubbed

Built: the medical records flow end to end on a simulated clock, from CMS intake to upload, with a voice sub-agent, a scenario runner and tracing to Phoenix, which prices every model call per wake and per task. Four scenarios pass on the real model (staff edits with a restart mid-pause, a fee and a wrong-patient PDF, a provider's own form, a provider silent until the deadline), each checked against six invariants such as "every recipient comes from the directory or the CMS".

Stubbed behind contracts shaped like the real APIs, so a real provider is one module and one registry line: two CMSs, email, fax, e-sign, voice and payments, plus a mock provider portal that a browser sub-agent drives in a real browser. Providers and staff are scripted per scenario. Not built yet: the staff UI.

How the scenarios prove it:

```mermaid
flowchart LR
  RU["Scenario runner"] -->|"advances the clock"| WK["Worker wakes due tasks"]
  WK --> AP["App: real model, real services"]
  AP -->|"sends, posts, calls"| ST["Stub CMS and channels"]
  ST --> WO["Stub world: scripted staff, provider, client"]
  WO -->|"replies through the real routes"| AP
  RU -->|"after the run"| CK["Expectations and six invariants"]
```

## Where the system breaks down today

These are limits chosen for an assignment, each with a production path.

- **Scale.** One worker on SQLite. Moving to Postgres, with several workers claiming due tasks through `FOR UPDATE SKIP LOCKED`, is a database-layer change; the wake model stays.
- **Free-text approvals.** The CMS thread is the front end and we do not own it, so a model reads replies and anyone in the thread can approve. Where a CMS offers buttons, the classifier step drops out, and its user roles can limit who approves.
- **Model variance.** At the deadline, one run faxed a last follow-up and the next submitted; a code guard now refuses anything sent once a task ends. Each scenario ran once or twice; production needs many runs and a pass rate.
- **Long threads.** Each wake re-sends the task's whole thread, so input grows with every wake. Old wakes can be summarised early, since each wake message already carries the case and the briefs.
- **Config while paused.** A firm's config must not change while one of its tasks waits on an approval, because the approval rule is checked again on resume.

## How a new use case would fit into the platform

A use case is a playbook, and the platform runs it with no change to the wake loop, approvals, tools or integrations. A playbook is three files and a registry line:

- **a module:** the inputs it reads from the CMS task, the progress the agent tracks, the outcome it must submit and how that is checked, the case facts required before acting, and the CMS fields whose change should wake the task;
- **a config:** message kinds with their recipient and attachments (firm approval rules refer to these), allowed tools and sub-agents, cadence and a deadline;
- **a skill:** how to work, in phases, with a quality check before submitting.

A firm opts in by mapping one of its CMS task types to the playbook.

Client check-in fits this way: call each active client every two weeks, note the update in the CMS, and open a records task when a new provider comes up. Three seams need work, because today every task is provider-shaped and starts from a CMS task: a scheduled trigger, a CMS task to anchor its thread, and a call that dials the client.

## What you would build next with more time

Both items aim at taking a new firm live quickly and safely.

- **Onboarding as config.** A firm's rules are already one config entry. Next is a validated onboarding flow for that entry (approval rules, capabilities, folders, cadence, provider mappings), and CMS adapters written purely as field maps, so supporting a new CMS means declaring its field names and status words. A Filevine or Litify adapter would prove the pattern against a real API.
- **A go-live reliability gate.** The scenario runner already plays a firm's config against scripted providers and staff and checks the invariants. Next is running each scenario many times per firm config before go-live and reporting a pass rate, with an evaluation set for the reply classifier, so a firm goes live on measured behaviour.

After that: the staff board, client check-in as the second playbook, and production work: several workers on Postgres, approver roles, and HIPAA controls (a BAA, retention limits, access logs).
