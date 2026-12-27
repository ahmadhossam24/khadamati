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
export interface Booking {id:number;reference:string;service_id:number;service_name:string;customer_name:string;contact_phone:string;contact_email:string;address:string;description:string;status:string;status_label:string;preferred_date:string|null;scheduled_at:string|null;completed_at:string|null;created_at:string;is_guest:boolean;technicians:TechnicianSummary[];attachments:{id:number;url:string}[]}
export interface History {id:number;previous_status:string;new_status:string;reason:string;created_at:string}
export const statusLabels:Record<string,string>={under_review:"Under Review",processing:"Processing",finished:"Finished",canceled:"Canceled"};
export const errorMessage=(e:unknown)=>e instanceof Error?e.message:"Request failed.";

export interface TechnicianSummary {id:number;name:string}
export interface Technician extends TechnicianSummary {phone_number:string}
export interface TechnicianAssignment {id:number;booking_id:number;technician_id:number;technician_name:string;assigned_by_id:number;assigned_at:string;unassigned_by_id:number|null;unassigned_at:string|null;end_reason:string;is_active:boolean}
export interface CompletionTechnician {technician_id:number;technician_name:string;captured_at:string}
export interface AssignmentHistory {assignments:TechnicianAssignment[];completion_technicians:CompletionTechnician[]}
export interface TechnicianBooking {id:number;reference:string;service_name:string;customer_name:string;contact_phone:string;address:string;description:string;status:string;status_label:string;preferred_date:string|null;scheduled_at:string|null;completed_at:string|null;created_at:string;attachments:{id:number;url:string}[]}

export interface Review {id:number;booking_id:number;booking_reference:string;service_name:string;rating:number;comment:string;status:string;is_featured:boolean;version:number;created_at:string;updated_at:string;moderated_at:string|null}
export interface PublicReview {id:number;service_name:string;rating:number;comment:string;created_at:string}
export interface PublicReviewPage extends PageData<PublicReview> {summary:{review_count:number;average_rating:number|null}}
export interface TechnicianReportRow {technician_id:number;name:string;is_active:boolean;completed_count:number;review_count:number;average_rating:number|null}
export interface Complaint {id:number;reference:string;booking_id:number|null;booking_reference:string|null;service_id:number;service_name:string;description:string;status:string;status_label:string;created_at:string;updated_at:string;archived_at:string|null;customer_name?:string;contact_phone?:string}
export interface ComplaintDetail extends Complaint {attachments:{id:number;url:string}[];responses:{id:number;is_staff:boolean;text:string;created_at:string}[];history:{id:number;previous_status:string;new_status:string;created_at:string}[]}
export const reviewLabels:Record<string,string>={pending:"Pending moderation",published:"Published",hidden:"Hidden"};
export const complaintLabels:Record<string,string>={under_review:"Under Review",in_progress:"In Progress",resolved:"Resolved"};

export interface NotificationItem {id:number;kind:string;title:string;message:string;occurred_at:string;created_at:string;read_at:string|null;target_url:string|null}
export interface NotificationPage extends PageData<NotificationItem>{unread_count:number}
export const notificationChanged=()=>window.dispatchEvent(new Event("fixpro-notifications-changed"));

export interface Advertisement {id:number;title:string;description:string;image_url:string|null;destination_url:string;starts_at:string;ends_at:string|null}
export interface StaffAdvertisement extends Advertisement {status:string;request_id:number|null;request_reference:string|null;is_available:boolean;first_available_at:string|null;created_at:string;updated_at:string}
export interface AdRequest {id:number;reference:string;applicant_id:number|null;name:string;phone:string;email:string;business_name:string;description:string;image_url:string|null;status:string;decision_note:string;reviewed_at:string|null;reviewed_by_id:number|null;created_at:string;advertisement_id:number|null}
export interface TechnicianApplication {id:number;reference:string;applicant_id:number|null;name:string;phone:string;cv_url:string|null;application_type:"work"|"train";service_id:number|null;other_field:string;field_name:string;notes:string;status:string;decision_note:string;reviewed_at:string|null;reviewed_by_id:number|null;created_at:string}

export interface SupportBooking {id:number;reference:string;service_name:string;status:string;status_label:string}
export interface SupportBookingDetail extends SupportBooking {description:string;preferred_date:string|null;scheduled_at:string|null;created_at:string;customer_name:string;contact_phone:string;address:string}
export interface SupportConversation {id:number;status:"open"|"pending"|"closed";status_label:string;created_at:string;updated_at:string;closed_at:string|null;last_message_sequence:number;unread_count:number;read_through:number;assigned:boolean;customer_name?:string;customer_phone?:string;assigned_to_id?:number|null;assigned_name?:string|null}
export interface SupportDetail extends SupportConversation {bookings:SupportBooking[];opposite_read_through:number}
export interface SupportMessage {id:number;sequence:number;sender_side:"staff"|"customer";is_mine:boolean;text:string;created_at:string;seen:boolean|null}
export interface SupportMessages {results:SupportMessage[];has_more:boolean}
export const supportStaff=(p:Profile)=>p.permissions.some(x=>x==="accounts.access_support_portal"||x==="accounts.access_manager_portal");
export const supportManager=(p:Profile)=>p.permissions.includes("accounts.access_manager_portal");
export const supportCustomer=(p:Profile)=>!supportStaff(p)&&p.permissions.includes("accounts.access_customer_portal");
