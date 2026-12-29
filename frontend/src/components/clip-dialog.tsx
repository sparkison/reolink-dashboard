import { ChevronLeft, ChevronRight, Download, Loader2 } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, type CameraEvent, clipUrl } from "@/lib/api"
import { clockWithSeconds, length } from "@/lib/format"
import { labelOf } from "@/lib/kinds"

type Props = { event: CameraEvent; camera: string; onClose: () => void; onEarlier?: () => void; onLater?: () => void }

export function ClipDialog({ event, camera, onClose, onEarlier, onLater }: Props) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle className="pr-8">
            {labelOf(event.kinds)} at {camera}
          </DialogTitle>
          <DialogDescription>
            {new Date(event.starts * 1000).toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}, {clockWithSeconds(event.starts)} · {length(event.ends - event.starts)}
          </DialogDescription>
        </DialogHeader>
        <Player key={event.id} id={event.id} />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex gap-2">
            <Button variant="outline" disabled={!onEarlier} onClick={onEarlier}>
              <ChevronLeft /> Earlier
            </Button>
            <Button variant="outline" disabled={!onLater} onClick={onLater}>
              Later <ChevronRight />
            </Button>
          </div>
          <Button variant="ghost" asChild>
            <a href={`${clipUrl(event.id)}?download=true`} download>
              <Download /> Download
            </a>
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

function Player({ id }: { id: number }) {
  const [state, setState] = useState<"loading" | "playing" | "failed">("loading")
  const [problem, setProblem] = useState("")
  return (
    <div className="relative flex aspect-video items-center justify-center overflow-hidden rounded-lg bg-neutral-900 text-sm text-neutral-300">
      {state !== "failed" && (
        <video
          src={clipUrl(id)}
          controls={state === "playing"}
          autoPlay
          muted
          playsInline
          className="size-full object-contain"
          onLoadedMetadata={() => setState("playing")}
          onError={() => {
            setState("failed")
            void api.clipProblem(id).then(setProblem)
          }}
        />
      )}
      {state === "loading" && (
        <p role="status" className="absolute flex items-center gap-2">
          <Loader2 className="size-4 animate-spin" /> Starting it on the hub…
        </p>
      )}
      {state === "failed" && (
        <p role="alert" className="px-6 text-center">
          {problem || "The recording couldn’t be loaded"}
        </p>
      )}
    </div>
  )
}
