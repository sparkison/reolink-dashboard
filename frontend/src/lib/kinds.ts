import { Bell, Car, Footprints, type LucideIcon, Package, PawPrint, User } from "lucide-react"

import type { Kind } from "@/lib/api"

export const KINDS: Record<Kind, { label: string; icon: LucideIcon; color: string }> = {
  doorbell: { label: "Doorbell", icon: Bell, color: "text-chart-3" },
  person: { label: "Person", icon: User, color: "text-chart-2" },
  vehicle: { label: "Vehicle", icon: Car, color: "text-chart-4" },
  animal: { label: "Animal", icon: PawPrint, color: "text-chart-1" },
  package: { label: "Package", icon: Package, color: "text-chart-5" },
  motion: { label: "Motion", icon: Footprints, color: "text-muted-foreground" },
}

/** An event the hub gave no label still started with something moving. */
export const kindsOf = (kinds: Kind[]): Kind[] => (kinds.length ? kinds : ["motion"])
export const labelOf = (kinds: Kind[]) => kindsOf(kinds).map((k) => KINDS[k].label).join(", ")
