import { Lock, Moon, Sun } from "lucide-react"
import { useTheme } from "next-themes"
import { useState } from "react"

import { CameraCard } from "@/components/camera-card"
import { ArrangeButton, CameraGrid } from "@/components/camera-grid"
import { EventsCard } from "@/components/events-card"
import { Footer } from "@/components/footer"
import { LiveDialog } from "@/components/live-dialog"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { UnlockForm } from "@/components/unlock-form"
import { useAuth, useChange, useStatus } from "@/hooks/use-data"
import { api, type AuthStatus, type Status } from "@/lib/api"
import { cn } from "@/lib/utils"

export default function App() {
  const { data: auth, error } = useAuth()
  const { resolvedTheme, setTheme } = useTheme()
  const lock = useChange(api.lock)
  const open = !!auth?.authenticated && !auth.away

  return (
    <div className="flex min-h-svh flex-col">
      <header className="sticky top-0 z-20 border-b bg-background/80 pt-[env(safe-area-inset-top)] backdrop-blur">
        <div className="mx-auto flex h-14 max-w-screen-2xl items-center justify-between px-4">
          <div className="flex items-center gap-2 font-semibold">
            <img src="favicon.svg" alt="" className="size-7" /> Cameras
          </div>
          <div className="flex items-center gap-1">
            {open && (
              <Button variant="ghost" size="icon" aria-label="Lock" disabled={lock.isPending} onClick={() => lock.mutate(undefined)}>
                <Lock />
              </Button>
            )}
            <Button variant="ghost" size="icon" aria-label="Toggle theme" onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>
              {resolvedTheme === "dark" ? <Sun /> : <Moon />}
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-screen-2xl flex-1 flex-col gap-4 px-3 py-4 sm:px-4 sm:py-6">
        {error && <Message>Couldn’t reach the server: {error.message}</Message>}
        {auth && !open && <Closed auth={auth} />}
        {open && <Cameras />}
      </main>
      <Footer />
    </div>
  )
}

function Message({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="p-12 text-center text-muted-foreground">
      {children}
    </p>
  )
}

function Closed({ auth }: { auth: AuthStatus }) {
  const title = auth.away ? "Only at home" : auth.ready ? "The cameras are locked" : "Set a password first"
  return (
    <Card className="mx-auto w-full max-w-sm">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {auth.away ? (
          <p>The cameras only open on your home network. You can change that in this app’s settings in dash-manager.</p>
        ) : auth.ready ? (
          <UnlockForm />
        ) : (
          <p>
            Nothing is shown until there is a password. Choose one in this app’s settings in dash-manager, or set <code>ADMIN_PASSWORD</code> if you run it by itself.
          </p>
        )}
      </CardContent>
    </Card>
  )
}

function Cameras() {
  const { data, error } = useStatus()
  const [camera, setCamera] = useState<number | null>(null)
  const [live, setLive] = useState<number | null>(null)
  const [arranging, setArranging] = useState(false)
  if (error && !data) return <Message>{error.message}</Message>
  if (!data) return <Skeleton className="h-64" />
  const watched = data.cameras.find((c) => c.id === live)
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <HubState status={data} />
        {data.cameras.length > 1 && <ArrangeButton arranging={arranging} onChange={setArranging} />}
      </div>
      {data.cameras.length > 0 && (
        <>
          <CameraGrid cameras={data.cameras} arranging={arranging}>
            {(c) => (
              <CameraCard
                camera={c}
                low={data.low_battery}
                selected={camera === c.id}
                onSelect={() => setCamera(camera === c.id ? null : c.id)}
                onLive={() => setLive(c.id)}
              />
            )}
          </CameraGrid>
          {watched && <LiveDialog key={watched.id} camera={watched} onClose={() => setLive(null)} />}
          <EventsCard status={data} camera={camera} onCamera={setCamera} />
        </>
      )}
    </>
  )
}

function HubState({ status: { hub } }: { status: Status }) {
  const retry = useChange(api.retry)
  if (hub.state === "online") {
    return (
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
        <span className="flex items-center gap-2">
          <span className="size-2 rounded-full bg-chart-1" /> {hub.model}
        </span>
        {hub.storage?.map((s, i) => (
          <span key={i} className={cn(!s.available && "text-destructive")}>
            Storage {hub.storage!.length > 1 && i + 1} {s.available ? `${s.used}% full` : "can’t be used"}
          </span>
        ))}
      </p>
    )
  }
  const text = {
    setup: "Add your hub’s address and password in this app’s settings in dash-manager.",
    connecting: "Connecting to the hub…",
    offline: "The hub can’t be reached. Trying again every few minutes. What you see is from before.",
    refused: "The hub didn’t accept the user name or password. Check them in this app’s settings: several wrong tries can lock the hub.",
  }[hub.state]
  return (
    <div role="status" className="flex flex-1 flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4">
      <p>{text}</p>
      {(hub.state === "offline" || hub.state === "refused") && (
        <Button variant="outline" disabled={retry.isPending} onClick={() => retry.mutate(undefined)}>
          Try again
        </Button>
      )}
    </div>
  )
}
