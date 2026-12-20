import {
  useState,
  useCallback,
  useEffect,
  useMemo,
  type FormEvent,
} from "react";
import {
  ArrowRight,
  ChevronLeft,
  LogOut,
  Stethoscope,
  PanelsTopLeft,
} from "lucide-react";
import {
  login,
  logout,
  authorized,
  RequestError,
  type Access,
} from "../../api/team";
import { reports } from "../doctor/api";
import { Operations } from "../staff/Operations";
import { Dashboard } from "../doctor/Dashboard";
import "../doctor/doctor.css";

type Area = "doctor" | "staff";

function SignIn({
  area,
  onLogin,
  notice,
}: {
  area: Area;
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
      const allowed = area === "doctor" ? ["doctor"] : ["staff", "admin"];
      if (!allowed.includes(auth.role)) {
        void logout(auth.access_token).catch(() => {});
        setError("This account does not have access to this dashboard.");
        return;
      }
      onLogin(auth);
    } catch (failure) {
      const status = failure instanceof RequestError ? failure.status : 0;
      setError(
        status === 429
          ? "Too many sign-in attempts. Please wait a minute and try again."
          : [401, 403].includes(status)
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
        {area === "doctor" ? (
          <Stethoscope size={26} />
        ) : (
          <PanelsTopLeft size={26} />
        )}
      </div>
      <h1>{area === "doctor" ? "Doctor sign-in" : "Staff sign-in"}</h1>
      <p className="muted">
        {area === "doctor"
          ? "Review patient screenings for Neurology OPD. Use your demo account."
          : "View Neurology OPD activity with your staff or administrator demo account."}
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

export function Portal({ area }: { area: Area }) {
  const [{ access, notice }, setSession] = useState<{
    access: Access | null;
    notice: string;
  }>({ access: null, notice: "" });
  const expire = useCallback(() => {
    // A delayed 401 from a previous user must not sign out the next user.
    setSession((current) =>
      current.access === access
        ? {
            access: null,
            notice: "Your session has ended. Sign in again to continue.",
          }
        : current,
    );
  }, [access]);

  const api = useMemo(
    () => access && authorized(access.access_token, expire),
    [access, expire],
  );
  const clinical = useMemo(
    () => api && area === "doctor" && reports(api),
    [api, area],
  );
  const signOut = useCallback(() => {
    if (!access) return;
    const cleared = { access: null, notice: "You’ve signed out." };
    setSession(cleared);
    void logout(access.access_token).catch(() => {
      setSession((current) =>
        current === cleared
          ? {
              access: null,
              notice:
                "This screen has been cleared. We couldn’t confirm sign-out on the server.",
            }
          : current,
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
      {clinical ? (
        <Dashboard api={clinical} />
      ) : api && access ? (
        <Operations api={api} admin={access.role === "admin"} />
      ) : (
        <SignIn
          area={area}
          onLogin={(user) => setSession({ access: user, notice: "" })}
          notice={notice}
        />
      )}
    </div>
  );
}
