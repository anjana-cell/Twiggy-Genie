import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { after, test } from 'node:test'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const vite = await createServer({
  configFile: fileURLToPath(new URL('../vite.config.js', import.meta.url)),
  server: { middlewareMode: true },
  appType: 'custom',
})
const { default: ChatMessage } = await vite.ssrLoadModule(
  '/src/components/ChatMessage.jsx',
)

after(async () => {
  await vite.close()
})

test('confirmation card shows the actual order ID without tool arguments', () => {
  const markup = renderToStaticMarkup(
    React.createElement(ChatMessage, {
      message: {
        role: 'assistant',
        content: 'Your order is placed.',
        toolActivity: [
          { tool_name: 'place_order', status: 'success', arguments: {
            confirmation_id: 'private-confirmation-id',
          } },
        ],
        orderConfirmation: {
          order_id: 'actual-order-id',
          total_amount: 250,
        },
      },
      onTrackLatest: () => {},
    }),
  )

  assert.match(markup, /actual-order-id/)
  assert.doesNotMatch(markup, /private-confirmation-id/)
  assert.doesNotMatch(markup, /confirmation_id/)
})
