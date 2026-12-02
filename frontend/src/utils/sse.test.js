import test from 'node:test'
import assert from 'node:assert/strict'
import { createSSEParser } from './sse.js'

test('parses named JSON events split across chunks', () => {
  const seen = []
  const feed = createSSEParser((name, data) => seen.push([name, data]))
  feed('retry: 1500\n\nevent: hello\ndata: {"unread"')
  assert.deepEqual(seen, [])
  feed(': 3}\n\n')
  feed('event: notifications\r\ndata: {"unread": 4, "new": [{"id": 9}]}\r\n\r\n')
  assert.deepEqual(seen, [
    ['hello', { unread: 3 }],
    ['notifications', { unread: 4, new: [{ id: 9 }] }],
  ])
})

test('ignores comments and keeps plain-text data', () => {
  const seen = []
  const feed = createSSEParser((name, data) => seen.push([name, data]))
  feed(': keep-alive\n\ndata: hello\ndata: world\n\n')
  assert.deepEqual(seen, [['message', 'hello\nworld']])
})
