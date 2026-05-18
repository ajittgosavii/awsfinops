/**
 * Reads an SSE stream from a fetch Response body.
 * Calls onEvent(parsedJson) for each "data: {...}" line.
 */
export async function readSSEStream(response, onEvent, onDone) {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() // keep incomplete line in buffer
      for (const line of lines) {
        const trimmed = line.trim()
        if (trimmed.startsWith('data: ')) {
          try {
            const data = JSON.parse(trimmed.slice(6))
            onEvent(data)
          } catch (_) {
            // skip malformed
          }
        }
      }
    }
  } finally {
    reader.releaseLock()
    if (onDone) onDone()
  }
}
