import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { copyFileSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import ts from "typescript";

// bun run typecheck runs tsc three times, and the third run checks the tests in
// src with tsconfig.test.json. tsc stops with an error when a config finds no
// files at all. The starter has one test in src, and deleting it must not break
// bun run typecheck, make lint or bun run build.
//
// These tests read tsconfig.test.json the way tsc does, in a copy of the
// frontend folder that has no node_modules. Nothing is type-checked here. Only
// the list of files the config finds is.

const FRONTEND = join(import.meta.dir, "..");

let dir: string;

beforeEach(() => {
  // A copy of the files at the root of the frontend folder, with an empty src.
  dir = mkdtempSync(join(tmpdir(), "typecheck-"));
  for (const entry of readdirSync(FRONTEND, { withFileTypes: true })) {
    if (entry.isFile()) copyFileSync(join(FRONTEND, entry.name), join(dir, entry.name));
  }
  mkdirSync(join(dir, "src"));
});

afterEach(() => {
  rmSync(dir, { recursive: true, force: true });
});

/** What tsc makes of tsconfig.test.json in the copy: its errors, and the files it would check. */
function readTestConfig(): { errors: string[]; files: string[] } {
  const errors: ts.Diagnostic[] = [];
  const config = ts.getParsedCommandLineOfConfigFile(
    join(dir, "tsconfig.test.json"),
    {},
    { ...ts.sys, onUnRecoverableConfigFileDiagnostic: (error) => errors.push(error) },
  );
  errors.push(...(config?.errors ?? []));

  return {
    errors: errors.map((error) => ts.flattenDiagnosticMessageText(error.messageText, "\n")),
    // Paths from the copy, so that they read the same on every machine.
    files: (config?.fileNames ?? []).map((file) => relative(dir, file)),
  };
}

describe("tsconfig.test.json", () => {
  test("it still finds a file to check when src has no tests", () => {
    writeFileSync(join(dir, "src/App.tsx"), "export default function App() {\n  return null;\n}\n");

    const { errors, files } = readTestConfig();

    expect(errors).toEqual([]);
    expect(files).not.toBeEmpty();
  });

  test("it finds the tests in src, and not the browser code beside them", () => {
    mkdirSync(join(dir, "src/parts"));
    writeFileSync(join(dir, "src/App.tsx"), "export default function App() {\n  return null;\n}\n");
    writeFileSync(join(dir, "src/api.test.ts"), "export {};\n");
    writeFileSync(join(dir, "src/parts/Button.test.tsx"), "export {};\n");

    const { errors, files } = readTestConfig();

    expect(errors).toEqual([]);
    expect(files).toContain("src/api.test.ts");
    expect(files).toContain("src/parts/Button.test.tsx");
    expect(files).not.toContain("src/App.tsx");
  });
});
