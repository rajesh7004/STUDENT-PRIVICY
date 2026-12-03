import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';

export const CREDENTIALS_VISIBLE_SECONDS = 10;

const CredentialsNotice = forwardRef(function CredentialsNotice(_, ref) {
  const [credentials, setCredentials] = useState(null);
  const [remaining, setRemaining] = useState(CREDENTIALS_VISIBLE_SECONDS);
  const [showPassword, setShowPassword] = useState(false);
  const timeoutRef = useRef(null);
  const intervalRef = useRef(null);

  function clearTimers() {
    clearTimeout(timeoutRef.current);
    clearInterval(intervalRef.current);
    timeoutRef.current = null;
    intervalRef.current = null;
  }

  function hide() {
    clearTimers();
    setCredentials(null);
    setRemaining(CREDENTIALS_VISIBLE_SECONDS);
    setShowPassword(false);
  }

  useImperativeHandle(ref, () => ({
    show(nextCredentials) {
      clearTimers();
      setCredentials(nextCredentials);
      setRemaining(CREDENTIALS_VISIBLE_SECONDS);
      setShowPassword(false);
      if (CREDENTIALS_VISIBLE_SECONDS > 0) {
        const startedAt = Date.now();
        intervalRef.current = setInterval(() => setRemaining(Math.max(0,
          Math.ceil((CREDENTIALS_VISIBLE_SECONDS * 1000 - (Date.now() - startedAt)) / 1000))), 250);
        timeoutRef.current = setTimeout(hide, CREDENTIALS_VISIBLE_SECONDS * 1000);
      }
    },
  }));

  useEffect(() => () => clearTimers(), []);

  async function copy(value) {
    try { await navigator.clipboard.writeText(value); } catch { /* Clipboard may be unavailable. */ }
  }

  if (!credentials) return null;
  return <section className="credentials-notice" aria-live="polite">
    <div className="section-head"><div><h3>{credentials.title || 'Account created'}</h3><p className="muted">Role: {credentials.role}
      {CREDENTIALS_VISIBLE_SECONDS > 0 && ` · Hiding in ${remaining}s`}</p></div>
      <button className="secondary-button" type="button" onClick={hide}>Done</button></div>
    {credentials.usn && <div className="credential-row"><span>USN</span><code>{credentials.usn}</code></div>}
    {credentials.department && <div className="credential-row"><span>Department</span><code>{credentials.department}</code></div>}
    <div className="credential-row"><span>Username</span><code>{credentials.username}</code>
      <button type="button" className="secondary-button" onClick={() => copy(credentials.username)}>Copy username</button></div>
    <div className="credential-row"><span>Password</span><input aria-label="Password" type={showPassword ? 'text' : 'password'} value={credentials.password} readOnly />
      <button type="button" className="secondary-button" onClick={() => setShowPassword((value) => !value)}>{showPassword ? 'Hide' : 'Show'}</button>
      <button type="button" className="secondary-button" onClick={() => copy(credentials.password)}>Copy password</button></div>
    <button type="button" className="secondary-button" onClick={() => copy(`Username: ${credentials.username}  Password: ${credentials.password}`)}>Copy both</button>
    <p className="muted">This password is shown only now and cannot be viewed again.</p>
  </section>;
});

export default CredentialsNotice;
