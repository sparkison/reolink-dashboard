import { Loader2, Play } from "lucide-react"
import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { VideoFrame, ZoomHint } from "@/components/video-frame"
import { type Camera, liveUrl, pictureUrl } from "@/lib/api"
import { LiveError, playLive } from "@/lib/live-player"
import { cn } from "@/lib/utils"

const AWAY = 15_000 // how long it keeps going in a tab nobody looks at

type State = { name: "starting" | "playing" } | { name: "stopped" | "failed"; why: string }

export function LiveDialog({ camera, onClose }: { camera: Camera; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null)
  const [sharp, setSharp] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState<State>({ name: "starting" })
  const [shape, setShape] = useState(camera.shape ?? 16 / 9)
  const battery = camera.battery !== null
  const over = state.name === "stopped" || state.name === "failed"

  useEffect(() => {
    const control = new AbortController()
    let timer = 0
    const stop = (next: State) => {
      if (control.signal.aborted) return
      control.abort()
      setState(next)
    }
    const looked = () => {
      window.clearTimeout(timer)
      if (document.hidden) timer = window.setTimeout(() => stop({ name: "stopped", why: "Paused while you were away." }), AWAY)
    }
    document.addEventListener("visibilitychange", looked)
    playLive(video.current!, liveUrl(camera.id, sharp ? "main" : "sub"), control.signal).then(
      (ranOut) =>
        stop(ranOut ? { name: "stopped", why: battery ? "Paused to save the camera’s battery." : "Still watching?" } : { name: "failed", why: "The camera stopped sending video." }),
      (e: unknown) => stop({ name: "failed", why: e instanceof LiveError ? e.message : "The connection was lost." }),
    )
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener("visibilitychange", looked)
      control.abort()
    }
  }, [camera.id, sharp, attempt, battery])

  const again = () => {
    setState({ name: "starting" })
    setAttempt(attempt + 1)
  }
  const choose = (hd: boolean) => {
    setState({ name: "starting" })
    setSharp(hd)
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle className="pr-8">{camera.name}, live</DialogTitle>
          <DialogDescription>{battery ? "Watching uses the camera’s battery, so it pauses after 3 minutes. There’s no sound." : "There’s no sound."}</DialogDescription>
        </DialogHeader>
        <DialogBody>
          <VideoFrame
            video={video}
            shape={shape}
            message={
              state.name !== "playing" && (
                <div role={state.name === "failed" ? "alert" : "status"} className="flex flex-col items-center gap-3 rounded-xl bg-black/75 px-5 py-4 text-white">
                  {over ? (
                    <>
                      {state.why}
                      <Button size="sm" className="pointer-events-auto" onClick={again}>
                        <Play /> {state.name === "failed" ? "Try again" : "Keep watching"}
                      </Button>
                    </>
                  ) : (
                    <span className="flex items-center gap-2">
                      <Loader2 className="size-4 animate-spin" /> {battery ? "Waking the camera…" : "Connecting…"}
                    </span>
                  )}
                </div>
              )
            }
            controls={
              <>
                <span className="flex items-center gap-1.5 px-1.5 text-sm font-medium">
                  <span className={cn("size-2 rounded-full", state.name === "playing" ? "bg-red-500 motion-safe:animate-pulse" : "bg-neutral-600")} /> Live
                </span>
                <Button variant={sharp ? "secondary" : "ghost"} size="sm" aria-pressed={sharp} title="Sharper, and more data" onClick={() => choose(!sharp)}>
                  HD
                </Button>
              </>
            }
          >
            <video
              ref={video}
              muted
              autoPlay
              playsInline
              poster={camera.picture_at ? pictureUrl(camera) : undefined}
              className={cn("size-full object-contain", over && "opacity-40")}
              onLoadedMetadata={(e) => setShape(e.currentTarget.videoWidth / e.currentTarget.videoHeight || 16 / 9)}
              onPlaying={() => setState((s) => (s.name === "starting" ? { name: "playing" } : s))}
            />
          </VideoFrame>
          <ZoomHint />
        </DialogBody>
      </DialogContent>
    </Dialog>
  )
}
