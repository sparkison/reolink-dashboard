import { CalendarDays } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Calendar } from "@/components/ui/calendar"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { dayKey, firstWeekday } from "@/lib/format"

const toDate = (day: string) => new Date(`${day}T00:00`)

/** A day up to and including today, as "2026-12-28". */
export function DatePicker({ id, value, today, onChange }: { id: string; value: string; today: string; onChange: (day: string) => void }) {
  const [open, setOpen] = useState(false)
  const day = toDate(value)
  const pick = (next: string) => {
    onChange(next)
    setOpen(false)
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button id={id} type="button" variant="outline" className="min-w-0 justify-start font-normal">
          <CalendarDays className="text-muted-foreground" />
          <span className="truncate">{day.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" })}</span>
        </Button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        collisionPadding={8}
        className="w-auto gap-1 p-1"
        onOpenAutoFocus={(e) => {
          // on the day, not the arrows. The calendar's own autoFocus is too early inside a dialog, which takes it back
          e.preventDefault()
          ;(e.currentTarget as HTMLElement).querySelector<HTMLElement>("td button[tabindex='0']")?.focus()
        }}
      >
        <Calendar
          mode="single"
          required
          weekStartsOn={firstWeekday() as 0 | 1 | 2 | 3 | 4 | 5 | 6}
          defaultMonth={day}
          disabled={{ after: toDate(today) }}
          selected={day}
          onSelect={(d: Date) => pick(dayKey(d))}
        />
        <div className="px-1 pb-1">
          <Button type="button" variant="ghost" size="sm" onClick={() => pick(today)}>
            Today
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  )
}
