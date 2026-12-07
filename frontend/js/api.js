import { CONFIG } from '../env.js'

const SERVER_UNREACHABLE = `Cannot reach the server at ${CONFIG.API_URL}. Is the application running?`

// Builds a readable message from a failed response: the backend sends {"detail": "..."},
// or FastAPI's validation form {"detail": [{"msg": "..."}, ...]} for a 422.
async function errorMessage(res) {
  let body
  try {
    body = await res.json()
  } catch {
    return `HTTP ${res.status}`
  }
  const detail = body?.detail
  if (typeof detail === 'string' && detail) return detail
  if (Array.isArray(detail) && detail.length > 0) return detail.map(item => item.msg).join('; ')
  return `HTTP ${res.status}`
}

// Calls the API and returns the JSON body. Throws an Error whose message is meant for the
// user: the backend's detail on an HTTP error, or a distinct message when the server cannot
// be reached at all.
async function request(path, options) {
  let res
  try {
    res = await fetch(`${CONFIG.API_URL}${path}`, options)
  } catch {
    throw new Error(SERVER_UNREACHABLE)
  }
  if (!res.ok) throw new Error(await errorMessage(res))
  return res.json()
}

function postJSON(path, payload) {
  return request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export async function getInstrumentDetails(instrumentName) {
  return request(`/getInstrumentDetails?${new URLSearchParams({ instrument_name: instrumentName })}`)
}

export async function getBestPosFromNotes(notes, instrument) {
  return postJSON('/getBestPosFromNotes', { notes, instrument })
}

export async function getAllPosFromNotes(notes, instrument) {
  return postJSON('/getAllPosFromNotes', { notes, instrument })
}

export async function uploadMIDIFile(file) {
  const formData = new FormData()
  formData.append('file', file)
  return request('/upload', { method: 'POST', body: formData })
}

export async function getOptimalPositionsFromMIDIFile(midiFileName, instrumentName) {
  return postJSON('/midi2optimalPositions', { midi_file_name: midiFileName, instrument_name: instrumentName })
}
