/** What the money atlas shows for one country and one year: a tone and a word. */
export interface AtlasFigures {
  first: number;
  home: string;
  names: Record<string, string>;
  /** Hundredths for every year from the first one; 0 stands for "no record". */
  times: Record<string, number[]>;
}

const STEPS = [112, 140, 200];

/** The same seven tones as on the server: from -3 over 0 to 3. */
export function toneOf(hundredths: number | undefined): string {
  if (!hundredths) return "none";
  const size = hundredths >= 100 ? hundredths : 10000 / hundredths;
  const step = STEPS.filter((edge) => size >= edge).length;
  return String(hundredths >= 100 || step === 0 ? step : -step);
}

export function wordOf(figures: AtlasFigures, code: string, year: number, locale: string): string {
  const name = figures.names[code];
  if (!name || code === figures.home) return name ?? "";
  const hundredths = figures.times[code]?.[year - figures.first];
  if (!hundredths) return `${name}, ${year}: —`;
  const digits = hundredths >= 100 ? 1 : 2;
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: digits });
  return `${name}, ${year}: × ${number.format(hundredths / 100)}`;
}
