// A small Server-Sent Events parser for streams read with fetch().
//
// The browser's EventSource can't send an Authorization header, so the token
// would have to go in the URL (and from there into server logs). Reading the
// stream with fetch() keeps the JWT in the header; this turns the text chunks
// into events. Follows the SSE format: blank-line separated blocks of
// `event:`, `data:` and `retry:` lines; lines starting with ':' are comments.

export function createSSEParser(onEvent) {
  let buffer = ''
  return function feed(chunk) {
    buffer += chunk.replace(/\r\n?/g, '\n')
    let index
    while ((index = buffer.indexOf('\n\n')) !== -1) {
      const block = buffer.slice(0, index)
      buffer = buffer.slice(index + 2)
      let name = 'message'
      const data = []
      for (const line of block.split('\n')) {
        if (!line || line.startsWith(':')) continue
        const colon = line.indexOf(':')
        const field = colon === -1 ? line : line.slice(0, colon)
        let value = colon === -1 ? '' : line.slice(colon + 1)
        if (value.startsWith(' ')) value = value.slice(1)
        if (field === 'event') name = value
        else if (field === 'data') data.push(value)
      }
      if (!data.length) continue
      const text = data.join('\n')
      let payload = text
      try { payload = JSON.parse(text) } catch { /* plain text data */ }
      onEvent(name, payload)
    }
  }
}
