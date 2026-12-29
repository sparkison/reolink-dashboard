export type CardWidth = "normal" | "half" | "wide" | "full"

const COLUMNS = 12
const WIDE = { normal: 4, half: 6, wide: 8, full: 12 }
/** On a tablet there's only room for two next to each other */
const NARROW = { normal: 6, half: 6, wide: 12, full: 12 }

/**
 * How many of the 12 columns each card takes. They stay in order, and each row is stretched to its full width, so there's
 * never a gap. Four are shown as two and two, instead of three and a lonely one.
 */
export function spans(widths: CardWidth[], narrow = false): number[] {
  const rows: number[][] = []
  for (const width of widths) {
    const size = (narrow ? NARROW : WIDE)[width] ?? WIDE.normal
    const row = rows.at(-1)
    if (row && sum(row) + size <= COLUMNS) row.push(size)
    else rows.push([size])
  }
  rows.forEach((row, i) => {
    const before = rows[i - 1]
    if (before?.length > 2 && row.length === 1 && row[0] <= COLUMNS / 2) row.unshift(before.pop()!)
  })
  return rows.flatMap(stretch)
}

const sum = (row: number[]) => row.reduce((a, b) => a + b, 0)

function stretch(row: number[]): number[] {
  const exact = row.map((size) => (size * COLUMNS) / sum(row))
  const result = exact.map(Math.floor)
  // what rounding down left over goes to those that lost the most
  const order = exact.map((_, i) => i).toSorted((a, b) => (exact[b] % 1) - (exact[a] % 1))
  for (let left = COLUMNS - sum(result), i = 0; left > 0; left--, i++) result[order[i]]++
  return result
}
