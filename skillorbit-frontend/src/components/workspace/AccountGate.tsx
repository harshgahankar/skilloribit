import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Navigate, useMatch } from "react-router-dom";
import { SESSION_EXPIRED_EVENT } from "../../api/client";
import { loadAccount } from "../../api/workspace";
import type { Account } from "../../api/workspace";
import LoginPage from "../../pages/LoginPage";
import { accountContext } from "./accountContext";

type AccountGateProps = {
  children: ReactNode;
};

export default function AccountGate({ children }: AccountGateProps) {
  const onLoginPage = useMatch("/login");
  const [account, setAccount] = useState<Account | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const expireSession = () => setAccount(null);
    window.addEventListener(SESSION_EXPIRED_EVENT, expireSession);
    loadAccount()
      .then((value) => { if (active) setAccount(value); })
      .catch(() => {})
      .finally(() => { if (active) setLoading(false); });
    return () => {
      active = false;
      window.removeEventListener(SESSION_EXPIRED_EVENT, expireSession);
    };
  }, []);

  if (account) {
    if (onLoginPage) return <Navigate to="/dashboard" replace />;
    return <accountContext.Provider value={{ account, onAccountChange: setAccount }}>{children}</accountContext.Provider>;
  }
  if (!loading && !onLoginPage) return <Navigate to="/login" replace />;
  return <LoginPage onAccount={setAccount} checkingSession={loading} />;
}
