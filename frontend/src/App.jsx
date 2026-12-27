import { useEffect, useRef, useState } from 'react'
import CartPanel from './components/CartPanel.jsx'
import ChatMessage from './components/ChatMessage.jsx'
import ProfileSetup from './components/ProfileSetup.jsx'
import { ApiError, checkApiHealth, createUserToken, sendChatMessage } from './services/api.js'
import './App.css'

const STARTER_PROMPTS = [
  'Find a fresh vegetarian lunch',
  'Show me Jain-friendly options',
  'What can I order without dairy?',
  'Help me stay within my budget',
]

function LogoMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg viewBox="0 0 42 42" fill="none">
        <path
          d="M33.8 8.2C23 7.6 12 11 8.4 19.8c-2.6 6.4 1.6 12.5 8.2 12.5 9.2 0 14.8-9.4 17.2-24.1Z"
          fill="currentColor"
        />
        <path d="M11 31c4.7-6.1 9.6-10.5 17.7-15.5" stroke="white" strokeWidth="2.3" strokeLinecap="round" />
      </svg>
    </span>
  )
}

function ProfileMenu({ profile, onStartNewSession, onClose }) {
  return (
    <div className="profile-menu" role="dialog" aria-label="Your profile">
      <div className="profile-menu-heading">
        <span className="profile-avatar profile-avatar-large">
          {profile.city.slice(0, 1).toUpperCase()}
        </span>
        <div>
          <strong>Your food profile</strong>
          <span>{profile.city}</span>
        </div>
      </div>
      <dl className="profile-details">
        <div><dt>Diet</dt><dd>{profile.diet}</dd></div>
        <div><dt>Budget</dt><dd>{formatRupees(profile.budget)}</dd></div>
        <div>
          <dt>Allergens</dt>
          <dd>{profile.allergens.length ? profile.allergens.join(', ') : 'None listed'}</dd>
        </div>
      </dl>
      <button className="profile-menu-action" type="button" onClick={onStartNewSession}>
        Change preferences
      </button>
      <button className="profile-menu-close" type="button" onClick={onClose} aria-label="Close profile menu">
        Close
      </button>
    </div>
  )
}

function formatRupees(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(value) || 0)
}

function getErrorMessage(error) {
  if (error instanceof ApiError) return error.message
  return 'The service could not be reached. Check the backend connection and try again.'
}

function App() {
  const [connection, setConnection] = useState('checking')
  const [profile, setProfile] = useState(null)
  const [accessToken, setAccessToken] = useState(null)
  const [setupMode, setSetupMode] = useState(true)
  const [profileError, setProfileError] = useState('')
  const [sessionExpired, setSessionExpired] = useState(false)
  const [messages, setMessages] = useState([])
  const [cart, setCart] = useState(null)
  const [hasPendingPreview, setHasPendingPreview] = useState(false)
  const [draft, setDraft] = useState('')
  const [isSending, setIsSending] = useState(false)
  const [isCreatingProfile, setIsCreatingProfile] = useState(false)
  const [chatError, setChatError] = useState('')
  const [profileMenuOpen, setProfileMenuOpen] = useState(false)
  const conversationEndRef = useRef(null)

  useEffect(() => {
    let active = true
    const refreshConnection = async () => {
      try {
        await checkApiHealth()
        if (active) setConnection('connected')
      } catch {
        if (active) setConnection('offline')
      }
    }

    refreshConnection()
    const intervalId = window.setInterval(refreshConnection, 30000)
    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [])

  useEffect(() => {
    conversationEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, isSending])

  async function handleProfileSubmit(nextProfile) {
    setIsCreatingProfile(true)
    setProfileError('')
    try {
      const session = await createUserToken(nextProfile)
      setAccessToken(session.access_token)
      setProfile(nextProfile)
      setSetupMode(false)
      setSessionExpired(false)
      setMessages([])
      setCart(null)
      setHasPendingPreview(false)
      setChatError('')
    } catch (error) {
      setProfileError(getErrorMessage(error))
    } finally {
      setIsCreatingProfile(false)
    }
  }

  function startNewSession() {
    setAccessToken(null)
    setSetupMode(true)
    setSessionExpired(false)
    setProfileMenuOpen(false)
    setMessages([])
    setCart(null)
    setHasPendingPreview(false)
    setChatError('')
  }

  async function handleSend(value = draft) {
    const message = value.trim()
    if (!message) {
      setChatError('Write a message before sending.')
      return
    }
    if (!accessToken || isSending) return

    const userMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content: message,
    }
    setMessages((current) => [...current, userMessage])
    setDraft('')
    setChatError('')
    setIsSending(true)

    try {
      const result = await sendChatMessage(message, accessToken)
      const toolActivity = Array.isArray(result.tool_activity) ? result.tool_activity : []
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: result.assistant_message || 'I could not produce a response.',
          toolActivity,
          error: result.error || null,
          orderConfirmation: result.order_confirmation || null,
        },
      ])
      if (result.cart) setCart(result.cart)
      updateOrderPreviewState(toolActivity, result.confirmation_ready)
      if (result.error) setChatError(result.error.message)
    } catch (error) {
      const payload = error instanceof ApiError ? error.payload : null
      const failure = payload?.error || {
        code: error instanceof ApiError ? error.code : 'backend_unavailable',
        message: getErrorMessage(error),
      }
      const activity = Array.isArray(payload?.tool_activity) ? payload.tool_activity : []

      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: payload?.assistant_message || failure.message,
          toolActivity: activity,
          error: failure,
          orderConfirmation: payload?.order_confirmation || null,
        },
      ])
      if (payload?.cart) setCart(payload.cart)
      updateOrderPreviewState(activity, payload?.confirmation_ready)
      setChatError(failure.message)

      if (error instanceof ApiError && error.status === 401) {
        setAccessToken(null)
        setSessionExpired(true)
        setHasPendingPreview(false)
      }
    } finally {
      setIsSending(false)
    }
  }

  function updateOrderPreviewState(activity, confirmationReady) {
    if (typeof confirmationReady === 'boolean') {
      setHasPendingPreview(confirmationReady)
      return
    }

    const previewCompleted = activity.some(
      (item) => item.tool_name === 'preview_order' && item.status === 'success',
    )
    const orderPlaced = activity.some(
      (item) => item.tool_name === 'place_order' && item.status === 'success',
    )
    const cartChanged = activity.some(
      (item) => item.tool_name === 'add_to_cart' && item.status === 'success',
    )
    const placementAttempted = activity.some((item) => item.tool_name === 'place_order')

    if (orderPlaced || cartChanged || placementAttempted) setHasPendingPreview(false)
    else if (previewCompleted) setHasPendingPreview(true)
  }

  function handleComposerSubmit(event) {
    event.preventDefault()
    handleSend()
  }

  function handleComposerKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      handleSend()
    }
  }

  const profileInitial = (profile?.name || profile?.city)?.slice(0, 1).toUpperCase() || 'T'

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Twiggy Genie home">
          <LogoMark />
          <span className="brand-copy">
            <strong>Twiggy Genie</strong>
            <small>Your thoughtful food companion</small>
          </span>
        </a>

        <div className="header-actions">
          <div className={`connection-pill connection-${connection}`} role="status">
            <span className="connection-dot" />
            <span>
              {connection === 'checking'
                ? 'Connecting...'
                : connection === 'connected'
                  ? 'Online'
                  : 'Connection issue'}
            </span>
          </div>
          {profile && (
            <div className="profile-control">
              <button
                className="profile-trigger"
                type="button"
                aria-expanded={profileMenuOpen}
                aria-label="Open user profile"
                onClick={() => setProfileMenuOpen((open) => !open)}
              >
                <span className="profile-avatar">{profileInitial}</span>
                <span className="profile-trigger-label">Profile</span>
                <span className="chevron" aria-hidden="true">⌄</span>
              </button>
              {profileMenuOpen && (
                <ProfileMenu
                  profile={profile}
                  onStartNewSession={startNewSession}
                  onClose={() => setProfileMenuOpen(false)}
                />
              )}
            </div>
          )}
        </div>
      </header>

      {setupMode ? (
        <main className="setup-main">
          <ProfileSetup
            initialProfile={profile}
            isSubmitting={isCreatingProfile}
            error={profileError || (sessionExpired ? 'Your session expired. Create a fresh profile session to continue.' : '')}
            onSubmit={handleProfileSubmit}
          />
        </main>
      ) : (
        <main className="workspace">
          <section className="chat-panel" aria-label="Twiggy Genie conversation">
            <div className="conversation-heading">
              <div>
                <p className="eyebrow">YOUR FOOD COMPANION</p>
                <h1>What sounds good?</h1>
                <p className="conversation-subtitle">
                I’ll keep your {profile.diet.toLowerCase()} preferences and allergies in mind.
                </p>
              </div>
              <div className="today-label"><span /> Ready when you are</div>
            </div>

            {sessionExpired && (
              <div className="session-alert" role="alert">
                <span>Your session expired. Start a new profile session to keep chatting.</span>
                <button type="button" onClick={startNewSession}>Set up again</button>
              </div>
            )}
            {chatError && !sessionExpired && (
              <div className="notice-banner" role="status">
                <span>{chatError}</span>
                <button type="button" aria-label="Dismiss message" onClick={() => setChatError('')}>×</button>
              </div>
            )}

            <div className="conversation-scroll">
              {messages.length === 0 ? (
                <div className="welcome-state">
                  <div className="welcome-art" aria-hidden="true">
                    <span className="welcome-sun" />
                    <span className="welcome-leaf leaf-one" />
                    <span className="welcome-leaf leaf-two" />
                    <span className="welcome-plate"><span /></span>
                  </div>
                  <div className="welcome-copy">
                    <span className="welcome-kicker">A little inspiration</span>
                    <h2>{profile.name ? `Hi ${profile.name}, what sounds good?` : 'Tell me what you’re craving.'}</h2>
                    <p>I can explore menus, check ingredients, and help you order with confidence.</p>
                  </div>
                  <div className="starter-grid" aria-label="Suggested messages">
                    {STARTER_PROMPTS.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        disabled={!accessToken || isSending}
                        onClick={() => handleSend(prompt)}
                      >
                        <span>{prompt}</span>
                        <span aria-hidden="true">↗</span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="message-list">
                  {messages.map((message) => (
                    <ChatMessage
                      key={message.id}
                      message={message}
                      onTrackLatest={() => handleSend('Track my latest order')}
                    />
                  ))}
                  {isSending && <TypingIndicator />}
                  <div ref={conversationEndRef} />
                </div>
              )}
            </div>

            <form className="composer" onSubmit={handleComposerSubmit}>
              <label className="sr-only" htmlFor="chat-message">Message Twiggy Genie</label>
              <textarea
                id="chat-message"
                value={draft}
                onChange={(event) => {
                  setDraft(event.target.value)
                  if (chatError === 'Write a message before sending.') setChatError('')
                }}
                onKeyDown={handleComposerKeyDown}
                placeholder={accessToken ? 'Ask me about a meal, menu, or your order…' : 'Set up your profile to start chatting'}
                maxLength={4000}
                rows={1}
                disabled={!accessToken || isSending}
              />
              <div className="composer-footer">
                <span><span className="sparkle">✳</span> Dietary-aware suggestions, grounded in real menus</span>
                <button className="send-button" type="submit" disabled={!accessToken || isSending || !draft.trim()} aria-label="Send message">
                  {isSending ? <span className="button-spinner" /> : <SendIcon />}
                </button>
              </div>
            </form>
            <p className="privacy-note">Twiggy Genie uses your profile to personalize food suggestions. Please verify restaurant details before ordering.</p>
          </section>

          <CartPanel
            cart={cart}
            budget={profile.budget}
            hasPendingPreview={hasPendingPreview}
            isBusy={isSending}
            onViewCart={() => handleSend('Show my cart and total')}
            onConfirmOrder={() => handleSend('yes')}
          />
        </main>
      )}
    </div>
  )
}

function TypingIndicator() {
  return (
    <div className="message-row assistant-row" role="status" aria-label="Twiggy Genie is responding">
      <span className="assistant-avatar">t</span>
      <div className="typing-bubble"><span /><span /><span /></div>
    </div>
  )
}

function SendIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M5 12h13M12 5l7 7-7 7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export default App
