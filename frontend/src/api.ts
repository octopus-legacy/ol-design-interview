/*
  A small client for the backend, with one function for each endpoint.
  docs/API.md is the full reference, and the shapes are in types.ts.

  Every call goes to a relative /api path. The app's dev server passes those on
  to the API, so there is no address to set and no CORS to think about.

  A call that fails throws an ApiError. The messages in an error are written for
  a developer. They are not customer copy. The words a customer sees are yours
  to write.

  Nothing is pushed from the API. To see a document settle or a result arrive,
  read the application again.
*/

import type {
  Application,
  ApplicationInput,
  ApplicationList,
  Document,
  ErrorDetail,
  ErrorResponse,
  FieldError,
  Health,
  Outcome,
  ResultInput,
} from "./types";

/**
 * The one error every function here throws.
 *
 * Most of the time the status, code, message and fields come straight from the
 * API's error body. Two codes are made here, for when there is no such body:
 *
 * - network_error: no answer arrived at all. The status is 0.
 * - unexpected_response: an answer arrived, and its body was not what the API
 *   sends. This is what a stopped API looks like from the app, because the dev
 *   server answers for it with an empty 500.
 */
export class ApiError extends Error {
  /** The HTTP status, such as 409. It is 0 when no answer arrived. */
  readonly status: number;
  /** A short name for what went wrong, such as application_locked. Branch on this. */
  readonly code: string;
  /** What to change in each field. Empty unless the code is validation_error. */
  readonly fields: FieldError[];

  constructor(
    status: number,
    code: string,
    message: string,
    fields: FieldError[] = [],
    cause?: unknown,
  ) {
    super(message, cause === undefined ? undefined : { cause });
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

/**
 * GET /api/health
 *
 * Says whether the API is up. It can be called at any time. No application is
 * involved, so no status matters.
 */
export function health(): Promise<Health> {
  return request("GET", "/api/health");
}

/**
 * POST /api/applications
 *
 * Starts an application. It can be called at any time. The surname and details
 * are both optional. The new application has the status draft.
 */
export function startApplication(input: ApplicationInput = {}): Promise<Application> {
  return request("POST", "/api/applications", withoutNullDetails(input));
}

/**
 * GET /api/applications
 *
 * Reads every application, in every status, newest first. The list is inside
 * items.
 */
export function listApplications(): Promise<ApplicationList> {
  return request("GET", "/api/applications");
}

/**
 * GET /api/applications/{application_id}
 *
 * Reads one application. Allowed in every status. Call it again to see a
 * document settle, a check settle or a result arrive.
 */
export function getApplication(applicationId: string): Promise<Application> {
  return request("GET", applicationPath(applicationId));
}

/**
 * PATCH /api/applications/{application_id}
 *
 * Saves progress. Allowed while the status is draft or more_info_needed. In any
 * other status it fails with 409 application_locked.
 *
 * A surname that is left out stays as it is, and null clears it. Details are
 * merged into what is saved, at the top level only, and a key sent as null is
 * removed.
 */
export function saveProgress(
  applicationId: string,
  changes: ApplicationInput,
): Promise<Application> {
  return request("PATCH", applicationPath(applicationId), withoutNullDetails(changes));
}

/**
 * POST /api/applications/{application_id}/documents
 *
 * Uploads one document. Allowed while the status is draft or more_info_needed.
 *
 * kind is free text that says what the document is, such as any_kind. The API
 * has no list of kinds. The file has to be a PNG, JPEG or PDF of up to 10 MB,
 * and each request takes one file.
 *
 * The answer is the document, not the application. It starts as processing and
 * settles a few seconds later, so read the application to see how it ends.
 */
export function uploadDocument(applicationId: string, file: File, kind: string): Promise<Document> {
  const form = new FormData();
  form.append("file", file);
  form.append("kind", kind);
  return request("POST", `${applicationPath(applicationId)}/documents`, form);
}

/**
 * DELETE /api/applications/{application_id}/documents/{document_id}
 *
 * Removes a document. Allowed while the status is draft or more_info_needed.
 * The answer is a 204 with no body, so nothing is returned.
 */
export async function removeDocument(applicationId: string, documentId: string): Promise<void> {
  const path = `${applicationPath(applicationId)}/documents/${encodeURIComponent(documentId)}`;
  // There is no body to read.
  await send("DELETE", path);
}

/**
 * POST /api/applications/{application_id}/submit
 *
 * Submits the application for review. Allowed while the status is draft or
 * more_info_needed, and the application needs a surname.
 *
 * The answer has the status in_review. What happens next depends on the
 * surname, and docs/API.md explains how. Read the application again to see it.
 */
export function submitApplication(applicationId: string): Promise<Application> {
  return request("POST", `${applicationPath(applicationId)}/submit`);
}

/**
 * POST /api/dev/applications/{application_id}/result
 *
 * A developer tool. A customer would never reach it. Delivers a result at once.
 * Allowed only while the status is in_review. In any other status it fails with
 * 409 not_in_review. `make result` does the same from the terminal.
 */
export function deliverResult(applicationId: string, outcome: Outcome): Promise<Application> {
  const body: ResultInput = { outcome };
  return request("POST", `/api/dev/applications/${encodeURIComponent(applicationId)}/result`, body);
}

/**
 * POST /api/dev/reset
 *
 * A developer tool. Puts back the example applications and removes everything
 * else, whatever status anything is in. `make reset` does the same from the
 * terminal.
 */
export function reset(): Promise<ApplicationList> {
  return request("POST", "/api/dev/reset");
}

// Everything below is how the functions above talk to the API.

/** The path of one application. The id is escaped, so a ? or # in it stays part of the id. */
function applicationPath(applicationId: string): string {
  return `/api/applications/${encodeURIComponent(applicationId)}`;
}

/**
 * The body for starting or saving an application. The API refuses details sent
 * as null, so null is left out, as if no details had been given. Everything
 * else is sent as it was given.
 */
function withoutNullDetails(input: ApplicationInput): ApplicationInput {
  const { details, ...rest } = input;
  return details == null ? rest : { ...rest, details };
}

/** Sends a request and reads the JSON in the answer. */
async function request<T>(
  method: string,
  path: string,
  body?: FormData | ApplicationInput | ResultInput,
): Promise<T> {
  const response = await send(method, path, body);
  try {
    return (await response.json()) as T;
  } catch (cause) {
    throw unexpectedResponse(method, path, response.status, cause);
  }
}

/** Sends a request and returns the answer. An answer that is not a success is thrown. */
async function send(
  method: string,
  path: string,
  body?: FormData | ApplicationInput | ResultInput,
): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  let content: FormData | string | undefined;
  if (body instanceof FormData) {
    // No Content-Type is set for a form. The browser writes it in full, with the
    // boundary the API needs to split the form into its parts.
    content = body;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    content = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(path, { method, headers, body: content });
  } catch (cause) {
    throw new ApiError(
      0,
      "network_error",
      `No answer arrived for ${method} ${path}. Check that make dev is still running.`,
      [],
      cause,
    );
  }
  if (!response.ok) throw await errorFrom(method, path, response);
  return response;
}

/** Turns an answer that is not a success into an ApiError. */
async function errorFrom(method: string, path: string, response: Response): Promise<ApiError> {
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    // The body is not JSON. It stays undefined, which the lines below allow for.
  }
  const error = errorIn(body);
  if (!error) return unexpectedResponse(method, path, response.status);
  // The body is not checked as it arrives, so fields could be anything. Only a list is passed on.
  const fields = Array.isArray(error.fields) ? error.fields : [];
  return new ApiError(response.status, error.code, error.message, fields);
}

/** The error inside a body, if the body has the API's error shape. */
function errorIn(body: unknown): ErrorDetail | undefined {
  const error = (body as Partial<ErrorResponse> | null | undefined)?.error;
  if (typeof error?.code !== "string" || typeof error.message !== "string") return undefined;
  return error;
}

/** The error for an answer whose body is not what the API sends. */
function unexpectedResponse(
  method: string,
  path: string,
  status: number,
  cause?: unknown,
): ApiError {
  return new ApiError(
    status,
    "unexpected_response",
    `${method} ${path} was answered with ${status}, and the body was not what the API sends. ` +
      "The API may not be running. Check the terminal running make dev.",
    [],
    cause,
  );
}
