import { Loader2, Pause, Play, Volume2, VolumeX } from "lucide-react"
import { useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { VideoFrame } from "@/components/video-frame"
import { useWhole } from "@/hooks/use-data"
import { api, clipUrl } from "@/lib/api"

const time = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`

/**
 * Plays what has arrived so far. Skipping needs all of it, so that switches to the whole file.
 * `seconds` is how long the hub says it is: the file itself only knows once all of it is here.
 */
export function ClipPlayer({ id, seconds, shape: expected }: { id: number; seconds: number; shape: number | null }) {
  const video = useRef<HTMLVideoElement>(null)
  const { data, isError } = useWhole(id)
  const whole = !!data?.whole
  const [src, setSrc] = useState("")
  const next = useRef<number | null>(null) // where to go on in the whole file
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading")
  const [problem, setProblem] = useState("")
  const [playing, setPlaying] = useState(false)
  const [waiting, setWaiting] = useState(false)
  const [muted, setMuted] = useState(true)
  const [at, setAt] = useState(0)
  const [ready, setReady] = useState(0)
  const [length, setLength] = useState(seconds)
  const [shape, setShape] = useState(expected ?? 16 / 9)

  const arrived = () => {
    const v = video.current
    if (!v) return
    const end = (ranges: TimeRanges) => (ranges.length ? ranges.end(ranges.length - 1) : 0)
    setReady(Math.max(end(v.buffered), Number.isFinite(end(v.seekable)) ? end(v.seekable) : 0))
    if (Number.isFinite(v.duration)) setLength(Math.max(seconds, v.duration))
  }
  // decided once: what's playing isn't replaced until someone skips
  if (!src && (data || isError)) setSrc(whole ? `${clipUrl(id)}?whole=true` : clipUrl(id))

  const jump = (to: number) => {
    const v = video.current
    if (!v || !whole) return
    setAt(to)
    if (!src.endsWith("whole=true")) {
      next.current = to
      setWaiting(true)
      setSrc(`${clipUrl(id)}?whole=true`)
    } else if (next.current !== null) next.current = to
    else v.currentTime = Math.min(to, v.duration - 0.1)
  }
  const toggle = () => {
    const v = video.current
    if (!v) return
    if (v.ended) jump(0)
    if (v.paused) void v.play().catch(() => {})
    else v.pause()
  }

  return (
    <VideoFrame
      video={video}
      shape={shape}
      message={
        state === "failed" ? (
          <p role="alert">{problem || "The recording couldn’t be loaded"}</p>
        ) : state === "loading" ? (
          <p role="status" className="flex items-center gap-2">
            <Loader2 className="size-4 animate-spin" /> Starting it on the hub…
          </p>
        ) : (
          waiting && <Loader2 aria-label="Loading" className="size-8 animate-spin drop-shadow-lg" />
        )
      }
      controls={
        <>
          <Button variant="ghost" size="icon-sm" aria-label={playing ? "Pause" : "Play"} disabled={state !== "ready"} onClick={toggle}>
            {playing ? <Pause /> : <Play />}
          </Button>
          <div className="relative flex h-7 min-w-12 flex-1 items-center">
            <div className="absolute inset-x-0 h-1 overflow-hidden rounded-full bg-white/15">
              <div className="absolute inset-y-0 left-0 bg-white/30" style={{ width: `${Math.min(100, (ready / length) * 100)}%` }} />
              <div className="absolute inset-y-0 left-0 bg-primary" style={{ width: `${Math.min(100, (at / length) * 100)}%` }} />
            </div>
            <input
              type="range"
              aria-label="Position"
              aria-valuetext={`${time(at)} of ${time(length)}`}
              min={0}
              max={length}
              step={0.1}
              value={at}
              disabled={state !== "ready" || !whole}
              title={whole ? undefined : "You can skip once the whole recording is here"}
              onChange={(e) => jump(Number(e.target.value))}
              className="seek relative w-full"
            />
          </div>
          <span className="shrink-0 px-1 text-xs tabular-nums">
            {time(at)} / {time(length)}
          </span>
          <Button variant="ghost" size="icon-sm" aria-label={muted ? "Turn the sound on" : "Turn the sound off"} disabled={state !== "ready"} onClick={() => setMuted(!muted)}>
            {muted ? <VolumeX /> : <Volume2 />}
          </Button>
        </>
      }
    >
      {state !== "failed" && src && (
        <video
          ref={video}
          src={src}
          autoPlay
          muted={muted}
          playsInline
          className="size-full object-contain"
          onLoadedMetadata={(e) => {
            setState("ready")
            if (next.current !== null) e.currentTarget.currentTime = next.current
            next.current = null
            setShape(e.currentTarget.videoWidth / e.currentTarget.videoHeight || 16 / 9)
          }}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onPlaying={() => setWaiting(false)}
          onWaiting={() => setWaiting(true)}
          onEnded={() => setWaiting(false)}
          onProgress={arrived}
          onDurationChange={arrived}
          onTimeUpdate={(e) => {
            if (next.current === null) setAt(e.currentTarget.currentTime)
            arrived()
          }}
          onError={() => {
            setState("failed")
            void api.clipProblem(id).then(setProblem)
          }}
        />
      )}
    </VideoFrame>
  )
}
