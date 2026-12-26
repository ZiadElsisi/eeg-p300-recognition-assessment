import { useEffect, useEffectEvent, useImperativeHandle, useRef } from 'react'
import circleAlertIcon from '../assets/icons/circle-alert.svg'
import { drawSignals, readTheme, WINDOW_S } from '../playback/drawSignals.js'
import './SignalChart.css'

/** The moving signals. The parent's clock calls draw(t) through the ref. */
export default function SignalChart({ ref, session, values, channels, unavailableNames }) {
  const canvas = useRef(null)
  const theme = useRef(null)
  const lastT = useRef(0)

  function draw(t) {
    lastT.current = t
    const element = canvas.current
    const { clientWidth: width, clientHeight: height } = element
    if (!width || !height) return
    const ratio = window.devicePixelRatio
    const pixelWidth = Math.round(width * ratio)
    const pixelHeight = Math.round(height * ratio)
    if (element.width !== pixelWidth || element.height !== pixelHeight) {
      element.width = pixelWidth
      element.height = pixelHeight
    }
    theme.current ??= readTheme(element)
    const context = element.getContext('2d')
    context.setTransform(ratio, 0, 0, ratio, 0, 0)
    drawSignals(context, { width, height, theme: theme.current, session, values, channels, t })
  }

  useImperativeHandle(ref, () => ({ draw }))

  // While stopped there are no frames, so a new size or channel needs its own drawing.
  const redraw = useEffectEvent(() => draw(lastT.current))
  useEffect(() => redraw(), [channels])
  useEffect(() => {
    const observer = new ResizeObserver(() => redraw())
    observer.observe(canvas.current)
    return () => observer.disconnect()
  }, [])

  const names = channels.map((index) => session.channels[index].name).join(', ')
  return (
    <section className="signal-chart">
      <div className="signal-chart__heading">
        <div>
          <h2>EEG Signals</h2>
          <p>Last {WINDOW_S} seconds · Amplitude (µV)</p>
        </div>
        <div className="signal-chart__legends">
          <p className="signal-chart__legend signal-chart__legend--spike">High Spike</p>
          <p className="signal-chart__legend">Picture Onset</p>
        </div>
      </div>
      {unavailableNames.length > 0 && (
        <p className="signal-chart__error" role="alert">
          <img src={circleAlertIcon} alt="" />
          {unavailableNames.length === 1 ? 'Channel' : 'Channels'} not available in this recording:{' '}
          {unavailableNames.join(', ')}
        </p>
      )}
      <div className="signal-chart__plot" style={{ '--rows': channels.length }}>
        <canvas ref={canvas} role="img" aria-label={`Moving signals of ${names}`} />
      </div>
      <p className="signal-chart__footer">Time relative to playback</p>
    </section>
  )
}
