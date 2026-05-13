const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000/api";

const ACCESS_KEY = "accessToken";
const REFRESH_KEY = "refreshToken";

export function getAccessToken() {
  return localStorage.getItem(ACCESS_KEY) || "";
}

export function clearTokens() {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

function saveTokens(tokens = {}) {
  if (tokens.access) localStorage.setItem(ACCESS_KEY, tokens.access);
  if (tokens.refresh) localStorage.setItem(REFRESH_KEY, tokens.refresh);
}

async function readResponse(response) {
  const text = await response.text();
  const data = text ? tryJson(text) : null;

  if (!response.ok) {
    const message =
      typeof data === "string"
        ? data
        : data?.detail || data?.error || JSON.stringify(data) || "Ошибка запроса";
    throw new Error(message);
  }

  return data;
}

function tryJson(text) {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

async function refreshAccessToken() {
  const refresh = localStorage.getItem(REFRESH_KEY);
  if (!refresh) throw new Error("Refresh token отсутствует");

  const response = await fetch(`${API_BASE_URL}/token/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
  });

  const data = await readResponse(response);
  saveTokens({ access: data.access });
  return data.access;
}

async function request(path, options = {}, retry = true) {
  const headers = new Headers(options.headers || {});
  const access = getAccessToken();

  if (access) headers.set("Authorization", `Bearer ${access}`);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });

  if (response.status === 401 && retry && localStorage.getItem(REFRESH_KEY)) {
    await refreshAccessToken();
    return request(path, options, false);
  }

  return readResponse(response);
}

const json = (body) => JSON.stringify(body);

export const authApi = {
  getAccessToken,
  clearTokens,
  async register(payload) {
    return request("/auth/register/", { method: "POST", body: json(payload) });
  },
  async login(payload) {
    const tokens = await request("/token/", { method: "POST", body: json(payload) });
    saveTokens(tokens);
    return tokens;
  },
};

export const vkApi = {
  tokenStatus: () => request("/vk/token/"),
  saveToken: (token) => request("/vk/token/", { method: "PUT", body: json({ token }) }),
  communities: () => request("/vk/communities/"),
  addCommunity: (payload) => request("/vk/communities/", { method: "POST", body: json(payload) }),
  patchCommunity: (id, payload) => request(`/vk/communities/${id}/`, { method: "PATCH", body: json(payload) }),
  deleteCommunity: (id) => request(`/vk/communities/${id}/`, { method: "DELETE" }),
};

export const pipelineApi = {
  startRun: () => request("/pipeline/runs/start/", { method: "POST" }),
  runs: () => request("/pipeline/runs/"),
};

export const postsApi = {
  posts(ownerId = "") {
    const query = ownerId ? `?owner_id=${encodeURIComponent(ownerId)}` : "";
    return request(`/posts/${query}`);
  },
};
