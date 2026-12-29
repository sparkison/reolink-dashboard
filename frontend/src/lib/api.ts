import type { CardWidth } from "@/lib/layout"

export type AuthStatus = { ready: boolean; away: boolean; authenticated: boolean }
export type Kind = "doorbell" | "person" | "vehicle" | "animal" | "package" | "motion"
/** A recording: `kinds` is what was recognised in it, and empty when the hub didn't say. */
export type CameraEvent = { id: number; camera: number; starts: number; ends: number; kinds: Kind[] }
export type Camera = {
  id: number
  name: string
  model: string
  doorbell: boolean
  online: boolean
  offline_since: number | null
  battery: number | null
  charging: boolean
  now: Kind[]
  picture_at: number | null
  /** How many times as wide as high its picture is */
  shape: number | null
  width: CardWidth
  events_today: number
  latest: CameraEvent | null
}
export type HubState = "setup" | "connecting" | "online" | "offline" | "refused"
export type Status = {
  hub: { state: HubState; since: number; model?: string; storage?: { used: number; available: boolean }[] }
  today: string
  keep_days: number
  low_battery: number
  cameras: Camera[]
}
export type Layout = { order: number[]; widths: Record<number, CardWidth> }
export type Day = { day: string; complete: boolean; events: CameraEvent[] }

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(`api/${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = data?.detail
    throw new Error(typeof detail === "string" ? detail : (detail?.[0]?.msg ?? `The server answered ${res.status}`))
  }
  return data as T
}

export const pictureUrl = (c: Camera) => `api/cameras/${c.id}/picture?at=${c.picture_at}`
export const liveUrl = (camera: number, quality: "sub" | "main") => `api/cameras/${camera}/live?quality=${quality}`
export const clipUrl = (id: number) => `api/events/${id}/clip`

export const api = {
  auth: () => request<AuthStatus>("auth"),
  unlock: (password: string) => request<AuthStatus>("auth/login", "POST", { password }),
  lock: () => request<AuthStatus>("auth/logout", "POST"),
  status: () => request<Status>("status"),
  day: (day: string) => request<Day>(`events?day=${day}`),
  takePicture: (camera: number) => request<{ picture_at: number }>(`cameras/${camera}/picture`, "POST"),
  arrange: (layout: Layout) => request("layout", "PUT", layout),
  retry: () => request("hub/retry", "POST"),
  whole: (id: number) => request<{ whole: boolean }>(`events/${id}/clip/whole`),
  /** Why a clip doesn't play. The video element only says that it doesn't. */
  clipProblem: async (id: number): Promise<string> => {
    const res = await fetch(clipUrl(id), { headers: { Range: "bytes=0-0" } }).catch(() => null)
    if (!res) return "Couldn’t reach the server"
    if (res.ok) return "This browser can’t play this recording. Try downloading it."
    return (await res.json().catch(() => null))?.detail ?? "The recording couldn’t be loaded"
  },
}
