import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

const css = readFileSync(resolve(__dirname, "../index.css"), "utf8");

describe("global dropdown styles", () => {
  let stylesheet: HTMLStyleElement;

  beforeEach(() => {
    stylesheet = document.createElement("style");
    stylesheet.textContent = css;
    document.head.append(stylesheet);
  });

  afterEach(() => {
    stylesheet.remove();
  });

  const caretRulesFor = (select: HTMLSelectElement) =>
    Array.from(stylesheet.sheet?.cssRules ?? [])
      .filter((rule): rule is CSSStyleRule => rule instanceof CSSStyleRule)
      .filter(
        (rule) =>
          select.matches(rule.selectorText) &&
          rule.style.getPropertyValue("appearance") === "none",
      );

  it("reserves space for the shared caret and truncates long selected labels", () => {
    const select = document.createElement("select");
    const rules = caretRulesFor(select);

    expect(rules).toHaveLength(1);
    const { selectorText, style } = rules[0];
    expect(style.getPropertyValue("-webkit-appearance")).toBe("none");
    expect(style.getPropertyValue("background-image")).toContain(
      "data:image/svg+xml",
    );
    const normalizeSelector = (selector: string) =>
      selector.trim().replace(/\s+/g, " ");
    const rawBlock = [
      ...css.matchAll(/^[ \t]*(select[^{}]*)\{([^{}]*)\}/gm),
    ].find(
      ([, selector]) =>
        normalizeSelector(selector) === normalizeSelector(selectorText),
    )?.[2];
    expect(rawBlock).toMatch(
      /(?:^|;)\s*background-position\s*:\s*right\s+0\.75em\s+center\s*(?:;|$)/,
    );
    expect(style.getPropertyValue("background-size")).toMatch(
      /^1em(?: auto)?$/,
    );
    expect(style.getPropertyValue("background-repeat")).toBe("no-repeat");
    expect(style.getPropertyValue("padding-right")).toBe("2.5em");
    expect(style.getPropertyValue("text-overflow")).toBe("ellipsis");

    select.size = 1;
    expect(caretRulesFor(select)).toHaveLength(1);
  });

  it("leaves multiple-selection controls and visible listboxes native", () => {
    const select = document.createElement("select");
    select.multiple = true;
    expect(caretRulesFor(select)).toHaveLength(0);

    select.multiple = false;
    select.size = 4;
    expect(caretRulesFor(select)).toHaveLength(0);
  });
});
