/*
  The shapes the API sends and accepts.

  They mirror backend/app/models.py field for field, and the backend is the
  source of truth. docs/API.md explains each one.

  In a response every field listed is always present. A field with nothing in it
  is null or empty, never missing. The one exception is fields on an error.

  Times are ISO 8601 strings in UTC with milliseconds, such as
  2026-03-04T09:30:05.123Z. JavaScript's Date reads them as they are.
*/

/** The statuses of an application. Only draft and more_info_needed allow changes. */
export type ApplicationStatus =
  | "draft"
  | "in_review"
  | "more_info_needed"
  | "approved"
  | "declined";

/** The three results a review can end in. */
export type Outcome = "approved" | "declined" | "more_info_needed";

/** Every upload starts as processing and settles a few seconds later. */
export type DocumentStatus = "processing" | "accepted" | "rejected";

/** Why a document was rejected. */
export type RejectionReasonCode = "blurry" | "expired";

export type CheckName = "identity" | "address" | "screening";

export type CheckStatus = "pending" | "passed" | "failed" | "needs_attention";

/** Why a document is asked for when more information is needed. */
export type RequestReasonCode = "address_not_confirmed";

/**
 * Free-form. The API stores whatever your app sends and never checks what is
 * inside, so the keys are yours to choose.
 */
export type Details = Record<string, unknown>;

/**
 * The body for starting an application and for saving progress.
 *
 * Nothing else is allowed at the top level. Anything else you collect belongs
 * inside details.
 */
export type ApplicationInput = {
  /** On a save, a surname that is left out stays as it is, and null clears it. */
  surname?: string | null;
  /**
   * On a save, merged into what is already saved, at the top level only. A key
   * sent as null is removed. Leave details out when there is nothing to send. It
   * cannot be null.
   */
  details?: Details;
};

export type Rejection = {
  reason_code: RejectionReasonCode;
  /** Written for a developer. It is not customer copy. */
  message: string;
};

/**
 * What is known about an uploaded file. The file itself is never stored.
 *
 * It shares its name with the browser's own Document type. A file that imports
 * this one sees this one, and a file that does not sees the browser's.
 */
export type Document = {
  id: string;
  /** Free text chosen by your app, such as any_kind. The API has no list of kinds. */
  kind: string;
  /** The name the file was sent with. It decides whether the document is accepted. */
  filename: string;
  content_type: string;
  size_bytes: number;
  status: DocumentStatus;
  /** Null unless the status is rejected. */
  rejection: Rejection | null;
  uploaded_at: string;
  /** Null while the status is processing. */
  processed_at: string | null;
};

export type Check = {
  name: CheckName;
  status: CheckStatus;
};

/** One thing the customer is asked for when more information is needed. */
export type DocumentRequest = {
  /**
   * The kind of document asked for. This backend always sends any_kind. The kind
   * of the document uploaded in answer is not checked against it.
   */
  document_kind: string;
  reason_code: RequestReasonCode;
  /** Written for a developer. It is not customer copy. */
  message: string;
};

export type ApprovedDecision = {
  outcome: "approved";
  decided_at: string;
};

/** Final. Nothing about the application can change afterwards. */
export type DeclinedDecision = {
  outcome: "declined";
  decided_at: string;
  /** Written for a developer. It is not customer copy. */
  message: string;
};

/** The customer can change details and documents, then submit again. */
export type MoreInfoNeededDecision = {
  outcome: "more_info_needed";
  decided_at: string;
  requests: DocumentRequest[];
};

/**
 * One of three shapes, told apart by the outcome. The outcome always matches the
 * application's status.
 */
export type Decision = ApprovedDecision | DeclinedDecision | MoreInfoNeededDecision;

/** The account an approved application gets. Every part of it is invented. */
export type Account = {
  account_name: string;
  /** Always 00-00-00, which no real bank uses. */
  sort_code: string;
  /** Eight digits, worked out from the application's id. */
  account_number: string;
};

export type Application = {
  id: string;
  status: ApplicationStatus;
  surname: string | null;
  details: Details;
  /** Oldest first. */
  documents: Document[];
  /** Empty until the application is submitted. Then identity, address and screening. */
  checks: Check[];
  /** Null until a result arrives, and null again while a later submit is in review. */
  decision: Decision | null;
  /** Null unless the status is approved. */
  account: Account | null;
  created_at: string;
  updated_at: string;
  /** The time of the latest submit. Null until the first one. */
  submitted_at: string | null;
};

/** The wrapper around a list of applications. Newest first. */
export type ApplicationList = {
  items: Application[];
};

/** The body for delivering a result on demand. */
export type ResultInput = {
  outcome: Outcome;
};

/** What the health check sends back. */
export type Health = {
  status: "ok";
};

export type FieldError = {
  /** The field the message is about, such as kind or details. */
  field: string;
  /** Written for a developer. It is not customer copy. */
  message: string;
};

export type ErrorDetail = {
  /** A short name for what went wrong, such as application_locked. */
  code: string;
  /** Written for a developer. It is not customer copy. */
  message: string;
  /**
   * Only a validation_error has this. Every other error leaves it out. The
   * backend's model allows null here, though the API never sends it.
   */
  fields?: FieldError[] | null;
};

/** The body of every response that is not a success. */
export type ErrorResponse = {
  error: ErrorDetail;
};
