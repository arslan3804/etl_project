import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { authApi, pipelineApi, postsApi, vkApi } from "./api";
import "./styles.css";

const AIRFLOW_URL = import.meta.env.VITE_AIRFLOW_URL || "http://localhost:8080";

const formatDate = (value) => (value ? new Date(value).toLocaleString("ru-RU") : "—");
const formatUnix = (value) => (value ? new Date(Number(value) * 1000).toLocaleString("ru-RU") : "—");
const errorText = (error) => error?.message || "Неизвестная ошибка";
const statusClass = (status) => ({ success: "ok", failed: "bad", running: "warn" }[status] || "muted");

function Alert({ type = "muted", children }) {
  return children ? <div className={`alert ${type}`}>{children}</div> : null;
}

function Button({ variant = "secondary", children, ...props }) {
  return <button className={`btn ${variant}`} {...props}>{children}</button>;
}

function AuthPage({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ username: "user1", email: "user1@example.com", password: "password123" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const change = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");

    try {
      if (mode === "register") await authApi.register(form);
      await authApi.login({ username: form.username, password: form.password });
      onLogin();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-card">
        <h1>VK ETL Dashboard</h1>
        <p>Личный кабинет для управления загрузкой постов VK в корпоративное хранилище.</p>

        <div className="tabs">
          <button className={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>Вход</button>
          <button className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>Регистрация</button>
        </div>

        <form className="form" onSubmit={submit}>
          <label>Логин<input value={form.username} onChange={change("username")} required /></label>
          {mode === "register" && <label>Email<input type="email" value={form.email} onChange={change("email")} required /></label>}
          <label>Пароль<input type="password" value={form.password} onChange={change("password")} required minLength={8} /></label>
          <Alert type="bad">{error}</Alert>
          <Button variant="primary" disabled={busy}>{busy ? "Подождите..." : mode === "login" ? "Войти" : "Зарегистрироваться"}</Button>
        </form>
      </section>
    </main>
  );
}

function Header({ onLogout }) {
  return (
    <header className="header">
      <div>
        <h1>VK ETL Dashboard</h1>
        <p>Django · Airflow · Kafka · Spark · PostgreSQL</p>
      </div>
      <nav>
        <a className="btn secondary" href={AIRFLOW_URL} target="_blank" rel="noreferrer">Airflow</a>
        <Button onClick={onLogout}>Выйти</Button>
      </nav>
    </header>
  );
}

function Stat({ label, value, hint }) {
  return <article className="stat"><span>{label}</span><strong>{value}</strong>{hint && <small>{hint}</small>}</article>;
}

function TokenCard({ status, refresh }) {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setError("");

    try {
      await vkApi.saveToken(token.trim());
      setToken("");
      setMessage("VK-токен сохранён.");
      await refresh();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>VK-токен</h2>
      <p>Токен хранится в backend в зашифрованном виде и не возвращается обратно в интерфейс.</p>
      <div className={`badge ${status?.has_token ? "ok" : "bad"}`}>
        {status?.has_token ? `Сохранён · ${formatDate(status.updated_at)}` : "Не сохранён"}
      </div>
      <form className="row-form" onSubmit={save}>
        <input type="password" placeholder="Вставьте VK-токен" value={token} onChange={(e) => setToken(e.target.value)} required />
        <Button variant="primary" disabled={busy}>{busy ? "Сохраняю..." : "Сохранить"}</Button>
      </form>
      <Alert type="ok">{message}</Alert>
      <Alert type="bad">{error}</Alert>
    </section>
  );
}

function CommunitiesCard({ items, refresh }) {
  const [form, setForm] = useState({ owner_id: "", name: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function add(event) {
    event.preventDefault();
    setBusy(true);
    setError("");

    try {
      await vkApi.addCommunity({ owner_id: Number(form.owner_id), name: form.name, is_active: true });
      setForm({ owner_id: "", name: "" });
      await refresh();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggle(item) {
    await vkApi.patchCommunity(item.id, { is_active: !item.is_active });
    await refresh();
  }

  async function remove(item) {
    if (!confirm(`Удалить сообщество ${item.owner_id}?`)) return;
    await vkApi.deleteCommunity(item.id);
    await refresh();
  }

  return (
    <section className="card">
      <h2>Сообщества VK</h2>
      <p>Для сообществ owner_id обычно отрицательный: например, -298765432.</p>
      <form className="row-form community-form" onSubmit={add}>
        <input placeholder="owner_id" value={form.owner_id} onChange={(e) => setForm({ ...form, owner_id: e.target.value })} required />
        <input placeholder="Название" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <Button variant="primary" disabled={busy}>Добавить</Button>
      </form>
      <Alert type="bad">{error}</Alert>
      <div className="table-wrap">
        <table>
          <thead><tr><th>owner_id</th><th>Название</th><th>Активно</th><th></th></tr></thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                <td>{item.owner_id}</td>
                <td>{item.name || "—"}</td>
                <td><Button variant={item.is_active ? "ok" : "secondary"} onClick={() => toggle(item)}>{item.is_active ? "Да" : "Нет"}</Button></td>
                <td className="right"><Button variant="danger" onClick={() => remove(item)}>Удалить</Button></td>
              </tr>
            ))}
            {!items.length && <tr><td colSpan="4" className="empty">Сообщества ещё не добавлены.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function RunsCard({ runs, refresh }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function start() {
    setBusy(true);
    setError("");

    try {
      await pipelineApi.startRun();
      await refresh();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>ETL-запуски</h2>
          <p>Ручной запуск создаёт DAG Run в Airflow. Если DAG paused, запуск будет ждать unpause.</p>
        </div>
        <div className="actions">
          <Button onClick={refresh}>Обновить</Button>
          <Button variant="primary" onClick={start} disabled={busy}>{busy ? "Запускаю..." : "Запустить"}</Button>
        </div>
      </div>
      <Alert type="bad">{error}</Alert>
      <div className="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Тип</th><th>Статус</th><th>Постов</th><th>Создан</th><th>Завершён</th><th>Ошибка</th></tr></thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id}>
                <td>{run.id}</td>
                <td>{run.run_type}</td>
                <td><span className={`status ${statusClass(run.status)}`}>{run.status}</span></td>
                <td>{run.total_posts}</td>
                <td>{formatDate(run.created_at)}</td>
                <td>{formatDate(run.finished_at)}</td>
                <td className="error-cell">{run.error_message || "—"}</td>
              </tr>
            ))}
            {!runs.length && <tr><td colSpan="7" className="empty">Запусков пока нет.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function PostsCard({ posts, communities, ownerFilter, setOwnerFilter, refresh }) {
  const [expanded, setExpanded] = useState(null);

  return (
    <section className="card posts-section">
      <div className="card-head">
        <div>
          <h2>Посты в хранилище</h2>
        </div>
        <div className="actions">
          <select value={ownerFilter} onChange={(e) => setOwnerFilter(e.target.value)}>
            <option value="">Все сообщества</option>
            {communities.map((item) => <option key={item.id} value={item.owner_id}>{item.owner_id} {item.name ? `· ${item.name}` : ""}</option>)}
          </select>
          <Button onClick={refresh}>Обновить</Button>
        </div>
      </div>

      <div className="posts-list">
        {posts.map((post) => (
          <article className="post-card" key={post.id}>
            <div className="post-head">
              <div className="post-title">
                <strong>{post.owner_id} / post {post.post_id}</strong>
                <span>{formatUnix(post.published_at)}</span>
              </div>
              <Button onClick={() => setExpanded(expanded === post.id ? null : post.id)}>raw_json</Button>
            </div>

            <p className="post-text">{post.text || "Без текста"}</p>
            <div className="metrics">
              <span>❤ {post.likes_count}</span>
              <span>💬 {post.comments_count}</span>
              <span>↗ {post.reposts_count}</span>
              <span>👁 {post.views_count}</span>
              <span>run #{post.etl_run_id || "—"}</span>
            </div>

            {expanded === post.id && <pre>{JSON.stringify(post.raw_json, null, 2)}</pre>}
          </article>
        ))}
        {!posts.length && <div className="empty-card">Посты ещё не загружены.</div>}
      </div>
    </section>
  );
}

function Dashboard({ onLogout }) {
  const [tokenStatus, setTokenStatus] = useState(null);
  const [communities, setCommunities] = useState([]);
  const [runs, setRuns] = useState([]);
  const [posts, setPosts] = useState([]);
  const [ownerFilter, setOwnerFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const activeCommunities = useMemo(() => communities.filter((item) => item.is_active).length, [communities]);
  const latestRun = runs[0];

  async function loadDashboard() {
    setError("");
    try {
      const [token, communityList, runList] = await Promise.all([
        vkApi.tokenStatus(),
        vkApi.communities(),
        pipelineApi.runs(),
      ]);
      setTokenStatus(token);
      setCommunities(communityList || []);
      setRuns(runList || []);
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function loadPosts(filter = ownerFilter) {
    try {
      setPosts((await postsApi.posts(filter)) || []);
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function refreshAll() {
    setLoading(true);
    await loadDashboard();
    await loadPosts();
    setLoading(false);
  }

  useEffect(() => { refreshAll(); }, []);
  useEffect(() => { loadPosts(ownerFilter); }, [ownerFilter]);

  function logout() {
    authApi.clearTokens();
    onLogout();
  }

  return (
    <div className="app">
      <Header onLogout={logout} />
      <main className="content">
        <section className="hero card">
          <div>
            <h1>Управление ETL-конвейером</h1>
            <p>Для использования ETL-конвейера нужно:</p>
            <ol>
              <li>Сохранить VK-токен</li>
              <li>Добавить сообщество</li>
              <li>Запустить загрузку</li>
            </ol>
          </div>
          <Button onClick={refreshAll}>Обновить всё</Button>
        </section>

        <Alert type="bad">{error}</Alert>
        <Alert>{loading ? "Загрузка данных..." : ""}</Alert>

        <section className="stats">
          <Stat label="VK-токен" value={tokenStatus?.has_token ? "Сохранён" : "Нет"} />
          <Stat label="Активные сообщества" value={activeCommunities} hint={`Всего: ${communities.length}`} />
          <Stat label="Последний запуск" value={latestRun?.status || "—"} hint={latestRun ? `${latestRun.run_type}, #${latestRun.id}` : "Запусков нет"} />
          <Stat label="Посты" value={posts.length} />
        </section>

        <div className="row-cards">
          <TokenCard status={tokenStatus} refresh={loadDashboard} />
          <CommunitiesCard items={communities} refresh={loadDashboard} />
        </div>

        <RunsCard runs={runs} refresh={loadDashboard} />
        <PostsCard posts={posts} communities={communities} ownerFilter={ownerFilter} setOwnerFilter={setOwnerFilter} refresh={() => loadPosts(ownerFilter)} />
      </main>
    </div>
  );
}

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(Boolean(authApi.getAccessToken()));
  return isAuthenticated ? <Dashboard onLogout={() => setIsAuthenticated(false)} /> : <AuthPage onLogin={() => setIsAuthenticated(true)} />;
}

createRoot(document.getElementById("root")).render(<App />);
