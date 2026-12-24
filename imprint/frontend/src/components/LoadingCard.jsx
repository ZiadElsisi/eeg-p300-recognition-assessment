import activityIcon from '../assets/icons/activity.svg'
import './LoadingCard.css'

export default function LoadingCard() {
  return (
    <div className="loading-card" role="status">
      <div className="loading-card__summary">
        <span className="loading-card__icon">
          <img src={activityIcon} alt="" />
        </span>
        <div className="loading-card__copy">
          <h2>Loading selected recording…</h2>
          <p>Reading the selected recording</p>
        </div>
      </div>
      <div className="loading-card__track">
        <div className="loading-card__fill" />
      </div>
    </div>
  )
}
