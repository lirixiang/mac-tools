import { useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError } from "../api";

interface Props {
  onSuccess: () => void;
}

export default function Login({ onSuccess }: Props) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!password || loading) return;
    setLoading(true);
    setError("");
    try {
      await api.login(password);
      onSuccess();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={(e) => void submit(e)}>
        <h1>💕 土味情话</h1>
        <p className="login-hint">请输入访问密码</p>
        <input
          type="password"
          autoFocus
          value={password}
          placeholder="密码"
          onChange={(e) => setPassword(e.target.value)}
        />
        <button className="primary" type="submit" disabled={loading}>
          {loading ? "登录中…" : "进入"}
        </button>
        {error ? <div className="login-error">{error}</div> : null}
      </form>
    </div>
  );
}
