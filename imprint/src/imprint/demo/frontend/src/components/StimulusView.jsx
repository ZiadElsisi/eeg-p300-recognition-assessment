import './StimulusView.css'

const TYPE_LABELS = { PROBE: 'Probe', IRRELEVANCE: 'Irrelevant', TARGET: 'Target' }

/** The picture on screen now, or a plus sign when picture is null. */
export default function StimulusView({ picture, drawings }) {
  const missing = picture && !(picture.stimulus_id in drawings)
  return (
    <div className="stimulus-view">
      <h2>Stimulus</h2>
      <div className="stimulus-view__screen">
        {/* All drawings stay in the page, so that showing one never needs a request. */}
        {Object.entries(drawings).map(([id, url]) => (
          <img key={id} src={url} alt="" hidden={id !== picture?.stimulus_id} />
        ))}
        {!picture && <span className="stimulus-view__plus">+</span>}
        {missing && <p>Picture unavailable</p>}
      </div>
      <p className="stimulus-view__type">
        {picture && (TYPE_LABELS[picture.picture_type] ?? picture.picture_type)}
      </p>
      <p className="stimulus-view__caption">
        {picture ? `Current stimulus · Picture ${picture.trial}` : 'Between pictures'}
      </p>
    </div>
  )
}
