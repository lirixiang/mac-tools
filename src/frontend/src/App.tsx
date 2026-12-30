import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import CategoryChips from "./components/CategoryChips";
import Login from "./components/Login";
import ResultList, { type View } from "./components/ResultList";
import SearchBar from "./components/SearchBar";
import Toast from "./components/Toast";

export default function App() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [query, setQuery] = useState("");
  const [categories, setCategories] = useState<string[]>([]);
  const [activeChip, setActiveChip] = useState("");
  const [status, setStatus] = useState("");
  const [view, setView] = useState<View | null>(null);
  const [toast, setToast] = useState("");

  const seqRef = useRef(0);
  const timerRef = useRef<number | undefined>(undefined);
  const toastTimerRef = useRef<number | undefined>(undefined);

  function showToast(msg: string) {
    setToast(msg);
    window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToast(""), 1200);
  }

  function copyText(text: string) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
    } finally {
      document.body.removeChild(ta);
    }
    return Promise.resolve();
  }

  function handleCopy(text: string) {
    copyText(text).then(() => showToast("已复制"));
  }

  /** 会话失效时退回登录页，返回 true 表示已处理。 */
  function handleUnauthorized(err: unknown): boolean {
    if (err instanceof ApiError && err.status === 401) {
      seqRef.current++;
      setAuthed(false);
      return true;
    }
    return false;
  }

  async function search(q: string) {
    const seq = ++seqRef.current;
    if (!q.trim()) {
      setView(null);
      setStatus("");
      return;
    }
    setStatus("搜索中…");
    try {
      const data = await api.search(q);
      if (seq !== seqRef.current) return;
      setStatus("");
      setView({ kind: "search", data, q });
    } catch (e) {
      if (seq !== seqRef.current) return;
      if (handleUnauthorized(e)) return;
      setStatus("请求失败：" + String(e instanceof Error ? e.message : e));
    }
  }

  async function randomList() {
    const seq = ++seqRef.current;
    setActiveChip("");
    setStatus("正在抽取…");
    try {
      const data = await api.rand(20);
      if (seq !== seqRef.current) return;
      setStatus("");
      setView({ kind: "random", nothings: data.nothings });
    } catch (e) {
      if (seq !== seqRef.current) return;
      if (handleUnauthorized(e)) return;
      setStatus("请求失败：" + String(e instanceof Error ? e.message : e));
    }
  }

  async function loadCategory(name: string) {
    const seq = ++seqRef.current;
    setActiveChip(name);
    setStatus("加载中…");
    try {
      const data = await api.talk(name);
      if (seq !== seqRef.current) return;
      setStatus("");
      setView({ kind: "category", talk: data.talk, total: data.total });
    } catch (e) {
      if (seq !== seqRef.current) return;
      if (handleUnauthorized(e)) return;
      setStatus("请求失败：" + String(e instanceof Error ? e.message : e));
    }
  }

  async function loadMenu() {
    try {
      const data = await api.menu();
      setCategories(data.categories);
    } catch {
      /* 分类加载失败不影响搜索 */
    }
  }

  function startSession() {
    setQuery("");
    setActiveChip("");
    setStatus("");
    setView(null);
    void loadMenu();
    void randomList();
  }

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      /* 退出失败也回到登录页 */
    }
    seqRef.current++;
    setAuthed(false);
    setCategories([]);
    setQuery("");
    setView(null);
    setStatus("");
  }

  function handleQueryChange(value: string) {
    setQuery(value);
    if (activeChip) setActiveChip("");
    window.clearTimeout(timerRef.current);
    if (!value.trim()) {
      seqRef.current++;
      setView(null);
      setStatus("");
      return;
    }
    timerRef.current = window.setTimeout(() => {
      void search(value);
    }, 250);
  }

  function handleSearchNow() {
    window.clearTimeout(timerRef.current);
    void search(query);
  }

  useEffect(() => {
    let cancelled = false;
    api
      .session()
      .then(({ authenticated }) => {
        if (cancelled) return;
        setAuthed(authenticated);
        if (authenticated) startSession();
      })
      .catch(() => {
        if (!cancelled) setAuthed(false);
      });
    return () => {
      cancelled = true;
      window.clearTimeout(timerRef.current);
      window.clearTimeout(toastTimerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (authed === null) {
    return (
      <div className="login-wrap">
        <div className="loading">加载中…</div>
      </div>
    );
  }

  if (!authed) {
    return (
      <Login
        onSuccess={() => {
          setAuthed(true);
          startSession();
        }}
      />
    );
  }

  return (
    <div className="wrap">
      <header>
        <h1>💕 土味情话</h1>
        <button className="logout" title="退出登录" onClick={() => void handleLogout()}>
          退出
        </button>
      </header>
      <SearchBar
        value={query}
        onChange={handleQueryChange}
        onSearchNow={handleSearchNow}
        onRandom={() => void randomList()}
      />
      <CategoryChips categories={categories} active={activeChip} onSelect={(name) => void loadCategory(name)} />
      <div id="status" className="loading">
        {status}
      </div>
      <ResultList view={view} onCopy={handleCopy} />
      <Toast message={toast} />
    </div>
  );
}
