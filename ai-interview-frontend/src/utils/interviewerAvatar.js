const STORAGE_KEY = 'interview-avatar-assignments'

export const interviewerAvatarPaths = Array.from(
  { length: 6 },
  (_, index) => `/interviewers/interviewer-${index + 1}.webp`
)

export const defaultInterviewerAvatar = interviewerAvatarPaths[0]

export function chooseInterviewerAvatar() {
  return interviewerAvatarPaths[Math.floor(Math.random() * interviewerAvatarPaths.length)]
}

function readAssignments() {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}')
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  } catch {
    return {}
  }
}

export function saveInterviewerAvatar(id, avatar) {
  const selected = interviewerAvatarPaths.includes(avatar) ? avatar : defaultInterviewerAvatar
  if (id == null || id === '') return selected

  try {
    const assignments = readAssignments()
    assignments[id] = selected
    localStorage.setItem(STORAGE_KEY, JSON.stringify(assignments))
  } catch {
    // Storage may be unavailable; keep the selected avatar for this page session.
  }
  return selected
}

export function assignInterviewerAvatar(id, preferredAvatar) {
  if (id != null && id !== '') {
    const existing = readAssignments()[id]
    if (interviewerAvatarPaths.includes(existing)) return existing
  }
  return saveInterviewerAvatar(id, interviewerAvatarPaths.includes(preferredAvatar)
    ? preferredAvatar
    : chooseInterviewerAvatar())
}

export function getInterviewerAvatar(id) {
  if (id != null && id !== '') {
    const existing = readAssignments()[id]
    if (interviewerAvatarPaths.includes(existing)) return existing
  }
  return assignInterviewerAvatar(id, chooseInterviewerAvatar())
}
