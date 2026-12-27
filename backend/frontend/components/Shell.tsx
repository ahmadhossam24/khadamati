import NotificationNav from "./NotificationNav";
import Link from "next/link";
import type {ReactNode} from "react";
export default function Shell({children}:{children:ReactNode}){return <div className="site"><div className="topbar">FIXPRO · Reliable maintenance services</div><nav className="site-nav"><Link className="brand" href="/">FIX<span>PRO</span></Link><div><Link href="/">Services</Link><Link href="/dashboard/">My bookings</Link><Link href="/complaints/">Complaints</Link><Link href="/support/">Support</Link><Link href="/technician/">Technician</Link><Link href="/staff/">Staff</Link><NotificationNav/><Link href="/account/">My account</Link></div></nav><main className="site-main">{children}</main><footer>FIXPRO · Services and bookings</footer></div>}
