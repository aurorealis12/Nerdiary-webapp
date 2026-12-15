// Letters that Unicode does not split into a base letter and an accent.
const EXTRA_PLAIN_LETTERS: Record<string, string> = {
  ł: 'l',
  Ł: 'L',
  ø: 'o',
  Ø: 'O',
  đ: 'd',
  Đ: 'D',
  ß: 'ss',
}

/**
 * Text for comparing in searches: lower case and without accents ("Mötley Wiedźmin" -> "motley wiedzmin").
 * The same rule as `plain()` in the backend search, so both searches behave alike.
 */
export const plainText = (text: string): string =>
  text
    .replace(/[łŁøØđĐß]/g, (letter) => EXTRA_PLAIN_LETTERS[letter])
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()

/**
 * The Polish noun form for a count: 1 dzieło, 2–4 dzieła (also 22–24), 0 and 5+ dzieł (also 12–14).
 * `few` is used for 2–4, `many` for the rest.
 */
export const plural = (count: number, one: string, few: string, many: string): string => {
  if (count === 1) return one
  const lastDigit = count % 10
  const lastTwo = count % 100
  return lastDigit >= 2 && lastDigit <= 4 && (lastTwo < 12 || lastTwo > 14) ? few : many
}

export const worksLabel = (count: number): string => `${count} ${plural(count, 'dzieło', 'dzieła', 'dzieł')}`
