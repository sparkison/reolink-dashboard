import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"

import { api } from "@/lib/api"

export const useAuth = () => useQuery({ queryKey: ["auth"], queryFn: api.auth })
export const useStatus = () => useQuery({ queryKey: ["status"], queryFn: api.status, refetchInterval: 10_000 })
export const useDay = (day: string, isToday: boolean) =>
  useQuery({ queryKey: ["day", day], queryFn: () => api.day(day), refetchInterval: isToday ? 60_000 : false, staleTime: 30_000 })

/** Refreshes everything after, and says so when it fails. */
export function useChange<V, R>(change: (v: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: change,
    onSuccess: () => qc.invalidateQueries(),
    onError: (e: Error) => toast.error(e.message),
  })
}
