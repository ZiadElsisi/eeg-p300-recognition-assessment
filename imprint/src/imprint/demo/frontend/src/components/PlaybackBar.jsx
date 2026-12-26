import './PlaybackBar.css'

const STATUS_LABELS = { playing: 'Playing', stopped: 'Stopped', finished: 'Finished' }

export default function PlaybackBar({ code, status, picture, total, onStop, onContinue, onBack }) {
  return (
    <section className="playback-bar" aria-label="Playback">
      <div className="playback-bar__item">
        <p className="playback-bar__label">Participant</p>
        <p className="playback-bar__value">{code}</p>
      </div>
      <div className="playback-bar__item">
        <p className="playback-bar__label">Playback status</p>
        <p className={`playback-bar__status playback-bar__status--${status}`} role="status">
          {STATUS_LABELS[status]}
        </p>
      </div>
      <div className="playback-bar__item">
        <p className="playback-bar__label">Picture</p>
        <p className="playback-bar__value">
          {picture} / {total}
        </p>
      </div>
      <div className="playback-bar__actions">
        {status !== 'playing' && (
          <button type="button" className="playback-bar__button" onClick={onBack}>
            Back to participants
          </button>
        )}
        {/* One button for both, so that keyboard focus stays on it. */}
        {status !== 'finished' && (
          <button
            key="toggle"
            type="button"
            className={`playback-bar__button playback-bar__button--${status}`}
            onClick={status === 'playing' ? onStop : onContinue}
          >
            {status === 'playing' ? 'Stop' : 'Continue'}
          </button>
        )}
      </div>
    </section>
  )
}
