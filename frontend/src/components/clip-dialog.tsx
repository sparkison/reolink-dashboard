import { ChevronLeft, ChevronRight, Download } from "lucide-react"

import { ClipPlayer } from "@/components/clip-player"
import { Button } from "@/components/ui/button"
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { ZoomHint } from "@/components/video-frame"
import { type Camera, type CameraEvent, clipUrl } from "@/lib/api"
import { clockWithSeconds, length } from "@/lib/format"
import { labelOf } from "@/lib/kinds"

type Props = { event: CameraEvent; camera?: Camera; onClose: () => void; onEarlier?: () => void; onLater?: () => void }

export function ClipDialog({ event, camera, onClose, onEarlier, onLater }: Props) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle className="pr-8">
            {labelOf(event.kinds)} at {camera?.name ?? "a camera"}
          </DialogTitle>
          <DialogDescription>
            {new Date(event.starts * 1000).toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}, {clockWithSeconds(event.starts)} · {length(event.ends - event.starts)}
          </DialogDescription>
        </DialogHeader>
        <DialogBody>
          <ClipPlayer key={event.id} id={event.id} seconds={event.ends - event.starts} shape={camera?.shape ?? null} />
          <ZoomHint />
        </DialogBody>
        <DialogFooter className="flex-row flex-wrap items-center justify-between sm:justify-between">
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
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
