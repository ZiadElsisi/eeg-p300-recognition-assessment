import searchIcon from '../assets/icons/search.svg'
import './SearchField.css'

export default function SearchField({ label, placeholder, value, onChange }) {
  return (
    <label className="search-field">
      <span className="search-field__label">{label}</span>
      <span className="search-field__control">
        <img src={searchIcon} alt="" />
        <input
          type="search"
          placeholder={placeholder}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      </span>
    </label>
  )
}
