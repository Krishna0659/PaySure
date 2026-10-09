import { apiErrorMessage } from '../lib/api-error'
import { API_ORIGIN } from '@/lib/config'
import { useState, useEffect } from 'react'
import { useAuth } from '@clerk/react'
import { UserContext } from './user-context'

// Changing identities remounts the state owner, so another user's profile is
// never displayed while a new request is in flight.
export function UserProvider({ children }) {
  const { userId } = useAuth()
  return <ProfileProvider key={userId || 'signed-out'}>{children}</ProfileProvider>
}

function ProfileProvider({ children }) {
  const { getToken, isLoaded, isSignedIn } = useAuth()
  const [profile, setProfile] = useState(null)
  const [pending, setPending] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!isSignedIn) return
    let active = true
    const fetchProfile = async () => {
      try {
        const token = await getToken()
        if (!token) throw new Error('No token')
        const res = await fetch(`${API_ORIGIN}/api/v1/users/me/sync`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` }
        })
        if (!res.ok) { const failure = await res.json().catch(() => ({})); throw new Error(apiErrorMessage(failure, res.status)); }
        const data = await res.json()
        if (active) { setProfile(data.data); setError(null) }
      } catch (err) {
        if (active) setError(err.message)
      } finally {
        if (active) setPending(false)
      }
    }
    fetchProfile()
    return () => { active = false }
  }, [isSignedIn, getToken])

  const loading = !isLoaded || (isSignedIn && pending)
  return <UserContext.Provider value={{ profile, loading, error, setProfile }}>{children}</UserContext.Provider>
}
