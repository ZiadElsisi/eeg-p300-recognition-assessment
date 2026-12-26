export const WINDOW_S = 10
const GRID_STEP_S = 2
const AXIS_HEIGHT = 28
const RIGHT_MARGIN = 14
const COMPACT_WIDTH = 480

const signed = (value) => (value > 0 ? `+${value}` : String(value).replace('-', '−'))

/** Reads the design tokens once, because a canvas cannot use CSS variables itself. */
export function readTheme(element) {
  const css = getComputedStyle(element)
  const token = (name) => css.getPropertyValue(name).trim()
  return {
    traces: ['--color-text-primary', '--color-text-secondary', '--color-data-reference'].map(token),
    text: token('--color-text-primary'),
    axisText: token('--color-text-secondary'),
    line: token('--color-border'),
    onset: token('--color-clinical-teal'),
    nameFont: token('--text-h3'),
    smallNameFont: token('--text-label'),
    axisFont: token('--text-caption'),
  }
}

/** Draws the seconds t - 10 to t of the chosen channels, one row for each. */
export function drawSignals(context, { width, height, theme, session, values, channels, t }) {
  context.clearRect(0, 0, width, height)
  context.lineJoin = 'round'
  context.textBaseline = 'middle'

  const compact = width < COMPACT_WIDTH
  const nameFont = (channel) =>
    compact || channel.role === 'eye' ? theme.smallNameFont : theme.nameFont
  const nameWidth = (index) => {
    const channel = session.channels[index]
    context.font = nameFont(channel)
    return context.measureText(channel.name).width
  }

  // On a narrow screen the names move inside the rows, to leave room for the signals.
  const left = compact ? 40 : Math.max(96, ...channels.map((index) => nameWidth(index) + 40))
  const right = width - RIGHT_MARGIN
  const bottom = height - AXIS_HEIGHT
  const rowHeight = bottom / channels.length
  const xOf = (time) => right - ((t - time) / WINDOW_S) * (right - left)

  function line(x1, y1, x2, y2, color, alpha = 1) {
    context.globalAlpha = alpha
    context.strokeStyle = color
    context.lineWidth = 1
    context.beginPath()
    context.moveTo(x1, y1)
    context.lineTo(x2, y2)
    context.stroke()
    context.globalAlpha = 1
  }

  // Time grid
  context.font = theme.axisFont
  context.fillStyle = theme.axisText
  for (let age = WINDOW_S; age >= 0; age -= GRID_STEP_S) {
    const x = Math.round(xOf(t - age)) + 0.5
    line(x, 0, x, bottom, theme.line, age === WINDOW_S ? 1 : 0.5)
    context.textAlign = 'center'
    context.fillText(`${signed(-age)} s`, x, bottom + 18)
  }

  // Rows
  channels.forEach((index, row) => {
    const channel = session.channels[index]
    const top = row * rowHeight
    const middle = top + rowHeight / 2
    const yOf = (value) => middle - (value / channel.scale_uv) * (rowHeight / 2)

    // Two thirds of the scale, as in the design: 50 in a row that runs from -75 to +75.
    const mark = Number(((channel.scale_uv * 2) / 3).toPrecision(2))
    context.font = theme.axisFont
    context.fillStyle = theme.axisText
    context.textAlign = 'right'
    for (const value of [mark, 0, -mark]) {
      const y = Math.round(yOf(value)) + 0.5
      line(left, y, right, y, theme.line, value === 0 ? 1 : 0.5)
      context.fillText(signed(value), left - 8, y)
    }
    const end = Math.round(top + rowHeight) - 0.5
    line(row === channels.length - 1 ? left : 0, end, right, end, theme.line)

    context.save()
    context.beginPath()
    context.rect(left, top, right - left, rowHeight)
    context.clip()
    const rate = session.sampling_rate_hz
    const first = Math.max(0, Math.floor((t - WINDOW_S) * rate))
    const last = Math.min(session.n_samples - 1, Math.floor(t * rate))
    const offset = index * session.n_samples
    context.strokeStyle = theme.traces[index % theme.traces.length]
    context.lineWidth = 1.25
    context.beginPath()
    let inGap = true
    for (let sample = first; sample <= last; sample += 1) {
      const value = values[offset + sample]
      // A missing value leaves a gap, so that the line does not hide it.
      if (Number.isFinite(value)) {
        if (inGap) context.moveTo(xOf(sample / rate), yOf(value))
        else context.lineTo(xOf(sample / rate), yOf(value))
      }
      inGap = !Number.isFinite(value)
    }
    context.stroke()
    context.restore()

    context.font = nameFont(channel)
    context.fillStyle = theme.text
    context.textAlign = 'left'
    if (compact) context.fillText(channel.name, left + 6, top + 12)
    else context.fillText(channel.name, 0, middle)
  })

  // Picture onsets
  context.setLineDash([4, 4])
  for (const { onset_s: onset } of session.pictures) {
    if (onset > t) break
    if (onset >= t - WINDOW_S) line(xOf(onset), 0, xOf(onset), bottom, theme.onset)
  }
  context.setLineDash([])
}
