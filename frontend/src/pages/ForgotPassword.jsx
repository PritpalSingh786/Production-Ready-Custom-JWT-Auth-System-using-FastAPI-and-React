import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, UserRound } from "lucide-react";
import AuthLayout from "../components/AuthLayout";
import { authAPI } from "../features/auth/authAPI";

export default function ForgotPassword() {
  const [userId, setUserId] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await authAPI.forgotPassword(userId);
      setMessage(data.message || "If your account exists, a reset link has been sent.");
      setUserId("");
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        "Could not process your request. Please try again."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="Enter your username and we’ll send a reset link if the account exists."
      footer={<Link to="/login"><ArrowLeft size={13} /> Back to sign in</Link>}
    >
      {error && <div className="error-alert">{error}</div>}
      {message && <div className="success-alert">{message}</div>}
      <form className="auth-form" onSubmit={submit}>
        <label htmlFor="userId">Username</label>
        <div className="input-wrap">
          <UserRound size={17} />
          <input
            id="userId"
            value={userId}
            onChange={(event) => setUserId(event.target.value)}
            placeholder="Your username"
            autoComplete="username"
            required
          />
        </div>
        <button className="primary-btn" disabled={busy || !!message}>
          {busy ? "Sending…" : "Send reset link"} <span>→</span>
        </button>
      </form>
    </AuthLayout>
  );
}
