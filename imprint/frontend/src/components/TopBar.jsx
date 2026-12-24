import activityIcon from '../assets/icons/activity.svg'
import './TopBar.css'

export default function TopBar({ title }) {
  return (
    <header className={title ? 'top-bar top-bar--titled' : 'top-bar'}>
      <div className="top-bar__brand">
        <img src={activityIcon} alt="" />
        <span>imprint</span>
      </div>
      {title && <h1 className="top-bar__title">{title}</h1>}
      <p className="top-bar__label">Simulated data</p>
    </header>
  )
}
