export interface Profile {
  id: number;
  phone_number: string;
  first_name: string;
  last_name: string;
  email: string;
  default_address: string;
  phone_verified_at: string | null;
  roles: string[];
  permissions: string[];
}
export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}
const base = "/api/v1/auth/";
export async function api<T>(path: string, method = "GET", body?: object, csrf?: string): Promise<T> {
  const headers: Record<string,string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (csrf) headers["X-CSRFToken"] = csrf;
  const response = await fetch(base + path, {
    method, headers, credentials: "same-origin", cache: "no-store",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail :
      data ? Object.values(data).flat().filter(x => typeof x === "string").join(" ") : "";
    throw new ApiError(response.status, detail || `Request failed (${response.status}).`);
  }
  return data as T;
}
export const csrfToken = () => api<{csrf_token:string}>("csrf/");
