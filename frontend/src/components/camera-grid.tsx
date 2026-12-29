import { closestCenter, DndContext, type DragEndEvent, KeyboardSensor, PointerSensor, useSensor, useSensors } from "@dnd-kit/core"
import { arrayMove, rectSortingStrategy, SortableContext, sortableKeyboardCoordinates, useSortable } from "@dnd-kit/sortable"
import { CSS } from "@dnd-kit/utilities"
import { useQueryClient } from "@tanstack/react-query"
import { GripVertical } from "lucide-react"
import type { CSSProperties, ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useChange } from "@/hooks/use-data"
import { api, type Camera, type Status } from "@/lib/api"
import { type CardWidth, spans } from "@/lib/layout"
import { cn } from "@/lib/utils"

const WIDTHS: Record<CardWidth, string> = { normal: "Normal width", half: "Half a row", wide: "Two thirds", full: "Full row" }

/** The cameras, in rows that are always filled. While arranging, they can be dragged and made wider. */
export function CameraGrid({ cameras, arranging, children }: { cameras: Camera[]; arranging: boolean; children: (camera: Camera) => ReactNode }) {
  const qc = useQueryClient()
  const save = useChange(api.arrange)
  const sensors = useSensors(useSensor(PointerSensor), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }))
  const widths = cameras.map((c) => c.width)
  const [narrow, wide] = [spans(widths, true), spans(widths)]

  const change = async (next: Camera[]) => {
    // shown right away; a refresh that's already on its way would still have the old arrangement
    qc.setQueryData<Status>(["status"], (s) => s && { ...s, cameras: next })
    await qc.cancelQueries({ queryKey: ["status"] }, { revert: false })
    save.mutate({ order: next.map((c) => c.id), widths: Object.fromEntries(next.map((c) => [c.id, c.width])) })
  }
  const drop = ({ active, over }: DragEndEvent) => {
    const [from, to] = [active.id, over?.id].map((id) => cameras.findIndex((c) => c.id + 1 === id))
    if (from >= 0 && to >= 0 && from !== to) void change(arrayMove(cameras, from, to))
  }

  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={drop}>
      {/* the first camera is number 0, which dnd-kit takes for none */}
      <SortableContext items={cameras.map((c) => c.id + 1)} strategy={rectSortingStrategy}>
        <ul aria-label="Cameras" className="grid grid-cols-1 gap-4 sm:grid-cols-12">
          {cameras.map((camera, i) => (
            <Tile
              key={camera.id}
              camera={camera}
              arranging={arranging}
              style={{ "--narrow": narrow[i], "--wide": wide[i] } as CSSProperties}
              onWidth={(width) => void change(cameras.map((c) => (c.id === camera.id ? { ...c, width } : c)))}
            >
              {children(camera)}
            </Tile>
          ))}
        </ul>
      </SortableContext>
    </DndContext>
  )
}

type TileProps = { camera: Camera; arranging: boolean; style: CSSProperties; onWidth: (width: CardWidth) => void; children: ReactNode }

function Tile({ camera, arranging, style, onWidth, children }: TileProps) {
  const drag = useSortable({ id: camera.id + 1, disabled: !arranging })
  return (
    <li
      ref={drag.setNodeRef}
      style={{ ...style, transform: CSS.Translate.toString(drag.transform), transition: drag.transition }}
      className={cn("relative grid min-w-0 sm:[grid-column:span_var(--narrow)] lg:[grid-column:span_var(--wide)]", drag.isDragging && "z-10 opacity-90 shadow-xl")}
    >
      <div className="grid min-w-0" inert={arranging}>
        {children}
      </div>
      {arranging && (
        <>
          <button
            ref={drag.setActivatorNodeRef}
            type="button"
            {...drag.attributes}
            {...drag.listeners}
            aria-label={`Move ${camera.name}`}
            className="absolute inset-0 flex cursor-grab touch-none items-center justify-center rounded-xl bg-black/45 text-white ring-2 ring-primary outline-none focus-visible:ring-4 active:cursor-grabbing"
          >
            <GripVertical className="size-10 drop-shadow" />
          </button>
          <Select value={camera.width} onValueChange={(v) => onWidth(v as CardWidth)}>
            <SelectTrigger size="sm" aria-label={`Width of ${camera.name}`} className="absolute top-2 right-2 hidden w-36 bg-background! sm:flex">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(WIDTHS).map(([value, label]) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </>
      )}
    </li>
  )
}

export function ArrangeButton({ arranging, onChange }: { arranging: boolean; onChange: (arranging: boolean) => void }) {
  return (
    <Button variant={arranging ? "default" : "outline"} size="sm" aria-pressed={arranging} onClick={() => onChange(!arranging)}>
      {arranging ? "Done" : "Arrange"}
    </Button>
  )
}
