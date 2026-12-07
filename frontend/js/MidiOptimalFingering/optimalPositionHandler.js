// Handles getting optimal positions from uploaded MIDI file

// Marker appended to the line of a chord changed to be playable, e.g.
// " [changed: C#2 -> C#3; dropped G#2]". Empty for an unchanged chord.
function adjustmentMarker(adjustment) {
  if (!adjustment) return ''
  const parts = []
  if (adjustment.folded.length > 0) {
    parts.push(adjustment.folded.map(f => `${f.from} -> ${f.to}`).join(', '))
  }
  if (adjustment.dropped.length > 0) {
    parts.push(`dropped ${adjustment.dropped.join(', ')}`)
  }
  return ` [changed: ${parts.join('; ')}]`
}

function adjustmentSummaryText(changedCount, totalCount, instrument) {
  if (changedCount === 0) return ''
  return (
    `${changedCount} of ${totalCount} chords were changed to be playable on ${instrument} ` +
    '(notes moved by octaves or dropped). They are marked [changed] below.'
  )
}

export function setupOptimalPositions(
  getOptimalPositionsButton,
  optimalPositionsText,
  instrumentSelect2,
  adjustmentSummary
) {
  getOptimalPositionsButton.addEventListener('click', async () => {
    optimalPositionsText.value = ''
    adjustmentSummary.textContent = ''
    if (!window.uploadedFileName) {
      console.warn('No uploaded MIDI file found.')
      return
    }
    try {
      const { getOptimalPositionsFromMIDIFile } = await import('../api.js')
      const instrument2 = instrumentSelect2.value
      const data = await getOptimalPositionsFromMIDIFile(window.uploadedFileName, instrument2)
      const positions = Object.entries(data)
      let changedCount = 0
      for (const [num, pos] of positions) {
        if (pos.adjustment) changedCount += 1
        const posStr =
          `Position ${num}: ` +
          pos.strings.map((s, i) => `String ${s}, Fret ${pos.frets[i]}, Finger ${pos.fingers[i]}`).join(' | ')
        optimalPositionsText.value += posStr + adjustmentMarker(pos.adjustment) + '\n'
      }
      adjustmentSummary.textContent = adjustmentSummaryText(changedCount, positions.length, instrument2)
    } catch (error) {
      console.error('Loading optimal positions failed:', error)
      adjustmentSummary.textContent = ''
      alert(error.message)
    }
  })
}
