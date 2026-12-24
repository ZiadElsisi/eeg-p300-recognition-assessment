import { useState } from 'react'
import checkmarkIcon from '../assets/icons/checkmark.svg'
import chevronIcon from '../assets/icons/chevron-down.svg'
import './ChannelSelect.css'

/** available and selected hold positions in channels, in their original order. One always stays selected. */
export default function ChannelSelect({ channels, available, selected, onChange }) {
  const [open, setOpen] = useState(false)

  function toggle(index) {
    onChange(
      channels
        .map((_, i) => i)
        .filter((i) => (i === index ? !selected.includes(i) : selected.includes(i))),
    )
  }

  return (
    <div className="channel-select">
      <p className="channel-select__label" id="channel-select-label">
        EEG Channels
      </p>
      <button
        type="button"
        className="channel-select__trigger"
        aria-expanded={open}
        aria-describedby="channel-select-label"
        onClick={() => setOpen(!open)}
      >
        {selected.length} {selected.length === 1 ? 'channel' : 'channels'} selected
        <img src={chevronIcon} alt="" />
      </button>
      {open && (
        <div className="channel-select__list" role="group" aria-labelledby="channel-select-label">
          {channels.map((channel, index) => {
            const checked = selected.includes(index)
            const missing = !available.includes(index)
            return (
              <label key={channel.name} className="channel-select__option">
                <input
                  type="checkbox"
                  className="visually-hidden"
                  checked={checked}
                  disabled={missing || (checked && selected.length === 1)}
                  onChange={() => toggle(index)}
                />
                <span className="channel-select__box">
                  {checked && <img src={checkmarkIcon} alt="" />}
                </span>
                {channel.name}
                {missing && <span className="channel-select__missing">Not available</span>}
              </label>
            )
          })}
        </div>
      )}
    </div>
  )
}
