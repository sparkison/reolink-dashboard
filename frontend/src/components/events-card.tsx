import { ChevronLeft, ChevronRight, Loader2, Play } from "lucide-react"
import { useState } from "react"

import { ClipDialog } from "@/components/clip-dialog"
import { DatePicker } from "@/components/date-picker"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useDay } from "@/hooks/use-data"
import type { Kind, Status } from "@/lib/api"
import { clock, length, shiftDay } from "@/lib/format"
import { KINDS, kindsOf, labelOf } from "@/lib/kinds"
import { cn } from "@/lib/utils"

const PAGE = 60

export function EventsCard({ status, camera, onCamera }: { status: Status; camera: number | null; onCamera: (c: number | null) => void }) {
  // null follows today past midnight
  const [picked, setPicked] = useState<string | null>(null)
  const [kind, setKind] = useState<Kind | null>(null)
  const [shown, setShown] = useState(PAGE)
  const [playing, setPlaying] = useState<number | null>(null)
  const day = picked ?? status.today
  const { data, error, isPending, isFetching } = useDay(day, day === status.today)

  const go = (to: string) => {
    setPicked(to === status.today ? null : to)
    setShown(PAGE)
  }
  const ofCamera = (data?.events ?? []).filter((e) => camera === null || e.camera === camera)
  const kinds = (Object.keys(KINDS) as Kind[]).map((k) => ({ kind: k, count: ofCamera.filter((e) => kindsOf(e.kinds).includes(k)).length })).filter((k) => k.count || k.kind === kind)
  const events = ofCamera.filter((e) => kind === null || kindsOf(e.kinds).includes(kind))
  const names = new Map(status.cameras.map((c) => [c.id, c.name]))
  const index = events.findIndex((e) => e.id === playing)

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Events
          {isFetching && !isPending && <Loader2 className="size-4 animate-spin text-muted-foreground" aria-label="Refreshing" />}
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex min-w-0 items-center gap-1">
            <Button variant="outline" size="icon" aria-label="Day before" disabled={day <= shiftDay(status.today, -status.keep_days)} onClick={() => go(shiftDay(day, -1))}>
              <ChevronLeft />
            </Button>
            <DatePicker id="day" value={day} today={status.today} onChange={go} />
            <Button variant="outline" size="icon" aria-label="Day after" disabled={day >= status.today} onClick={() => go(shiftDay(day, 1))}>
              <ChevronRight />
            </Button>
          </div>
          <Select value={camera === null ? "all" : String(camera)} onValueChange={(v) => onCamera(v === "all" ? null : Number(v))}>
            <SelectTrigger aria-label="Camera">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All cameras</SelectItem>
              {status.cameras.map((c) => (
                <SelectItem key={c.id} value={String(c.id)}>
                  {c.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {kinds.length > 0 && (
          <div className="flex flex-wrap gap-2" role="group" aria-label="Show only">
            <Chip on={kind === null} onClick={() => setKind(null)}>
              All {ofCamera.length}
            </Chip>
            {kinds.map(({ kind: k, count }) => {
              const { icon: Icon, label } = KINDS[k]
              return (
                <Chip key={k} on={kind === k} onClick={() => setKind(kind === k ? null : k)}>
                  <Icon className="size-3.5" aria-hidden /> {label} {count}
                </Chip>
              )
            })}
          </div>
        )}
        {error && (
          <p role="alert" className="text-destructive">
            {error.message}
          </p>
        )}
        {data && !data.complete && <p className="text-sm text-muted-foreground">The hub didn’t answer for every camera, so some recordings may be missing.</p>}
        {isPending && (
          <div className="flex flex-col gap-2" role="status" aria-label="Asking the hub">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-14" />
            ))}
          </div>
        )}
        {data && !events.length && <p className="py-6 text-center text-muted-foreground">{ofCamera.length ? "Nothing like that this day." : "Nothing was recorded this day."}</p>}
        <ul className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
          {events.slice(0, shown).map((e) => {
            const { icon: Icon, color } = KINDS[kindsOf(e.kinds)[0]]
            return (
              <li key={e.id}>
                <button
                  type="button"
                  onClick={() => setPlaying(e.id)}
                  className="group flex w-full items-center gap-3 rounded-lg border p-2.5 text-left outline-none transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-md bg-muted group-hover:bg-background", color)}>
                    <Icon className="size-5" aria-hidden />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{labelOf(e.kinds)}</span>
                    <span className="block truncate text-sm text-muted-foreground">{names.get(e.camera) ?? "A camera that’s gone"}</span>
                  </span>
                  <span className="shrink-0 text-right text-sm tabular-nums">
                    {clock(e.starts)}
                    <span className="block text-muted-foreground">{length(e.ends - e.starts)}</span>
                  </span>
                  <Play className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                </button>
              </li>
            )
          })}
        </ul>
        {events.length > shown && (
          <Button variant="outline" className="self-center" onClick={() => setShown(shown + PAGE)}>
            Show more ({events.length - shown} left)
          </Button>
        )}
      </CardContent>
      {index >= 0 && (
        <ClipDialog
          event={events[index]}
          camera={status.cameras.find((c) => c.id === events[index].camera)}
          onClose={() => setPlaying(null)}
          // the list has the newest first
          onEarlier={index < events.length - 1 ? () => setPlaying(events[index + 1].id) : undefined}
          onLater={index > 0 ? () => setPlaying(events[index - 1].id) : undefined}
        />
      )}
    </Card>
  )
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={cn(
        "flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm tabular-nums outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50",
        on ? "border-primary bg-primary text-primary-foreground" : "hover:bg-muted",
      )}
    >
      {children}
    </button>
  )
}
