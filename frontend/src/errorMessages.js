const messages = new Map([
  ['Username or email already exists', 'That username or email is already in use.'],
  ['Board not found', 'This board is no longer available.'],
  ['Board member not found', 'This person is no longer a board member.'],
  ['User is already a member of the board', 'This person is already a board member.'],
  ['The board owner cannot be removed', 'You cannot remove the board owner.'],
  ["The board owner's role cannot be changed", "You cannot change the board owner's role."],
  ['Message cannot be empty', 'Write a message before sending.'],
  ['Viewers cannot send board events', 'You need edit access to change this board.'],
  ['This board has a newer revision', 'This board has changed. Review the latest version before saving.'],
])

export class UserError extends Error {}

// Only show known messages. Validation details can include the full board payload.
export function apiMessage(detail, fallback) {
  const reason = Array.isArray(detail) ? detail[0]?.msg : detail
  if (typeof reason !== 'string') return fallback
  if (/edge (source|target) points to unknown node/i.test(reason)) {
    return 'A connection points to a missing component. Remove or reconnect it, then try again.'
  }
  if (/duplicate node ids/i.test(reason)) return 'Two components share an ID. Remove the duplicate and add it again.'
  if (/Invalid architecture document/i.test(reason)) return 'Check the components, connections and data model for invalid entries.'
  return messages.get(reason) || fallback
}

export async function responseError(response, fallback) {
  if (response.status >= 500) return new UserError('The server could not complete your request. Please try again later.')
  if (response.status === 429) return new UserError('Too many requests. Wait a moment and try again.')
  const body = await response.json().catch(() => null)
  return new UserError(apiMessage(body?.detail, fallback))
}

export function errorMessage(error, fallback) {
  if (error instanceof UserError) return error.message
  if (/failed to fetch|networkerror|load failed/i.test(error?.message)) {
    return 'Could not reach the server. Check your connection and try again.'
  }
  return fallback
}
