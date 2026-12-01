import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import {
  ApiError,
  deliverResult,
  getApplication,
  health,
  listApplications,
  removeDocument,
  reset,
  saveProgress,
  startApplication,
  submitApplication,
  uploadDocument,
} from "./api";
import type { Application, ApplicationInput, Document } from "./types";

// Nothing here reaches a real API. fetch is replaced with a fake that notes what
// the client asked for and answers with whatever the test chose.

/** What the client passed to fetch. */
type Call = { url: string; init: RequestInit };

const realFetch = globalThis.fetch;
let calls: Call[] = [];

beforeEach(() => {
  calls = [];
});

afterEach(() => {
  globalThis.fetch = realFetch;
});

/** Replaces fetch with a fake. It notes each call, then answers or fails as respond does. */
function fakeFetch(respond: () => Response | Promise<Response>) {
  const fake = async (input: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(input), init: init ?? {} });
    return respond();
  };
  // In Bun, fetch has one part that a browser's does not: preconnect. The fake
  // keeps the real one, so that it is a whole fetch. The client never calls it.
  globalThis.fetch = Object.assign(fake, { preconnect: realFetch.preconnect });
}

/** A response with a JSON body, as the API sends one. */
function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** The one call the client made. */
function onlyCall(): Call {
  expect(calls).toHaveLength(1);
  const call = calls[0];
  if (!call) throw new Error("The client did not call fetch.");
  return call;
}

/**
 * The headers of a call, with their names in lower case. Bun's Headers does
 * that by itself. A DOM library added for component tests can replace Headers
 * with one that keeps the capitals, so the names are put in lower case here too.
 */
function headersOf(call: Call) {
  return Object.fromEntries([...new Headers(call.init.headers)].map(([name, value]) => [name.toLowerCase(), value]));
}

/** The JSON body of a call, read back into a value. */
function jsonBodyOf(call: Call): unknown {
  if (typeof call.init.body !== "string") throw new Error("The body is not a string of JSON.");
  return JSON.parse(call.init.body);
}

/** Runs a call that should fail, and returns the ApiError it throws. */
async function failureOf(run: () => Promise<unknown>): Promise<ApiError> {
  try {
    await run();
  } catch (error) {
    if (error instanceof ApiError) return error;
    throw error;
  }
  throw new Error("The call was expected to fail, and it did not.");
}

const JSON_ONLY_ACCEPTED = { accept: "application/json" };
const JSON_SENT = { accept: "application/json", "content-type": "application/json" };

// Invented, like everything else in this repo.
const DOCUMENT: Document = {
  id: "doc_91b4e07a2c5d",
  kind: "any_kind",
  filename: "clear.png",
  content_type: "image/png",
  size_bytes: 32210,
  status: "processing",
  rejection: null,
  uploaded_at: "2026-02-09T10:24:51.000Z",
  processed_at: null,
};

const APPLICATION: Application = {
  id: "app_7c1e5a9d03b2",
  status: "draft",
  surname: "Arkwright",
  details: { first_name: "Tamsin" },
  documents: [DOCUMENT],
  checks: [],
  decision: null,
  account: null,
  created_at: "2026-02-09T10:12:44.000Z",
  updated_at: "2026-02-09T10:24:51.000Z",
  submitted_at: null,
};

describe("these tests", () => {
  test("read header names in lower case, whatever the Headers in use does with capitals", async () => {
    // A DOM library added for component tests can put a Headers of its own in
    // place of Bun's, and some keep the capitals of a name. This one does.
    class KeepsCapitals {
      private readonly pairs: [string, string][];

      constructor(init: Record<string, string> = {}) {
        this.pairs = Object.entries(init);
      }

      [Symbol.iterator]() {
        return this.pairs[Symbol.iterator]();
      }
    }
    const realHeaders = globalThis.Headers;
    globalThis.Headers = KeepsCapitals as unknown as typeof Headers;

    try {
      fakeFetch(() => json({ status: "ok" }));
      await health();

      expect(headersOf(onlyCall())).toEqual(JSON_ONLY_ACCEPTED);
    } finally {
      globalThis.Headers = realHeaders;
    }
  });
});

describe("each call", () => {
  test("health reads /api/health", async () => {
    fakeFetch(() => json({ status: "ok" }));

    const result = await health();

    const call = onlyCall();
    expect(call.url).toBe("/api/health");
    expect(call.init.method).toBe("GET");
    expect(headersOf(call)).toEqual(JSON_ONLY_ACCEPTED);
    expect(call.init.body).toBeUndefined();
    expect(result).toEqual({ status: "ok" });
  });

  test("startApplication posts an empty JSON object when it is given nothing", async () => {
    fakeFetch(() => json(APPLICATION, 201));

    const result = await startApplication();

    const call = onlyCall();
    expect(call.url).toBe("/api/applications");
    expect(call.init.method).toBe("POST");
    expect(headersOf(call)).toEqual(JSON_SENT);
    expect(jsonBodyOf(call)).toEqual({});
    expect(result).toEqual(APPLICATION);
  });

  test("startApplication posts the surname and details it is given", async () => {
    fakeFetch(() => json(APPLICATION, 201));

    await startApplication({ surname: "Arkwright", details: { first_name: "Tamsin" } });

    const call = onlyCall();
    expect(call.url).toBe("/api/applications");
    expect(call.init.method).toBe("POST");
    expect(headersOf(call)).toEqual(JSON_SENT);
    expect(jsonBodyOf(call)).toEqual({ surname: "Arkwright", details: { first_name: "Tamsin" } });
  });

  test("listApplications reads /api/applications and returns the list wrapper", async () => {
    fakeFetch(() => json({ items: [APPLICATION] }));

    const result = await listApplications();

    const call = onlyCall();
    expect(call.url).toBe("/api/applications");
    expect(call.init.method).toBe("GET");
    expect(headersOf(call)).toEqual(JSON_ONLY_ACCEPTED);
    expect(call.init.body).toBeUndefined();
    expect(result).toEqual({ items: [APPLICATION] });
  });

  test("getApplication reads one application by its id", async () => {
    fakeFetch(() => json(APPLICATION));

    const result = await getApplication("app_7c1e5a9d03b2");

    const call = onlyCall();
    expect(call.url).toBe("/api/applications/app_7c1e5a9d03b2");
    expect(call.init.method).toBe("GET");
    expect(headersOf(call)).toEqual(JSON_ONLY_ACCEPTED);
    expect(call.init.body).toBeUndefined();
    expect(result).toEqual(APPLICATION);
  });

  test("saveProgress patches the application with a JSON body", async () => {
    fakeFetch(() => json(APPLICATION));

    const result = await saveProgress("app_7c1e5a9d03b2", {
      surname: "Arkwright",
      details: { first_name: "Tamsin" },
    });

    const call = onlyCall();
    expect(call.url).toBe("/api/applications/app_7c1e5a9d03b2");
    expect(call.init.method).toBe("PATCH");
    expect(headersOf(call)).toEqual(JSON_SENT);
    expect(jsonBodyOf(call)).toEqual({ surname: "Arkwright", details: { first_name: "Tamsin" } });
    expect(result).toEqual(APPLICATION);
  });

  test("saveProgress sends a null surname and a null key inside details as they are", async () => {
    fakeFetch(() => json(APPLICATION));

    await saveProgress("app_7c1e5a9d03b2", { surname: null, details: { first_name: null } });

    expect(jsonBodyOf(onlyCall())).toEqual({ surname: null, details: { first_name: null } });
  });

  test("uploadDocument posts the file and its kind as a form, with no content type", async () => {
    fakeFetch(() => json(DOCUMENT, 201));
    const file = new File(["not a real image"], "clear.png", { type: "image/png" });

    const result = await uploadDocument("app_7c1e5a9d03b2", file, "any_kind");

    const call = onlyCall();
    expect(call.url).toBe("/api/applications/app_7c1e5a9d03b2/documents");
    expect(call.init.method).toBe("POST");
    // The browser writes the content type of a form itself, with the boundary in it.
    expect(headersOf(call)).toEqual(JSON_ONLY_ACCEPTED);
    const form = call.init.body;
    if (!(form instanceof FormData)) throw new Error("The body is not a FormData object.");
    expect([...form.keys()].sort()).toEqual(["file", "kind"]);
    expect(form.get("kind")).toBe("any_kind");
    const sent = form.get("file");
    if (!(sent instanceof File)) throw new Error("The file part is not a file.");
    expect(sent.name).toBe("clear.png");
    expect(sent.type).toBe("image/png");
    expect(await sent.text()).toBe("not a real image");
    expect(result).toEqual(DOCUMENT);
  });

  test("removeDocument deletes the document and copes with a 204 that has no body", async () => {
    fakeFetch(() => new Response(null, { status: 204 }));

    const result = await removeDocument("app_7c1e5a9d03b2", "doc_91b4e07a2c5d");

    const call = onlyCall();
    expect(call.url).toBe("/api/applications/app_7c1e5a9d03b2/documents/doc_91b4e07a2c5d");
    expect(call.init.method).toBe("DELETE");
    expect(headersOf(call)).toEqual(JSON_ONLY_ACCEPTED);
    expect(call.init.body).toBeUndefined();
    expect(result).toBeUndefined();
  });

  test("submitApplication posts with no body", async () => {
    const inReview: Application = { ...APPLICATION, status: "in_review" };
    fakeFetch(() => json(inReview, 202));

    const result = await submitApplication("app_7c1e5a9d03b2");

    const call = onlyCall();
    expect(call.url).toBe("/api/applications/app_7c1e5a9d03b2/submit");
    expect(call.init.method).toBe("POST");
    expect(headersOf(call)).toEqual(JSON_ONLY_ACCEPTED);
    expect(call.init.body).toBeUndefined();
    expect(result).toEqual(inReview);
  });

  test("deliverResult posts the outcome to the developer route", async () => {
    const declined: Application = { ...APPLICATION, status: "declined" };
    fakeFetch(() => json(declined));

    const result = await deliverResult("app_7c1e5a9d03b2", "declined");

    const call = onlyCall();
    expect(call.url).toBe("/api/dev/applications/app_7c1e5a9d03b2/result");
    expect(call.init.method).toBe("POST");
    expect(headersOf(call)).toEqual(JSON_SENT);
    expect(jsonBodyOf(call)).toEqual({ outcome: "declined" });
    expect(result).toEqual(declined);
  });

  test("reset posts to the developer route with no body and returns the list wrapper", async () => {
    fakeFetch(() => json({ items: [APPLICATION] }));

    const result = await reset();

    const call = onlyCall();
    expect(call.url).toBe("/api/dev/reset");
    expect(call.init.method).toBe("POST");
    expect(headersOf(call)).toEqual(JSON_ONLY_ACCEPTED);
    expect(call.init.body).toBeUndefined();
    expect(result).toEqual({ items: [APPLICATION] });
  });

  test("every path is relative, under /api, and has no trailing slash", async () => {
    const file = new File(["not a real image"], "clear.png", { type: "image/png" });
    // A new response each time, because a response can only be read once.
    fakeFetch(() => json(APPLICATION));

    await health();
    await startApplication();
    await listApplications();
    await getApplication("app_1");
    await saveProgress("app_1", {});
    await uploadDocument("app_1", file, "any_kind");
    await removeDocument("app_1", "doc_1");
    await submitApplication("app_1");
    await deliverResult("app_1", "approved");
    await reset();

    expect(calls).toHaveLength(10);
    for (const call of calls) {
      expect(call.url).toStartWith("/api/");
      expect(call.url).not.toEndWith("/");
    }
  });

  test("an id is escaped, so a ? or # in it stays part of the id", async () => {
    fakeFetch(() => new Response(null, { status: 204 }));

    await removeDocument("app 1?x", "doc#1");

    expect(onlyCall().url).toBe("/api/applications/app%201%3Fx/documents/doc%231");
  });
});

describe("details are never sent as null", () => {
  // The types do not allow null here. This is a way past them, for a value that
  // reaches the client untyped.
  const nullDetails = { surname: "Arkwright", details: null } as unknown as ApplicationInput;

  test("saveProgress leaves null details out of the body", async () => {
    fakeFetch(() => json(APPLICATION));

    await saveProgress("app_7c1e5a9d03b2", nullDetails);

    expect(jsonBodyOf(onlyCall())).toEqual({ surname: "Arkwright" });
    // The value the caller passed in is left as it was.
    expect(nullDetails.details).toBeNull();
  });

  test("startApplication leaves null details out of the body", async () => {
    fakeFetch(() => json(APPLICATION, 201));

    await startApplication(nullDetails);

    expect(jsonBodyOf(onlyCall())).toEqual({ surname: "Arkwright" });
  });

  test("details that are left out are not sent at all", async () => {
    fakeFetch(() => json(APPLICATION));

    await saveProgress("app_7c1e5a9d03b2", { surname: "Arkwright" });

    expect(onlyCall().init.body).toBe('{"surname":"Arkwright"}');
  });
});

describe("a call that fails", () => {
  test("a JSON error body gives an ApiError with its status, code and message", async () => {
    const message =
      "Application app_2f8b6d4e91a7 is in_review, so it cannot change. " +
      "Changes are only allowed while the status is draft or more_info_needed.";
    fakeFetch(() => json({ error: { code: "application_locked", message } }, 409));

    const error = await failureOf(() => submitApplication("app_2f8b6d4e91a7"));

    expect(error).toBeInstanceOf(Error);
    expect(error.name).toBe("ApiError");
    expect(error.status).toBe(409);
    expect(error.code).toBe("application_locked");
    expect(error.message).toBe(message);
    expect(error.fields).toEqual([]);
  });

  test("a validation error carries its fields", async () => {
    const fields = [
      { field: "file", message: "Send the file in a form part named file." },
      { field: "kind", message: "kind cannot be blank." },
    ];
    const message = "The request is not valid. The fields list says what to change.";
    fakeFetch(() => json({ error: { code: "validation_error", message, fields } }, 422));
    const file = new File(["not a real image"], "clear.png", { type: "image/png" });

    const error = await failureOf(() => uploadDocument("app_7c1e5a9d03b2", file, " "));

    expect(error.status).toBe(422);
    expect(error.code).toBe("validation_error");
    expect(error.message).toBe(message);
    expect(error.fields).toEqual(fields);
  });

  test("a fields list that is not a list is left out, so fields is always an array", async () => {
    const message = "The request is not valid. The fields list says what to change.";
    const notLists: unknown[] = ["kind", { field: "kind", message: "kind cannot be blank." }, 3, true, null];

    for (const fields of notLists) {
      fakeFetch(() => json({ error: { code: "validation_error", message, fields } }, 422));

      const error = await failureOf(() => saveProgress("app_7c1e5a9d03b2", {}));

      expect(error.status).toBe(422);
      expect(error.code).toBe("validation_error");
      expect(error.message).toBe(message);
      expect(error.fields).toEqual([]);
    }
  });

  test("an error from removing a document is still an ApiError", async () => {
    const message = "Application app_7c1e5a9d03b2 has no document with the id doc_missing.";
    fakeFetch(() => json({ error: { code: "document_not_found", message } }, 404));

    const error = await failureOf(() => removeDocument("app_7c1e5a9d03b2", "doc_missing"));

    expect(error.status).toBe(404);
    expect(error.code).toBe("document_not_found");
    expect(error.message).toBe(message);
  });

  test("an error body that is not JSON still gives a usable ApiError", async () => {
    fakeFetch(() => new Response("<html><body>Bad Gateway</body></html>", { status: 502 }));

    const error = await failureOf(() => getApplication("app_7c1e5a9d03b2"));

    expect(error.status).toBe(502);
    expect(error.code).toBe("unexpected_response");
    expect(error.message).toContain("GET /api/applications/app_7c1e5a9d03b2");
    expect(error.message).toContain("502");
    expect(error.fields).toEqual([]);
  });

  test("an error body that is JSON in some other shape still gives a usable ApiError", async () => {
    fakeFetch(() => json({ detail: "Not Found" }, 404));

    const error = await failureOf(() => listApplications());

    expect(error.status).toBe(404);
    expect(error.code).toBe("unexpected_response");
    expect(error.message).toContain("404");
    expect(error.fields).toEqual([]);
  });

  test("a success whose body is not JSON gives a usable ApiError", async () => {
    fakeFetch(() => new Response("<!doctype html><title>Not the API</title>", { status: 200 }));

    const error = await failureOf(() => listApplications());

    expect(error.status).toBe(200);
    expect(error.code).toBe("unexpected_response");
    expect(error.message).toContain("GET /api/applications");
  });

  test("a network failure gives an ApiError with status 0 and keeps the cause", async () => {
    const cause = new TypeError("Failed to fetch");
    fakeFetch(() => Promise.reject(cause));

    const error = await failureOf(() => saveProgress("app_7c1e5a9d03b2", { surname: "Arkwright" }));

    expect(error).toBeInstanceOf(Error);
    expect(error.name).toBe("ApiError");
    expect(error.status).toBe(0);
    expect(error.code).toBe("network_error");
    expect(error.message).toContain("PATCH /api/applications/app_7c1e5a9d03b2");
    expect(error.fields).toEqual([]);
    expect(error.cause).toBe(cause);
  });
});

// The starter page calls health and the list when it loads, and reports the API
// as out of reach if either fails. These are the two ways that happens.
describe("when the API cannot be reached", () => {
  test("the dev server's empty 500 for a stopped API is an ApiError", async () => {
    // What the dev server's proxy sends when nothing is listening on the API's port.
    fakeFetch(
      () => new Response("", { status: 500, headers: { "Content-Type": "text/plain" } }),
    );

    const fromHealth = await failureOf(() => health());
    const fromList = await failureOf(() => listApplications());

    for (const error of [fromHealth, fromList]) {
      expect(error.status).toBe(500);
      expect(error.code).toBe("unexpected_response");
      expect(error.message).toContain("make dev");
    }
  });

  test("no answer at all, as when the dev server has stopped too, is an ApiError", async () => {
    fakeFetch(() => Promise.reject(new TypeError("Failed to fetch")));

    const fromHealth = await failureOf(() => health());
    const fromList = await failureOf(() => listApplications());

    for (const error of [fromHealth, fromList]) {
      expect(error.status).toBe(0);
      expect(error.code).toBe("network_error");
      expect(error.message).toContain("make dev");
    }
  });
});
