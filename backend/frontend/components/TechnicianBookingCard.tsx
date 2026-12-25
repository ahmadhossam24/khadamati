import type {TechnicianBooking} from "../lib/api";
export default function TechnicianBookingCard({booking:b}:{booking:TechnicianBooking}){
 return <section className="booking-card"><div className="booking-head"><h3>{b.service_name}</h3><span className={`status ${b.status}`}>{b.status_label}</span></div><small className="reference">{b.reference}</small><p><strong>Customer:</strong> {b.customer_name} · {b.contact_phone}</p><p><strong>Address:</strong> {b.address}</p><p className="preline">{b.description}</p><p><strong>Appointment:</strong> {b.scheduled_at?new Date(b.scheduled_at).toLocaleString():"Not scheduled"}</p>{b.attachments.map(a=><p key={a.id}><a href={a.url}>Download problem photo {a.id}</a></p>)}</section>
}
