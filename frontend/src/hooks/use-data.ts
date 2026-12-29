import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"

import { api } from "@/lib/api"

export const useAuth = () => useQuery({ queryKey: ["auth"], queryFn: api.auth })
export const useStatus = () => useQuery({ queryKey: ["status"], queryFn: api.status, refetchInterval: 10_000 })
export const useDay = (day: string, isToday: boolean) =>
  useQuery({ queryKey: ["day", day], queryFn: () => api.day(day), refetchInterval: isToday ? 60_000 : false, staleTime: 30_000 })

/** Whether all of a recording has arrived from the hub. Until then it can be watched, but not skipped around in. */
export const useWhole = (id: number) =>
  useQuery({ queryKey: ["whole", id], queryFn: () => api.whole(id), refetchInterval: (q) => (q.state.data?.whole ? false : 1500), staleTime: 0, gcTime: 0 })

/** Refreshes everything after, and says so when it fails. */
export function useChange<V, R>(change: (v: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: change,
    onSuccess: () => qc.invalidateQueries(),
    onError: (e: Error) => toast.error(e.message),
  })
}
