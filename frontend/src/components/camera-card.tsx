import { BatteryCharging, BatteryLow, BatteryMedium, Camera as CameraIcon, Loader2, RefreshCw, Video, WifiOff } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { useChange } from "@/hooks/use-data"
import { api, type Camera, pictureUrl } from "@/lib/api"
import { ago, clock } from "@/lib/format"
import { KINDS, kindsOf, labelOf } from "@/lib/kinds"
import { cn } from "@/lib/utils"

type Props = { camera: Camera; low: number; selected: boolean; onSelect: () => void; onLive: () => void }

/** The picture shows only this camera's events below; the round button takes a new one. */
export function CameraCard({ camera, low, selected, onSelect, onLive }: Props) {
  const take = useChange(api.takePicture)
  const wakes = camera.battery !== null
  const Battery = camera.charging ? BatteryCharging : camera.battery !== null && camera.battery < low ? BatteryLow : BatteryMedium
  return (
    <div className={cn("flex min-w-0 flex-col overflow-hidden rounded-xl border bg-card transition-shadow", selected && "ring-2 ring-ring")}>
      <div className="relative flex-1 bg-neutral-900 text-neutral-300" style={{ aspectRatio: Math.max(16 / 9, Math.min(camera.shape ?? 0, 32 / 9)) }}>
        <button
          type="button"
          aria-pressed={selected}
          aria-label={`Show events from ${camera.name}`}
          onClick={onSelect}
          className="absolute inset-0 flex items-center justify-center outline-none focus-visible:ring-3 focus-visible:ring-ring focus-visible:ring-inset"
        >
          {camera.picture_at ? (
            <img src={pictureUrl(camera)} alt="" className={cn("size-full object-contain", !camera.online && "opacity-50 grayscale")} />
          ) : (
            <span className="flex flex-col items-center gap-2 px-6 text-center text-sm">
              <CameraIcon className="size-6" />
              {wakes ? "A picture comes with the next motion" : "No picture yet"}
            </span>
          )}
        </button>
        {camera.now.length > 0 && (
          <span className="pointer-events-none absolute top-2 left-2 flex items-center gap-1.5 rounded-full bg-black/70 px-2.5 py-1 text-xs font-medium text-white">
            <span className="size-2 rounded-full bg-red-500 motion-safe:animate-pulse" />
            {labelOf(camera.now.length > 1 ? camera.now.filter((k) => k !== "motion") : camera.now)} now
          </span>
        )}
        {camera.picture_at && (
          <span className="pointer-events-none absolute bottom-2 left-2 rounded-full bg-black/70 px-2.5 py-1 text-xs text-white">{ago(camera.picture_at)}</span>
        )}
        {camera.online && (
          <Button size="sm" aria-label={`Watch ${camera.name} live`} onClick={onLive} className="absolute right-12 bottom-2 h-8 rounded-full bg-black/70 text-white hover:bg-black/90">
            <Video /> Live
          </Button>
        )}
        {camera.online && (
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                size="icon"
                aria-label={`Take a new picture with ${camera.name}`}
                disabled={take.isPending}
                onClick={() => take.mutate(camera.id)}
                className="absolute right-2 bottom-2 rounded-full bg-black/70 text-white hover:bg-black/90"
              >
                {take.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />}
              </Button>
            </TooltipTrigger>
            <TooltipContent>{wakes ? "New picture. Wakes the camera, which uses a little battery." : "New picture"}</TooltipContent>
          </Tooltip>
        )}
      </div>
      <div className="flex flex-col gap-1 p-3">
        <div className="flex items-center justify-between gap-3">
          <h3 className="truncate font-medium">{camera.name}</h3>
          <div className="flex shrink-0 items-center gap-3 text-sm">
            {camera.battery !== null && (
              <span className={cn("flex items-center gap-1 tabular-nums", camera.battery < low ? "font-medium text-destructive" : "text-muted-foreground")}>
                <Battery className="size-4" aria-hidden />
                <span className="sr-only">Battery</span>
                {camera.battery}%{camera.charging && <span className="sr-only">, charging</span>}
              </span>
            )}
            {!camera.online && (
              <span className="flex items-center gap-1 text-destructive">
                <WifiOff className="size-4" aria-hidden /> Offline
              </span>
            )}
          </div>
        </div>
        <Latest camera={camera} />
      </div>
    </div>
  )
}

function Latest({ camera }: { camera: Camera }) {
  if (!camera.latest) return <p className="text-sm text-muted-foreground">Nothing today</p>
  const Icon = KINDS[kindsOf(camera.latest.kinds)[0]].icon
  return (
    <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="truncate">
        {labelOf(camera.latest.kinds)} at {clock(camera.latest.starts)}
      </span>
      <span className="ml-auto shrink-0 tabular-nums">{camera.events_today} today</span>
    </p>
  )
}
