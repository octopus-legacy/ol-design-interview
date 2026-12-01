<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/death-tech-lockup-endorsed-on-dark.svg">
  <img src="assets/death-tech-lockup-endorsed-on-light.svg" alt="death.tech, part of octopuslegacy" height="36">
</picture>

`// design engineer interview · api reference`

# The backend API

The backend is finished and runs on your own machine. This page is the reference
for it: every endpoint, every shape, and the rules that decide what comes back.

Do not read it end to end. Look things up when you need them.

- [The basics](#the-basics)
- [Endpoints at a glance](#endpoints-at-a-glance)
- [Statuses, and which allow changes](#statuses-and-which-allow-changes)
- [Shapes](#shapes)
- [Endpoints in detail](#endpoints-in-detail)
- [How results are decided](#how-results-are-decided)
- [Delays](#delays)
- [Behaviour worth knowing before you build](#behaviour-worth-knowing-before-you-build)
- [Errors](#errors)
- [The example applications](#the-example-applications)
- [Try it from the terminal](#try-it-from-the-terminal)

---

## The basics

- `make dev` runs the API at `http://localhost:8000`. Every route is under `/api`.
- The app's dev server passes `/api` on to the API. From the app, call `/api/...`
  on the app's own address and there is no CORS to think about. A browser on any
  `localhost` port may also call the API directly.
- Bodies are JSON in both directions, with two exceptions. An upload is a
  multipart form, and removing a document sends back no body at all.
- There is no sign-in.
- No route ends in a slash. `/api/applications/` is a 404.
- Times are ISO 8601 strings in UTC with milliseconds, such as
  `2026-03-04T09:30:05.123Z`. JavaScript's `Date` reads them as they are.
- Ids look like `app_7c1e5a9d03b2` and `doc_91b4e07a2c5d`.
- `frontend/src/api.ts` and `frontend/src/types.ts` are a typed client for every
  endpoint here.
- <http://localhost:8000/docs> has interactive docs. That page loads its scripts
  and styles from the internet. <http://localhost:8000/openapi.json> holds the
  same description as JSON and is served by the API itself.

## Endpoints at a glance

| Method   | Path                                                     | What it does                          | On success                   |
| -------- | -------------------------------------------------------- | ------------------------------------- | ---------------------------- |
| `GET`    | `/api/health`                                            | Says the API is up                    | `200` `{"status": "ok"}`     |
| `POST`   | `/api/applications`                                      | Start an application                  | `201` an application         |
| `GET`    | `/api/applications`                                      | Every application, newest first       | `200` `{"items": [...]}`     |
| `GET`    | `/api/applications/{application_id}`                     | Read one application                  | `200` an application         |
| `PATCH`  | `/api/applications/{application_id}`                     | Save progress                         | `200` an application         |
| `POST`   | `/api/applications/{application_id}/documents`           | Upload a document                     | `201` a document             |
| `DELETE` | `/api/applications/{application_id}/documents/{document_id}` | Remove a document                 | `204` and no body            |
| `POST`   | `/api/applications/{application_id}/submit`              | Submit for review                     | `202` an application         |
| `POST`   | `/api/dev/applications/{application_id}/result`          | Developer tool. Deliver a result now  | `200` an application         |
| `POST`   | `/api/dev/reset`                                         | Developer tool. Put the examples back | `200` `{"items": [...]}`     |

Anything that is not a success is an error in [one shape](#errors).

## Statuses, and which allow changes

An application is always in one of five statuses.

```text
                            +--> approved
draft --submit--> in_review +--> declined
                      ^     +--> more_info_needed
                      |                 |
                      +-----submit------+
```

| Status             | What it means                                  | Save, upload, remove and submit    |
| ------------------ | ---------------------------------------------- | ---------------------------------- |
| `draft`            | Started and not yet submitted                  | Allowed                            |
| `in_review`        | Submitted. The checks are running              | Refused, `409 application_locked`  |
| `more_info_needed` | A result arrived, and it asks for something more | Allowed                          |
| `approved`         | A result arrived, and it is a yes. Final       | Refused, `409 application_locked`  |
| `declined`         | A result arrived, and it is a no. Final        | Refused, `409 application_locked`  |

Reading is allowed in every status.

## Shapes

Every field listed is always present. A field with nothing in it is `null` or
empty, never missing. The one exception is `fields` on an error.

### Application

```json
{
  "id": "app_9b1f0c3a7d2e",
  "status": "draft",
  "surname": null,
  "details": {},
  "documents": [],
  "checks": [],
  "decision": null,
  "account": null,
  "created_at": "2026-03-04T09:30:05.123Z",
  "updated_at": "2026-03-04T09:30:05.123Z",
  "submitted_at": null
}
```

| Field          | Type                                 | Notes                                                                                             |
| -------------- | ------------------------------------ | ------------------------------------------------------------------------------------------------- |
| `id`           | string                               |                                                                                                   |
| `status`       | string                               | `draft`, `in_review`, `more_info_needed`, `approved` or `declined`                                |
| `surname`      | string or `null`                     | Kept exactly as sent. It decides the result of a submit. See [how results are decided](#how-results-are-decided) |
| `details`      | object                               | Whatever your app sends. See below                                                                |
| `documents`    | list of [documents](#document)       | Oldest first                                                                                      |
| `checks`       | list of [checks](#check)             | Empty until the application is submitted. Then `identity`, `address` and `screening`, in that order |
| `decision`     | a [decision](#decision) or `null`    | `null` until a result arrives, and `null` again while a later submit is in review                 |
| `account`      | an [account](#account) or `null`     | `null` unless the status is `approved`                                                            |
| `created_at`   | string                               |                                                                                                   |
| `updated_at`   | string                               | Moves on a save, an upload, a removal, a submit and a result. It does not move when a check or a document settles |
| `submitted_at` | string or `null`                     | The time of the latest submit                                                                     |

**The keys inside `details` are entirely your choice.** The API stores any JSON
object and never looks inside it. It has no list of expected keys and no required
ones. What to collect is the question in the brief, and the backend does not
answer it.

### Document

What is known about an uploaded file. The file itself is never stored.

```json
{
  "id": "doc_4e52bdcbe38f",
  "kind": "any_kind",
  "filename": "blurry.png",
  "content_type": "image/png",
  "size_bytes": 82606,
  "status": "rejected",
  "rejection": {
    "reason_code": "blurry",
    "message": "The file name contains blurry, so the document is treated as too blurry to read."
  },
  "uploaded_at": "2026-03-04T09:31:00.000Z",
  "processed_at": "2026-03-04T09:31:04.000Z"
}
```

| Field          | Type             | Notes                                                                    |
| -------------- | ---------------- | ------------------------------------------------------------------------ |
| `id`           | string           |                                                                          |
| `kind`         | string           | Free text chosen by your app. The API has no list of kinds               |
| `filename`     | string           | The name the file was sent with. It decides the result                   |
| `content_type` | string           | `image/png`, `image/jpeg` or `application/pdf`                           |
| `size_bytes`   | integer          |                                                                          |
| `status`       | string           | `processing`, `accepted` or `rejected`. Every upload starts as `processing` |
| `rejection`    | object or `null` | `null` unless the status is `rejected`                                   |
| `uploaded_at`  | string           |                                                                          |
| `processed_at` | string or `null` | `null` while the status is `processing`                                  |

A rejection has a `reason_code`, which is `blurry` or `expired`, and a `message`.

### Check

```json
{ "name": "identity", "status": "passed" }
```

`name` is `identity`, `address` or `screening`. `status` is `pending`, `passed`,
`failed` or `needs_attention`.

Each result leaves the checks in one pattern:

| Result                         | `identity` | `address`         | `screening` |
| ------------------------------ | ---------- | ----------------- | ----------- |
| `approved`                     | `passed`   | `passed`          | `passed`    |
| `declined`                     | `passed`   | `passed`          | `failed`    |
| `more_info_needed`             | `passed`   | `needs_attention` | `passed`    |
| No result, still `in_review`   | `passed`   | `passed`          | `pending`   |

### Decision

One of three shapes. `outcome` tells them apart, and it always matches the
application's status.

```json
{ "outcome": "approved", "decided_at": "2026-03-04T09:30:11.123Z" }
```

```json
{
  "outcome": "declined",
  "decided_at": "2026-03-04T09:30:11.123Z",
  "message": "The screening check failed, so the application was declined. This is final and nothing about the application can change."
}
```

```json
{
  "outcome": "more_info_needed",
  "decided_at": "2026-03-04T09:30:11.123Z",
  "requests": [
    {
      "document_kind": "any_kind",
      "reason_code": "address_not_confirmed",
      "message": "The address check could not confirm the address. Upload a new document, then submit again. Any upload that is accepted answers this, whatever its kind."
    }
  ]
}
```

This backend always sends that one request, word for word. The `kind` of the
document uploaded in answer is not checked against `document_kind`.

### Account

Only on an approved application. Every part of it is invented.

```json
{
  "account_name": "Example Current Account",
  "sort_code": "00-00-00",
  "account_number": "10182385"
}
```

`account_name` and `sort_code` are always those two values. `account_number` is
eight digits worked out from the application's id, so it is the same on every
read.

### Error

```json
{
  "error": {
    "code": "validation_error",
    "message": "The request is not valid. The fields list says what to change.",
    "fields": [{ "field": "kind", "message": "kind cannot be blank." }]
  }
}
```

`fields` is only there on a `validation_error`. Every code is listed under
[errors](#errors).

## Endpoints in detail

### `GET /api/health`

Returns `200` and `{"status": "ok"}`.

### `POST /api/applications`

Starts an application. The body is optional. With no body the application starts
empty.

```json
{ "surname": "Example", "details": { "any_key": "any value" } }
```

| Field     | Type             | Notes                                              |
| --------- | ---------------- | -------------------------------------------------- |
| `surname` | string or `null` | Optional                                           |
| `details` | object           | Optional. A key sent as `null` is left out         |

Returns `201` and the [application](#application), with the status `draft`.

Errors: `422 validation_error`. Any top-level field other than `surname` and
`details` is refused, so a field sent at the top level by mistake is not silently
dropped. It belongs inside `details`.

### `GET /api/applications`

Returns `200` and `{"items": [...]}`, a list of every
[application](#application), newest first.

### `GET /api/applications/{application_id}`

Returns `200` and the [application](#application).

Errors: `404 application_not_found`.

### `PATCH /api/applications/{application_id}`

Saves progress. Allowed while the status is `draft` or `more_info_needed`. The
body is required and has the same two fields as starting an application. `{}` is
a valid body.

- **`surname`** left out stays as it is. Sent as `null`, it is cleared.
- **`details`** are merged into what is saved, at the top level only.
  - A key you send replaces the saved key whole, even when its value is an object
    or a list.
  - A key you leave out stays as it is.
  - A key sent as `null` is removed.
  - A `null` deeper down is kept as `null`.

| Saved before                           | Sent as `details`               | Saved after                              |
| -------------------------------------- | ------------------------------- | ---------------------------------------- |
| `{"a": 1, "b": {"x": 1, "y": 2}}`      | `{"b": {"z": 3}, "c": "new"}`   | `{"a": 1, "b": {"z": 3}, "c": "new"}`    |
| `{"a": 1, "b": {"z": 3}, "c": "new"}`  | `{"a": null}`                   | `{"b": {"z": 3}, "c": "new"}`            |

Returns `200` and the whole [application](#application).

Errors: `422 validation_error`, `404 application_not_found`,
`409 application_locked`.

### `POST /api/applications/{application_id}/documents`

Uploads one document. Allowed while the status is `draft` or `more_info_needed`.

The body is a multipart form with two parts:

| Part   | What it is | Notes                                                                             |
| ------ | ---------- | --------------------------------------------------------------------------------- |
| `file` | A file     | PNG, JPEG or PDF, up to 10 MB. Its name can be at most 255 characters             |
| `kind` | Text       | What the document is. Free text chosen by your app, at most 100 characters, not blank. Spaces around it are removed |

One file per request. A form with more than one part named `file` is refused
with a `422 validation_error` on the field `file`. To upload two files, make two
requests. A form with more than one part named `kind` is refused the same way,
on the field `kind`.

In the browser, build a `FormData` object and send it as the body. Leave the
`Content-Type` header unset and the browser writes it in full.

Returns `201` and the [document](#document), not the application. Its status is
`processing`. Read the application to see it settle.

The type is taken from what the browser sends with the file. The backend never
looks inside a file. It counts the bytes and discards them.

Errors: `422 validation_error`, `415 unsupported_file_type`,
`413 file_too_large`, `404 application_not_found`, `409 application_locked`.

### `DELETE /api/applications/{application_id}/documents/{document_id}`

Removes a document. Allowed while the status is `draft` or `more_info_needed`.

Returns `204` and **no body**. There is nothing to parse.

Errors: `404 application_not_found`, `404 document_not_found`,
`409 application_locked`.

### `POST /api/applications/{application_id}/submit`

Submits the application for review. Allowed while the status is `draft` or
`more_info_needed`. There is no body.

The application needs a surname and nothing else. The API does not check
`details` or the documents. A surname that is only spaces counts as missing.

Returns `202` and the [application](#application). Its status is `in_review`,
its three checks are `pending` and its `decision` is `null`. The result comes
later. See [how results are decided](#how-results-are-decided).

Errors: `422 surname_required`, `404 application_not_found`,
`409 application_locked`.

### `POST /api/dev/applications/{application_id}/result`

A developer tool. A customer would never reach it. It delivers a result at once
to an application that is `in_review`, whatever the surname would have given.
`make result` does the same from the terminal.

```json
{ "outcome": "declined" }
```

`outcome` is `approved`, `declined` or `more_info_needed`. The body is required.

Returns `200` and the [application](#application), already in its new status.

Errors: `422 validation_error`, `404 application_not_found`,
`409 not_in_review`.

### `POST /api/dev/reset`

A developer tool. Puts back the five
[example applications](#the-example-applications) and removes everything else.
There is no body. `make reset` does the same from the terminal.

Returns `200` and `{"items": [...]}`, the list as it now stands.

## How results are decided

Nothing is checked for real. Two simple rules decide every result, so you can
reach any state on purpose.

### The surname decides the result of a submit

| Surname       | Result                                                    |
| ------------- | --------------------------------------------------------- |
| `pass`        | `approved`                                                |
| `fail`        | `declined`                                                |
| `info`        | `more_info_needed`                                        |
| Anything else | None. The status stays `in_review` for ever               |

Matching ignores capitals and the spaces around the surname, so `PaSs` counts as
`pass`, with or without spaces around it. The whole surname has to match, so
`Passmore` does not.

After a submit, the checks settle one at a time. With the default delay of 6
seconds:

| Time after the submit | What changes                                                        |
| --------------------- | ------------------------------------------------------------------- |
| 0 seconds             | `in_review`. All three checks are `pending`                         |
| 2 seconds             | `identity` becomes `passed`                                         |
| 4 seconds             | `address` becomes `passed`, or `needs_attention` for the surname `info` |
| 6 seconds             | `screening` settles and the result arrives with it                  |

For any other surname the first two checks pass, `screening` stays `pending` and
no result arrives. That is how the backend is meant to behave. To end the wait,
deliver a result yourself with `make result` or the developer route above.

### After more information is needed

An application that is `more_info_needed` can change again. What the next submit
gives depends on the documents:

- If a document has been uploaded since the result arrived, and its file name is
  one that is accepted, the next submit is `approved`, whatever the surname. A
  document that is still `processing` counts.
- If not, the surname decides again.

### The file name decides the result of an upload

| File name                              | Result                                     |
| -------------------------------------- | ------------------------------------------ |
| Contains `blurry`                      | `rejected`, with the reason code `blurry`  |
| Contains `expired`                     | `rejected`, with the reason code `expired` |
| Anything else                          | `accepted`                                 |

Capitals make no difference. A name containing both words is rejected as
`blurry`. The three files in `sample-documents/` give one of each: `clear.png`,
`blurry.png` and `expired.png`.

Every upload is `processing` first and settles 4 seconds later by default.

## Delays

Two environment variables set how long things take. Each is a number of seconds,
zero or more, and decimals are allowed.

| Variable                 | Default | What it sets                                         |
| ------------------------ | ------- | ---------------------------------------------------- |
| `RESULT_DELAY_SECONDS`   | `6`     | The time between a submit and its result             |
| `DOCUMENT_DELAY_SECONDS` | `4`     | The time an upload stays `processing`                |

Set them where the API starts:

```bash
RESULT_DELAY_SECONDS=20 DOCUMENT_DELAY_SECONDS=1 make dev
```

The first two checks always settle a third and two thirds of the way to the
result. A submit or an upload keeps the delay that was set when it was made. A
value that is not a number, or is below zero, makes a submit or an upload fail
with a `500 internal_error`.

A delay of `0` means no wait at all. With `DOCUMENT_DELAY_SECONDS=0` an upload
answers `201` with the document already `accepted` or `rejected`. With
`RESULT_DELAY_SECONDS=0` a submit that leads to a result answers `202` with that
result already in place, for example any submit with the surname `pass`, `fail`
or `info`. A submit that leads to none still answers `in_review`, with its first
two checks already `passed`. The rest of this page describes what happens when
there is a wait.

Time is the real clock. Nothing is sped up or simulated, so a 6 second wait takes
6 seconds.

## Behaviour worth knowing before you build

- **Results arrive later, and nothing is pushed.** A submit answers at once with
  `in_review`. An upload answers at once with `processing`. There is no web
  socket, no event stream and no callback. The app asks again, by reading the
  application, until the status has changed. How often it asks is your decision.
- **Some applications never get a result.** Any surname other than `pass`, `fail`
  or `info` stays `in_review` until you deliver a result yourself. This is
  deliberate.
- **Saving merges, at the top level only.** See
  [`PATCH`](#patch-apiapplicationsapplication_id). Send a nested object whole
  each time.
- **Unknown top-level fields are refused.** Only `surname` and `details` sit at
  the top level. Everything else you collect goes inside `details`.
- **JSON needs its header.** Send `Content-Type: application/json` with a JSON
  body. Without it the body is not read as JSON and the answer is a `422`.
- **Uploads are multipart, one file per request.** Do not set `Content-Type`
  yourself. To upload two files, make two requests. Send `kind` once too.
- **An upload answers with the document, not the application.**
- **Removing a document answers `204` with no body.** Code that parses every
  response as JSON will fail on it.
- **Only `draft` and `more_info_needed` allow changes.** In any other status a
  save, an upload, a removal or a submit is a `409 application_locked`.
- **`decision` goes back to `null`** when an application that needed more
  information is submitted again.
- **`updated_at` is not a signal for everything.** It does not move when a check
  or a document settles.
- **Error messages are written for a developer.** So are the messages inside a
  decision and a rejection. The words a customer reads are yours to write. Use
  the codes to decide what to say.
- **Data lasts.** Applications are kept in `data/app.db` and are still there
  after a restart. `make reset` puts back the examples and removes the rest.

## Errors

Every response that is not a success has the same shape:

```json
{ "error": { "code": "application_locked", "message": "..." } }
```

| Status | Code                    | When                                                                               |
| ------ | ----------------------- | ---------------------------------------------------------------------------------- |
| `400`  | `bad_request`           | The body could not be read at all, for example a JSON body that is not UTF-8 text  |
| `403`  | `origin_not_allowed`    | A request that changes data, sent by a page that is not on `localhost` or `127.0.0.1` |
| `404`  | `application_not_found` | No application has this id. A reset removes every application except the examples |
| `404`  | `document_not_found`    | The application has no document with this id                                       |
| `404`  | `not_found`             | No route matches, for example a path with a trailing slash                         |
| `405`  | `method_not_allowed`    | The path exists but not with this method                                           |
| `409`  | `application_locked`    | A change to an application that is `in_review`, `approved` or `declined`           |
| `409`  | `not_in_review`         | A result delivered to an application that is not `in_review`                       |
| `413`  | `file_too_large`        | The file is over 10 MB                                                             |
| `415`  | `unsupported_file_type` | The file is not a PNG, a JPEG or a PDF                                             |
| `422`  | `validation_error`      | The request is not valid. `fields` says what to change                             |
| `422`  | `surname_required`      | A submit when the application has no surname                                       |
| `500`  | `internal_error`        | The API hit something unexpected. The traceback is in the terminal running it      |

A `validation_error` has a `fields` list. Each item has a `field` and a
`message`. `field` is the name of the field or form part at fault, such as
`surname`, `details`, `outcome`, `file` or `kind`. It is `body` when the problem
is with the body as a whole, for example JSON with a mistake in it.

The errors listed under each endpoint above are the ones that belong to it. Five
are left out there, because they are not tied to one endpoint: `400 bad_request`,
`403 origin_not_allowed`, `404 not_found`, `405 method_not_allowed` and
`500 internal_error`. Any route that takes a body can answer with a
`400 bad_request`.

Only a page on `localhost` or `127.0.0.1` can change data. A browser says which
page sent a request in the `Origin` header. A `POST`, `PATCH` or `DELETE` whose
`Origin` is anywhere else gets a `403 origin_not_allowed`, whether it is sent to
the API or to the app's dev server. A request with no `Origin` header is
accepted, so `curl` works as it is. Reading is never refused this way. The app
does not meet this error while it is open on `localhost` or `127.0.0.1`.

One answer is outside this shape. A page that is not on `localhost` or
`127.0.0.1` cannot call the API directly. The browser's preflight request from
such a page gets a plain-text `400` from the framework, before the API runs. A
call to `/api/...` on the app's own address never meets this.

An upload is checked before the application is looked up. A bad upload to an id
that does not exist reports the problem with the upload.

## The example applications

`make generate` and `make reset` both leave exactly these five, one in each
status. Everyone in them is invented.

| Id                 | Status             | Surname       | Documents                         |
| ------------------ | ------------------ | ------------- | --------------------------------- |
| `app_7c1e5a9d03b2` | `draft`            | `Arkwright`   | One, `clear.png`, accepted        |
| `app_2f8b6d4e91a7` | `in_review`        | `Okoro`       | None                              |
| `app_e40a3c7f15d8` | `more_info_needed` | `Marlowe`     | One, `blurry.png`, rejected       |
| `app_b58d2e6a47c1` | `approved`         | `Fairweather` | None                              |
| `app_09f3a1c6e2b4` | `declined`         | `Pettigrew`   | None                              |

None of these surnames decides a result, so each example stays as it is until you
do something to it. The one that is `in_review` waits until you deliver a result.

Each example has one key inside `details`, and two have a document with a
made-up `kind`. Those are examples only, not a list to follow.

## Try it from the terminal

With `make dev` running, from the root of the repo. This takes the example draft
through a request for more information to an approval. Each result takes 6
seconds to arrive, so the block waits 7 seconds after each submit and takes
about 15 seconds in all.

```bash
A=localhost:8000/api/applications/app_7c1e5a9d03b2

curl $A
curl -X PATCH $A \
  -H 'Content-Type: application/json' \
  -d '{"surname": "info", "details": {"any_key": "any value"}}'
curl -X POST $A/submit
sleep 7
curl $A
curl -X POST $A/documents \
  -F kind=any_kind -F file=@sample-documents/clear.png
curl -X POST $A/submit
sleep 7
curl $A
make reset
```

What each step answers, in order:

| Step | Answer |
| --- | --- |
| `curl $A` | The example draft |
| The `PATCH` | `200`, with the surname `info` saved |
| The first submit | `202`, and the status is `in_review` |
| `curl $A`, after the wait | The status is `more_info_needed` |
| The upload | `201` and the document, which is `processing` |
| The second submit | `202`, and the status is `in_review` again |
| `curl $A`, after the wait | The status is `approved`, with an account |
| `make reset` | Puts the examples back |
