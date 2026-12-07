// Match common address spellings without changing the displayed place name.
const ROMAN: Record<string, string> = { i: "1", ii: "2", iii: "3", iv: "4", v: "5" };
const PLACE_TYPES = /\b(hospital|apartment|mall|school|hotel|tower)s\b/g;

function singularPlaceType(text: string): string {
  return text.replace(PLACE_TYPES, "$1");
}

export function normalizePlaceName(text: string): string {
  const name = text.normalize("NFKC").toLowerCase()
    .replace(/[०-९]/g, (digit) => String(digit.charCodeAt(0) - "०".charCodeAt(0)))
    .replace(/[^\p{L}\p{M}\p{N}]+/gu, " ")
    .replace(/(?:\bsec(?:tor)?|सेक्टर)\s*(?=\d)/gu, "sector ")
    .replace(/\bphase\s*(iii|iv|ii|i|v)\b/g, (_, number) => `phase ${ROMAN[number]}`)
    .trim();
  const local = name.replace(/\b(?:gurgaon|gurugram|ggn|haryana|india)\b|गुरुग्राम|गुड़गांव|हरियाणा/gu, " ").trim();
  return (local || name).replace(/\s+/g, " ");
}

function oneEdit(a: string, b: string): boolean {
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  if (a.length === b.length) {
    return a.slice(i + 1) === b.slice(i + 1)
      || (a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2));
  }
  return a.length < b.length ? a.slice(i) === b.slice(i + 1) : a.slice(i + 1) === b.slice(i);
}

export type PlaceQuery = { text: string; words: string[] };

export function placeQuery(text: string): PlaceQuery {
  const normalized = normalizePlaceName(text);
  return { text: normalized, words: normalized.split(" ") };
}

/** Prefer exact names and phrases. Allow one letter typo, never one digit typo. */
export function placeScore(name: string, words: string[], query: PlaceQuery): number {
  if (!name || !query.text) return 0;
  if (name === query.text) return 100;
  if (singularPlaceType(name) === singularPlaceType(query.text)) return 97;
  if (name.startsWith(query.text + " ")) return 91;
  if (` ${name} `.includes(` ${query.text} `)) return 82;

  let score = 0;
  let edits = 0;
  for (const term of query.words) {
    if (words.includes(term)) {
      score += 3;
    } else if (term.length >= 3 && !/\d/.test(term) && words.some((word) => word.startsWith(term))) {
      score += 2;
    } else if (term.length >= 5 && edits === 0 && !/\d/.test(term)
      && words.some((word) => word[0] === term[0] && oneEdit(singularPlaceType(term), singularPlaceType(word)))) {
      edits++;
    } else {
      return 0;
    }
  }
  const extraWords = Math.max(0, words.length - query.words.length);
  return edits ? 25 + Math.min(score, 17) - Math.min(extraWords, 5) : 52 + Math.min(score, 17);
}

/** Use address words to narrow a name match without promoting places by address alone. */
export function addressScore(name: PlaceQuery, address: string[], query: PlaceQuery): number {
  if (query.words.length < 2) return 0;
  const subject = query.words.filter((word) => !address.includes(word));
  if (!subject.length || subject.length === query.words.length) return 0;
  const score = placeScore(name.text, name.words, { text: subject.join(" "), words: subject });
  return score >= 52 ? 34 + score / 10 : 0;
}
