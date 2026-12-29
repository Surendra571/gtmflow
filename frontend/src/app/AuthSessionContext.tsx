import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

export interface AuthSessionState {
  token: string | null;
  organizationId: string | null;
  isDemo: boolean;
  sessionExpired: boolean;
  signIn: (token: string, organizationId?: string | null) => void;
  setOrganizationId: (organizationId: string | null) => void;
  signOut: () => void;
}

const AuthSessionContext = createContext<AuthSessionState>({
  token: null,
  organizationId: null,
  isDemo: true,
  sessionExpired: false,
  signIn: () => {},
  setOrganizationId: () => {},
  signOut: () => {},
});

export function AuthSessionProvider({
  children,
  value,
}: {
  children: ReactNode;
  value?: Partial<AuthSessionState>;
}) {
  const [storedToken, setStoredToken] = useState<string | null>(() =>
    typeof window !== "undefined" ? window.localStorage.getItem("gtmflow_auth_token") : null
  );
  const [storedOrgId, setStoredOrgId] = useState<string | null>(() =>
    typeof window !== "undefined" ? window.localStorage.getItem("gtmflow_org_id") : null
  );
  const [sessionExpired, setSessionExpired] = useState(false);

  const signIn = useCallback((newToken: string, newOrgId?: string | null) => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("gtmflow_auth_token", newToken);
      if (newOrgId) {
        window.localStorage.setItem("gtmflow_org_id", newOrgId);
      }
    }
    setStoredToken(newToken);
    if (newOrgId !== undefined) {
      setStoredOrgId(newOrgId);
    }
    setSessionExpired(false);
  }, []);

  const setOrganizationId = useCallback((orgId: string | null) => {
    if (typeof window !== "undefined") {
      if (orgId) {
        window.localStorage.setItem("gtmflow_org_id", orgId);
      } else {
        window.localStorage.removeItem("gtmflow_org_id");
      }
    }
    setStoredOrgId(orgId);
  }, []);

  const signOut = useCallback(() => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("gtmflow_auth_token");
      window.localStorage.removeItem("gtmflow_org_id");
    }
    setStoredToken(null);
    setStoredOrgId(null);
    setSessionExpired(false);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    function handleExpired() {
      window.localStorage.removeItem("gtmflow_auth_token");
      window.localStorage.removeItem("gtmflow_org_id");
      setStoredToken(null);
      setStoredOrgId(null);
      setSessionExpired(true);
    }
    window.addEventListener("gtmflow:session-expired", handleExpired);
    return () => window.removeEventListener("gtmflow:session-expired", handleExpired);
  }, []);

  const token = value?.token !== undefined ? value.token : storedToken;
  const organizationId =
    value?.organizationId !== undefined ? value.organizationId : storedOrgId;
  const isDemo = value?.isDemo !== undefined ? value.isDemo : !token;

  return (
    <AuthSessionContext.Provider
      value={{
        token,
        organizationId,
        isDemo,
        sessionExpired: value?.sessionExpired ?? sessionExpired,
        signIn,
        setOrganizationId,
        signOut,
      }}
    >
      {children}
    </AuthSessionContext.Provider>
  );
}

export function useAuthSession() {
  return useContext(AuthSessionContext);
}
