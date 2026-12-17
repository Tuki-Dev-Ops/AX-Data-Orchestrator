import type { User } from 'oidc-client-ts'
import { useEffect, useState } from 'react'
import { auth } from './lib/auth'
import { navigate, usePath } from './lib/nav'
import { ErrorBox } from './lib/ui'
import { INVITE_KEY } from './pages/AcceptInvite'
import { Console } from './pages/Console'
import { Landing } from './pages/Landing'

// An authorization code can be exchanged once; StrictMode runs effects twice, so share one promise.
let callback: Promise<User> | undefined
const finishLogin = () => auth.signinRedirectCallback().then((u) => {
  const to = typeof u.state === 'string' && u.state.startsWith('/app') ? u.state : '/app'
  navigate(to, true)
  return u
})

export default function App() {
  const path = usePath()
  const [user, setUser] = useState<User | null | undefined>(undefined)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    if (window.location.pathname === '/invite') {
      // Token is in the fragment (never sent to servers); keep it only until login completes.
      const token = new URLSearchParams(window.location.hash.slice(1)).get('token')
      if (token) sessionStorage.setItem(INVITE_KEY, token)
      navigate('/app', true)
    }
    // no iframe silent sign-in: Keycloak sends frame-ancestors 'self'; renewal uses the refresh token
    const start = window.location.pathname === '/callback' ? (callback ??= finishLogin()) : auth.getUser()
    start.then((u) => setUser(u ?? null), (err) => { setError(err); setUser(null); navigate('/', true) })
    const onLoaded = (u: User) => setUser(u)
    const onGone = () => setUser(null)
    auth.events.addUserLoaded(onLoaded)
    auth.events.addUserUnloaded(onGone)
    auth.events.addSilentRenewError(onGone)
    return () => {
      auth.events.removeUserLoaded(onLoaded)
      auth.events.removeUserUnloaded(onGone)
      auth.events.removeSilentRenewError(onGone)
    }
  }, [])

  const inApp = path.startsWith('/app')
  // Signed out in the console: our own Google-only login page, which comes back here afterwards.
  useEffect(() => { if (inApp && user === null) navigate(`/login?next=${encodeURIComponent(window.location.pathname)}`, true) }, [inApp, user])

  if (user === undefined || (inApp && !user)) {
    return <p role="status" className="grid min-h-screen place-items-center text-[15px] text-sub">잠시만 기다려 주세요…</p>
  }
  if (!inApp) {
    return (
      <>
        <Landing signedIn={!!user} onStart={() => navigate(user ? '/app' : '/login')} onLogin={() => navigate('/login')} />
        {error ? <div className="fixed bottom-6 left-1/2 w-[min(420px,calc(100vw-32px))] -translate-x-1/2"><ErrorBox error={error} /></div> : null}
      </>
    )
  }
  return <Console path={path} />
}
