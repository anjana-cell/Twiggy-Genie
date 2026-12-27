import ReactMarkdown from 'react-markdown'

function formatToolName(name = '') {
  return name.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function ToolActivity({ items }) {
  if (!items?.length) return null

  return (
    <details className="tool-activity">
      <summary>
        <span className="activity-spark" aria-hidden="true">✳</span>
        Used {items.length} {items.length === 1 ? 'tool' : 'tools'}
        <span className="activity-chevron" aria-hidden="true">⌄</span>
      </summary>
      <ul>
        {items.map((item, index) => (
          <li className={`tool-row tool-${item.status || 'success'}`} key={`${item.tool_name}-${index}`}>
            <span className="tool-status-icon" aria-hidden="true">
              {item.status === 'error' ? '!' : item.status === 'blocked' ? '–' : '✓'}
            </span>
            <span className="tool-description">
              <strong>{formatToolName(item.tool_name)}</strong>
            </span>
            <span className="tool-status-label">{item.status || 'success'}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}

function OrderConfirmationCard({ order, onTrackLatest }) {
  if (!order?.order_id) return null
  const amount = Number(order.total_amount)
  const formattedAmount = Number.isFinite(amount)
    ? new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(amount)
    : null

  return (
    <section className="order-confirmation-card" aria-label="Order confirmation">
      <div className="order-confirmation-heading">
        <span className="order-success-mark" aria-hidden="true">✓</span>
        <div>
          <span className="order-kicker">ORDER CONFIRMED</span>
          <strong>Your order is placed</strong>
        </div>
      </div>
      <div className="order-confirmation-details">
        <span>Order ID</span>
        <strong className="order-reference">{order.order_id}</strong>
        {formattedAmount && (
          <>
            <span>Total</span>
            <strong>{formattedAmount}</strong>
          </>
        )}
      </div>
      <button className="track-order-button" type="button" onClick={onTrackLatest}>
        Track this order <span aria-hidden="true">→</span>
      </button>
    </section>
  )
}

function ChatMessage({ message, onTrackLatest }) {
  const isUser = message.role === 'user'

  return (
    <article className={`message-row ${isUser ? 'user-row' : 'assistant-row'}`}>
      {!isUser && <span className="assistant-avatar" aria-hidden="true">t</span>}
      <div className={`message-content ${isUser ? 'user-content' : 'assistant-content'}`}>
        <div className="message-author">{isUser ? 'You' : 'Twiggy Genie'}</div>
        <div className={`message-bubble ${isUser ? 'user-bubble' : 'assistant-bubble'}`}>
          {isUser
            ? <p>{message.content}</p>
            : (
              <div className="markdown-content">
                <ReactMarkdown
                  components={{
                    a: ({ href, children, ...props }) => (
                      <a href={href} target="_blank" rel="noreferrer noopener" {...props}>{children}</a>
                    ),
                  }}
                >
                  {message.content}
                </ReactMarkdown>
              </div>
            )}
        </div>
        {!isUser && <ToolActivity items={message.toolActivity} />}
        {!isUser && message.orderConfirmation && (
          <OrderConfirmationCard
            order={message.orderConfirmation}
            onTrackLatest={onTrackLatest}
          />
        )}
        {!isUser && message.error && (
          <div className="message-error" role="status">
            <span aria-hidden="true">!</span>
            <span>{message.error.message}</span>
          </div>
        )}
      </div>
      {isUser && <span className="user-avatar" aria-hidden="true">You</span>}
    </article>
  )
}

export default ChatMessage
