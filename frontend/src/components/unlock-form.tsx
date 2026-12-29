import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Loader2 } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { api } from "@/lib/api"

/** Password prompt. Unlocks this browser for 30 days. */
export function UnlockForm({ onUnlocked }: { onUnlocked?: () => void }) {
  const qc = useQueryClient()
  const [password, setPassword] = useState("")
  const unlock = useMutation({
    mutationFn: () => api.unlock(password),
    onSuccess: (s) => {
      qc.setQueryData(["auth"], s)
      void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "auth" })
      setPassword("")
      onUnlocked?.()
    },
  })

  return (
    <form
      className="flex w-full flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        if (password) unlock.mutate()
      }}
    >
      <Input
        type="password"
        autoComplete="current-password"
        placeholder="Password"
        aria-label="Password"
        autoFocus
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      {unlock.isError && <p className="text-sm text-destructive">{unlock.error.message}</p>}
      <Button type="submit" disabled={!password || unlock.isPending}>
        {unlock.isPending && <Loader2 className="animate-spin" />} Unlock
      </Button>
    </form>
  )
}
