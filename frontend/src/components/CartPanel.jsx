function formatRupees(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(value) || 0)
}

function CartPanel({ cart, budget, hasPendingPreview, isBusy, onViewCart, onConfirmOrder }) {
  const items = Array.isArray(cart?.items) ? cart.items : null
  const subtotal = Number(cart?.subtotal)
  const remaining = Number(budget) - subtotal

  return (
    <aside className="cart-panel" aria-label="Your cart and order">
      <div className="cart-panel-heading">
        <div>
          <span className="eyebrow">YOUR ORDER</span>
          <h2>Cart overview</h2>
        </div>
        <span className="cart-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M4 8h16l-1.2 12H5.2L4 8Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
            <path d="M9 9V6a3 3 0 0 1 6 0v3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </span>
      </div>

      <div className="cart-content">
        {items === null ? (
          <div className="cart-empty cart-not-loaded">
            <span className="cart-empty-art" aria-hidden="true">⌑</span>
            <strong>Your cart will show up here</strong>
            <p>Ask Twiggy Genie to view your cart or add a dish you like.</p>
          </div>
        ) : items.length === 0 ? (
          <div className="cart-empty">
            <span className="cart-empty-art" aria-hidden="true">⌑</span>
            <strong>Your cart is empty</strong>
            <p>Once you find something you love, ask Twiggy Genie to add it.</p>
          </div>
        ) : (
          <ul className="cart-items">
            {items.map((item) => (
              <li className="cart-item" key={item.dish_id}>
                <span className="dish-initial" aria-hidden="true">
                  {item.dish_name?.slice(0, 1).toUpperCase() || 'D'}
                </span>
                <span className="dish-copy">
                  <strong>{item.dish_name}</strong>
                  <small>{item.quantity} × {formatRupees(item.unit_price)}</small>
                </span>
                <strong className="dish-total">{formatRupees(item.item_total)}</strong>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="cart-totals">
        <div className="total-line">
          <span>Subtotal</span>
          <strong>{items === null ? '—' : formatRupees(subtotal)}</strong>
        </div>
        <div className="total-line budget-line">
          <span>Your budget</span>
          <strong>{formatRupees(budget)}</strong>
        </div>
        {items !== null && (
          <div className={`remaining-line ${remaining < 0 ? 'over-budget' : ''}`}>
            <span>{remaining < 0 ? 'Over budget' : 'Remaining'}</span>
            <strong>{formatRupees(Math.abs(remaining))}</strong>
          </div>
        )}
      </div>

      <div className="budget-meter" aria-label={items === null ? 'Cart not loaded' : `${formatRupees(subtotal)} of ${formatRupees(budget)} budget used`}>
        <div className="budget-meter-track">
          <span style={{ width: `${items === null || Number(budget) <= 0 ? 0 : Math.min(100, Math.max(0, subtotal / Number(budget) * 100))}%` }} />
        </div>
        <span>{items === null ? 'View your cart to see your budget' : `${Math.min(100, Math.max(0, subtotal / Number(budget) * 100)).toFixed(0)}% of budget used`}</span>
      </div>

      <div className="cart-actions">
        {hasPendingPreview ? (
          <div className="confirmation-card">
            <span className="confirmation-badge" aria-hidden="true">✓</span>
            <div>
              <strong>Preview ready</strong>
              <p>Review the order preview in chat before confirming.</p>
            </div>
            <button type="button" className="primary-button confirm-button" onClick={onConfirmOrder} disabled={isBusy}>
              Confirm order
            </button>
            <small>This sends an explicit “yes” to the assistant. The backend validates the preview.</small>
          </div>
        ) : (
          <button type="button" className="secondary-button" onClick={onViewCart} disabled={isBusy}>
            View cart with Twiggy Genie <span aria-hidden="true">↗</span>
          </button>
        )}
        <p className="cart-disclaimer">Order previews and placement are confirmed by the backend.</p>
      </div>
    </aside>
  )
}

export default CartPanel
