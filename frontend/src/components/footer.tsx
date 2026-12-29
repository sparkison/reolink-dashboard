import { cn } from "@/lib/utils"

const PROFILE = "https://github.com/sparkison"
const REPO = `${PROFILE}/reolink-dashboard`
const LINK = "flex items-center gap-2 rounded-md outline-none transition-colors hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"

/** Filled in by vite.config.ts: v1.2.0 for a release, or v1.2.0-3-gabc1234 for one made 3 commits later. */
declare const __APP_VERSION__: string
const VERSION = __APP_VERSION__

/** The same in every dashboard, apart from REPO. */
export function Footer({ className }: { className?: string }) {
  return (
    <footer className={cn("border-t", className)}>
      <div className="mx-auto flex max-w-screen-2xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-4 text-xs text-muted-foreground">
        <div className="flex items-center gap-2">
          © 2026
          <a href={PROFILE} target="_blank" rel="noreferrer" className={LINK}>
            <img src="sparkison.webp" alt="" className="size-5 rounded-full" />
            sparkison
          </a>
        </div>
        <div className="flex items-center gap-4">
          {/^v\d+(\.\d+)*$/.test(VERSION) ? (
            <a href={`${REPO}/releases/tag/${VERSION}`} target="_blank" rel="noreferrer" aria-label={`Version ${VERSION}`} className={LINK}>
              {VERSION}
            </a>
          ) : (
            <span>{VERSION}</span>
          )}
          <a href={REPO} target="_blank" rel="noreferrer" className={LINK}>
            <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden className="size-4">
              <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" />
            </svg>
            Source on GitHub
          </a>
        </div>
      </div>
    </footer>
  )
}
