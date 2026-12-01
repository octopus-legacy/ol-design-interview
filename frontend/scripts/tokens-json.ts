// Writes the design tokens in a CSS file as a JSON file that a design tool can
// import. tokens.css serves the code. The JSON gives a design tool the same
// names, values and descriptions, so both start from the same tokens.
//
// The JSON is in the Design Tokens Community Group format, version 2025.10.
// Tokens are grouped by the first part of their name, so --color-page becomes
// "page" in "color". Each token has its value from the CSS, written the way the
// format asks. A design tool works in pixels and takes one font name, so sizes
// and font families are written that way:
//
//   A colour        #F8F6F1 or rgba(115, 102, 69, 0.2) becomes its red, green and
//                   blue parts from 0 to 1, its alpha, and its hex code in capitals.
//   A size          becomes a number and the unit "px". A size in rem is written
//                   in pixels, at 16 pixels to 1rem, so 0.25rem becomes 4px.
//   A number        1.5 stays a number.
//   A font weight   400 stays a number. A word the format has, such as bold,
//                   stays a word.
//   A font stack    becomes its first font name, without its quotes.
//   A shadow        becomes its colour, offsets, blur and spread.
//
// Numbers are stored by value, so 1.50 in the CSS is 1.5 in the JSON. To compare
// the two files, compare values, not text.
//
// Known limits. Where this script has no type for a value, the token keeps its
// CSS value as text and has no type. The description at the top of the JSON
// names those tokens, and so does the command when it writes the file. A design
// tool may skip them.
//
//   - A size in a unit other than px or rem.
//   - A colour in a notation other than hex, rgb() or rgba(), such as hsl() or a
//     colour name.
//   - A font weight that is not a number from 1 to 1000 or one of the format's
//     words. The format has no bolder or lighter.
//   - A value that points at another token, such as var(--color-primary). The
//     format has its own way to write that, {color.primary}. This script does
//     not use it.
//   - A time such as 150ms, an easing such as ease-out, or a border such as
//     1px solid. The format has types for these. This script does not write
//     them.
//
// A token that is set more than once. The JSON can hold each token once.
//
//   - Set again inside an at-rule, such as @media (prefers-reduced-motion: reduce)
//     or @media (prefers-color-scheme: dark). The JSON has the value set outside
//     any at-rule, and the value inside is passed over.
//   - Only set inside an at-rule. The JSON has the first value set there.
//   - Set twice outside any at-rule, such as under :root and again under
//     [data-theme="dark"]. That is an error, because this script cannot tell
//     which of the two a design tool should have.
//
// The description at the top of the JSON names the tokens in the first two
// cases, and so does the command when it writes the file.
//
// Three more things to know.
//
//   - 16 pixels to 1rem is the usual default in a browser. tokens.css keeps its
//     sizes in rem, so in the browser they still follow the reader's text size.
//   - A bare 0 has no unit, so it is a number, even among sizes. In a shadow it
//     can only be a length, so there it is 0px.
//   - Two-word groups come from the TWO_WORD_GROUPS list below. A new one, such
//     as --letter-spacing-tight, lands in a group called "letter" until it is
//     added to that list.
//
// Design tools differ in how much of the format they read. Check what yours
// imports.
//
// USAGE, below, lists the ways to run it.

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, relative, resolve } from "node:path";

const FRONTEND = resolve(import.meta.dir, "..");
const DEFAULT_CSS = resolve(FRONTEND, "src/styles/tokens.css");
const DEFAULT_JSON = resolve(FRONTEND, "src/styles/tokens.json");

const USAGE = `Usage:
  bun run tokens:json                  reads src/styles/tokens.css and writes src/styles/tokens.json
  bun run tokens:json <css> <json>     reads the first file and writes the second
  bun run tokens:check                 writes nothing, and fails if the JSON is missing or out of date
  bun run tokens:check <css> <json>    the same check, for another pair of files`;

/** A problem to tell the person about in plain words, with no stack trace. */
class TokensError extends Error {}

// Reading the CSS.

/** One custom property from the CSS. */
export interface CssToken {
  /** The name without its leading dashes, such as "color-page". */
  name: string;
  /** The value on one line, without any comment that was inside it. */
  value: string;
  /** The comment that explains the token, if it has one. */
  description?: string;
  /** Where the token is in the file. A token can run over more than one line. */
  startLine: number;
  endLine: number;
  /** True when the token is also set inside an at-rule, such as @media. That value is not this one. */
  setAgainInAtRule?: true;
  /** True when the token is set inside an at-rule and nowhere else. The value is the first one set there. */
  onlyInAtRule?: true;
}

// A comment, matched whole, so that a custom property inside one is skipped.
const COMMENT = /\/\*(?<comment>[\s\S]*?)\*\//;
// A quoted string, or a url() with no quotes, such as
// url(data:image/png;base64,AAAA). A string cannot run over a line, so a stray
// quote cannot take in the tokens after it.
const STRING_OR_URL = /"(?:[^"\\\n]|\\[\s\S])*"|'(?:[^'\\\n]|\\[\s\S])*'|url\(\s*[^\s"'()][^)]*\)/;
// A custom property, up to the semicolon that ends it. It must follow a space,
// a brace, a semicolon or the end of a comment, so that a selector such as
// .button--primary:hover is not read as one. The name is matched loosely, so
// that an odd name is an error and is not passed over. A comment inside the
// value is matched whole, so that a semicolon in it does not end the value. So
// is a quoted string, and a url() with no quotes, so that a semicolon or a
// brace in one does not end the value either.
const TOKEN = new RegExp(
  String.raw`(?<=^|[\s{;]|\*\/)--(?<name>[^\s:;{}()]+)\s*:(?<value>(?:\/\*[\s\S]*?\*\/|${STRING_OR_URL.source}|[^;{}])*)`,
);
// The start of an at-rule, such as @media. It must begin a statement, so that an
// @ in the middle of a selector, as in .wide\@large, is not read as one.
const AT_RULE = /(?<=^|[\s{};]|\*\/)(?<atRule>@[\w-]+)/;
// What opens a block, closes one, or ends a statement.
const PUNCTUATION = /(?<punctuation>[{};])/;
// Everything that is read from the CSS, in one pass. A string or a url() outside
// a token is matched whole too, and then passed over. Without that, text that
// looks like the start of a comment inside one, such as content: "/*", would
// take in the tokens after it, and a brace inside one would open or close a
// block. Capitals make no difference to url(, as in CSS.
const PIECE = new RegExp(
  `${COMMENT.source}|${TOKEN.source}|${STRING_OR_URL.source}|${AT_RULE.source}|${PUNCTUATION.source}`,
  "gi",
);
// The pieces of a value that are read whole, in the order TOKEN tries them. Text
// that looks like a comment inside a string or a url() is part of that piece.
const COMMENT_OR_STRING_OR_URL = new RegExp(`${COMMENT.source}|${STRING_OR_URL.source}`, "gi");
// A comment that starts with a custom property is a token that was commented
// out. It is code, not words about the token that follows it.
const COMMENTED_OUT_TOKEN = /^\s*--[^\s:;{}()]+\s*:/;
// What a name can be made of: letters and numbers from any alphabet, hyphens
// and underscores. The format does not allow a dot or a brace in a name, and
// this script does not read a CSS escape, such as \. for a dot.
const NAME = /^[\p{L}\p{M}\p{N}_-]+$/u;

/**
 * Finds every custom property in the CSS, with the comment that explains it.
 *
 * The comment on the same line as a token is its description. If there is none,
 * the comment that ends on the line above is, when nothing but space lies
 * between the two. A comment with a blank line after it is a heading for a
 * section, and is not used. Nor is a comment with a selector or a declaration
 * after it, which is about that and not about the token. A comment between a
 * value and its semicolon is the description only when the token has no other.
 * A token that was commented out is never a description.
 *
 * A token can be set more than once. The value kept is the one set outside any
 * at-rule, and a value set inside an at-rule, such as @media, is passed over.
 * A token that is only set inside an at-rule keeps the first value set there.
 * A token set twice outside any at-rule is an error.
 */
export function readCssTokens(css: string): CssToken[] {
  const tokens: CssToken[] = [];
  // For each name, the value that is kept, and whether it was set inside an at-rule.
  const kept = new Map<string, { token: CssToken; inAtRule: boolean }>();
  // The token read last, whether or not it was kept. A comment on its line is about it.
  let lastRead: CssToken | undefined;
  let commentAbove: { text: string; endLine: number; endIndex: number } | undefined;
  // The blocks that are open, innermost last. True for one that an at-rule opened.
  const openBlocks: boolean[] = [];
  // True from the start of an at-rule to the brace or the semicolon that follows it.
  let atRuleStarted = false;

  for (const match of css.matchAll(PIECE)) {
    const startLine = lineNumberAt(css, match.index);
    const endLine = lineNumberAt(css, match.index + match[0].trimEnd().length);
    const { comment, name, value, atRule, punctuation } = match.groups ?? {};

    if (comment !== undefined) {
      const text = COMMENTED_OUT_TOKEN.test(comment) ? "" : onOneLine(comment);
      if (lastRead && lastRead.endLine === startLine) {
        if (text) lastRead.description = text;
      } else {
        commentAbove = { text, endLine, endIndex: match.index + match[0].length };
      }
      continue;
    }
    if (atRule !== undefined) {
      atRuleStarted = true;
      continue;
    }
    if (punctuation !== undefined) {
      if (punctuation === "{") openBlocks.push(atRuleStarted);
      if (punctuation === "}") openBlocks.pop();
      atRuleStarted = false;
      continue;
    }
    // A string or a url() outside a token, which is passed over.
    if (name === undefined || value === undefined) continue;
    // The conditions of an at-rule can look like a token, as in @supports ( --css: variables ).
    if (atRuleStarted) continue;

    if (!NAME.test(name)) {
      throw new TokensError(
        `--${name}, on line ${startLine}, has a character that a token name in the JSON cannot have. ` +
          "Use letters, numbers, hyphens and underscores.",
      );
    }

    const { kept: valueKept, comments } = splitComments(value);
    const token: CssToken = { name, value: valueKept, startLine, endLine };
    const isDirectlyAbove =
      commentAbove !== undefined &&
      startLine - commentAbove.endLine <= 1 &&
      css.slice(commentAbove.endIndex, match.index).trim() === "";
    const description = (isDirectlyAbove && commentAbove?.text) || comments;
    if (description) token.description = description;
    commentAbove = undefined;
    lastRead = token;

    const inAtRule = openBlocks.includes(true);
    const earlier = kept.get(name);

    if (earlier === undefined) {
      if (inAtRule) token.onlyInAtRule = true;
      tokens.push(token);
      kept.set(name, { token, inAtRule });
    } else if (inAtRule) {
      // An override, or one more value where there are only overrides. It is passed over.
      if (!earlier.inAtRule) earlier.token.setAgainInAtRule = true;
    } else if (earlier.inAtRule) {
      // Every value so far was inside an at-rule. This one is outside, so it is the one to keep.
      token.setAgainInAtRule = true;
      tokens.splice(tokens.indexOf(earlier.token), 1);
      tokens.push(token);
      kept.set(name, { token, inAtRule });
    } else {
      throw new TokensError(
        `--${name} is set twice, on lines ${earlier.token.startLine} and ${startLine}. ` +
          "The JSON can hold each token once. " +
          "If one of the two is an override under another selector, move it to another CSS file. " +
          "Otherwise remove one.",
      );
    }
  }

  return tokens;
}

function lineNumberAt(text: string, index: number): number {
  return text.slice(0, index).split("\n").length;
}

/** Trims the text and puts it on one line, with single spaces. */
function onOneLine(text: string): string {
  return text.trim().replace(/\s+/g, " ");
}

/**
 * Takes the comments out of a value. Gives what is left, and the text of the
 * comments, each on one line. Text that only looks like a comment, inside a
 * quoted string or a url(), stays in the value.
 */
function splitComments(value: string): { kept: string; comments: string } {
  const comments: string[] = [];
  const kept = value.replace(COMMENT_OR_STRING_OR_URL, (piece: string, comment: string | undefined) => {
    if (comment === undefined) return piece;
    comments.push(comment);
    return " ";
  });
  return { kept: onOneLine(kept), comments: onOneLine(comments.join(" ")) };
}

// Building the JSON.

type TokenType = "color" | "dimension" | "fontFamily" | "fontWeight" | "number" | "shadow";

/** A colour in sRGB, the colour space that hex codes and rgb() are written in. */
interface ColourValue {
  colorSpace: "srgb";
  /** Red, green and blue, each from 0 to 1. */
  components: [number, number, number];
  /** From 0, which is clear, to 1, which is solid. */
  alpha: number;
  /** The same colour as six hex digits. It does not carry the alpha. */
  hex: string;
}

/** A size in pixels. The format has rem too, which this script does not write. */
interface DimensionValue {
  value: number;
  unit: "px";
}

interface ShadowValue {
  color: ColourValue;
  offsetX: DimensionValue;
  offsetY: DimensionValue;
  blur: DimensionValue;
  spread: DimensionValue;
  inset?: true;
}

interface DesignToken {
  /** A string is a font name, a font weight word, or a CSS value kept as text. */
  $value: string | number | ColourValue | DimensionValue | ShadowValue | ShadowValue[];
  $type?: TokenType;
  $description?: string;
}

type TokenGroup = Record<string, DesignToken>;

interface DesignTokensFile {
  $description: string;
  [name: string]: string | DesignToken | TokenGroup;
}

// Groups with a two-word name. A token outside these is grouped by the first
// word of its name. Add to this list if the CSS gains another two-word group.
const TWO_WORD_GROUPS = ["font-family", "font-size", "font-weight", "line-height", "focus-outline"];

/**
 * Arranges the tokens in the Design Tokens Community Group format. The
 * description is for the file as a whole.
 *
 * Groups and tokens keep the order of the CSS, with one exception that comes
 * from JavaScript: in a group, names that are whole numbers, such as "1", come
 * first and in number order.
 */
export function toDesignTokens(tokens: CssToken[], description: string): DesignTokensFile {
  const topLevel = emptyGroup<DesignToken | TokenGroup>();

  for (const token of tokens) {
    const { group, rest } = splitName(token.name);
    const designToken = toDesignToken(group, token);
    const existing = topLevel[group];

    if (rest === undefined) {
      // A one-word name such as --gutter has no group, so it sits at the top level.
      if (existing) throw clashError(group);
      topLevel[group] = designToken;
    } else if (existing === undefined) {
      const newGroup = emptyGroup<DesignToken>();
      newGroup[rest] = designToken;
      topLevel[group] = newGroup;
    } else if (isToken(existing)) {
      throw clashError(group);
    } else {
      existing[rest] = designToken;
    }
  }

  return { $description: description, ...topLevel };
}

/**
 * A group with nothing in it yet. An ordinary object comes with names of its
 * own, such as constructor and __proto__. A token with one of those names would
 * be mistaken for what is already there, or dropped without a word. This object
 * starts with no names at all, so every name is a name like any other.
 */
function emptyGroup<Entry>(): Record<string, Entry> {
  return Object.create(null);
}

function isToken(entry: DesignToken | TokenGroup): entry is DesignToken {
  return "$value" in entry;
}

/** Splits "color-on-page" into the group "color" and the rest, "on-page". */
function splitName(name: string): { group: string; rest?: string } {
  const twoWordGroup = TWO_WORD_GROUPS.find((group) => name === group || name.startsWith(`${group}-`));
  const group = twoWordGroup ?? name.split("-")[0] ?? name;
  const rest = name.slice(group.length + 1);
  return rest === "" ? { group } : { group, rest };
}

function clashError(name: string): TokensError {
  return new TokensError(
    `--${name} is a token and also the start of other token names. ` +
      `The JSON cannot hold both. Rename --${name}, or the tokens that start with it.`,
  );
}

function toDesignToken(group: string, token: CssToken): DesignToken {
  const designToken = valueAndType(group, token.value);
  if (token.description) designToken.$description = token.description;
  return designToken;
}

/** The names of the tokens that have no type in the JSON, as the CSS writes them. */
function namesWithNoType(tokens: CssToken[]): string[] {
  return tokens
    .filter((token) => valueAndType(splitName(token.name).group, token.value).$type === undefined)
    .map((token) => `--${token.name}`);
}

// Writing each value the way the format asks.

const PLAIN_NUMBER = /^-?(\d+\.?\d*|\.\d+)$/;
// The two units this script reads a size in. Both are written as px.
const PX_OR_REM = /^(?<number>-?(\d+\.?\d*|\.\d+))(?<unit>px|rem)$/;
// The usual default text size in a browser. 16 is a power of two, so
// multiplying by it is exact and 0.7rem is 11.2px, not 11.200000000000001px.
const PX_PER_REM = 16;
// The words the format has for a font weight. Capitals matter, so Bold is not one.
const FONT_WEIGHT_WORDS = [
  "thin",
  "hairline",
  "extra-light",
  "ultra-light",
  "light",
  "normal",
  "regular",
  "book",
  "medium",
  "semi-bold",
  "demi-bold",
  "bold",
  "extra-bold",
  "ultra-bold",
  "black",
  "heavy",
  "extra-black",
  "ultra-black",
];
const HEX_COLOUR = /^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/i;
const RGB_COLOUR = /^rgba?\((?<inside>[^()]*)\)$/i;
const ZERO_PX: DimensionValue = { value: 0, unit: "px" };

/**
 * Gives a CSS value the form and the type the format has for it. Where this
 * script has no type for it, the token keeps its CSS value as text and has no
 * type.
 */
function valueAndType(group: string, value: string): DesignToken {
  // A value that points at another token is kept as text. See the known limits at the top.
  if (value.includes("var(")) return { $value: value };

  if (group === "font-family") {
    const name = firstFontName(value);
    return name ? { $value: name, $type: "fontFamily" } : { $value: value };
  }
  if (group === "font-weight") {
    const weight = readFontWeight(value);
    return weight === undefined ? { $value: value } : { $value: weight, $type: "fontWeight" };
  }

  const colour = readColour(value);
  if (colour) return { $value: colour, $type: "color" };

  const dimension = readDimension(value);
  if (dimension) return { $value: dimension, $type: "dimension" };

  if (PLAIN_NUMBER.test(value)) return { $value: Number(value), $type: "number" };

  const shadows = readShadows(value);
  if (shadows) return { $value: shadows, $type: "shadow" };

  return { $value: value };
}

/**
 * The first font name in a font stack, without its quotes. A design tool takes
 * one font name. The fonts after the first are fallbacks for a browser.
 */
function firstFontName(stack: string): string | undefined {
  return splitOutside(stack, ",")[0]?.replace(/^(["'])(.*)\1$/, "$2");
}

/**
 * Reads a font weight the format has: a number from 1 to 1000, or one of its
 * words. Anything else gives undefined, such as bolder, which the format has
 * no word for.
 */
function readFontWeight(value: string): number | string | undefined {
  if (FONT_WEIGHT_WORDS.includes(value)) return value;
  const weight = plainNumber(value);
  // Text that is not a plain number is NaN here, and NaN is never in range.
  return weight >= 1 && weight <= 1000 ? weight : undefined;
}

/** Reads a size in px or rem, and gives it in pixels. Any other unit gives undefined. */
function readDimension(value: string): DimensionValue | undefined {
  const { number, unit } = PX_OR_REM.exec(value)?.groups ?? {};
  if (number === undefined) return undefined;
  return { value: unit === "rem" ? Number(number) * PX_PER_REM : Number(number), unit: "px" };
}

/** Reads a colour written as hex, rgb() or rgba(). Any other notation gives undefined. */
function readColour(value: string): ColourValue | undefined {
  if (HEX_COLOUR.test(value)) return readHex(value);
  const inside = RGB_COLOUR.exec(value)?.groups?.inside;
  return inside === undefined ? undefined : readRgb(inside);
}

function readHex(value: string): ColourValue {
  const digits = value.slice(1);
  // #FA0 is short for #FFAA00, so each digit of a short code is written twice.
  const full = digits.length <= 4 ? [...digits].map((digit) => digit + digit).join("") : digits;
  const pairs = full.match(/../g) ?? [];
  const [red = 0, green = 0, blue = 0, alpha = 255] = pairs.map((pair) => Number.parseInt(pair, 16));
  return srgb(red, green, blue, alpha / 255);
}

/**
 * Reads the inside of rgb() or rgba(), written with commas or with spaces. Red,
 * green and blue are numbers up to 255. The alpha is a number up to 1 or a
 * percentage.
 */
function readRgb(inside: string): ColourValue | undefined {
  const [redText, greenText, blueText, alphaText = "1", ...others] = inside
    .split(/[\s,/]+/)
    .filter((part) => part !== "");
  if (redText === undefined || greenText === undefined || blueText === undefined || others.length > 0) {
    return undefined;
  }

  const red = plainNumber(redText);
  const green = plainNumber(greenText);
  const blue = plainNumber(blueText);
  const alpha = alphaText.endsWith("%") ? plainNumber(alphaText.slice(0, -1)) / 100 : plainNumber(alphaText);

  // Text that is not a plain number, such as 50%, is NaN here, and NaN is never in range.
  const inRange = [red, green, blue].every((channel) => channel >= 0 && channel <= 255) && alpha >= 0 && alpha <= 1;
  return inRange ? srgb(red, green, blue, alpha) : undefined;
}

/** The number that a piece of CSS stands for, or NaN if it is not a plain number. */
function plainNumber(text: string): number {
  return PLAIN_NUMBER.test(text) ? Number(text) : Number.NaN;
}

/** A colour from red, green and blue out of 255, and an alpha from 0 to 1. */
function srgb(red: number, green: number, blue: number, alpha: number): ColourValue {
  const hex = [red, green, blue].map((channel) => Math.round(channel).toString(16).padStart(2, "0")).join("");
  return {
    colorSpace: "srgb",
    components: [red / 255, green / 255, blue / 255],
    alpha,
    hex: `#${hex.toUpperCase()}`,
  };
}

/**
 * Reads one shadow, or several with commas between them, as CSS writes them.
 * Gives undefined if any part is one the format has no type for.
 */
function readShadows(value: string): ShadowValue | ShadowValue[] | undefined {
  const shadows: ShadowValue[] = [];

  for (const text of splitOutside(value, ",")) {
    const shadow = readShadow(text);
    if (!shadow) return undefined;
    shadows.push(shadow);
  }

  const [first, ...others] = shadows;
  return others.length === 0 ? first : shadows;
}

function readShadow(text: string): ShadowValue | undefined {
  const allParts = splitOutside(text, " ");
  const parts = allParts.filter((part) => part !== "inset");

  // CSS lets the colour come before the lengths or after them.
  const colourFirst = readColour(parts[0] ?? "");
  const colour = colourFirst ?? readColour(parts.at(-1) ?? "");
  const lengths = (colourFirst ? parts.slice(1) : parts.slice(0, -1)).map(readShadowLength);

  // CSS needs the two offsets. The format needs the blur and the spread too, and both are 0 when CSS leaves them out.
  const [offsetX, offsetY, blur = ZERO_PX, spread = ZERO_PX, ...others] = lengths;
  if (!colour || !offsetX || !offsetY || others.length > 0 || lengths.includes(undefined)) return undefined;

  const shadow: ShadowValue = { color: colour, offsetX, offsetY, blur, spread };
  if (parts.length < allParts.length) shadow.inset = true;
  return shadow;
}

/** Reads a length in a shadow. A bare 0 can only be a length there, so it is 0px. */
function readShadowLength(text: string): DimensionValue | undefined {
  return text === "0" ? ZERO_PX : readDimension(text);
}

/** Splits text at a separator, but not at one inside quotes or brackets. */
function splitOutside(text: string, separator: "," | " "): string[] {
  const parts: string[] = [];
  let part = "";
  let openQuote = "";
  let depth = 0;

  for (const character of text) {
    if (openQuote) {
      if (character === openQuote) openQuote = "";
    } else if (character === '"' || character === "'") {
      openQuote = character;
    } else if (character === "(") {
      depth += 1;
    } else if (character === ")") {
      depth -= 1;
    }

    if (character === separator && !openQuote && depth === 0) {
      parts.push(part);
      part = "";
    } else {
      part += character;
    }
  }
  parts.push(part);

  return parts.map((each) => each.trim()).filter((each) => each !== "");
}

// The command line.

interface Arguments {
  check: boolean;
  cssPath: string;
  jsonPath: string;
}

function readArguments(args: string[]): Arguments {
  const check = args.includes("--check");
  const paths = args.filter((arg) => arg !== "--check");
  const unknownOption = paths.find((path) => path.startsWith("-"));

  if (unknownOption) throw new TokensError(`Unknown option: ${unknownOption}\n\n${USAGE}`);

  const [cssPath, jsonPath, ...others] = paths;
  if (cssPath === undefined) return { check, cssPath: DEFAULT_CSS, jsonPath: DEFAULT_JSON };
  if (jsonPath === undefined || others.length > 0) {
    throw new TokensError(`Give no paths, or two: the CSS file to read, then the JSON file to write.\n\n${USAGE}`);
  }
  const resolved = { check, cssPath: resolve(cssPath), jsonPath: resolve(jsonPath) };
  refuseToWriteOverCss(resolved);
  return resolved;
}

/**
 * Stops before a CSS file is written over with JSON. The second path is the
 * file to write, and it is easy to give the CSS file there by mistake, when the
 * JSON file does not exist yet and the shell completes the path.
 */
function refuseToWriteOverCss({ cssPath, jsonPath }: Arguments): void {
  if (jsonPath.toLowerCase().endsWith(".css")) {
    const suggestion = shown(cssPath).replace(/(\.css)?$/i, ".json");
    throw new TokensError(
      `The second path is the JSON file to write, and ${shown(jsonPath)} is a CSS file. Nothing was written. ` +
        `Give another path for the JSON, such as ${suggestion}.`,
    );
  }
  if (jsonPath === cssPath) {
    throw new TokensError(
      `Both paths are the same file: ${shown(cssPath)}. The first is the CSS file to read ` +
        "and the second is the JSON file to write. Nothing was written.",
    );
  }
}

/** The JSON file that goes with a CSS file, and what there is to say about it once it is written. */
interface Expected {
  json: string;
  /** One line for each thing a person should know that the JSON does not show at a glance. */
  notes: string[];
}

/** Reads the CSS and returns the text of the JSON file that goes with it, and the notes on it. */
function expectedJson(cssPath: string): Expected {
  if (!existsSync(cssPath)) {
    throw new TokensError(
      `Cannot find the CSS file to read: ${shown(cssPath)}\n` +
        `Check the path. With no paths, the file read is ${shown(DEFAULT_CSS)}.`,
    );
  }

  const tokens = readCssTokens(readFileSync(cssPath, "utf8"));
  if (tokens.length === 0) {
    throw new TokensError(
      `No tokens found in ${shown(cssPath)}. A token is a custom property, such as --color-page: #F8F6F1;`,
    );
  }

  const noType = namesWithNoType(tokens);
  const setAgain = tokens.filter((token) => token.setAgainInAtRule).map((token) => `--${token.name}`);
  const onlyInAtRule = tokens.filter((token) => token.onlyInAtRule).map((token) => `--${token.name}`);

  const file = toDesignTokens(tokens, fileDescription(noType, setAgain, onlyInAtRule));
  const notes: string[] = [];
  if (noType.length > 0) {
    notes.push(`Kept as text, with no type: ${noType.join(", ")}. A design tool may skip these.`);
  }
  if (setAgain.length > 0) {
    notes.push(
      `Set again inside an at-rule, such as @media: ${setAgain.join(", ")}. The JSON has the value set outside it.`,
    );
  }
  if (onlyInAtRule.length > 0) {
    notes.push(
      `Only set inside an at-rule, such as @media: ${onlyInAtRule.join(", ")}. The JSON has the first value set there.`,
    );
  }
  return { json: `${JSON.stringify(file, null, 2)}\n`, notes };
}

/** True for the pair of files that the script uses when it is given no paths. */
function isDefaultPair(cssPath: string, jsonPath: string): boolean {
  return cssPath === DEFAULT_CSS && jsonPath === DEFAULT_JSON;
}

/**
 * The note at the top of the JSON: what made the file, how to make it again,
 * how the values are written, which tokens have no type, and which are set
 * inside an at-rule.
 *
 * It names no file, so the same CSS gives the same JSON wherever the two files
 * are.
 */
function fileDescription(noType: string[], setAgain: string[], onlyInAtRule: string[]): string {
  const keptAsText =
    noType.length === 0
      ? ""
      : " This script has no type for the values of these tokens, so they keep their CSS value as text " +
        `and have no type: ${noType.join(", ")}.`;
  const setAgainInAtRule =
    setAgain.length === 0
      ? ""
      : " These tokens are set again inside an at-rule, such as @media. " +
        `This file has the value set outside it, and not the value set inside: ${setAgain.join(", ")}.`;
  const setOnlyInAtRule =
    onlyInAtRule.length === 0
      ? ""
      : " These tokens are only set inside an at-rule, such as @media. " +
        `This file has the first value set there: ${onlyInAtRule.join(", ")}.`;

  return (
    "Generated by scripts/tokens-json.ts from the CSS file that holds the design tokens. " +
    "Do not edit this file by hand. " +
    "If that CSS file changes, run bun run tokens:json in the frontend folder to make this file again. " +
    "The tokens are in the Design Tokens Community Group format, version 2025.10, for design tools that import it. " +
    "Each token has its value from the CSS, written the way the format asks. " +
    "A colour is its red, green and blue parts from 0 to 1, with its alpha and its hex code. " +
    "A size is a number of pixels. A size in rem in the CSS is written in pixels, at 16 pixels to 1rem. " +
    "A font family is the first font name in its font stack." +
    keptAsText +
    setAgainInAtRule +
    setOnlyInAtRule
  );
}

/**
 * A path as it is shown in messages: from the folder the command was run in,
 * or in full if the file is outside that folder.
 */
function shown(path: string): string {
  const fromHere = relative(process.cwd(), path);
  return fromHere.startsWith("..") ? path : fromHere;
}

function write(expected: Expected, { cssPath, jsonPath }: Arguments): number {
  mkdirSync(dirname(jsonPath), { recursive: true });
  writeFileSync(jsonPath, expected.json);
  console.log(`Wrote ${shown(jsonPath)} from ${shown(cssPath)}.`);
  for (const note of expected.notes) console.log(note);
  return 0;
}

function check(expected: Expected, { cssPath, jsonPath }: Arguments): number {
  const howToFix = isDefaultPair(cssPath, jsonPath)
    ? "To make it again, run bun run tokens:json in the frontend folder."
    : "To make it again, run bun run tokens:json with the same two paths.";

  if (!existsSync(jsonPath)) {
    console.error(`${shown(jsonPath)} is missing. ${howToFix}`);
    return 1;
  }

  // Git can check a file out with Windows line endings. That is not a change to the tokens.
  const current = readFileSync(jsonPath, "utf8").replaceAll("\r\n", "\n");
  if (current !== expected.json) {
    console.error(`${shown(jsonPath)} is out of date. It does not match ${shown(cssPath)}. ${howToFix}`);
    return 1;
  }

  console.log(`${shown(jsonPath)} is up to date with ${shown(cssPath)}.`);
  return 0;
}

/** Runs the command and returns its exit code. */
function main(args: string[]): number {
  try {
    const options = readArguments(args);
    const expected = expectedJson(options.cssPath);
    return options.check ? check(expected, options) : write(expected, options);
  } catch (error) {
    if (!(error instanceof TokensError)) throw error;
    console.error(error.message);
    return 1;
  }
}

if (import.meta.main) {
  process.exitCode = main(process.argv.slice(2));
}
