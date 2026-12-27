const PRODUCTION_API_URL = "https://shoescout.onrender.com";

export const API_BASE_URL =
  import.meta.env.VITE_API_URL || (import.meta.env.PROD ? PRODUCTION_API_URL : "http://localhost:8000");

export class ApiError extends Error {
  /** @param {string} message @param {number} status */
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function parseError(res) {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return "Please check what you entered.";
  } catch {
    /* non-JSON error body */
  }
  if (res.status === 429) return "Too many requests. Give it a minute and try again.";
  return `Request failed (${res.status})`;
}

/**
 * Fetch JSON from the API; throws ApiError with a user-friendly message on non-2xx.
 * @param {string} path  e.g. "/shoes?page=1"
 * @param {RequestInit} [options]
 * @returns {Promise<any>}
 */
export async function apiFetch(path, options = {}) {
  let res;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, options);
  } catch {
    throw new ApiError("Can't reach the server. It may be waking up; try again in a few seconds.", 0);
  }
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return res.json();
}

/** @param {string} path @param {object} body */
export function apiPost(path, body) {
  return apiFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** @param {unknown} error @returns {string} */
export function errorMessage(error) {
  return error instanceof Error ? error.message : "Something went wrong.";
}
