import { type PointerEvent, type RefObject, useCallback, useEffect, useRef, useState } from "react"

const MOST = 8
type View = { scale: number; x: number; y: number }
type Point = { x: number; y: number }
export type Box = { left: number; top: number; width: number; height: number }
const WHOLE: View = { scale: 1, x: 0, y: 0 }

const limit = (n: number, low: number, high: number) => Math.min(high, Math.max(low, n))

/**
 * Zooms what's inside `stage`: with the wheel, by pinching, by drawing a box around something, or with a double-click.
 * Zoomed in, dragging moves it around.
 */
export function useZoom(stage: RefObject<HTMLElement | null>) {
  const [view, setView] = useState(WHOLE)
  const [box, setBox] = useState<Box | null>(null)
  const pointers = useRef(new Map<number, Point>())
  const from = useRef<Point | null>(null)

  const change = useCallback(
    (next: (v: View) => View) => {
      const { clientWidth: w = 0, clientHeight: h = 0 } = stage.current ?? {}
      setView((v) => {
        const n = next(v)
        const scale = limit(n.scale, 1, MOST)
        return { scale, x: limit(n.x, w * (1 - scale), 0), y: limit(n.y, h * (1 - scale), 0) }
      })
    },
    [stage],
  )

  /** Around a point, which stays where it is */
  const zoom = useCallback(
    (by: number, at?: Point) => {
      const p = at ?? { x: (stage.current?.clientWidth ?? 0) / 2, y: (stage.current?.clientHeight ?? 0) / 2 }
      change((v) => {
        const scale = limit(v.scale * by, 1, MOST)
        return { scale, x: p.x - ((p.x - v.x) * scale) / v.scale, y: p.y - ((p.y - v.y) * scale) / v.scale }
      })
    },
    [change, stage],
  )
  const move = useCallback((x: number, y: number) => change((v) => ({ ...v, x: v.x + x, y: v.y + y })), [change])
  const reset = useCallback(() => setView(WHOLE), [])

  const place = useCallback(
    (e: { clientX: number; clientY: number }): Point => {
      const r = stage.current!.getBoundingClientRect()
      return { x: limit(e.clientX - r.left, 0, r.width), y: limit(e.clientY - r.top, 0, r.height) }
    },
    [stage],
  )

  useEffect(() => {
    const el = stage.current
    if (!el) return
    // React's own wheel events can't keep the page from scrolling
    const wheel = (e: WheelEvent) => {
      e.preventDefault()
      const lines = e.deltaMode === 1 ? 16 : 1
      zoom(Math.exp(-limit(e.deltaY * lines, -100, 100) * (e.ctrlKey ? 0.01 : 0.003)), place(e))
    }
    el.addEventListener("wheel", wheel, { passive: false })
    const resized = new ResizeObserver(() => change((v) => v))
    resized.observe(el)
    return () => {
      el.removeEventListener("wheel", wheel)
      resized.disconnect()
    }
  }, [stage, zoom, place, change])

  const handlers = {
    onPointerDown: (e: PointerEvent) => {
      // capturing the pointer would take the click away from a button over the video
      if (e.button !== 0 || (e.target as Element).closest("button")) return
      e.currentTarget.setPointerCapture(e.pointerId)
      const p = place(e)
      pointers.current.set(e.pointerId, p)
      from.current = view.scale === 1 && e.pointerType === "mouse" ? p : null
    },
    onPointerMove: (e: PointerEvent) => {
      const before = pointers.current.get(e.pointerId)
      if (!before) return
      const p = place(e)
      const other = [...pointers.current].find(([id]) => id !== e.pointerId)?.[1]
      pointers.current.set(e.pointerId, p)
      if (other) {
        const apart = (a: Point) => Math.max(20, Math.hypot(a.x - other.x, a.y - other.y))
        zoom(apart(p) / apart(before), { x: (p.x + other.x) / 2, y: (p.y + other.y) / 2 })
        move((p.x - before.x) / 2, (p.y - before.y) / 2)
      } else if (from.current) {
        const a = from.current
        setBox({ left: Math.min(a.x, p.x), top: Math.min(a.y, p.y), width: Math.abs(a.x - p.x), height: Math.abs(a.y - p.y) })
      } else if (view.scale > 1) {
        move(p.x - before.x, p.y - before.y)
      }
    },
    onPointerUp: (e: PointerEvent) => {
      pointers.current.delete(e.pointerId)
      const { clientWidth: w, clientHeight: h } = stage.current!
      if (from.current && box && box.width > 12 && box.height > 12) {
        const scale = Math.min(MOST, w / box.width, h / box.height)
        const middle = { x: box.left + box.width / 2, y: box.top + box.height / 2 }
        change(() => ({ scale, x: w / 2 - middle.x * scale, y: h / 2 - middle.y * scale }))
      }
      from.current = null
      setBox(null)
    },
    onPointerCancel: (e: PointerEvent) => {
      pointers.current.delete(e.pointerId)
      from.current = null
      setBox(null)
    },
    onDoubleClick: (e: React.MouseEvent) => (view.scale > 1 ? reset() : zoom(2.5, place(e))),
    onKeyDown: (e: React.KeyboardEvent) => {
      const step = 60
      const keys: Record<string, () => void> = {
        "+": () => zoom(1.5),
        "=": () => zoom(1.5),
        "-": () => zoom(1 / 1.5),
        "0": reset,
        ArrowLeft: () => move(step, 0),
        ArrowRight: () => move(-step, 0),
        ArrowUp: () => move(0, step),
        ArrowDown: () => move(0, -step),
      }
      const act = keys[e.key]
      if (!act || e.metaKey || e.ctrlKey || (e.key.startsWith("Arrow") && view.scale === 1)) return
      e.preventDefault()
      act()
    },
  }
  return { view, box, zoom, reset, handlers, most: view.scale >= MOST }
}
