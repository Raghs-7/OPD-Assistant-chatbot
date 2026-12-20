import {
  useState,
  useCallback,
  useEffect,
  useMemo,
  type FormEvent,
} from "react";
import { ArrowRight, ChevronLeft, LogOut, Stethoscope } from "lucide-react";
import { login, logout, reports, RequestError, type Access } from "./api";
import { Dashboard } from "./Dashboard";
import "./doctor.css";

function SignIn({
  onLogin,
  notice,
}: {
  onLogin: (user: Access) => void;
  notice: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    event.currentTarget.reset();
    setBusy(true);
    setError("");
    try {
      const auth = await login(
        String(form.get("username")).trim(),
        String(form.get("password")),
      );
      if (auth.role !== "doctor") {
        void logout(auth.access_token).catch(() => {});
        setError("This account does not have access to the doctor dashboard.");
        return;
      }
      onLogin(auth);
    } catch (failure) {
      setError(
        failure instanceof RequestError && [401, 403].includes(failure.status)
          ? "Check your username and password and try again."
          : "Unable to sign in. Please try again later.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="panel doctor-login">
      <div className="login-icon">
        <Stethoscope size={26} />
      </div>
      <h1>Doctor sign-in</h1>
      <p className="muted">
        Review patient screenings for Neurology OPD. Use your demo account.
      </p>
      <form method="post" onSubmit={submit}>
        <label>
          Username
          <input
            type="text"
            name="username"
            autoComplete="username"
            required
            disabled={busy}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            name="password"
            autoComplete="current-password"
            required
            disabled={busy}
          />
        </label>
        {error ? (
          <p role="alert" className="error">
            {error}
          </p>
        ) : (
          notice && (
            <p role="status" className="muted">
              {notice}
            </p>
          )
        )}
        <button className="primary" type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"} <ArrowRight size={18} />
        </button>
      </form>
    </main>
  );
}

export function Doctor() {
  const [access, setAccess] = useState<Access | null>(null);
  const [notice, setNotice] = useState("");
  const expire = useCallback(() => {
    setAccess(null);
    setNotice("Your session has ended. Sign in again to continue.");
  }, []);

  const api = useMemo(
    () => access && reports(access.access_token, expire),
    [access, expire],
  );
  const signOut = useCallback(() => {
    if (!access) return;
    setAccess(null);
    setNotice("You’ve signed out.");
    void logout(access.access_token).catch(() => {
      setNotice(
        "This screen has been cleared. We couldn’t confirm sign-out on the server.",
      );
    });
  }, [access]);

  useEffect(() => {
    if (!access) return;
    const deadline = Date.now() + access.expires_in * 1000;
    const timer = window.setTimeout(expire, access.expires_in * 1000);
    function checkExpiry() {
      if (Date.now() >= deadline) expire();
    }
    document.addEventListener("visibilitychange", checkExpiry);
    window.addEventListener("pagehide", signOut);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", checkExpiry);
      window.removeEventListener("pagehide", signOut);
    };
  }, [access, expire, signOut]);

  return (
    <div className="app doctor">
      <header className="masthead">
        <div className="masthead-inner">
          <div className="brand">
            <img src="/brand.svg" alt="" width={42} height={42} />
            NeuroCare
          </div>
          <span className="department">Neurology OPD</span>
          <nav className="ml-auto flex items-center gap-4">
            <span className="demo max-sm:hidden!">Demo mode</span>
            {access ? (
              <button className="text-btn" onClick={signOut}>
                <LogOut size={17} />
                Sign out
              </button>
            ) : (
              <a className="text-btn font-semibold" href="/">
                <ChevronLeft size={17} />
                Patient kiosk
              </a>
            )}
          </nav>
        </div>
      </header>
      {api ? (
        <Dashboard api={api} />
      ) : (
        <SignIn onLogin={setAccess} notice={notice} />
      )}
    </div>
  );
}
