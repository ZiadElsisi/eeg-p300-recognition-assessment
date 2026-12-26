// The only three requests the page makes. See the API section of issue #48.

async function request(path, signal) {
  let reply
  try {
    reply = await fetch(path, { signal })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('The demo program is not responding. Check that it is running.', {
      cause: error,
    })
  }
  if (!reply.ok) {
    const body = await reply.json().catch(() => null)
    throw new Error(body?.error ?? `The request failed (status ${reply.status}).`)
  }
  return reply
}

export async function getPeople(signal) {
  const reply = await request('/api/people', signal)
  return (await reply.json()).people
}

/** Loads everything needed for playback, so that playback itself makes no requests. */
export async function getRecording(id, signal) {
  const personId = encodeURIComponent(id)
  const session = await (await request(`/api/sessions/${personId}`, signal)).json()
  const buffer = await (await request(`/api/signals/${personId}`, signal)).arrayBuffer()

  const expectedBytes =
    session.channels.length * session.n_samples * Float32Array.BYTES_PER_ELEMENT
  if (buffer.byteLength !== expectedBytes) {
    throw new Error('The signals do not match the length of the session.')
  }
  return { session, values: new Float32Array(buffer) }
}
