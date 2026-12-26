import { useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import ChannelSelect from '../components/ChannelSelect.jsx'
import PlaybackBar from '../components/PlaybackBar.jsx'
import SignalChart from '../components/SignalChart.jsx'
import StimulusView from '../components/StimulusView.jsx'
import { usePlayback } from '../playback/usePlayback.js'
import './PlaybackScreen.css'

const CHANNELS_AT_START = 3

/** position: the latest picture that has started, or -1. visible: whether it is still shown. */
function pictureAt({ pictures, picture_duration_s: length }, t) {
  const position = pictures.findLastIndex((picture) => picture.onset_s <= t)
  return { position, visible: position >= 0 && t < pictures[position].onset_s + length }
}

/** The positions of the channels that hold at least one real value. */
function findAvailableChannels({ channels, n_samples: length }, values) {
  return channels
    .map((_, index) => index)
    .filter((index) =>
      values.subarray(index * length, (index + 1) * length).some((value) => Number.isFinite(value)),
    )
}

export default function PlaybackScreen({ recording, onBack }) {
  const { session, values, drawings } = recording
  const chart = useRef(null)
  const [available] = useState(() => findAvailableChannels(session, values))
  const [channels, setChannels] = useState(() => available.slice(0, CHANNELS_AT_START))
  const [shown, setShown] = useState({ position: -1, visible: false })

  const { status, stop, resume } = usePlayback(session.duration_s, (t) => {
    chart.current.draw(t)
    const next = pictureAt(session, t)
    if (next.position !== shown.position || next.visible !== shown.visible) {
      // The picture has to change in the same screen refresh as the signals.
      flushSync(() => setShown(next))
    }
  })

  const unavailableNames = session.channels
    .filter((_, index) => !available.includes(index))
    .map((channel) => channel.name)
  const latest = session.pictures[shown.position]
  return (
    <main className="playback-screen">
      <PlaybackBar
        code={session.code}
        status={status}
        picture={latest?.trial ?? 0}
        total={session.pictures.length}
        onStop={stop}
        onContinue={resume}
        onBack={onBack}
      />
      <div className="playback-screen__workspace">
        <SignalChart
          ref={chart}
          session={session}
          values={values}
          channels={channels}
          unavailableNames={unavailableNames}
        />
        <section className="playback-screen__side">
          <StimulusView picture={shown.visible ? latest : null} drawings={drawings} />
          <ChannelSelect
            channels={session.channels}
            available={available}
            selected={channels}
            onChange={setChannels}
          />
          {/* Does nothing yet: the request for the result belongs to issue #49. */}
          <button type="button" className="playback-screen__result" aria-disabled="true">
            Show Result
          </button>
        </section>
      </div>
    </main>
  )
}
