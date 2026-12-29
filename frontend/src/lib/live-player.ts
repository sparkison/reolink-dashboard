type Managed = Window & { ManagedMediaSource?: typeof MediaSource }

/** A problem to tell the person looking */
export class LiveError extends Error {}

/** Plays a live video as it comes in, until it ends or `signal` stops it. Whether it ran its full time. */
export async function playLive(video: HTMLVideoElement, url: string, signal: AbortSignal): Promise<boolean> {
  const Source = (window as Managed).ManagedMediaSource ?? window.MediaSource // iPhones only have the first
  if (!Source) throw new LiveError("This browser can’t show live video. An iPhone needs iOS 17.1 or later.")
  const res = await fetch(url, { signal })
  if (!res.ok || !res.body) {
    const detail = (await res.json().catch(() => null))?.detail
    throw new LiveError(typeof detail === "string" ? detail : "The live video couldn’t be opened")
  }
  const type = res.headers.get("Content-Type") ?? ""
  const until = performance.now() + Number(res.headers.get("X-Seconds") ?? 0) * 1000
  const reader = res.body.getReader()
  const source = new Source()
  const address = URL.createObjectURL(source)
  try {
    if (!Source.isTypeSupported(type)) throw new LiveError("This browser can’t play this camera’s HD video.")
    video.disableRemotePlayback = true
    video.src = address
    await once(source, "sourceopen", signal)
    const buffer = source.addSourceBuffer(type)
    while (true) {
      const { done, value } = await reader.read()
      if (done) return performance.now() > until - 3000
      if (source.readyState !== "open") throw new LiveError("This browser stopped playing the video.")
      buffer.appendBuffer(value)
      await once(buffer, "updateend", signal)
      if (video.error) throw new LiveError("This browser couldn’t play the video.")
      const ranges = video.buffered
      if (!ranges.length) continue
      const [start, end] = [ranges.start(ranges.length - 1), ranges.end(ranges.length - 1)]
      // stay close to what's happening now, for example after the connection was slow
      if (video.currentTime < start || end - video.currentTime > 3) video.currentTime = Math.max(start, end - 0.6)
      if (video.paused) void video.play().catch(() => {})
      if (video.currentTime - ranges.start(0) > 30) {
        buffer.remove(0, video.currentTime - 10)
        await once(buffer, "updateend", signal)
      }
    }
  } finally {
    void reader.cancel().catch(() => {})
    URL.revokeObjectURL(address)
  }
}

function once(target: EventTarget, name: string, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const stopped = () => reject(signal.reason)
    if (signal.aborted) return stopped()
    signal.addEventListener("abort", stopped, { once: true })
    target.addEventListener(
      name,
      () => {
        signal.removeEventListener("abort", stopped)
        resolve()
      },
      { once: true },
    )
  })
}
