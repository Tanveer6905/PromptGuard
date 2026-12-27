import { expect, test } from '@playwright/test'

test('the replay-only API rejects file uploads without creating a comparison', async ({ request }) => {
  const before = await (await request.get('/api/suites')).json()
  const result = await request.post('/api/runs/replay', {
    multipart: {
      suite: { name: 'test.yaml', mimeType: 'application/yaml', buffer: Buffer.from('version: 1') },
    },
  })
  expect(result.status()).toBe(415)
  expect((await result.json()).error.code).toBe('unsupported_media')
  expect((await (await request.get('/api/suites')).json()).total).toBe(before.total)
})
