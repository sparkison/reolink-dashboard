import { execFileSync } from "node:child_process"
import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

/** Given by the release and the Docker build, which has no Git history to ask. */
function version() {
  if (process.env.APP_VERSION) return process.env.APP_VERSION
  try {
    return execFileSync("git", ["describe", "--tags", "--always", "--dirty"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim()
  } catch {
    return "dev"
  }
}

export default defineConfig({
  // relative, so it works both on its own port and under a path, like /my/ in dash-manager
  base: "./",
  define: { __APP_VERSION__: JSON.stringify(version()) },
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  server: { proxy: { "/api": process.env.DASHBOARD_API ?? "http://localhost:7230" } },
})
