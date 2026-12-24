import { useEffect, useEffectEvent, useRef, useState } from 'react'

/**
 * The one clock of the playback. It starts by itself and calls onFrame(t) on every screen
 * refresh, where t is the number of seconds played. Time spent stopped is not counted.
 */
export function usePlayback(durationS, onFrame) {
  const [status, setStatus] = useState('playing')
  const played = useRef(0)
  const showFrame = useEffectEvent(onFrame)

  useEffect(() => {
    if (status !== 'playing') return undefined
    const startedAt = performance.now() - played.current * 1000
    let request
    function tick() {
      const t = Math.min((performance.now() - startedAt) / 1000, durationS)
      played.current = t
      showFrame(t)
      if (t < durationS) request = requestAnimationFrame(tick)
      else setStatus('finished')
    }
    request = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(request)
  }, [status, durationS])

  return {
    status,
    stop: () => setStatus('stopped'),
    resume: () => setStatus('playing'),
  }
}
