const API_BASE_URL = (
    window.WINGMATE_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export async function apiRequest(path, options = {}) {
    const token = sessionStorage.getItem("wingmate_access_token");

    const headers = {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
    };

    const response = await fetch(`${API_BASE_URL}${path}`, {
        ...options,
        headers,
    });

    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json")
        ? await response.json()
        : null;

    if (!response.ok) {
        const message = data?.detail || `Request failed (${response.status})`;
        throw new Error(
            typeof message === "string" ? message : "The request could not be completed."
        );
    }

    return data;
}

export async function login(username, password) {
    const result = await apiRequest("/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
    });

    if (!result?.access_token) {
        throw new Error("The server did not return an access token.");
    }

    sessionStorage.setItem("wingmate_access_token", result.access_token);
    return result;
}

export function logout() {
    sessionStorage.removeItem("wingmate_access_token");
}
