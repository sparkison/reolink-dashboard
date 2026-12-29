export const dayKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`

/** 0 for Sunday, 1 for Monday: whatever is usual where this browser is from */
export function firstWeekday(): number {
  const locale = new Intl.Locale(navigator.language) as Intl.Locale & { getWeekInfo?: () => { firstDay: number }; weekInfo?: { firstDay: number } }
  return ((locale.getWeekInfo?.() ?? locale.weekInfo)?.firstDay ?? 7) % 7
}

/** "2026-12-28" and -1 give "2026-12-27" */
export function shiftDay(day: string, by: number): string {
  const d = new Date(`${day}T00:00`)
  d.setDate(d.getDate() + by)
  return dayKey(d)
}

export const clock = (at: number) => new Date(at * 1000).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })

export const clockWithSeconds = (at: number) => new Date(at * 1000).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" })

export function length(seconds: number): string {
  return seconds < 60 ? `${seconds} sec` : `${Math.floor(seconds / 60)} min${seconds % 60 ? ` ${seconds % 60} sec` : ""}`
}

export function ago(at: number, now = Date.now() / 1000): string {
  const minutes = Math.max(0, Math.floor((now - at) / 60))
  if (minutes < 1) return "just now"
  if (minutes < 60) return `${minutes} min ago`
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} hr ago`
  const days = Math.floor(minutes / 60 / 24)
  return days === 1 ? "yesterday" : `${days} days ago`
}
