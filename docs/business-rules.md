# Business rules

## Brands and roles

- A user sees only brands they belong to.
- Viewer reads. Editor also manages contacts, lists, templates and drafts.
  Sender also sends, schedules, cancels and test-sends. Admin also manages
  members and sender settings. A superuser creates brands and users.
- A superuser acts as Admin of every brand without being a member. Accounts are
  created in the Django admin.
- Admins add members who already have an account, by email. A brand keeps at
  least one Admin through the API.
- Brands are deactivated, never deleted. An inactive brand is hidden from its
  members.

## Sender accounts

- Members see name, channel and provider. Only Admins see settings or change
  them.
- Passwords and keys are encrypted and never returned. Leaving one empty keeps
  the saved value.
- Changing an SMTP server, port, security or username needs the password again,
  so a saved password cannot be redirected.

## Brand accent colour

- Optional, stored as `#RRGGBB`; anything else is rejected.

## Addresses

- Phone numbers are stored in international (E.164) form, using the brand's
  country for local numbers. A local number missing its leading zero is refused
  unless the importer asks for it to be added.
- Email addresses are compared case-insensitively.

## Consent

- Every import records, for each channel, who confirmed permission, when, and
  the source. Without confirmation the import is refused.
- Manual entry records the same.
- A contact with no consent for a channel is not messaged on it.
- Consent belongs to the address. A changed number or email needs it again.

## Import

- CSV, XLSX (first sheet) or pasted text: at most 20,000 rows and 5 MB.
- Columns are read from a header row (`name`, `phone`, `email`); without one,
  each value is recognised by its shape.
- Preview saves nothing and reports the same counts as the import.
- An existing contact only has blank fields filled. Nothing is overwritten.
- A row is skipped with a reason if an address is invalid, repeats an earlier
  row, or its number and email belong to different contacts.

## Suppression

- Per brand and per channel. Staff may block both at once.
- Always wins over consent. Importing never removes it.
- Checked when the audience is built and again just before each send.
- An unsubscribe blocks only that channel for that brand. Other brands are not
  affected.
- Editors add entries, one or many at once. A file with a header row is read
  from its phone and email columns only; anything else that looks like an
  address and is not valid is reported. Removing any entry needs a brand
  admin and a reason; the removed entry stays as history.

## Content

- Placeholders: `{{first_name}}`, `{{full_name}}`, `{{brand}}`. An unknown
  `{{name}}` is rejected. Single braces are ordinary text.
- A missing name becomes "Customer".
- Email HTML is sanitised when saved. Values filled into it are escaped.
- The subject is a single line.
- Styles that could load or run something are refused. Placeholders cannot be
  used in links or styles.
- An SMS has at most 1,600 characters.
- Every marketing email carries an unsubscribe link.
- Opening the link changes nothing; the person confirms. A mail program's
  one-click button unsubscribes directly. Links never expire.
- A mail server on a private address is refused.

## Summaries

- Periods are today, 7 days (default), 30 days and all, in the brand's
  timezone. Campaign, contact and do-not-message counts are current totals.
- Failure rate is failed / (sent + failed), and empty until one finishes.
- A campaign is stalled when the scheduler is over five minutes late, or its
  queued messages are not being picked up.

## Campaigns

- Status: `DRAFT` → `SCHEDULED` → `SENDING` → `COMPLETED`, or `CANCELLED`.
- Audience: all contacts of the brand, chosen lists, or chosen contacts.
- Messages are released in batches, by default 100 every 60 seconds.
- Only drafts and scheduled campaigns can be edited. Content and audience are
  fixed when sending starts.
- One message per address, even if a contact is in several lists.
- Skipped recipients are recorded with a reason.
- `COMPLETED` means every message has a final result, not that it was queued.
- Cancel is allowed until completion. It stops messages not yet claimed; a
  message already sending keeps its real result.
- Times are entered and shown in the brand's timezone. A warning is returned
  when the chosen time falls in quiet hours.
- A scheduled campaign that fails to start does not block other campaigns.
- "Send now" is a campaign scheduled for now; the scheduler starts it.
- A campaign keeps its own copy of the content.
- Changing a scheduled campaign needs a Sender. Only drafts can be deleted.
- A sender or list used by an unfinished campaign cannot be deleted.
- A campaign of a deactivated brand waits.

## Messages

- Status: `WAITING` → `QUEUED` → `SENDING` → `SENT` or `FAILED`.
- A safe retry returns `SENDING` → `QUEUED`, a limited number of times, then
  `FAILED`.
- Suppression found after the claim gives `SENDING` → `SKIPPED`.
- `WAITING` and `QUEUED` may become `SKIPPED` or `CANCELLED`.
- A retry is not made once the campaign is cancelled.
- `SENT` means the provider accepted it, not that it was delivered.
- Retry only when the provider certainly did not accept the message. A timeout
  after sending, or an unclear gateway response, is not retried.
