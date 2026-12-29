import { Maximize, Minimize, ZoomIn, ZoomOut } from "lucide-react"
import { type ReactNode, type RefObject, useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { useZoom } from "@/hooks/use-zoom"
import { cn } from "@/lib/utils"

type PhoneVideo = HTMLVideoElement & { webkitEnterFullscreen?: () => void }
type Props = {
  video: RefObject<HTMLVideoElement | null>
  /** How many times as wide as high, until the video says so itself */
  shape: number
  /** The video itself */
  children: ReactNode
  /** Over the video: that it's loading, or what's wrong */
  message?: ReactNode
  /** On the left of the bar below it */
  controls?: ReactNode
}

/** A video that can be zoomed. The browser's own controls would be zoomed too, so it has a bar of its own. */
export function VideoFrame({ video, shape, children, message, controls }: Props) {
  const frame = useRef<HTMLDivElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const { view, box, zoom, reset, handlers, most } = useZoom(stage)
  const [full, setFull] = useState(false)
  const zoomed = view.scale > 1

  useEffect(() => {
    const changed = () => setFull(!!document.fullscreenElement && document.fullscreenElement === frame.current)
    document.addEventListener("fullscreenchange", changed)
    return () => document.removeEventListener("fullscreenchange", changed)
  }, [])

  const toggleFull = () => {
    if (full) void document.exitFullscreen()
    else if (frame.current?.requestFullscreen) void frame.current.requestFullscreen().catch(() => {})
    else (video.current as PhoneVideo | null)?.webkitEnterFullscreen?.() // iPhones only do this for the video itself
  }

  return (
    <div ref={frame} className={cn("dark flex min-w-0 flex-col overflow-hidden bg-neutral-950 text-neutral-200", full ? "h-full" : "rounded-lg")}>
      <div
        ref={stage}
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
        tabIndex={0}
        role="group"
        aria-label="Video. Plus and minus zoom, and the arrow keys move around when zoomed in."
        className={cn(
          "relative min-h-0 w-full overflow-hidden outline-none select-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
          full ? "flex-1" : "max-h-[68svh]",
          zoomed ? "cursor-grab touch-none active:cursor-grabbing" : "cursor-crosshair touch-pan-y",
        )}
        style={full ? undefined : { aspectRatio: shape }}
        {...handlers}
      >
        <div className="size-full origin-top-left" style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})` }}>
          {children}
        </div>
        {box && <div className="pointer-events-none absolute border-2 border-white bg-white/15 shadow-[0_0_0_1px_rgb(0_0_0/0.5)]" style={box} />}
        {message && <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-4 text-center text-sm">{message}</div>}
      </div>
      <div className="flex shrink-0 flex-wrap items-center gap-x-1 gap-y-0.5 px-1.5 py-1">
        <div className="flex min-w-0 flex-1 items-center gap-1">{controls}</div>
        <div className="flex items-center">
          <Button variant="ghost" size="icon-sm" aria-label="Zoom out" disabled={!zoomed} onClick={() => zoom(1 / 1.5)}>
            <ZoomOut />
          </Button>
          <Button variant="ghost" size="sm" className="w-13 px-0 tabular-nums" aria-label="Show the whole picture" disabled={!zoomed} onClick={reset}>
            {Math.round(view.scale * 100)}%
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label="Zoom in" disabled={most} onClick={() => zoom(1.5)}>
            <ZoomIn />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label={full ? "Leave full screen" : "Full screen"} onClick={toggleFull}>
            {full ? <Minimize /> : <Maximize />}
          </Button>
        </div>
      </div>
    </div>
  )
}

export function ZoomHint() {
  return (
    <p className="text-xs text-muted-foreground">
      <span className="pointer-coarse:hidden">Drag over an area to zoom in on it, or scroll. Double-click to go back.</span>
      <span className="hidden pointer-coarse:inline">Pinch to zoom, or double-tap.</span>
    </p>
  )
}
