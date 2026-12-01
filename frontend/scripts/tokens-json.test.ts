import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { readCssTokens, toDesignTokens } from "./tokens-json";

const SCRIPT = join(import.meta.dir, "tokens-json.ts");
const TOKENS_CSS = join(import.meta.dir, "../src/styles/tokens.css");
const TOKENS_JSON = join(import.meta.dir, "../src/styles/tokens.json");

// A small CSS file of made-up tokens, used only by these tests.
const OTHER_CSS = `/* Made-up tokens, used only by the tests. */

:root {
  /* Colour. */

  --color-page: #101820; /* The page background */
  --color-on-page: #FFFFFF;

  /*
    A note that runs over
    two lines.
  */
  --color-accent: #0A7B83;

  --font-family-body: "Figtree", system-ui, sans-serif; /* Body text */
  --font-size-md: 18px; /* Body text */
  --space-1: 0.25rem; /* The smallest gap */
  --border-width-thin: 1px; /* Thin lines */
}
`;

/** Builds the JSON for a piece of CSS, as a plain object. */
function build(css: string, description = "A description.") {
  return JSON.parse(JSON.stringify(toDesignTokens(readCssTokens(css), description)));
}

// The values a token in the JSON can have, as far as these tests read them.
interface Size {
  value: number;
  unit: string;
}
interface Colour {
  components: number[];
  alpha: number;
  hex: string;
}
interface Shadow {
  color: Colour;
  offsetX: Size;
  offsetY: Size;
  blur: Size;
  spread: Size;
}
type JsonValue = string | number | Size | Colour | Shadow;

/** A colour as the format writes it, from red, green and blue out of 255. */
function srgb(red: number, green: number, blue: number, hex: string, alpha = 1) {
  return { colorSpace: "srgb", components: [red / 255, green / 255, blue / 255], alpha, hex };
}

function px(value: number) {
  return { value, unit: "px" };
}

/** Reads custom properties straight from CSS, without the generator, as [name, value] pairs. */
function cssDeclarations(css: string): [string, string][] {
  const withoutComments = css.replace(/\/\*[\s\S]*?\*\//g, "");
  return [...withoutComments.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)].map((match) => [
    match[1] ?? "",
    (match[2] ?? "").trim(),
  ]);
}

/**
 * Puts a CSS value in the form that cssValue, below, writes one, so that the
 * two can be compared. A size in rem is written in pixels, at 16 pixels to
 * 1rem. A font stack is its first font name, without its quotes. A number such
 * as 0.20 is written the short way, 0.2.
 */
function comparable([name, value]: [string, string]): [string, string] {
  if (name.startsWith("--font-family-")) return [name, firstFontName(value)];
  const inPixels = value.replace(/(-?[\d.]+)rem/g, (_, rem: string) => `${Number(rem) * 16}px`);
  return [name, inPixels.replace(/\d+\.\d+/g, (number) => String(Number(number)))];
}

/** The first font name in a font stack that has no comma inside a name, without its quotes. */
function firstFontName(stack: string): string {
  return (stack.split(",")[0] ?? "").trim().replace(/["']/g, "");
}

/**
 * Writes a value from the JSON as the CSS value it stands for. A colour that is
 * solid is written as its hex code, and one that is not as rgba(), which is how
 * tokens.css writes them.
 */
function cssValue(value: JsonValue): string {
  if (typeof value !== "object") return String(value);
  if ("unit" in value) return `${value.value}${value.unit}`;
  if ("hex" in value) {
    if (value.alpha === 1) return value.hex;
    const [red, green, blue] = value.components.map((part) => Math.round(part * 255));
    return `rgba(${red}, ${green}, ${blue}, ${value.alpha})`;
  }
  return [value.offsetX, value.offsetY, value.blur, value.spread, value.color].map(cssValue).join(" ");
}

/** Walks the JSON and returns every token as a [CSS name, CSS value] pair. */
function jsonTokens(node: unknown, path: string[] = []): [string, string][] {
  if (typeof node !== "object" || node === null) return [];
  if ("$value" in node) return [[`--${path.join("-")}`, cssValue(node.$value as JsonValue)]];
  return Object.entries(node).flatMap(([key, child]) => jsonTokens(child, [...path, key]));
}

function sorted(pairs: [string, string][]): [string, string][] {
  return [...pairs].sort(([a], [b]) => a.localeCompare(b));
}

/** The names from a list of [name, value] pairs, sorted. */
function sortedNames(pairs: [string, string][]): string[] {
  return pairs.map(([name]) => name).sort();
}

/** Runs the script the way the command line does. */
function run(args: string[], cwd: string, script = SCRIPT) {
  const result = Bun.spawnSync([process.execPath, script, ...args], { cwd });
  return {
    exitCode: result.exitCode,
    stdout: result.stdout.toString(),
    stderr: result.stderr.toString(),
  };
}

let dir: string;

beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), "tokens-json-"));
});

afterEach(() => {
  rmSync(dir, { recursive: true, force: true });
});

describe("the tokens in tokens.css", () => {
  // These tests read tokens.css as it is. Each form a value can take, and each
  // place a comment can be, is checked on made-up tokens, further down.
  // bun run tokens:check, which make lint runs, compares the whole of
  // tokens.json with tokens.css.
  const css = readFileSync(TOKENS_CSS, "utf8");
  const declarations = cssDeclarations(css);

  test("each one appears exactly once in the JSON", () => {
    const names = sortedNames(jsonTokens(build(css)));

    expect(declarations.length).toBeGreaterThan(40);
    expect(new Set(names).size).toBe(names.length);
    expect(names).toEqual(sortedNames(declarations));
  });

  test("the committed tokens.json holds each one exactly once", () => {
    const committed = JSON.parse(readFileSync(TOKENS_JSON, "utf8"));

    expect(sortedNames(jsonTokens(committed))).toEqual(sortedNames(declarations));
  });

  test("they are grouped by the first part of their name, in the order of the CSS", () => {
    const json = build(css);
    const groups = Object.keys(json).filter((key) => !key.startsWith("$"));

    expect(groups).toEqual([
      "color",
      "font-family",
      "font-size",
      "font-weight",
      "line-height",
      "space",
      "radius",
      "shadow",
      "focus-outline",
    ]);
    expect(Object.keys(json.color)).toContain("on-danger-surface");
    expect(Object.keys(json["font-size"])).toContain("2xl");
    expect(Object.keys(json.space)).toEqual(["1", "2", "3", "4", "5", "6", "7", "8"]);
    expect(Object.keys(json.radius)).toEqual(["control", "callout", "card"]);
    expect(Object.keys(json["focus-outline"])).toEqual(["width", "offset"]);
  });

  test("every one has a type", () => {
    const json = build(css);
    const groups = Object.entries(json).filter(([key]) => !key.startsWith("$"));
    let checked = 0;

    for (const [group, tokens] of groups) {
      for (const [name, token] of Object.entries(tokens as Record<string, { $type?: string }>)) {
        expect(token.$type, `--${group}-${name}`).toBeString();
        checked += 1;
      }
    }
    expect(checked).toBe(declarations.length);
  });

  test("each one has the type the format has for it", () => {
    const json = build(css);

    expect(json.color.page.$type).toBe("color");
    expect(json["font-family"].body.$type).toBe("fontFamily");
    expect(json["font-size"].md.$type).toBe("dimension");
    expect(json["font-weight"].bold.$type).toBe("fontWeight");
    expect(json["line-height"].tight.$type).toBe("number");
    expect(json.space["1"].$type).toBe("dimension");
    expect(json.radius.card.$type).toBe("dimension");
    expect(json.shadow.card.$type).toBe("shadow");
    expect(json["focus-outline"].width.$type).toBe("dimension");
  });

  test("every size is in pixels, at 16 pixels to 1rem", () => {
    const json = build(css);
    const sizes = [json["font-size"], json.space, json.radius, json["focus-outline"]].flatMap(
      (group) => Object.values(group) as { $value: Size }[],
    );

    expect(sizes).toHaveLength(19);
    for (const size of sizes) expect(size.$value.unit).toBe("px");
    // 0.25rem and 4rem in the CSS, and a radius that is in px there too.
    expect(json.space["1"].$value).toEqual(px(4));
    expect(json.space["8"].$value).toEqual(px(64));
    expect(json.radius.card.$value).toEqual(px(10));
  });

  test("each font family is the first font name in its stack, without its quotes", () => {
    const json = build(css);

    for (const name of ["body", "heading"]) {
      const stack = declarations.find(([declared]) => declared === `--font-family-${name}`)?.[1] ?? "";

      expect(firstFontName(stack)).not.toBe("");
      expect(json["font-family"][name]).toMatchObject({ $value: firstFontName(stack), $type: "fontFamily" });
    }
  });

  test("the shadow is its colour, offsets, blur and spread", () => {
    const json = build(css);

    expect(json.shadow.card.$type).toBe("shadow");
    expect(Object.keys(json.shadow.card.$value)).toEqual(["color", "offsetX", "offsetY", "blur", "spread"]);
  });
});

describe("grouping", () => {
  test("a name that starts with an unknown word is grouped by that word", () => {
    const json = build("--border-width-thin: 1px;");

    expect(json).toEqual({
      $description: "A description.",
      border: { "width-thin": { $value: px(1), $type: "dimension" } },
    });
  });

  test("a one-word name sits at the top level", () => {
    const json = build("--gutter: 16px;");

    expect(json.gutter).toEqual({ $value: px(16), $type: "dimension" });
  });

  test("a group or a token can have a name that every JavaScript object has, such as __proto__", () => {
    const json = build(
      "--constructor-size: 16px;\n--__proto__-size: 2px;\n--space-__proto__: 4px;\n--space-toString: 8px;",
    );

    expect(jsonTokens(json)).toEqual([
      ["--constructor-size", "16px"],
      ["--__proto__-size", "2px"],
      ["--space-__proto__", "4px"],
      ["--space-toString", "8px"],
    ]);
  });

  test("a one-word name that every JavaScript object has sits at the top level too", () => {
    const json = build("--__proto__: 1px;\n--valueOf: 2px;");

    expect(jsonTokens(json)).toEqual([
      ["--__proto__", "1px"],
      ["--valueOf", "2px"],
    ]);
  });

  test("a token that is also the start of other token names is an error", () => {
    const css = "--shadow: 0 0 2px #000000;\n--shadow-card: 0 0 4px #000000;";

    expect(() => build(css)).toThrow("--shadow is a token and also the start of other token names");
  });
});

describe("descriptions", () => {
  test("the comment on the same line as a token is its description", () => {
    const json = build("--color-page: #FFFFFF; /* The page background */");

    expect(json.color.page.$description).toBe("The page background");
  });

  test("with no comment on the same line, the comment directly above is used, on one line", () => {
    const json = build(OTHER_CSS);

    expect(json.color.accent.$description).toBe("A note that runs over two lines.");
  });

  test("a comment with a blank line after it is a heading, not a description", () => {
    const json = build("/* Colour. */\n\n--color-page: #FFFFFF;");

    expect(json.color.page).not.toHaveProperty("$description");
  });

  test("a comment on the same line as one token is not used for the next token", () => {
    const json = build(OTHER_CSS);

    expect(json.color.page.$description).toBe("The page background");
    expect(json.color["on-page"]).not.toHaveProperty("$description");
  });

  test("a comment between a value and its semicolon is the description, and is not part of the value", () => {
    const json = build("--space-1: 0.25rem /* 4px */;");

    expect(json.space["1"]).toEqual({ $value: px(4), $type: "dimension", $description: "4px" });
  });

  test("a comment between a value and its semicolon is not used when the token has another description", () => {
    const json = build("/* The smallest gap */\n--space-1: 0.25rem /* 4px */;");

    expect(json.space["1"].$description).toBe("The smallest gap");
    expect(json.space["1"].$value).toEqual(px(4));
  });

  test("a semicolon in a comment inside a value does not end the value", () => {
    const json = build("--space-1: 0.25rem /* 4px; the smallest */;\n--space-2: 0.5rem;");

    expect(jsonTokens(json)).toEqual([
      ["--space-1", "4px"],
      ["--space-2", "8px"],
    ]);
    expect(json.space["1"].$description).toBe("4px; the smallest");
  });

  test("a custom property inside a comment is not a token", () => {
    const json = build("/* Was --space-9: 5rem; */\n\n--space-1: 0.25rem;");

    expect(json.space).toEqual({ "1": { $value: px(4), $type: "dimension" } });
  });

  test("a token that was commented out is not the description of the token below it", () => {
    const json = build("/* --color-old: #FFFFFF; */\n--color-page: #000000; /* --color-older: #111111; */");

    expect(Object.keys(json.color)).toEqual(["page"]);
    expect(json.color.page).not.toHaveProperty("$description");
  });

  test("a comment with a selector or a declaration after it is not the description of the token below it", () => {
    const header = "/*\n  Add your own tokens here.\n*/\n:root { --color-page: #FFFFFF; }";
    const aboutARule = ".card { color: red; } /* Cards are red */\n:root { --color-page: #FFFFFF; }";
    const insideTheRule = ":root { /* The page background */\n  --color-page: #FFFFFF;\n}";

    expect(build(header).color.page).not.toHaveProperty("$description");
    expect(build(aboutARule).color.page).not.toHaveProperty("$description");
    expect(build(insideTheRule).color.page.$description).toBe("The page background");
  });

  test("the description of the file is at the top level", () => {
    const json = build(OTHER_CSS, "Where this file came from.");

    expect(Object.keys(json)[0]).toBe("$description");
    expect(json.$description).toBe("Where this file came from.");
  });
});

describe("types", () => {
  test("a colour is its red, green and blue parts from 0 to 1, its alpha and its hex code", () => {
    const json = build("--color-page: #F8F6F1;");

    expect(json.color.page).toEqual({
      $value: { colorSpace: "srgb", components: [248 / 255, 246 / 255, 241 / 255], alpha: 1, hex: "#F8F6F1" },
      $type: "color",
    });
  });

  test("a short hex colour is written out in full, in capitals", () => {
    const json = build("--color-page: #fa0;");

    expect(json.color.page.$value).toEqual(srgb(255, 170, 0, "#FFAA00"));
  });

  test("a hex colour with an alpha part keeps it as the alpha", () => {
    const json = build("--color-overlay: #16053580;");

    expect(json.color.overlay.$value).toEqual(srgb(22, 5, 53, "#160535", 128 / 255));
  });

  test("a colour written as rgb() or rgba() is a color", () => {
    const json = build(
      "--color-overlay: rgba(22, 5, 53, 0.6);\n--color-ink: rgb(22 5 53);\n--color-veil: rgb(22 5 53 / 60%);",
    );

    expect(json.color.overlay).toEqual({ $value: srgb(22, 5, 53, "#160535", 0.6), $type: "color" });
    expect(json.color.ink).toEqual({ $value: srgb(22, 5, 53, "#160535"), $type: "color" });
    expect(json.color.veil).toEqual({ $value: srgb(22, 5, 53, "#160535", 0.6), $type: "color" });
  });

  test("a colour in another notation keeps its CSS value, with no type", () => {
    const json = build("--color-page: hsl(40, 33%, 96%);\n--color-ink: rebeccapurple;");

    expect(json.color.page).toEqual({ $value: "hsl(40, 33%, 96%)" });
    expect(json.color.ink).toEqual({ $value: "rebeccapurple" });
  });

  test("a size in px is a number and the unit px", () => {
    const json = build("--radius-card: 10px;\n--space-pull: -.5px;");

    expect(json.radius.card).toEqual({ $value: { value: 10, unit: "px" }, $type: "dimension" });
    expect(json.space.pull).toEqual({ $value: { value: -0.5, unit: "px" }, $type: "dimension" });
  });

  test("a size in rem is written in pixels, at 16 pixels to 1rem", () => {
    const json = build(
      "--space-1: 0.25rem;\n--space-pull: -.5rem;\n--font-size-2xl: 2.0625rem;\n--font-size-odd: 0.7rem;",
    );

    expect(json.space["1"]).toEqual({ $value: { value: 4, unit: "px" }, $type: "dimension" });
    expect(json.space.pull).toEqual({ $value: { value: -8, unit: "px" }, $type: "dimension" });
    expect(json["font-size"]["2xl"]).toEqual({ $value: { value: 33, unit: "px" }, $type: "dimension" });
    expect(json["font-size"].odd).toEqual({ $value: { value: 11.2, unit: "px" }, $type: "dimension" });
  });

  test("a size in a unit the format does not have keeps its CSS value, with no type", () => {
    const json = build("--space-1: 0.25em;");

    expect(json.space["1"]).toEqual({ $value: "0.25em" });
  });

  test("a number is stored by value, so 1.50 in the CSS is 1.5 in the JSON", () => {
    const json = build("--line-height-body: 1.50;\n--space-1: 0.250rem;");

    expect(json["line-height"].body).toEqual({ $value: 1.5, $type: "number" });
    expect(json.space["1"].$value).toEqual(px(4));
  });

  test("a bare 0 has no unit, so it is a number, even among sizes", () => {
    const json = build("--space-0: 0;\n--space-1: 0.25rem;");

    expect(json.space["0"]).toEqual({ $value: 0, $type: "number" });
    expect(json.space["1"].$type).toBe("dimension");
  });

  test("a font stack is its first font name, as a string without its quotes", () => {
    const json = build(
      `--font-family-body: "Figtree", system-ui, 'Segoe UI', sans-serif;\n--font-family-heading: 'Segoe UI', serif;`,
    );

    expect(json["font-family"].body).toEqual({ $value: "Figtree", $type: "fontFamily" });
    expect(json["font-family"].heading).toEqual({ $value: "Segoe UI", $type: "fontFamily" });
  });

  test("a single font is that font name", () => {
    const json = build("--font-family-body: Figtree;");

    expect(json["font-family"].body).toEqual({ $value: "Figtree", $type: "fontFamily" });
  });

  test("a comma inside a quoted font name does not split the name", () => {
    const json = build(`--font-family-body: "Fig, Tree", serif;`);

    expect(json["font-family"].body.$value).toBe("Fig, Tree");
  });

  test("a font weight from 1 to 1000 is a number", () => {
    const json = build("--font-weight-least: 1;\n--font-weight-bold: 700;\n--font-weight-most: 1000;");

    expect(json["font-weight"]).toEqual({
      least: { $value: 1, $type: "fontWeight" },
      bold: { $value: 700, $type: "fontWeight" },
      most: { $value: 1000, $type: "fontWeight" },
    });
  });

  test("a font weight written as one of the format's words stays a word", () => {
    const json = build("--font-weight-bold: bold;\n--font-weight-semibold: semi-bold;\n--font-weight-regular: normal;");

    expect(json["font-weight"]).toEqual({
      bold: { $value: "bold", $type: "fontWeight" },
      semibold: { $value: "semi-bold", $type: "fontWeight" },
      regular: { $value: "normal", $type: "fontWeight" },
    });
  });

  test("a font weight that is neither keeps its CSS value, with no type", () => {
    const json = build(
      "--font-weight-none: 0;\n--font-weight-over: 1001;\n--font-weight-relative: bolder;\n--font-weight-capitals: Bold;",
    );

    expect(json["font-weight"]).toEqual({
      none: { $value: "0" },
      over: { $value: "1001" },
      relative: { $value: "bolder" },
      capitals: { $value: "Bold" },
    });
  });

  test("a shadow is its colour, offsets, blur and spread", () => {
    const json = build("--shadow-card: 0px 4px 12px -2px rgba(22, 5, 53, 0.2);");

    expect(json.shadow.card).toEqual({
      $value: {
        color: srgb(22, 5, 53, "#160535", 0.2),
        offsetX: px(0),
        offsetY: px(4),
        blur: px(12),
        spread: px(-2),
      },
      $type: "shadow",
    });
  });

  test("a shadow with no blur or spread has 0px for them, and a bare 0 in a shadow is 0px", () => {
    const json = build("--shadow-line: 0 1px #160535;");

    expect(json.shadow.line.$value).toEqual({
      color: srgb(22, 5, 53, "#160535"),
      offsetX: px(0),
      offsetY: px(1),
      blur: px(0),
      spread: px(0),
    });
  });

  test("a length in rem inside a shadow is written in pixels too", () => {
    const json = build("--shadow-card: 0 0.25rem 0.75rem #160535;");

    expect(json.shadow.card.$value).toEqual({
      color: srgb(22, 5, 53, "#160535"),
      offsetX: px(0),
      offsetY: px(4),
      blur: px(12),
      spread: px(0),
    });
  });

  test("a shadow can be inset, and can have its colour first", () => {
    const json = build("--shadow-well: inset #160535 0px 1px 2px;");

    expect(json.shadow.well).toEqual({
      $value: {
        color: srgb(22, 5, 53, "#160535"),
        offsetX: px(0),
        offsetY: px(1),
        blur: px(2),
        spread: px(0),
        inset: true,
      },
      $type: "shadow",
    });
  });

  test("two shadows in one value are a list of shadows", () => {
    const json = build("--shadow-card: 0px 1px 2px rgba(22, 5, 53, 0.2), 0px 4px 12px #160535;");

    expect(json.shadow.card.$type).toBe("shadow");
    expect(json.shadow.card.$value).toEqual([
      { color: srgb(22, 5, 53, "#160535", 0.2), offsetX: px(0), offsetY: px(1), blur: px(2), spread: px(0) },
      { color: srgb(22, 5, 53, "#160535"), offsetX: px(0), offsetY: px(4), blur: px(12), spread: px(0) },
    ]);
  });

  test("a shadow with a part the format has no type for keeps its CSS value, with no type", () => {
    const json = build("--shadow-card: 0 4px 12px hsl(0, 0%, 0%);\n--shadow-text: 0 0.5em 1em #000000;");

    expect(json.shadow.card).toEqual({ $value: "0 4px 12px hsl(0, 0%, 0%)" });
    expect(json.shadow.text).toEqual({ $value: "0 0.5em 1em #000000" });
  });

  test("a value that points at another token keeps its CSS value, with no type", () => {
    const json = build(
      "--color-primary: #160535;\n--color-interactive: var(--color-primary);\n" +
        "--font-family-heading: var(--font-family-body);\n--font-weight-heading: var(--font-weight-bold);",
    );

    expect(json.color.interactive).toEqual({ $value: "var(--color-primary)" });
    expect(json["font-family"].heading).toEqual({ $value: "var(--font-family-body)" });
    expect(json["font-weight"].heading).toEqual({ $value: "var(--font-weight-bold)" });
  });
});

describe("reading the CSS", () => {
  test("a token that is set twice is an error that names it and both lines", () => {
    const css = "--color-page: #FFFFFF;\n--color-muted: #4D506F;\n--color-page: #000000;";

    expect(() => readCssTokens(css)).toThrow("--color-page is set twice, on lines 1 and 3");
  });

  test("the error for a token set twice does not say to remove an override", () => {
    const css = `:root { --color-card: #FFFFFF; }\n[data-theme="dark"] { --color-card: #000000; }`;

    expect(() => readCssTokens(css)).toThrow(
      "--color-card is set twice, on lines 1 and 2. The JSON can hold each token once. " +
        "If one of the two is an override under another selector, move it to another CSS file. " +
        "Otherwise remove one.",
    );
  });

  test("a token set again inside an at-rule keeps the value set outside it", () => {
    const css = [
      ":root {",
      "  --duration-spin: 1.2s; /* One turn of the spinner */",
      "  --space-1: 0.25rem;",
      "}",
      "@media (prefers-reduced-motion: reduce) {",
      "  :root {",
      "    --duration-spin: 0s;",
      "  }",
      "}",
    ].join("\n");

    const tokens = readCssTokens(css);

    expect(tokens.map((token) => [token.name, token.value, token.description])).toEqual([
      ["duration-spin", "1.2s", "One turn of the spinner"],
      ["space-1", "0.25rem", undefined],
    ]);
    expect(tokens.map((token) => token.setAgainInAtRule)).toEqual([true, undefined]);
    expect(tokens.map((token) => token.onlyInAtRule)).toEqual([undefined, undefined]);
  });

  test.each([
    "@media (prefers-color-scheme: dark)",
    "@media print",
    "@supports (color: oklch(0 0 0))",
    "@container card (min-width: 20rem)",
    "@layer theme",
  ])("%s is an at-rule that a token can be set again inside", (atRule) => {
    const css = `:root { --color-page: #FFFFFF; }\n${atRule} {\n  :root { --color-page: #000000; }\n}`;

    const tokens = readCssTokens(css);

    expect(tokens.map((token) => [token.name, token.value])).toEqual([["color-page", "#FFFFFF"]]);
    expect(tokens[0]?.setAgainInAtRule).toBe(true);
  });

  test("an at-rule nested inside a rule counts too", () => {
    const css = [
      ":root {",
      "  --duration-spin: 1.2s;",
      "  @media (prefers-reduced-motion: reduce) {",
      "    --duration-spin: 0s;",
      "  }",
      "}",
    ].join("\n");

    const tokens = readCssTokens(css);

    expect(tokens.map((token) => [token.name, token.value])).toEqual([["duration-spin", "1.2s"]]);
    expect(tokens[0]?.setAgainInAtRule).toBe(true);
  });

  test("the value set outside any at-rule is kept wherever it comes in the file", () => {
    const css = [
      "@media (prefers-color-scheme: dark) { :root { --color-page: #000000; /* At night */ } }",
      ":root { --color-muted: #4D506F; }",
      ":root { --color-page: #FFFFFF; /* The page */ }",
    ].join("\n");

    const tokens = readCssTokens(css);

    expect(tokens.map((token) => [token.name, token.value, token.description])).toEqual([
      ["color-muted", "#4D506F", undefined],
      ["color-page", "#FFFFFF", "The page"],
    ]);
    expect(tokens.map((token) => token.setAgainInAtRule)).toEqual([undefined, true]);
    expect(tokens.map((token) => token.onlyInAtRule)).toEqual([undefined, undefined]);
  });

  test("a comment on a value that was passed over is not the description of any token", () => {
    const css = [
      ":root { --duration-spin: 1.2s; }",
      "@media (prefers-reduced-motion: reduce) {",
      "  :root {",
      "    /* Stands still */",
      "    --duration-spin: 0s; /* No motion */",
      "    --duration-fade: 0s;",
      "  }",
      "}",
    ].join("\n");

    expect(readCssTokens(css).map((token) => [token.name, token.value, token.description])).toEqual([
      ["duration-spin", "1.2s", undefined],
      ["duration-fade", "0s", undefined],
    ]);
  });

  test("a token that is only set inside an at-rule keeps the first value set there", () => {
    const css = [
      "@media (prefers-color-scheme: dark) { :root { --color-page: #101010; } }",
      "@media (prefers-contrast: more) { :root { --color-page: #000000; } }",
    ].join("\n");

    const tokens = readCssTokens(css);

    expect(tokens.map((token) => [token.name, token.value])).toEqual([["color-page", "#101010"]]);
    expect(tokens[0]?.onlyInAtRule).toBe(true);
    expect(tokens[0]?.setAgainInAtRule).toBeUndefined();
  });

  test("a token set at each step of @keyframes is not an error", () => {
    const css = "@keyframes turn { from { --angle-turn: 0deg; } to { --angle-turn: 360deg; } }";

    const tokens = readCssTokens(css);

    expect(tokens.map((token) => [token.name, token.value])).toEqual([["angle-turn", "0deg"]]);
    expect(tokens[0]?.onlyInAtRule).toBe(true);
  });

  test("a token set twice outside any at-rule is an error even when it is also set inside one", () => {
    const css = [
      ":root { --space-gap: 1px; }",
      "@media print { :root { --space-gap: 2px; } }",
      ".card { --space-gap: 3px; }",
    ].join("\n");

    expect(() => readCssTokens(css)).toThrow("--space-gap is set twice, on lines 1 and 3");
  });

  test("an at-rule with no block, such as @import, has no tokens inside it", () => {
    const css = [
      `@charset "utf-8";`,
      `@import url("other.css") layer(base);`,
      "@layer base, theme;",
      ":root { --color-page: #FFFFFF; }",
      ".card { --color-page: #000000; }",
    ].join("\n");

    expect(() => readCssTokens(css)).toThrow("--color-page is set twice, on lines 4 and 5");
  });

  test("an @ in the middle of a selector does not start an at-rule", () => {
    const css = ".wide\\@large { --color-page: #FFFFFF; }\n:root { --color-page: #000000; }";

    expect(() => readCssTokens(css)).toThrow("--color-page is set twice, on lines 1 and 2");
  });

  test("text that looks like a token in the conditions of an at-rule is not a token", () => {
    const css = "@supports ( --css: variables ) {\n  :root { --color-page: #FFFFFF; }\n}";

    expect(readCssTokens(css).map((token) => [token.name, token.value])).toEqual([["color-page", "#FFFFFF"]]);
  });

  test("a brace inside quotes, a comment or url() does not open or close a block", () => {
    const css = [
      "@media print {",
      `  .a::before { content: "}"; background: url(}.png); } /* } */`,
      "  :root { --color-page: #000000; }",
      "}",
      ":root { --color-page: #FFFFFF; }",
    ].join("\n");

    const tokens = readCssTokens(css);

    expect(tokens.map((token) => [token.name, token.value])).toEqual([["color-page", "#FFFFFF"]]);
    expect(tokens[0]?.setAgainInAtRule).toBe(true);
  });

  test("a selector with two dashes in it is not a token", () => {
    const css = ".button--primary:hover { color: red; }\n:root { --color-page: #FFFFFF; }";

    expect(readCssTokens(css).map((token) => token.name)).toEqual(["color-page"]);
  });

  test("a semicolon or a brace inside quotes or url() does not end the value", () => {
    const css = [
      `--icon-tick: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg'/>"); /* A tick */`,
      "--icon-dot: url(data:image/png;base64,AAAA);",
      `--quote-open: "{;}";`,
      "--quote-close: ';\\';';",
      "--space-1: 0.25rem;",
    ].join("\n");

    expect(readCssTokens(css).map((token) => [token.name, token.value])).toEqual([
      ["icon-tick", `url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg'/>")`],
      ["icon-dot", "url(data:image/png;base64,AAAA)"],
      ["quote-open", `"{;}"`],
      ["quote-close", "';\\';'"],
      ["space-1", "0.25rem"],
    ]);
    expect(readCssTokens(css)[0]?.description).toBe("A tick");
  });

  test("text that looks like a comment inside quotes or url() stays in the value", () => {
    const css = [
      `--quote-open: "/* not a comment */"; /* A real comment */`,
      "--icon-dot: url(data:image/svg+xml;utf8,/*dot*/);",
      `--quote-close: '/* nor this */' /* 2nd */;`,
    ].join("\n");

    expect(readCssTokens(css).map((token) => [token.name, token.value, token.description])).toEqual([
      ["quote-open", `"/* not a comment */"`, "A real comment"],
      ["icon-dot", "url(data:image/svg+xml;utf8,/*dot*/)", undefined],
      ["quote-close", "'/* nor this */'", "2nd"],
    ]);
  });

  test("text that looks like a comment inside quotes or url() outside a token does not hide the tokens after it", () => {
    const css = [
      `.open::before { content: "/*"; background: url(icons/*.svg); }`,
      ":root { --space-1: 0.25rem; }",
      `.close::after { content: '*/'; }`,
      ":root { --space-2: 0.5rem; }",
    ].join("\n");

    expect(readCssTokens(css).map((token) => [token.name, token.value])).toEqual([
      ["space-1", "0.25rem"],
      ["space-2", "0.5rem"],
    ]);
  });

  test("url( in capitals is read whole too", () => {
    const css = "--icon-dot: URL(data:image/png;base64,AAAA);\n--space-1: 0.25rem;";

    expect(readCssTokens(css).map((token) => [token.name, token.value])).toEqual([
      ["icon-dot", "URL(data:image/png;base64,AAAA)"],
      ["space-1", "0.25rem"],
    ]);
  });

  test("a token straight after a comment, with no space between the two, is still a token", () => {
    const css = ":root{/* The page background */--color-page: #FFFFFF;/* Muted */--color-muted: #4D506F}";

    expect(readCssTokens(css).map((token) => [token.name, token.value])).toEqual([
      ["color-page", "#FFFFFF"],
      ["color-muted", "#4D506F"],
    ]);
  });

  test("a quote with no partner does not take in the tokens after it", () => {
    const css = `--size-screen: 5";\n--font-family-body: "Figtree", sans-serif;`;

    expect(readCssTokens(css).map((token) => token.name)).toEqual(["size-screen", "font-family-body"]);
  });

  test("a name can have letters from any alphabet", () => {
    const json = build("--color-café: #123456;\n--color-page: #FFFFFF;");

    expect(Object.keys(json.color)).toEqual(["café", "page"]);
    expect(json.color.café.$value.hex).toBe("#123456");
  });

  test("a name with a character that a name in the JSON cannot have is an error that names it and its line", () => {
    const css = "--color-page: #FFFFFF;\n--space-1\\.5: 0.375rem;";

    expect(() => readCssTokens(css)).toThrow(
      "--space-1\\.5, on line 2, has a character that a token name in the JSON cannot have",
    );
  });
});

describe("with no arguments", () => {
  // The script finds tokens.css from its own place on disk, so these tests run a
  // copy of it in a folder of its own. The real tokens.json is never written to.
  // bun run tokens:check, which make lint runs, is what compares the real one
  // with tokens.css.
  function copyOfFrontend(): { script: string; json: string } {
    mkdirSync(join(dir, "scripts"));
    mkdirSync(join(dir, "src/styles"), { recursive: true });
    copyFileSync(SCRIPT, join(dir, "scripts/tokens-json.ts"));
    copyFileSync(TOKENS_CSS, join(dir, "src/styles/tokens.css"));
    return { script: join(dir, "scripts/tokens-json.ts"), json: join(dir, "src/styles/tokens.json") };
  }

  test("it reads src/styles/tokens.css and writes src/styles/tokens.json", () => {
    const copy = copyOfFrontend();
    const realJson = readFileSync(TOKENS_JSON, "utf8");

    const result = run([], dir, copy.script);

    expect(result.stderr).toBe("");
    expect(result.exitCode).toBe(0);
    expect(result.stdout).toBe("Wrote src/styles/tokens.json from src/styles/tokens.css.\n");
    // Names only. "With two paths", below, checks the values too, on made-up tokens.
    const json = JSON.parse(readFileSync(copy.json, "utf8"));
    const declarations = cssDeclarations(readFileSync(TOKENS_CSS, "utf8"));
    expect(sortedNames(jsonTokens(json))).toEqual(sortedNames(declarations));
    expect(readFileSync(TOKENS_JSON, "utf8")).toBe(realJson);
  });

  test("the JSON says how it was made, which format it is in and how sizes and font families are written", () => {
    const copy = copyOfFrontend();
    run([], dir, copy.script);

    const json = JSON.parse(readFileSync(copy.json, "utf8"));

    expect(json.$description).toContain("Generated by scripts/tokens-json.ts");
    expect(json.$description).toContain("bun run tokens:json");
    expect(json.$description).toContain("Design Tokens Community Group format, version 2025.10");
    expect(json.$description).toContain("A size in rem in the CSS is written in pixels, at 16 pixels to 1rem.");
    expect(json.$description).toContain("A font family is the first font name in its font stack.");
    expect(json.$description).not.toContain("no type");
    expect(json.$description).not.toContain("at-rule");
  });

  test("--check reads the same two files", () => {
    const copy = copyOfFrontend();

    const before = run(["--check"], dir, copy.script);
    run([], dir, copy.script);
    const after = run(["--check"], dir, copy.script);

    expect(before.exitCode).not.toBe(0);
    expect(before.stderr).toContain("src/styles/tokens.json is missing");
    expect(after.stderr).toBe("");
    expect(after.exitCode).toBe(0);
    expect(after.stdout).toContain("src/styles/tokens.json is up to date");
  });

  test("the file is the same as the one written when the same two files are given as paths", () => {
    const copy = copyOfFrontend();
    const elsewhere = join(dir, "elsewhere/out.json");

    run([], dir, copy.script);
    run([TOKENS_CSS, elsewhere], dir);

    expect(readFileSync(elsewhere, "utf8")).toBe(readFileSync(copy.json, "utf8"));
  });
});

describe("with two paths", () => {
  test("it reads the first path and writes the other", () => {
    const cssPath = join(dir, "other.css");
    const jsonPath = join(dir, "out/other.json");
    writeFileSync(cssPath, OTHER_CSS);
    const realJson = readFileSync(TOKENS_JSON, "utf8");

    const result = run([cssPath, jsonPath], dir);

    expect(result.stderr).toBe("");
    expect(result.exitCode).toBe(0);
    const json = JSON.parse(readFileSync(jsonPath, "utf8"));
    expect(sorted(jsonTokens(json))).toEqual(sorted(cssDeclarations(OTHER_CSS).map(comparable)));
    expect(Object.keys(json)).toEqual(["$description", "color", "font-family", "font-size", "space", "border"]);
    expect(json["font-family"].body.$value).toBe("Figtree");
    expect(json.space["1"].$value).toEqual(px(4));
    expect(readFileSync(TOKENS_JSON, "utf8")).toBe(realJson);
  });

  test("the description at the top is the same whatever the two paths are", () => {
    mkdirSync(join(dir, "deep/down"), { recursive: true });
    writeFileSync(join(dir, "other.css"), OTHER_CSS);
    writeFileSync(join(dir, "deep/down/tokens.css"), OTHER_CSS);

    run(["other.css", "other.json"], dir);
    run(["deep/down/tokens.css", "out/tokens.json"], dir);

    const other = readFileSync(join(dir, "other.json"), "utf8");
    expect(JSON.parse(other).$description).toContain("Generated by scripts/tokens-json.ts");
    // The description is the only part that could differ, so the whole file is compared.
    expect(readFileSync(join(dir, "out/tokens.json"), "utf8")).toBe(other);
  });

  test("the JSON names the tokens that this script has no type for", () => {
    const css =
      "--space-1: 0.25em;\n--space-2: 0.5rem;\n--color-page: hsl(40, 33%, 96%);\n--font-weight-heavy: bolder;";
    writeFileSync(join(dir, "other.css"), css);

    run(["other.css", "other.json"], dir);

    const json = JSON.parse(readFileSync(join(dir, "other.json"), "utf8"));
    expect(json.$description).toContain(
      "This script has no type for the values of these tokens, so they keep their CSS value as text and have no type: " +
        "--space-1, --color-page, --font-weight-heavy.",
    );
  });

  test("the command names the tokens it kept as text, after the line that says what it wrote", () => {
    const css = [
      "--space-1: 0.25em;",
      "--space-2: 0.5rem;",
      "--color-page: #FFFFFF;",
      "--color-link: var(--color-page);",
      "--duration-spin: 1.2s;",
    ].join("\n");
    writeFileSync(join(dir, "other.css"), css);

    const result = run(["other.css", "other.json"], dir);

    expect(result.stderr).toBe("");
    expect(result.exitCode).toBe(0);
    expect(result.stdout.split("\n")).toEqual([
      "Wrote other.json from other.css.",
      "Kept as text, with no type: --space-1, --color-link, --duration-spin. A design tool may skip these.",
      "",
    ]);
  });

  test("with every token typed and none set twice, the command prints only what it wrote", () => {
    writeFileSync(join(dir, "other.css"), OTHER_CSS);

    const result = run(["other.css", "other.json"], dir);

    expect(result.stdout).toBe("Wrote other.json from other.css.\n");
  });

  test("the JSON and the command name the tokens that are set inside an at-rule", () => {
    const css = [
      ":root { --space-gap: 0.5rem; --space-edge: 1rem; }",
      "@media (prefers-contrast: more) { :root { --space-gap: 1rem; --color-line: #000000; } }",
    ].join("\n");
    writeFileSync(join(dir, "other.css"), css);

    const result = run(["other.css", "other.json"], dir);

    const json = JSON.parse(readFileSync(join(dir, "other.json"), "utf8"));
    expect(jsonTokens(json)).toEqual([
      ["--space-gap", "8px"],
      ["--space-edge", "16px"],
      ["--color-line", "#000000"],
    ]);
    expect(json.$description).toContain(
      "These tokens are set again inside an at-rule, such as @media. " +
        "This file has the value set outside it, and not the value set inside: --space-gap.",
    );
    expect(json.$description).toContain(
      "These tokens are only set inside an at-rule, such as @media. " +
        "This file has the first value set there: --color-line.",
    );
    expect(result.stderr).toBe("");
    expect(result.exitCode).toBe(0);
    expect(result.stdout.split("\n")).toEqual([
      "Wrote other.json from other.css.",
      "Set again inside an at-rule, such as @media: --space-gap. The JSON has the value set outside it.",
      "Only set inside an at-rule, such as @media: --color-line. The JSON has the first value set there.",
      "",
    ]);
  });

  test("--check passes for a file with a token set again inside an at-rule, and says nothing more", () => {
    const css = ":root { --space-gap: 0.5rem; }\n@media (prefers-contrast: more) { :root { --space-gap: 1rem; } }";
    writeFileSync(join(dir, "other.css"), css);
    run(["other.css", "other.json"], dir);

    const result = run(["--check", "other.css", "other.json"], dir);

    expect(result.exitCode).toBe(0);
    expect(result.stdout).toBe("other.json is up to date with other.css.\n");
  });

  test("the file to write cannot be the CSS file that is read, and the CSS is left as it was", () => {
    mkdirSync(join(dir, "styles"));
    writeFileSync(join(dir, "styles/other.css"), OTHER_CSS);

    for (const second of ["styles/other.css", "./styles/../styles/other.css", join(dir, "styles/other.css")]) {
      const result = run(["styles/other.css", second], dir);

      expect(result.exitCode).not.toBe(0);
      expect(result.stdout).toBe("");
      expect(result.stderr).toContain("styles/other.css is a CSS file");
      expect(result.stderr).toContain("Nothing was written.");
      expect(result.stderr).toContain("styles/other.json");
      expect(result.stderr).not.toContain("    at ");
      expect(readFileSync(join(dir, "styles/other.css"), "utf8")).toBe(OTHER_CSS);
    }
  });

  test("the file to write cannot be any other CSS file either", () => {
    writeFileSync(join(dir, "other.css"), OTHER_CSS);
    writeFileSync(join(dir, "tokens.CSS"), "--space-1: 0.25rem;\n");

    for (const second of ["tokens.CSS", "new.css"]) {
      const result = run(["other.css", second], dir);

      expect(result.exitCode).not.toBe(0);
      expect(result.stderr).toContain(`${second} is a CSS file`);
      expect(result.stderr).toContain("Nothing was written.");
    }
    expect(readFileSync(join(dir, "tokens.CSS"), "utf8")).toBe("--space-1: 0.25rem;\n");
    expect(existsSync(join(dir, "new.css"))).toBe(false);
  });

  test("the two paths cannot be the same file, whatever its name ends in", () => {
    writeFileSync(join(dir, "tokens.txt"), OTHER_CSS);

    const result = run(["tokens.txt", "tokens.txt"], dir);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr).toContain("Both paths are the same file: tokens.txt");
    expect(result.stderr).toContain("Nothing was written.");
    expect(readFileSync(join(dir, "tokens.txt"), "utf8")).toBe(OTHER_CSS);
  });

  test("a JSON file can have any other ending, such as .tokens", () => {
    writeFileSync(join(dir, "other.css"), OTHER_CSS);

    const result = run(["other.css", "other.tokens"], dir);

    expect(result.exitCode).toBe(0);
    expect(JSON.parse(readFileSync(join(dir, "other.tokens"), "utf8")).color.page.$type).toBe("color");
  });

  test("paths are taken from the folder the command is run in", () => {
    writeFileSync(join(dir, "other.css"), OTHER_CSS);

    const result = run(["other.css", "other.json"], dir);

    expect(result.exitCode).toBe(0);
    expect(existsSync(join(dir, "other.json"))).toBe(true);
  });

  test("one path on its own is an error that says how to use the script", () => {
    writeFileSync(join(dir, "other.css"), OTHER_CSS);

    const result = run(["other.css"], dir);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr).toContain("Usage");
  });

  test("an option the script does not know is an error that names it, and nothing is written", () => {
    writeFileSync(join(dir, "other.css"), OTHER_CSS);

    const result = run(["--chek", "other.css", "other.json"], dir);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr).toContain("Unknown option: --chek");
    expect(existsSync(join(dir, "other.json"))).toBe(false);
  });
});

describe("with --check", () => {
  let cssPath: string;
  let jsonPath: string;

  beforeEach(() => {
    cssPath = join(dir, "other.css");
    jsonPath = join(dir, "other.json");
    writeFileSync(cssPath, OTHER_CSS);
  });

  test("it passes when the JSON is in step with the CSS", () => {
    run([cssPath, jsonPath], dir);

    const result = run(["--check", cssPath, jsonPath], dir);

    expect(result.stderr).toBe("");
    expect(result.exitCode).toBe(0);
    expect(result.stdout).toContain("other.json is up to date");
  });

  test("it fails and names the file after a value is changed, and writes nothing", () => {
    run([cssPath, jsonPath], dir);
    const before = readFileSync(jsonPath, "utf8");
    writeFileSync(cssPath, OTHER_CSS.replace("#101820", "#000000"));

    const result = run(["--check", cssPath, jsonPath], dir);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr).toContain("other.json is out of date");
    expect(readFileSync(jsonPath, "utf8")).toBe(before);
  });

  test("it fails and names the file when the JSON is missing, and writes nothing", () => {
    const result = run(["--check", cssPath, jsonPath], dir);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr).toContain("other.json is missing");
    expect(existsSync(jsonPath)).toBe(false);
  });

  test("it does not mind which line endings the JSON has", () => {
    run([cssPath, jsonPath], dir);
    writeFileSync(jsonPath, readFileSync(jsonPath, "utf8").replaceAll("\n", "\r\n"));

    const result = run(["--check", cssPath, jsonPath], dir);

    expect(result.exitCode).toBe(0);
  });
});

describe("when something is wrong with the CSS file", () => {
  test("a missing file is an error that names the path, with no stack trace", () => {
    const result = run(["nowhere.css", "out.json"], dir);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr).toContain("Cannot find the CSS file to read: nowhere.css");
    expect(result.stderr).not.toContain("    at ");
    expect(existsSync(join(dir, "out.json"))).toBe(false);
  });

  test("a file with no tokens in it is an error, and nothing is written", () => {
    writeFileSync(join(dir, "empty.css"), "/* Add your own tokens here. */\n");

    const result = run(["empty.css", "out.json"], dir);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr).toContain("No tokens found in empty.css");
    expect(existsSync(join(dir, "out.json"))).toBe(false);
  });

  test("a name the JSON cannot hold is an error with no stack trace, and nothing is written", () => {
    writeFileSync(join(dir, "odd.css"), "--space-1\\.5: 0.375rem;\n");

    const result = run(["odd.css", "out.json"], dir);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr).toContain("--space-1\\.5, on line 1, has a character");
    expect(result.stderr).not.toContain("    at ");
    expect(existsSync(join(dir, "out.json"))).toBe(false);
  });
});
