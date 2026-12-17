import { InMemoryWebStorage, UserManager, WebStorageStateStore } from 'oidc-client-ts'

// Google SSO only (ADR-0008): kc_idp_hint skips the Keycloak page and goes straight to Google.
// In development without a Google IdP, Keycloak ignores the hint and shows its own form (scripts/keycloak-sync.py).
// Tokens live in memory only (never localStorage/sessionStorage); a reload re-runs SSO silently via Keycloak's session.
// shortcut: SPA + PKCE; move to a BFF (httpOnly session cookie, tokens server-side) before public launch.
export const auth = new UserManager({
  authority: import.meta.env.VITE_OIDC_AUTHORITY ?? 'http://127.0.0.1:18080/realms/udcp',
  client_id: 'udcp-console',
  redirect_uri: `${window.location.origin}/callback`,
  post_logout_redirect_uri: window.location.origin,
  response_type: 'code',
  scope: 'openid email profile',
  extraQueryParams: { kc_idp_hint: 'google' },
  userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
  automaticSilentRenew: true,
  revokeTokensOnSignout: true, // logout also revokes the refresh token at Keycloak
})

// state carries the page to return to after login.
export const login = (returnTo = '/app') => auth.signinRedirect({ state: returnTo })
export const logout = () => auth.signoutRedirect()
// Keycloak account console: the user can see and sign out their own devices and sessions.
export const accountUrl = `${auth.settings.authority}/account`
