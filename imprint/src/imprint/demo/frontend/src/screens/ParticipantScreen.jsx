import { useEffect, useRef, useState } from 'react'
import { getPeople, getRecording } from '../api/client.js'
import circleAlertIcon from '../assets/icons/circle-alert.svg'
import Button from '../components/Button.jsx'
import ErrorCard from '../components/ErrorCard.jsx'
import LoadingCard from '../components/LoadingCard.jsx'
import Overlay from '../components/Overlay.jsx'
import ParticipantList from '../components/ParticipantList.jsx'
import SearchField from '../components/SearchField.jsx'
import { loadDrawings } from '../stimuli/drawings.js'
import './ParticipantScreen.css'

export default function ParticipantScreen({ onRecordingLoaded }) {
  const [attempt, setAttempt] = useState(0)
  const [people, setPeople] = useState(null)
  const [peopleError, setPeopleError] = useState(null)
  const [search, setSearch] = useState('')
  const [selectedId, setSelectedId] = useState(null)
  const [loading, setLoading] = useState(false)
  const [recordingError, setRecordingError] = useState(null)
  const recordingRequest = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    getPeople(controller.signal).then(setPeople, (error) => {
      if (!controller.signal.aborted) setPeopleError(error.message)
    })
    return () => controller.abort()
  }, [attempt])

  useEffect(() => () => recordingRequest.current?.abort(), [])

  function retryPeople() {
    setPeopleError(null)
    setAttempt(attempt + 1)
  }

  async function start() {
    const controller = new AbortController()
    recordingRequest.current = controller
    setLoading(true)
    try {
      const recording = await getRecording(selectedId, controller.signal)
      const drawings = await loadDrawings(recording.session.pictures)
      if (!controller.signal.aborted) onRecordingLoaded({ ...recording, drawings })
    } catch (error) {
      if (controller.signal.aborted) return
      setLoading(false)
      setRecordingError(error.message)
    }
  }

  const selected = people?.find((person) => person.id === selectedId)

  return (
    <main className="participant-screen">
      <div className="participant-screen__heading">
        <h1>Select a participant</h1>
        <p>Choose a recording to start the experiment.</p>
      </div>

      <section className="participant-screen__panel">
        <div className="participant-screen__recordings">
          <h2>Available recordings</h2>
          <Recordings
            people={people}
            error={peopleError}
            onRetry={retryPeople}
            search={search}
            onSearch={setSearch}
            selectedId={selectedId}
            onSelect={setSelectedId}
          />
        </div>
        <div className="participant-screen__action">
          <p aria-live="polite">{selected && `${selected.code} selected`}</p>
          <Button disabled={!selected || loading} onClick={start}>
            Start Experiment
          </Button>
        </div>
      </section>

      {loading && (
        <Overlay label="Loading selected recording">
          <LoadingCard />
        </Overlay>
      )}
      {recordingError && (
        <Overlay
          label="Recording could not be loaded"
          onClose={() => setRecordingError(null)}
        >
          <ErrorCard
            title="Recording could not be loaded"
            message={recordingError}
            actionLabel="Choose another participant"
            onAction={() => setRecordingError(null)}
          />
        </Overlay>
      )}
    </main>
  )
}

function Recordings({ people, error, onRetry, search, onSearch, selectedId, onSelect }) {
  if (error) {
    return (
      <ErrorCard
        title="Participants could not be loaded"
        message={error}
        actionLabel="Try again"
        onAction={onRetry}
      />
    )
  }
  if (!people) {
    return (
      <p className="participant-screen__note" role="status">
        Loading participants…
      </p>
    )
  }
  if (people.length === 0) {
    return (
      <div className="participant-screen__empty">
        <img src={circleAlertIcon} alt="" />
        <p>No recordings found</p>
      </div>
    )
  }

  const query = search.trim().toLowerCase()
  const matches = people.filter((person) => person.code.toLowerCase().includes(query))
  return (
    <>
      <SearchField
        label="Search recordings"
        placeholder="Participant code"
        value={search}
        onChange={onSearch}
      />
      {matches.length > 0 ? (
        <ParticipantList people={matches} selectedId={selectedId} onSelect={onSelect} />
      ) : (
        <p className="participant-screen__note">No participant matches this search.</p>
      )}
    </>
  )
}
