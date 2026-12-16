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

export async function businessApi<T>(path:string, method="GET", body?:object, csrf?:string):Promise<T> {
  const headers:Record<string,string> = {Accept:"application/json"};
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"]="application/json";
  if (csrf) headers["X-CSRFToken"]=csrf;
  const response=await fetch("/api/v1/"+path,{method,headers,credentials:"same-origin",cache:"no-store",body:body===undefined?undefined:isForm?body:JSON.stringify(body)});
  const data=await response.json().catch(()=>null);
  if (!response.ok) {
    const detail=typeof data?.detail==="string"?data.detail:data?Object.entries(data).map(([k,v])=>`${k}: ${Array.isArray(v)?v.join(", "):String(v)}`).join("; "):"";
    throw new ApiError(response.status,detail||`Request failed (${response.status}).`);
  }
  return data as T;
}
export interface PageData<T>{count:number;next:string|null;previous:string|null;results:T[]}
export interface Service {id:number;name:string;slug:string;short_description:string;description:string;icon_key:string;cover_url:string|null;display_order:number;is_published?:boolean}
export interface Booking {id:number;reference:string;service_id:number;service_name:string;customer_name:string;contact_phone:string;contact_email:string;address:string;description:string;status:string;status_label:string;preferred_date:string|null;scheduled_at:string|null;completed_at:string|null;created_at:string;is_guest:boolean;attachments:{id:number;url:string}[]}
export interface History {id:number;previous_status:string;new_status:string;reason:string;created_at:string}
export const statusLabels:Record<string,string>={under_review:"Under Review",processing:"Processing",finished:"Finished",canceled:"Canceled"};
export const errorMessage=(e:unknown)=>e instanceof Error?e.message:"Request failed.";
