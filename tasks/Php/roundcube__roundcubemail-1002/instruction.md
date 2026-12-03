## Role

You are a senior php engineer working in the `roundcube/roundcubemail` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Remove attachments from stored messages

Mailboxes fill up with attachments nobody needs any more, and IMAP offers no way to delete just a
part of a message. Add a feature to Roundcube that removes attachments from a message stored on
the IMAP server: Roundcube stores a copy of the message in which each removed attachment is
replaced by a short notice, and deletes the original.

The feature has a storage API (for a single message) and a mail action (for one or many messages,
used by a new "Remove from message" entry in the attachment menu of the message view).

## 1. Storage API

Add `rcube_storage::remove_attachments($uid, $parts, $folder = null)`, which returns `false` in
`rcube_storage`, and implement it in `rcube_imap`.

- `$uid` is a message UID, or a UID-folder identifier as used in multi-folder search results
  (`<UID>-<folder>`, the folder in it takes precedence over `$folder`).
- `$folder` defaults to the current folder.
- `$parts` is a list of attachment identifiers, or the string `'*'`.
  - An **attachment identifier** is the `mime_id` of an entry of `rcube_message::$attachments` of
    that message. This includes the identifiers Roundcube gives to files it extracts from
    uuencoded message text (`uu.…`) and from `winmail.dat` (TNEF) parts (`winmail.…`).
  - `'*'` stands for every attachment the message view lists when the message is opened, except
    those that cannot be removed (see 1.6).
- It returns the UID of the new message (an integer), or `false` when nothing was changed.

### 1.1 The new message

The new message is stored in the folder of the original. It has exactly the flags and keywords the
original has (other than `\Recent`), and the same arrival time (`INTERNALDATE`).

### 1.2 Content of the new message

Every byte of the new message is the same as in the original, except for the removed attachments:

1. **A part of a multipart entity.** The part, i.e. everything from just after the line break that
   ends the boundary line before it up to just before the line break that precedes the next
   boundary line (or up to the end of the multipart body when the closing boundary line is
   missing), is replaced by the *notice part*: these lines, each ending in CRLF,

   ```
   Content-Type: text/plain; charset=UTF-8
   Content-Disposition: inline
   Content-Transfer-Encoding: 8bit

   ```

   followed by `Attachment removed: <name>` with no line break after it.
2. **The body of a non-multipart message**, i.e. of the whole message or of a message attached as
   `message/rfc822`. The `Content-Type`, `Content-Transfer-Encoding` and `Content-Disposition`
   fields are removed from the header of that message, the three header lines of the notice part
   are added after its last remaining field, and its body becomes `Attachment removed: <name>`
   with no line break after it.
3. **A uuencoded file.** In the decoded text of the part that contains it, the lines from its
   `begin` line through its `end` line are replaced by `Attachment removed: <name>` followed by the
   line break that ended the `end` line (if there was one). The text is then encoded again with the
   part's `Content-Transfer-Encoding`; the rest of the decoded text and the header of the part stay
   as they were.
4. **A file from a `winmail.dat` part.** The whole `winmail.dat` part is replaced as in item 1, and
   `<name>` is the name of the `winmail.dat` part.

`<name>` is the file name Roundcube gives the attachment (`rcube_message_part::$filename`), or its
MIME type (`rcube_message_part::$mimetype`) when it has none. Identifiers may be given in any
order and more than once. When an attachment is selected together with an attachment that
contains it (for example an attached message and a file of that message), only the containing
one is replaced.

### 1.3 The original

Once the new message is stored, the original is deleted the way Roundcube deletes messages, with
the user's settings for it: it is moved to the Trash folder (`trash_mbox`), which is created when
it does not exist. It is deleted permanently instead (flagged
`\Deleted` and expunged) when no Trash folder is configured, when the message is in the Trash
folder, or when it is in the Junk folder (`junk_mbox`) and `delete_junk` is enabled.

### 1.4 Failures

If any step fails, `remove_attachments()` returns `false` and the mailbox is left as it was: the
original is unchanged (content, flags and arrival time), and no new message remains.

### 1.5 Roundcube after the call

Roundcube shows the folder as if the new message had been there instead of the original, in the
same request and in later ones. If there is a current search result, it contains the new message
in place of the original. The current folder of the storage object stays as it was.

### 1.6 Requests that change nothing

`remove_attachments()` returns `false` and changes nothing when the message does not exist, when
no attachment is selected, when an identifier is not one of the message's attachment
identifiers, or when a selected attachment is within signed or encrypted content
(`multipart/signed`, `multipart/encrypted`, `application/pkcs7-mime`,
`application/x-pkcs7-mime`), the signature itself included. An attached message is an attachment
of its own, whatever it contains. With `'*'`, attachments within signed or encrypted content are
not selected, and the call returns `false` when no attachment remains selected.

## 2. Mail action

Add the AJAX action `strip-attachments` of the mail task (`rcmail_action_mail_strip_attachments`),
with these POST parameters:

- `_uid`: the messages, in any form other mail actions accept (`rcmail_action::get_uids()`): a UID,
  a comma-separated list, UID-folder identifiers, or `*` for all messages of the folder, or of the
  current search result when there is one.
- `_mbox`: the folder, defaulting to the current folder.
- `_part`: attachment identifiers (an array or a comma-separated string), or `*`. A selection of
  more than one message (including `_uid=*`) requires `_part=*`.
- `_search`: the current search request, as for other mail actions.

Every selected message is processed with `remove_attachments()`; a message that cannot be changed
is skipped. When at least one message was changed, the response calls the client function
`attachments_removed(old_id, new_id, folder)` for each changed message and shows a confirmation
message. The identifiers are UID-folder identifiers when the selection came from a multi-folder
search result or used that form, and plain UIDs otherwise.

When nothing was changed, the response shows a message and calls no `attachments_removed`: for a
single message an error, reporting server errors (such as an exceeded quota) the way other mail
actions do. An invalid request (no message, no attachment, or a list of attachments for more than
one message) shows an error and changes nothing.

A message for which the user allowed remote content in this session keeps that permission under
its new UID.

## Environment

The image contains a Dovecot IMAP server: run `dovecot` to start it on 127.0.0.1:143. It accepts
any user name with the password `pass` and has a mailbox quota of 2 MB per user.

## Requirements (observable behavior)

Every rule in the Task section above is a requirement and is graded: sections 1.1-1.6 for the storage API and section 2 for the mail action. Existing behaviour of Roundcube must not change.

## Interface

New API (all other names used by the tests are existing Roundcube API):

- `rcube_storage::remove_attachments($uid, $parts, $folder = null)` - returns `false` in `rcube_storage`.
- `rcube_imap::remove_attachments($uid, $parts, $folder = null)` - returns the new UID (int) or `false`.
- Mail action `strip-attachments`, class `rcmail_action_mail_strip_attachments` (AJAX, POST `_uid`, `_mbox`, `_part`, `_search`).
- Client function called by the response: `attachments_removed(old_id, new_id, folder)`.
- Notice text: `Attachment removed: <name>`; notice part header lines `Content-Type: text/plain; charset=UTF-8`,
  `Content-Disposition: inline`, `Content-Transfer-Encoding: 8bit`.

No other new names are required. The identifiers `__construct` and `__destruct` in the tests are PHP's
constructor and destructor of a test-only helper, and `_several` occurs only inside a MIME boundary
string (`=_several`); none of them is a name your implementation must provide.

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
