/** Messages the browser writes itself. English is the source, so it needs no dictionary. */

type Values = Readonly<Record<string, string | number>>;
/** One text, or the Ukrainian forms for 1, for 2 to 4 and for 5 or more. */
type Dictionary = Readonly<Record<string, string | readonly [string, string, string]>>;

/** The page brings the texts of its language with it. An English page brings none. */
function readDictionary(): Dictionary {
  // The unit tests run without a page.
  if (typeof document === "undefined") return {};
  const text = document.getElementById("browser-messages")?.textContent;
  return text ? (JSON.parse(text) as Dictionary) : {};
}

const dictionary = readDictionary();

export const pageLanguage = (): string => document.documentElement.lang || "en";
/** Dates in the page's own words, whatever the browser is set to. */
export const dateLocale = (): string => (pageLanguage() === "uk" ? "uk" : "en-GB");

function fill(text: string, values: Values): string {
  return text.replace(/\{(\w+)\}/g, (hole, name: string) => String(values[name] ?? hole));
}

export function t(text: string, values: Values = {}): string {
  const found = dictionary[text];
  return fill(typeof found === "string" ? found : text, values);
}

/** The form that agrees with the count. Both English forms hold `{count}`. */
export function tn(count: number, one: string, many: string): string {
  const forms = dictionary[many];
  if (Array.isArray(forms)) {
    const kinds = ["one", "few", "many"];
    const kind = kinds.indexOf(new Intl.PluralRules("uk").select(count));
    return fill(String(forms[kind] ?? forms[2]), { count });
  }
  return fill(count === 1 ? one : many, { count });
}
