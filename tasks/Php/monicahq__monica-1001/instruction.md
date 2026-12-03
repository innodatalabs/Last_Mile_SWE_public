# Merging duplicate contacts, and reverting a merge

Monica has no way to merge duplicate contacts. Duplicates are common - a person typed in twice, a
contact imported from a phone that already existed, a vault member's own contact created next to an
existing card for the same person - and today the only way out is to copy everything by hand and
delete one of them, which loses relationships, history, reminders, files and anything else that is not
copied, and leaves address-book and calendar clients with stale cards and events.

Add the ability to **merge** one or more duplicate contacts into a surviving contact of the same vault:
everything the duplicates own or take part in ends up on the survivor, the duplicates disappear, and
the vault looks as if the person had always been entered once - in the application, in the vault's
CardDAV address book and in its CalDAV calendars (important dates and tasks). The merge is
all-or-nothing.

Also add the ability to **revert** a merge: the duplicates come back and take back what came from them,
while what happened to the survivor after the merge is preserved.

The complete behaviour is specified in the Requirements above; the classes, keys, route and exceptions are
in the Interface below.

# Requirements

## 1. Terms

- A merge has one **survivor** and one or more **duplicates**, all contacts of the same vault. The
  duplicates are given as an ordered list; "the first duplicate" below means the first in that order.
- A **member contact** is the contact a user of the vault is represented by in that vault (the contact
  `User::getContactInVault()` returns for that user and vault).
- **Blank** means `null`, or a text made only of whitespace.
- Comparisons that ignore case and surrounding whitespace are written "compared loosely".

## 2. Who may merge, and what is refused

1. The author must belong to the account, the vault must belong to the account, the survivor must be a
   contact of the vault, and the author must be allowed to edit the vault. These are checked the way
   every other contact service of the application checks them, with the same exceptions.
2. A merge needs at least one duplicate. A duplicate may not be listed twice and may not be the survivor;
   such input is refused with a validation exception.
3. Every duplicate must be a contact of the vault that is not deleted; otherwise the merge is refused
   with `ModelNotFoundException`.
4. At most one of the contacts taking part (the survivor and the duplicates) may be a member contact.
   A duplicate whose `can_be_deleted` is false may only be merged away when it is a member contact.
   Otherwise the merge is refused with `CantBeDeletedException`.
5. A refused merge changes nothing.

## 3. All or nothing

A merge either happens completely or not at all: if anything fails part-way, every change already made
by that merge is undone and the failure reaches the caller.

## 4. The survivor's own information

1. The survivor keeps every value it has. Each of its blank fields among first name, middle name, last
   name, nickname, maiden name, prefix, suffix, gender, pronoun, religion, template and avatar takes the
   value of the first duplicate whose value is not blank.
2. Company and job position go together: if the survivor has neither, it takes the company **and** the job
   position of the first duplicate that has either; otherwise it keeps its own two values.
3. The survivor is active (not archived) after the merge if it or any duplicate was active.
4. If a duplicate is a member contact, the survivor becomes that member's contact in the vault, and the
   survivor can no longer be deleted (`can_be_deleted` false).
5. The survivor is marked as updated at the time of the merge (`updated_at` and `last_updated_at`).

## 5. What the survivor receives

Everything a duplicate owns or takes part in is handed over to the survivor. Records are handed over one
for one and keep their own data and identifiers, except where section 6 says something is kept once.

1. **Owned records:** notes, calls, pets, goals, quick facts, mood tracking events, feed entries, tasks,
   important dates, reminders (with the notifications already scheduled for them), contact information,
   gifts, and every recorded occurrence of a life metric (with the time it was recorded).
2. **Documents and photos** attached to the duplicate, including its avatar file.
3. **Participation:** labels, groups, addresses, journal posts, life events and timeline events the
   duplicate takes part in.
4. **Loans:** the survivor takes the duplicate's place as lender or as borrower.
5. **Payments:** life events paid by the duplicate are paid by the survivor.
6. **Relationships:** every relationship that starts or ends at the duplicate starts or ends at the
   survivor instead. Each relationship keeps its type and its direction - who is related to whom.
7. **Per-user state:** how often each user has viewed the contact, and whether it is one of the user's
   favorites.

## 6. Kept once

After the merge the survivor does not hold the same thing twice. When the survivor and a duplicate (or two
duplicates) hold the same thing, the survivor's own copy is kept, or else the copy of the first duplicate
that held it; the other copies are removed.

1. **Labels, groups, journal posts, life events, timeline events:** the survivor takes part once. In a
   group both were in, the survivor keeps its own role.
2. **Addresses:** the same address, or an address of the same type whose line 1, line 2, city, province,
   postal code and country are equal when compared loosely, is linked to the survivor once; the survivor
   keeps its own link as it is (current or past address). An address that is no longer linked to any
   contact after this is removed.
3. **Contact information:** entries of the same type whose values are equal when compared loosely.
4. **Important dates:** a contact has at most one birthdate and at most one date of death. The survivor
   keeps its own; if it has none, it takes the first duplicate's; the other ones are removed. Other dates
   of the same type, with the same day, month and year and a loosely equal label, are kept once.
5. **Reminders:** reminders with a loosely equal label and the same day, month, year, type and frequency
   are kept once; the notifications scheduled for a removed reminder are removed with it.
6. **Loans:** the same loan with the same lender and the same borrower is recorded once. A loan between
   the survivor and a duplicate becomes a loan of the survivor to itself.
7. **Relationships:** a relationship that would relate the survivor to itself is removed; relationships
   with the same type, from the same contact, to the same contact, are kept once. Relationships that
   differ in type or direction are all kept.
8. **Per-user state:** one entry per user: the numbers of views are added up, and the contact is a favorite
   of the user if any of the merged contacts was.
9. Removed important dates and tasks are deleted the way the application deletes them.

## 7. The duplicates

1. After the merge every duplicate is deleted the way the application deletes contacts: it is no longer
   found among the vault's contacts, it no longer owns or takes part in anything, and no relationship
   starts or ends at it.
2. Its avatar is no longer set.

## 8. Several duplicates

Merging several duplicates in one call gives the same result as merging them one after the other, in the
order given, as one all-or-nothing operation (and as one merge for section 11).

## 9. Address book and calendars

The vault is published to CardDAV clients as an address book (one card per contact and per group) and to
CalDAV clients as two calendars (important dates, tasks).

1. After a merge, every card and every calendar object shows the merged state: the survivor's card
   describes the survivor as it is after the merge, group cards name their members as they are after the
   merge, and the events and tasks of the survivor point at the survivor.
2. A client that synchronised before the merge learns of every change with its next synchronisation:
   whatever the merge changed is reported changed, and whatever the merge removed (the duplicates' cards,
   removed dates and tasks) is reported deleted.
3. A merge does not hide from a client any change it has not received yet, including changes made before
   the merge.
4. A card fetched right after the merge describes the merged state, even if it was also fetched just before.

## 10. The stored card

The application keeps, for every contact, the vCard it was imported with or last exported with, and
exports from it: the properties the application writes itself are replaced on every export, the other
properties of the stored card are passed through unchanged. The properties the application writes itself
are `FN`, `N`, `NICKNAME`, `GENDER`, `CATEGORIES`, `ADR`, `ORG`, `TITLE`, `BDAY`, `TEL`, `EMAIL`, `IMPP`, `URL`,
`X-SOCIAL-PROFILE` and `REV`; `VERSION`, `PRODID`, `UID`, `SOURCE` and `KIND` identify the card.

1. Every other property of a duplicate's stored card is added to the survivor's stored card, so the
   survivor's card carries it, unless the survivor's card already has the same property (same name,
   parameters and value).
2. The survivor's card keeps its own identity: one `UID` (the survivor's), one `VERSION`, one `PRODID`,
   one `SOURCE`, one `REV`.

## 11. Reverting a merge

A merge is reverted by naming one of its duplicates. All duplicates of that merge come back.

1. The author must belong to the account, the vault must belong to the account, and the author must be
   allowed to edit the vault.
2. When no merge of the vault that has not been reverted yet has the named contact among its duplicates,
   the revert is refused with `ModelNotFoundException`. The most recent such merge is the one reverted.
3. The revert is refused with `ConsolidationCannotBeUndoneException` when a later merge of the vault that has not
   been reverted involves the survivor or any duplicate of this merge (that later merge must be reverted
   first), or when the survivor has been deleted since.
4. A revert is all or nothing, and a refused revert changes nothing.

What a revert does:

5. The duplicates are no longer deleted and are as they were before the merge (their own values and
   their avatar included), and everything the merge handed over from a duplicate belongs to that
   duplicate again; everything the merge removed (section 6) comes back as the same records,
   with the same identifiers; combined per-user state is split back; a member contact taken over by the
   survivor is the member's contact again; the survivor's values the merge changed (section 4.1 to 4.4)
   are as they were before the merge.
6. Later changes win: a value changed since the merge keeps its new value; a record deleted since the
   merge stays deleted; a record the survivor received after the merge stays with the survivor.
7. The survivor's stored card is as it was before the merge, unless it was replaced since.
8. Section 9 applies to a revert as it does to a merge: the cards of the duplicates, of the survivor and
   of the groups whose membership changes, and the dates and tasks that go back or come back, are
   reported changed to clients that synchronised before the revert, and every card and calendar object
   shows the reverted state.
9. A reverted merge cannot be reverted again; the contacts can be merged again.

## 12. Web route

`POST /vaults/{vault}/contacts/{contact}/consolidate` with the duplicates' ids in `duplicate_ids` merges them
into `{contact}` on behalf of the signed-in user and redirects to the survivor's contact page. Invalid
input comes back the way the application returns validation errors from its web routes.

## Environment

- The tests run on SQLite: `database/database-test.sqlite` (the `testing` connection set in phpunit.xml).
  It must be migrated before running tests, and again after you add or change a migration:
  `php artisan migrate --database=testing --env=testing --force`
  (or delete the file, `touch` it again and migrate, to start from scratch).
- Run tests with `php -d memory_limit=-1 vendor/bin/phpunit --no-coverage [path]`.
- The grader rebuilds the test database from the migrations in `database/migrations` before running the suite.

## Interface

## Merge service

```php
App\Domains\Contact\ManageContact\Services\ConsolidateContacts
```

A service like the application's other contact services (`(new ConsolidateContacts)->execute($data)`).

```php
public function execute(array $data): App\Models\Contact
```

| key | value |
|---|---|
| `account_id` | the author's account (uuid) |
| `author_id` | the user performing the merge (uuid) |
| `vault_id` | the vault (uuid) |
| `contact_id` | the survivor (uuid) |
| `duplicate_ids` | list of the duplicates' ids (uuids), in order |

Returns the survivor, as it is after the merge.

## Revert service

```php
App\Domains\Contact\ManageContact\Services\UndoContactConsolidation
```

```php
public function execute(array $data): App\Models\Contact
```

| key | value |
|---|---|
| `account_id` | the author's account (uuid) |
| `author_id` | the user performing the revert (uuid) |
| `vault_id` | the vault (uuid) |
| `contact_id` | one of the duplicates of the merge to revert (uuid) |

Returns the contact named by `contact_id`, as it is after the revert.

## Exceptions

| exception | when |
|---|---|
| `Illuminate\Validation\ValidationException` | invalid input (requirements 2.2) |
| `Illuminate\Database\Eloquent\ModelNotFoundException` | requirements 2.3, 11.2, and the existing permission checks |
| `App\Exceptions\NotEnoughPermissionException` | the author may not edit the vault (existing) |
| `App\Exceptions\CantBeDeletedException` | requirements 2.4 (existing) |
| `App\Exceptions\ConsolidationCannotBeUndoneException` | requirements 11.3 - **new**, a plain exception class in `app/Exceptions` |

## Web route

```
POST /vaults/{vault}/contacts/{contact}/consolidate
```

Route name `contact.consolidate.store`, registered with the other routes of a contact in `routes/web.php`.
Form field `duplicate_ids` (array of contact ids). Redirects to `contact.show` of the survivor.

## Storage

How merges are remembered for reverting is up to you. Migrations in `database/migrations` are run against
the test database before the tests run.
