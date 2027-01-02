import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Eye, EyeOff, Info, MailCheck } from "lucide-react";
import { toast } from "sonner";
import { Logo } from "../components/Logo";
import { DotField } from "../components/DotField";
import { Button, Checkbox, Field, Notice } from "../components/ui";
import { get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { rememberSignupHint } from "../lib/signupHint";
import { Mascot, stageSize } from "../components/Mascot";
import { Captcha } from "../components/Captcha";

/**
 * Sign-in, sign-up and verify keep their flow and take the new colours (design.md v3). Form on white on the left;
 * on laptops the one place outside marketing that carries the brand gradient, as a side panel with a single line.
 */
function Shell({ title, subtitle, children, footer }) {
  useEffect(() => { const prev = document.title; document.title = `${title} · AIMVA`; return () => { document.title = prev; }; }, [title]);
  return (
    <main className="grid min-h-dvh bg-bg lg:grid-cols-[minmax(0,1fr)_minmax(0,0.9fr)]">
      <div className="flex flex-col px-4 py-8 sm:px-10">
        <Logo />
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
          {/* He watches you type, and shuts his eyes for the password (owner 2026-11-21). */}
          <Mascot watch mood="hello" size={stageSize(150, 120)} arrive="pop" className="-ml-4 mb-2" />
          <h1 className="text-2xl font-semibold text-strong">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm text-muted">{subtitle}</p>}
          <div className="mt-7">{children}</div>
          {footer && <p className="mt-8 text-sm text-muted">{footer}</p>}
        </div>
      </div>
      <aside aria-hidden className="relative hidden overflow-hidden lg:block" style={{ background: "linear-gradient(160deg, var(--color-strong) 0%, var(--color-strong) 38%, var(--color-accent) 100%)" }}>
        <DotField className="absolute inset-0 size-full" />
        <div className="pointer-events-none absolute left-12 right-12 top-[18%] max-w-md">
          <p className="serif-moment text-h1 leading-tight text-white">Say what you sell. Get a page, ads, and a reply to every lead in their own language.</p>
          <p className="mt-5 text-sm text-white/70">For clinics, builders, coaching centres and every business that runs on enquiries.</p>
        </div>
      </aside>
    </main>
  );
}

function PasswordInput({ value, onChange, autoComplete = "current-password", placeholder = "••••••••" }) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <input
        className="input pr-10"
        type={show ? "text" : "password"}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete={autoComplete}
        placeholder={placeholder}
        required
      />
      <button
        type="button"
        className="absolute inset-y-0 right-0 grid w-10 place-items-center text-muted hover:text-ink"
        onClick={() => setShow((s) => !s)}
        aria-label={show ? "Hide password" : "Show password"}
      >
        {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
      </button>
    </div>
  );
}

function strength(pw) {
  let s = 0;
  if (pw.length >= 8) s++;
  if (pw.length >= 12) s++;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) s++;
  if (/\d/.test(pw)) s++;
  if (/[^A-Za-z0-9]/.test(pw)) s++;
  return Math.min(4, s);
}

function StrengthBar({ pw }) {
  const s = strength(pw);
  const colors = ["bg-rose-500", "bg-rose-500", "bg-amber-400", "bg-lime-400", "bg-emerald-400"];
  if (!pw) return null;
  return (
    <div className="mt-2 flex gap-1">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="h-1 flex-1 overflow-hidden rounded-full bg-ink/[0.06]">
          <motion.div className={`h-full rounded-full ${colors[s]}`} initial={false} animate={{ scaleX: i < s ? 1 : 0 }} style={{ originX: 0 }} transition={{ type: "spring", stiffness: 300, damping: 26 }} />
        </div>
      ))}
    </div>
  );
}

// "Continue with Google": a plain link to the backend, which sends you to Google and back signed in. The button only
// shows once the server has a Google sign-in client set up (keys stay in backend/.env).
const GOOGLE_ERRORS = {
  cancelled: "Google sign-in was cancelled.",
  expired: "That Google sign-in took too long. Please try again.",
  unverified: "Google hasn't verified that email address yet.",
  use_password: "An account already uses this email. Sign in with your password, or reset it below.",
  locked: "Account temporarily locked after too many attempts. Try again in 15 minutes.",
  off: "Google sign-in isn't switched on yet. Use your email instead.",
  failed: "Couldn't sign in with Google. Please try again.",
};

function useGoogleEnabled() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    let alive = true;
    get("/api/auth/google").then((d) => alive && setOn(!!d.enabled)).catch(() => {});
    return () => { alive = false; };
  }, []);
  return on;
}

function GoogleMark() {
  return (
    <svg viewBox="0 0 48 48" className="size-[18px] shrink-0" aria-hidden>
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59A14.5 14.5 0 0 1 9.5 24c0-1.59.28-3.14.76-4.59l-7.98-6.19A23.94 23.94 0 0 0 0 24c0 3.87.92 7.53 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}

function GoogleButton({ label }) {
  const on = useGoogleEnabled();
  const [going, setGoing] = useState(false);
  if (!on) return null;
  return (
    <div className="mb-6">
      <a
        href="/api/auth/google/start"
        onClick={() => setGoing(true)}
        aria-busy={going}
        className={`btn-ghost h-11 w-full gap-2.5 ${going ? "pointer-events-none opacity-70" : ""}`}
      >
        <GoogleMark />
        {going ? "Opening Google…" : label}
      </a>
      <p className="mt-2 text-center text-xs text-muted">
        By continuing with Google you agree to the <Link to="/terms" target="_blank" className="underline underline-offset-2 hover:text-strong">Terms</Link> and <Link to="/privacy" target="_blank" className="underline underline-offset-2 hover:text-strong">Privacy policy</Link>.
      </p>
      <div className="mt-6 flex items-center gap-3 text-xs text-muted" role="separator">
        <span className="h-px flex-1 bg-line-strong" />or use your email<span className="h-px flex-1 bg-line-strong" />
      </div>
    </div>
  );
}

function useGoogleError() {
  const [params] = useSearchParams();
  return GOOGLE_ERRORS[params.get("google_error")] || (params.get("google_error") ? GOOGLE_ERRORS.failed : "");
}

function devNotice(code) {
  if (code) toast.info(`Dev mode (SMTP not set up): your code is ${code}`, { duration: 20000 });
}

export function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const googleError = useGoogleError();
  const [error, setError] = useState(googleError);
  const { setUser } = useAuth();
  const navigate = useNavigate();

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const d = await post("/api/auth/login", { email, password });
      // Where to go next is decided by GuestOnly in App.jsx as soon as the user is set (it reads `landing`):
      // one project goes to its Home, two or more to the Projects window, and an invite link still opens first.
      setUser({ ...d.user, landing: d.landing, ...(d.workspace ? { workspace: d.workspace } : {}) });
    } catch (err) {
      if (err.status === 403 && err.data?.needs_verification) {
        devNotice(err.data.dev_code);
        navigate(`/verify?email=${encodeURIComponent(email)}`);
        return;
      }
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell
      title="Welcome back"
      subtitle="Sign in to your AIMVA workspace."
      footer={<>New to AIMVA? <Link to="/signup" className="font-semibold text-brand hover:underline">Create an account</Link></>}
    >
      <GoogleButton label="Continue with Google" />
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice tone="danger">{error}</Notice>}
        <Field label="Email">
          <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required autoFocus />
        </Field>
        {/* The link sits beside the label, outside it: inside, the field was read out as "Password Forgot?". */}
        <div className="relative">
          <Field label="Password">
            <PasswordInput value={password} onChange={setPassword} />
          </Field>
          <Link to="/forgot" className="absolute -top-1 right-0 inline-flex min-h-6 items-center text-xs font-semibold text-brand hover:underline">Forgot?</Link>
        </div>
        <Button type="submit" busy={busy} className="h-11 w-full">Sign in</Button>
      </form>
    </Shell>
  );
}

export function SignupPage() {
  const [form, setForm] = useState({ name: "", email: "", company: "", password: "" });
  const [agree, setAgree] = useState(false);  // unticked by default: DPDP wants a clear yes (backend stores the version)
  const [captcha, setCaptcha] = useState("");
  const [tries, setTries] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const { search } = useLocation();
  useEffect(() => { rememberSignupHint(search); }, [search]);  // ?for=…&industry=… from a use-case page
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target ? e.target.value : e }));

  const submit = async (e) => {
    e.preventDefault();
    if (!agree) { setError("Please tick the box to agree to the Terms and Privacy Policy."); return; }
    setBusy(true);
    setError("");
    try {
      const d = await post("/api/auth/signup", { ...form, captcha, accept_terms: true });
      devNotice(d.dev_code);
      navigate(`/verify?email=${encodeURIComponent(form.email)}`);
    } catch (err) {
      setError(err.message);
      setCaptcha("");
      setTries((n) => n + 1);  // each check answer works once
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell
      title="Create your account"
      subtitle="We'll email you a 6-digit code to verify your address."
      footer={<>Already have an account? <Link to="/login" className="font-semibold text-brand hover:underline">Sign in</Link></>}
    >
      <GoogleButton label="Sign up with Google" />
      <form onSubmit={submit} className="space-y-4">
        {error && <Notice tone="danger">{error}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name">
            <input className="input" value={form.name} onChange={set("name")} autoComplete="name" required autoFocus />
          </Field>
          <Field label="Company (optional)">
            <input className="input" value={form.company} onChange={set("company")} autoComplete="organization" />
          </Field>
        </div>
        <Field label="Work email">
          <input className="input" type="email" value={form.email} onChange={set("email")} autoComplete="email" required />
        </Field>
        <Field label="Password" hint="At least 8 characters, mixing letters with numbers or symbols.">
          <PasswordInput value={form.password} onChange={set("password")} autoComplete="new-password" />
          <StrengthBar pw={form.password} />
        </Field>
        <Captcha onToken={setCaptcha} resetKey={tries} />
        <Checkbox checked={agree} onChange={setAgree} label={<>
          I agree to the <Link to="/terms" target="_blank" className="underline underline-offset-2">Terms</Link> and have read the <Link to="/privacy" target="_blank" className="underline underline-offset-2">Privacy policy</Link>.
        </>} />
        <Button type="submit" busy={busy} className="h-11 w-full">Create account</Button>
      </form>
    </Shell>
  );
}

function CodeInput({ value, onChange, onComplete }) {
  const refs = useRef([]);
  const digits = value.padEnd(6, " ").split("").slice(0, 6);
  const setAt = (i, ch) => {
    const arr = value.padEnd(6, " ").split("");
    arr[i] = ch;
    const next = arr.join("").replace(/\s+$/, "");
    onChange(next);
    if (next.replace(/\s/g, "").length === 6) onComplete?.(next);
  };
  return (
    <div className="flex justify-between gap-2" onPaste={(e) => {
      const t = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6);
      if (t) {
        e.preventDefault();
        onChange(t);
        refs.current[Math.min(t.length, 5)]?.focus();
        if (t.length === 6) onComplete?.(t);
      }
    }}>
      {digits.map((d, i) => (
        <motion.input
          key={i}
          ref={(el) => (refs.current[i] = el)}
          animate={d.trim() ? { scale: [1, 1.08, 1] } : { scale: 1 }}
          transition={{ duration: 0.25 }}
          className={`input h-14 w-full max-w-14 text-center font-display text-2xl font-bold ${d.trim() ? "ring-brand/40" : ""}`}
          inputMode="numeric"
          autoComplete={i === 0 ? "one-time-code" : "off"}
          value={d.trim()}
          aria-label={`Digit ${i + 1}`}
          autoFocus={i === 0}
          onChange={(e) => {
            const typed = e.target.value.replace(/\D/g, "");
            if (typed.length > 2) {
              // Autofill / multi-char insert: spread the digits from this box onward.
              const next = (value.slice(0, i) + typed).slice(0, 6);
              onChange(next);
              refs.current[Math.min(next.length, 5)]?.focus();
              if (next.length === 6) onComplete?.(next);
              return;
            }
            const ch = typed.slice(-1);
            if (!ch) return;
            setAt(i, ch);
            refs.current[i + 1]?.focus();
          }}
          onKeyDown={(e) => {
            if (e.key === "Backspace") {
              e.preventDefault();
              setAt(i, " ");
              if (!d.trim()) refs.current[i - 1]?.focus();
            }
          }}
        />
      ))}
    </div>
  );
}

function useCooldown(initial = 60) {
  const [left, setLeft] = useState(initial);
  useEffect(() => {
    if (left <= 0) return;
    const t = setTimeout(() => setLeft((l) => l - 1), 1000);
    return () => clearTimeout(t);
  }, [left]);
  return [left, setLeft];
}

export function VerifyPage() {
  const [params] = useSearchParams();
  const email = params.get("email") || "";
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [left, setLeft] = useCooldown(60);
  const { setUser } = useAuth();
  const navigate = useNavigate();

  const verify = async (c = code) => {
    if (c.replace(/\s/g, "").length !== 6) return;
    setBusy(true);
    setError("");
    try {
      const d = await post("/api/auth/verify-email", { email, code: c });
      setUser(d.user);
      // A new account starts with its idea (/start); an account that is already set up goes to the app.
      navigate(d.user?.industry ? "/app" : "/start", { replace: true });
    } catch (err) {
      setError(err.message);
      setCode("");
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    try {
      const d = await post("/api/auth/resend-code", { email });
      devNotice(d.dev_code);
      toast.success("A new code is on its way.");
      setLeft(60);
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <Shell title="Check your inbox" subtitle={<>We sent a 6-digit code to <b className="text-ink">{email}</b>. It expires in 10 minutes.</>}>
      <div className="mb-6 grid place-items-center">
        <div className="grid size-14 place-items-center rounded-2xl bg-success-soft text-success">
          <MailCheck className="size-7" />
        </div>
      </div>
      {error && <Notice tone="danger">{error}</Notice>}
      <CodeInput value={code} onChange={setCode} onComplete={verify} />
      <Button className="mt-6 h-11 w-full" busy={busy} onClick={() => verify()}>Verify email</Button>
      <p className="mt-5 text-center text-sm text-muted">
        Didn't get it? Check spam, or{" "}
        {left > 0 ? <span className="text-muted">resend in {left}s</span> : (
          <button className="font-semibold text-brand hover:underline" onClick={resend}>resend code</button>
        )}
      </p>
    </Shell>
  );
}

export function ForgotPage() {
  const [step, setStep] = useState("email");
  const [email, setEmail] = useState("");
  const [captcha, setCaptcha] = useState("");
  const [tries, setTries] = useState(0);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { setUser } = useAuth();
  const navigate = useNavigate();

  const request = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const d = await post("/api/auth/forgot-password", { email, captcha });
      devNotice(d.dev_code);
      setStep("reset");
    } catch (err) {
      setError(err.message);
      setCaptcha("");
      setTries((n) => n + 1);
    } finally {
      setBusy(false);
    }
  };

  const reset = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const d = await post("/api/auth/reset-password", { email, code, password });
      setUser(d.user);
      toast.success("Password updated.");
      navigate("/app", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell
      title={step === "email" ? "Reset your password" : "Enter code & new password"}
      subtitle={step === "email" ? "We'll email you a reset code." : <>If an account exists for <b className="text-ink">{email}</b>, a code is on its way.</>}
      footer={<Link to="/login" className="font-semibold text-brand hover:underline">Back to sign in</Link>}
    >
      {error && <Notice tone="danger">{error}</Notice>}
      {step === "email" ? (
        <form onSubmit={request} className="space-y-4">
          <Field label="Email">
            <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
          </Field>
          <Captcha onToken={setCaptcha} resetKey={tries} />
          <Button type="submit" busy={busy} className="h-11 w-full">Send reset code</Button>
        </form>
      ) : (
        <form onSubmit={reset} className="space-y-5">
          <CodeInput value={code} onChange={setCode} />
          <Field label="New password">
            <PasswordInput value={password} onChange={setPassword} autoComplete="new-password" />
            <StrengthBar pw={password} />
          </Field>
          <Button type="submit" busy={busy} className="h-11 w-full">Update password</Button>
          <p className="flex items-center gap-1.5 text-xs text-muted"><Info className="size-3.5" /> This signs you out on other devices.</p>
        </form>
      )}
    </Shell>
  );
}
