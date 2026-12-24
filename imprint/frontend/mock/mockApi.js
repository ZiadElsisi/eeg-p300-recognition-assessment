// Stand-in for the Python program, following the API in issue #48.
// It only runs under "npm run dev" and "npm run preview", and is never part of the build.
// All values are generated here. No participant data is read or stored.
//
// Open the page with ?mock=<name> to see another situation:
//   empty          no prepared people
//   many           twelve people, to check a longer list
//   people-error   the list request fails
//   session-error  Participant 3 has a missing file (500)
//   signals-error  the signals of Participant 3 cannot be read (500)
//   unknown-id     the session of Participant 3 is not found (404)
//   no-channel     channel Cz has no values, and Pz has a gap of two seconds
//   short          a session of 6 pictures, to reach the end quickly
//   no-picture     a session of 6 pictures, two of them without a drawing

const SAMPLING_RATE_HZ = 250
const N_PICTURES = 480
const REPLY_DELAY_MS = 600

const createPeople = (count) =>
  Array.from({ length: count }, (_, i) => {
    const number = String(i + 1)
    return { id: `P${number.padStart(3, '0')}`, code: `Participant ${number}` }
  })

const channels = [
  ...['Fz', 'Cz', 'Pz', 'P3', 'P4', 'Oz'].map((name) => ({ name, role: 'brain', scale_uv: 75 })),
  { name: 'EYE_HORIZONTAL', role: 'eye', scale_uv: 75 },
  { name: 'EYE_VERTICAL', role: 'eye', scale_uv: 300 },
]

/** Cz has no values at all, and Pz has none from second 2 to second 4. */
function removeValues(session, values) {
  const at = (channel, second) => channel * session.n_samples + second * session.sampling_rate_hz
  values.fill(NaN, at(1, 0), at(2, 0))
  values.fill(NaN, at(2, 2), at(2, 4))
}

function createSession(person, scenario) {
  const isShort = scenario === 'short' || scenario === 'no-picture'
  const nPictures = isShort ? 6 : N_PICTURES
  const pictures = []
  let onset = 1
  for (let i = 0; i < nPictures; i += 1) {
    const stimulus = (i * 5) % 12
    const file = scenario === 'no-picture' && i < 2 ? 98 : stimulus
    pictures.push({
      trial: i + 1,
      block: Math.floor(i / 120) + 1,
      onset_s: Number(onset.toFixed(3)),
      stimulus_id: `stimulus-${String(file + 1).padStart(4, '0')}`,
      picture_type: stimulus === 0 ? 'PROBE' : stimulus === 1 ? 'TARGET' : 'IRRELEVANCE',
    })
    onset += 2 + ((i * 7) % 10) / 10
  }
  const duration = Math.ceil(onset + 1)
  return {
    ...person,
    sampling_rate_hz: SAMPLING_RATE_HZ,
    n_samples: duration * SAMPLING_RATE_HZ,
    duration_s: duration,
    picture_duration_s: 0.3,
    channels,
    pictures,
  }
}

function createSignals(session) {
  const values = new Float32Array(session.channels.length * session.n_samples)
  session.channels.forEach((channel, c) => {
    const size = channel.scale_uv / 5
    for (let s = 0; s < session.n_samples; s += 1) {
      const t = s / session.sampling_rate_hz
      values[c * session.n_samples + s] =
        size * (Math.sin(2 * Math.PI * 10 * t + c) + Math.sin(2 * Math.PI * 1.3 * t + 2 * c))
    }
  })
  return values
}

function sendJson(response, status, body) {
  response.statusCode = status
  response.setHeader('Content-Type', 'application/json')
  response.end(JSON.stringify(body))
}

export function reply(url, scenario, response) {
  const people = createPeople(scenario === 'empty' ? 0 : scenario === 'many' ? 12 : 5)
  if (url === '/api/people') {
    if (scenario === 'people-error') {
      return sendJson(response, 500, { error: 'The folder of prepared people cannot be read.' })
    }
    return sendJson(response, 200, { people })
  }

  const [, kind, id] = url.match(/^\/api\/(sessions|signals)\/([^/]+)$/) ?? []
  const person = people.find((candidate) => candidate.id === id)
  if (!person || (scenario === 'unknown-id' && id === 'P003')) {
    return sendJson(response, 404, { error: `No person has the id ${id}.` })
  }
  if (id === 'P003' && scenario === 'session-error' && kind === 'sessions') {
    return sendJson(response, 500, { error: 'P003_calibration.edf is missing.' })
  }
  if (id === 'P003' && scenario === 'signals-error' && kind === 'signals') {
    return sendJson(response, 500, { error: 'P003_session.edf cannot be read.' })
  }

  const session = createSession(person, scenario)
  if (kind === 'sessions') return sendJson(response, 200, session)
  const values = createSignals(session)
  if (scenario === 'no-channel') removeValues(session, values)
  const { buffer } = values
  response.setHeader('Content-Type', 'application/octet-stream')
  response.setHeader('Content-Length', buffer.byteLength)
  return response.end(new Uint8Array(buffer))
}

function handle(request, response, next) {
  const url = request.url.split('?')[0]
  if (!url.startsWith('/api/')) return next()
  const page = request.headers.referer
  const scenario = page ? new URL(page).searchParams.get('mock') : null
  setTimeout(() => reply(url, scenario, response), REPLY_DELAY_MS)
}

export function mockApi() {
  return {
    name: 'imprint-mock-api',
    apply: 'serve',
    configureServer: (server) => void server.middlewares.use(handle),
    configurePreviewServer: (server) => void server.middlewares.use(handle),
  }
}
