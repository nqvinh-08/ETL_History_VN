import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { configureAuth, request } from './api';
import type { TokenResponse } from './types';

const ACCESS_KEY = 'su-viet.access-token';
const REFRESH_KEY = 'su-viet.refresh-token';

interface AuthContextValue {
  isAuthenticated: boolean;
  role: 'super_admin' | 'admin' | 'editor' | 'viewer' | null;
  setRole: (role: 'super_admin' | 'admin' | 'editor' | 'viewer' | null) => void;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [access, setAccess] = useState(() => localStorage.getItem(ACCESS_KEY));
  const [refresh, setRefresh] = useState(() => localStorage.getItem(REFRESH_KEY));
  const [role, setRole] = useState<AuthContextValue['role']>(null);

  const expired = useCallback(() => {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
    setAccess(null);
    setRefresh(null);
    setRole(null);
  }, []);

  useEffect(() => {
    const syncTokens = (event: Event) => {
      const tokens = (event as CustomEvent<TokenResponse>).detail;
      localStorage.setItem(ACCESS_KEY, tokens.access_token);
      localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
      setAccess(tokens.access_token);
      setRefresh(tokens.refresh_token);
      if (tokens.user) setRole(tokens.user.role);
    };
    window.addEventListener('su-viet:tokens', syncTokens);
    return () => window.removeEventListener('su-viet:tokens', syncTokens);
  }, []);

  useEffect(() => configureAuth({ access, refresh, expired }), [access, refresh, expired]);

  const login = useCallback(async (username: string, password: string) => {
    const tokens = await request<TokenResponse>('/admin/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
      headers: { 'Content-Type': 'application/json' },
    });
    localStorage.setItem(ACCESS_KEY, tokens.access_token);
    localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
    setAccess(tokens.access_token);
    setRefresh(tokens.refresh_token);
    if (tokens.user) setRole(tokens.user.role);
  }, []);

  const logout = useCallback(async () => {
    const currentRefresh = localStorage.getItem(REFRESH_KEY);
    try {
      if (currentRefresh) await request('/admin/auth/logout', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: currentRefresh }),
      }, false);
    } finally {
      expired();
    }
  }, [expired]);

  const value = useMemo(
    () => ({ isAuthenticated: Boolean(access), role, setRole, login, logout }),
    [access, role, login, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}
