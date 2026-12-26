import checkmarkIcon from '../assets/icons/checkmark.svg'
import recordingSelectedIcon from '../assets/icons/recording-selected.svg'
import recordingIcon from '../assets/icons/recording.svg'
import './ParticipantList.css'

export default function ParticipantList({ people, selectedId, onSelect }) {
  return (
    <div className="participant-list" role="radiogroup" aria-label="Available recordings">
      {people.map(({ id, code }) => {
        const selected = id === selectedId
        return (
          <label key={id} className="participant-list__row">
            <input
              type="radio"
              name="participant"
              className="visually-hidden"
              checked={selected}
              onChange={() => onSelect(id)}
            />
            <img src={selected ? recordingSelectedIcon : recordingIcon} alt="" />
            <span className="participant-list__code">{code}</span>
            <span className="participant-list__indicator">
              {selected && <img src={checkmarkIcon} alt="" />}
            </span>
          </label>
        )
      })}
    </div>
  )
}
