import { useState } from 'react'
import TopBar from './components/TopBar.jsx'
import ParticipantScreen from './screens/ParticipantScreen.jsx'
import PlaybackScreen from './screens/PlaybackScreen.jsx'

export default function App() {
  const [recording, setRecording] = useState(null)

  return (
    <>
      <TopBar title={recording && 'Experiment Playback'} />
      {recording ? (
        <PlaybackScreen recording={recording} onBack={() => setRecording(null)} />
      ) : (
        <ParticipantScreen onRecordingLoaded={setRecording} />
      )}
    </>
  )
}
