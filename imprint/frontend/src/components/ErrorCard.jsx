import circleAlertIcon from '../assets/icons/circle-alert.svg'
import Button from './Button.jsx'
import './ErrorCard.css'

export default function ErrorCard({ title, message, actionLabel, onAction }) {
  return (
    <div className="error-card" role="alert">
      <h2>{title}</h2>
      <div className="error-card__message">
        <img src={circleAlertIcon} alt="" />
        <p>{message}</p>
      </div>
      <Button onClick={onAction}>{actionLabel}</Button>
    </div>
  )
}
