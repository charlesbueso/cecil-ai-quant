# Plan: each user's portfolio, fed by their broker emails (privacy first)

Status: **proposal - nothing built yet.** Decide the open questions at the end first.

## Why

Today Cecil recommends without knowing what you already own. With your real positions it can:

- show P&L in pesos, exposure by sector, currency and broker, and concentration risk;
- make recommendations that fit what you hold ("you already have 35% in chips, MU adds more of the same");
- follow your actual trades and tell you when a stop or target is hit.

That is what makes Cecil part of your method instead of just another chat.

## How the data can get in (options compared)

| Option | How it works | Privacy | Cost / friction | Verdict |
|---|---|---|---|---|
| **A. Upload** | The user uploads an account statement (PDF), a CSV export or a screenshot; Cecil reads it | Best: the user picks every document | Zero; manual each month | **Phase 1** |
| **B. Forwarding filter** | The user creates a Gmail filter: "emails from GBM/IBKR/Bitso → forward to `cecil.portafolio+<code>@gmail.com`". Cecil only reads that dedicated inbox | Very good: Cecil **only ever sees broker emails**, and the user turns it off by deleting the filter | Free (Cecil's own Gmail, IMAP or Gmail API on the owner's account); ~2 min setup with a guide | **Phase 2** |
| C. Gmail OAuth (full access) | "Sign in with Google" granting `gmail.readonly`, filtered with a search query | Weak: technically reads the whole mailbox; scary consent screen | Restricted scope: Google verification + CASA security assessment for more than 100 users. In testing mode, tokens expire every 7 days | **No** |
| D. "Claude's Gmail connector" | It works inside the Claude apps, for the person signed in to Claude | Not applicable: Cecil's server can't use it for your friends' accounts | - | Not possible for this case |

> Note on D: the Gmail connector you use in Claude is for you inside Claude. Cecil is its own server, so the
> right path is B (only broker emails reach Cecil) or A (you upload them).

## The flow (option B, the magic one)

1. Ajustes → "Conecta tu broker" → the user chooses GBM+, IBKR, Bitso, etc.
2. Cecil gives them **their own address** (`cecil.portafolio+k7f2q@gmail.com`) and a guide with a screenshot for each step:
   Gmail → Settings → Forwarding → Add address.
3. Gmail sends a confirmation code to that address. **Cecil receives it and shows it in the app**
   ("Your code is 123456 - paste it in Gmail"). Zero searching.
4. A Gmail filter `from:(@gbm.com OR @interactivebrokers.com ...)` → forward.
5. From then on every trade confirmation or statement arrives, Cecil reads it in seconds, and the user gets a
   notification in their inbox: "I detected: you bought 10 NVDA at $172.30 USD. Is that right?" ✔ / ✖.

## Privacy, explicitly (what we promise and how we deliver it)

| Promise | How it's enforced |
|---|---|
| Cecil only sees broker emails | The filter is the user's; the dedicated inbox only receives forwards; any email from a sender that isn't a known broker is discarded without reading the body |
| We keep the minimum | We store **trades, positions and balances**, never the email. The original is deleted after parsing (we only keep a hash so nothing is processed twice) |
| Account numbers never leave | Redacted (`****1234`) **before** sending anything to Claude and before saving |
| Nothing is saved without your OK | Each detection is "proposed" until the user confirms it (same as the profile's confirmed facts) |
| You can see and delete everything | "What Cecil knows about me" page: each document received, each trade, each position, with a delete button and a "Delete my whole portfolio" button |
| Not even the owner sees it | Admin and Analytics show costs and aggregates, **never other people's positions**. Written as a rule in code and in the terms |
| Shut it off in one click | Delete the Gmail filter = no more data arrives. In Cecil: "Disconnect" invalidates the personal address (new code) |
| Sent to Anthropic only what's needed | Only the already-redacted text of the trade; the Anthropic API doesn't train on API data |

## Data model (sketch)

- `portfolio_accounts` (user, broker, currency, masked label)
- `holdings` (account, ticker, qty, avg cost, currency, as of, source)
- `transactions` (account, date, type buy/sell/dividend/deposit, ticker, qty, price, fees, status proposed/confirmed)
- `inbound_documents` (user, broker, received_at, sha256, parsed_status, error) - **without the content**

## Parsing

1. Deterministic parsers for known formats (IBKR CSV/Flex, GBM+ trade confirmation, Bitso) - exact and free.
2. Fallback with Claude (Haiku, structured JSON output with a schema) for PDFs/screenshots, with validation:
   the quantities and amounts add up, the ticker exists, the date is plausible.
3. Everything goes into "proposed" until the user confirms.

## Phases

| Phase | What | Effort |
|---|---|---|
| 1 | Upload of statements/CSV/screenshots → positions → "My portfolio" with P&L in pesos + recommendations aware of the portfolio | 2-3 days |
| 2 | Personal forwarding address + guided setup + automatic code reading | 2-3 days |
| 3 | Alerts on real positions (stops/targets), dividends, monthly summary | 1-2 days |

## Open questions for Carlos

1. What brokers do your friends use? (to prioritize parsers: GBM+, IBKR, Bitso, Fidelity, Kuspit…)
2. Can you share **one sample** email/statement per broker (with numbers covered) to build the parsers?
3. Do we create the `cecil.portafolio@gmail.com` account (or a domain one, e.g. `portafolio@carlosbuesojr.com`)?
4. Do we start with phase 1 (upload) while we build phase 2?
