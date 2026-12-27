const configuredApiUrl = import.meta.env.VITE_API_BASE_URL
const API_BASE_URL = import.meta.env.DEV
  ? '/__api'
  : (configuredApiUrl || 'http://localhost:8000').replace(/\/+$/, '')

export class ApiError extends Error {
  constructor({ status = 0, code = 'request_failed', message, payload = null }) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.payload = payload
  }
}

async function readJson(response) {
  try {
    return await response.json()
  } catch {
    return null
  }
}

function createApiError(response, payload) {
  if (payload?.error?.message) {
    return new ApiError({
      status: response.status,
      code: payload.error.code || 'request_failed',
      message: payload.error.message,
      payload,
    })
  }

  if (response.status === 401) {
    return new ApiError({
      status: 401,
      code: 'invalid_token',
      message: 'Your session is invalid or has expired. Set up a fresh profile session.',
      payload,
    })
  }
  if (response.status === 429) {
    return new ApiError({
      status: 429,
      code: 'rate_limited',
      message: 'Twiggy Genie is busy right now. Please try again in a moment.',
      payload,
    })
  }
  if (response.status >= 500) {
    return new ApiError({
      status: response.status,
      code: 'backend_unavailable',
      message: 'The backend is temporarily unavailable. Please try again.',
      payload,
    })
  }

  return new ApiError({
    status: response.status,
    code: 'request_failed',
    message: typeof payload?.detail === 'string'
      ? payload.detail
      : 'The request could not be completed.',
    payload,
  })
}

async function request(path, options = {}) {
  const { token, headers: extraHeaders, ...requestOptions } = options
  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...requestOptions,
      headers: {
        Accept: 'application/json',
        ...(requestOptions.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...extraHeaders,
      },
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError({
      code: 'backend_unavailable',
      message: 'Could not connect to Twiggy Genie. Check that the backend is running.',
    })
  }

  const payload = await readJson(response)
  if (!response.ok) throw createApiError(response, payload)
  return payload
}

export async function checkApiHealth() {
  return request('/health')
}

export async function createUserToken(profile) {
  const tokenProfile = {
    diet: profile.diet,
    allergens: profile.allergens,
    city: profile.city,
    budget: profile.budget,
  }
  const result = await request('/api/eval/token', {
    method: 'POST',
    body: JSON.stringify(tokenProfile),
  })

  if (!result?.access_token) {
    throw new ApiError({
      code: 'invalid_auth_response',
      message: 'The backend did not return a user session. Please try again.',
    })
  }
  return result
}

export async function sendChatMessage(message, token) {
  return request('/api/chat', {
    method: 'POST',
    token,
    body: JSON.stringify({ message }),
  })
}
