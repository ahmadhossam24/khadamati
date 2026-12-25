import io
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from PIL import Image
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError,close_old_connections,transaction
from django.test import TestCase,TransactionTestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.accounts.roles import assign_role
from apps.bookings.tests.test_assignments import fixtures,client,ROOT
from apps.catalog.models import Service
from apps.notifications.models import Notification
from apps.notifications.services import process_batch
from apps.opportunities.models import Advertisement,AdvertisementRequest,TechnicianApplication,OpportunityEvent
from apps.opportunities.services import activate_due,save_ad,set_ad_status

def photo():
    b=io.BytesIO();Image.new('RGB',(10,10)).save(b,format='PNG')
    return SimpleUploadedFile('reference.png',b.getvalue(),content_type='image/png')

def pdf():
    # Minimal PDF fixture (header/trailer); validation is bounded signature, not a PDF sanitizer.
    return SimpleUploadedFile('candidate.pdf',b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n',content_type='application/pdf')

class OpportunityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.users,self.service=fixtures()
        self.owner,self.manager,self.tech,self.b,self.c,self.support=self.users
        self.other=User.objects.create_user('+12025550149');assign_role(self.other,'Customer')
        self.inactive=User.objects.create_user('+12025550144');assign_role(self.inactive,'Customer')
        self.inactive.is_active=False;self.inactive.save(update_fields=['is_active'])
        self.mc=client(self.manager);self.oc=client(self.owner);self.guest=client()
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        override=override_settings(MEDIA_ROOT=self.tmp.name);override.enable();self.addCleanup(override.disable)
    def request(self,actor=None,expected=201,**data):
        r=(actor or self.guest).post(ROOT+'advertisement-requests/',{'name':'Advertiser','phone':'+12025550196','description':'Campaign idea',**data},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def application(self,actor=None,expected=201,**data):
        r=(actor or self.guest).post(ROOT+'applications/',{'name':'Candidate','phone':'+12025550196','application_type':'work',**data},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def ad(self,expected=201,**data):
        r=self.mc.post(ROOT+'staff/advertisements/',{'title':'Campaign','description':'Public description',**data},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def publish(self,row,status='published',expected=200):
        r=self.mc.post(ROOT+f'staff/advertisements/{row["id"]}/status/',{'status':status},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def decision(self,path,pk,state,expected=200):
        r=self.mc.post(ROOT+f'staff/{path}/{pk}/decision/',{'status':state,'decision_note':'Staff decision'},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def test_guest_and_registered_ad_request_and_staff_privacy(self):
        a=self.request();b=self.request(self.oc,business_name='Business')
        self.assertEqual(set(a),{'reference','status'})
        self.assertIsNone(AdvertisementRequest.objects.get(reference=a['reference']).applicant_id)
        self.assertEqual(AdvertisementRequest.objects.get(reference=b['reference']).applicant_id,self.owner.pk)
        for path in ('staff/advertisement-requests/','staff/applications/','staff/advertisements/'):
            for c in [self.guest,self.oc,client(self.tech),client(self.support)]:
                self.assertEqual(c.get(ROOT+path).status_code,403)
        self.assertEqual(self.guest.get(ROOT+'advertisement-requests/').status_code,405)
        self.assertEqual(self.mc.get(ROOT+'staff/advertisement-requests/?status=pending&search=Business').json()['count'],1)
    def test_request_approval_is_separate_from_publication(self):
        a=self.request();r=AdvertisementRequest.objects.get(reference=a['reference'])
        self.ad(expected=400,request_id=r.pk)
        self.decision('advertisement-requests',r.pk,'approved')
        self.assertEqual(self.guest.get(ROOT+'advertisements/').json()['count'],0)
        row=self.ad(request_id=r.pk)
        self.assertEqual(row['status'],'draft');self.assertEqual(row['request_reference'],r.reference)
        self.ad(expected=409,request_id=r.pk)
        self.decision('advertisement-requests',r.pk,'rejected',409)
        self.assertEqual(self.guest.get(ROOT+'advertisements/').json()['count'],0)
        self.publish(row)
        self.assertEqual(self.guest.get(ROOT+'advertisements/').json()['count'],1)
    def test_rejected_request_cannot_link(self):
        a=self.request();r=AdvertisementRequest.objects.get(reference=a['reference'])
        self.decision('advertisement-requests',r.pk,'rejected')
        self.ad(expected=400,request_id=r.pk)
    def test_request_image_private_and_bad_file_rejected(self):
        bad=self.guest.post(ROOT+'advertisement-requests/',{'name':'Advertiser','phone':'+12025550196','description':'x','image':SimpleUploadedFile('bad.png',b'x')},format='multipart')
        self.assertEqual(bad.status_code,400)
        r=self.guest.post(ROOT+'advertisement-requests/',{'name':'Advertiser','phone':'+12025550196','description':'x','image':photo()},format='multipart')
        self.assertEqual(r.status_code,201,r.content)
        a=AdvertisementRequest.objects.get(reference=r.json()['reference'])
        path=ROOT+f'staff/advertisement-requests/{a.pk}/image/'
        self.assertEqual(self.guest.get(path).status_code,403)
        self.assertEqual(self.oc.get(path).status_code,403)
        response=self.mc.get(path)
        self.assertEqual(response.status_code,200)
        self.assertTrue(b''.join(response.streaming_content).startswith(b'\xff\xd8'))
        self.assertIn('attachment',response['Content-Disposition'])
    def test_application_website_service_other_and_registered(self):
        a=self.application(service_id=self.service.pk)
        b=self.application(self.oc,other_field='Carpentry',application_type='train',notes='Beginner')
        ar=TechnicianApplication.objects.get(reference=a['reference']);br=TechnicianApplication.objects.get(reference=b['reference'])
        self.assertEqual(ar.field_name,self.service.name);self.assertIsNone(ar.applicant_id)
        self.assertEqual(br.field_name,'Carpentry');self.assertEqual(br.applicant_id,self.owner.pk)
        self.assertEqual(self.mc.get(ROOT+'staff/applications/?application_type=train&search=Carpentry').json()['count'],1)
        self.service.name='Renamed';self.service.save()
        ar.refresh_from_db();self.assertNotEqual(ar.field_name,self.service.name)
    def test_application_validation(self):
        self.application(expected=400)
        self.application(expected=400,other_field='Carpentry',service_id=self.service.pk)
        self.application(expected=400,other_field='Carpentry',application_type='invalid')
        self.application(expected=400,other_field='Carpentry',phone='123')
        self.application(expected=400,other_field='Carpentry',status='accepted')
        self.service.is_published=False;self.service.save()
        self.application(expected=400,service_id=self.service.pk)
        self.application(expected=400,service_id=9999)
        self.assertEqual(TechnicianApplication.objects.count(),0)
    def test_application_cv_optional_private_and_pdf_only(self):
        r=self.guest.post(ROOT+'applications/',{'name':'Candidate','phone':'+12025550196','application_type':'train','other_field':'Carpentry','cv':pdf()},format='multipart')
        self.assertEqual(r.status_code,201,r.content)
        app=TechnicianApplication.objects.get(reference=r.json()['reference'])
        url=ROOT+f'staff/applications/{app.pk}/cv/'
        self.assertEqual(self.oc.get(url).status_code,403)
        self.assertEqual(self.guest.get(url).status_code,403)
        self.assertEqual(client(self.tech).get(url).status_code,403)
        response=self.mc.get(url)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response['Content-Type'],'application/pdf')
        self.assertIn('attachment',response['Content-Disposition'])
        self.assertTrue(b''.join(response.streaming_content).startswith(b'%PDF-'))
        self.assertIn('no-store',response['Cache-Control'])
        r=self.guest.post(ROOT+'applications/',{'name':'Candidate','phone':'+12025550196','application_type':'work','other_field':'Carpentry','cv':SimpleUploadedFile('fake.pdf',b'<html>test</html>')},format='multipart')
        self.assertEqual(r.status_code,400)
        no_cv=self.application(service_id=self.service.pk)
        other=TechnicianApplication.objects.get(reference=no_cv['reference'])
        self.assertEqual(self.mc.get(ROOT+f'staff/applications/{other.pk}/cv/').status_code,404)
    def test_application_staff_decision_no_role_grant(self):
        a=self.application(self.oc,service_id=self.service.pk);r=TechnicianApplication.objects.get(reference=a['reference'])
        self.assertEqual(self.oc.post(ROOT+f'staff/applications/{r.pk}/decision/',{'status':'accepted'},format='json').status_code,403)
        self.decision('applications',r.pk,'reviewed')
        accepted=self.decision('applications',r.pk,'accepted')
        self.assertEqual(accepted['status'],'accepted');self.assertEqual(accepted['reviewed_by_id'],self.manager.pk)
        self.decision('applications',r.pk,'pending',409)
        self.owner.refresh_from_db();self.assertFalse(self.owner.is_staff)
    def test_csrf_for_guests(self):
        c=APIClient(enforce_csrf_checks=True)
        self.assertEqual(c.post(ROOT+'applications/',{'name':'Candidate','phone':'+12025550196','application_type':'train','other_field':'Other'},format='json').status_code,403)
        self.assertEqual(c.post(ROOT+'advertisement-requests/',{'name':'A','phone':'+12025550196','description':'x'},format='json').status_code,403)
    def test_invalid_schedule_url_status_and_permissions(self):
        now=timezone.now()
        self.ad(expected=400,starts_at=now.isoformat(),ends_at=(now-timedelta(days=1)).isoformat())
        self.ad(expected=400,destination_url='javascript:alert(1)')
        self.ad(expected=400,destination_url='ftp://example.com/a')
        self.ad(expected=400,status='published')
        r=self.ad(ends_at=(now-timedelta(days=1)).isoformat(),starts_at=(now-timedelta(days=2)).isoformat())
        self.publish(r,expected=409)
        self.assertEqual(self.oc.post(ROOT+'staff/advertisements/',{'title':'x','description':'x'},format='json').status_code,403)
    def test_public_ad_image_visibility_and_multipart_update(self):
        r=self.mc.post(ROOT+'staff/advertisements/',{'title':'Campaign','description':'text','image':photo(),'ends_at':''},format='multipart')
        self.assertEqual(r.status_code,201,r.content)
        row=r.json();pid=row['id'];path=ROOT+f'advertisements/{pid}/image/'
        self.assertEqual(self.guest.get(path).status_code,404)
        self.publish(row)
        res=self.guest.get(path);self.assertEqual(res.status_code,200)
        self.assertTrue(b''.join(res.streaming_content).startswith(b'\xff\xd8'))
        self.assertEqual(self.guest.get(ROOT+f'advertisements/{pid}/').json()['title'],'Campaign')
        res=self.mc.patch(ROOT+f'staff/advertisements/{pid}/',{'title':'Updated','ends_at':'','image':photo()},format='multipart')
        self.assertEqual(res.status_code,200,res.content)
        self.assertEqual(res.json()['title'],'Updated')
        self.publish(row,'inactive')
        self.assertEqual(self.guest.get(path).status_code,404)
        self.assertEqual(self.guest.get(ROOT+f'advertisements/{pid}/').status_code,404)
    def test_scheduled_first_availability_and_expiration(self):
        now=timezone.now()
        row=self.ad(starts_at=(now+timedelta(hours=1)).isoformat(),ends_at=(now+timedelta(hours=2)).isoformat())
        self.publish(row)
        self.assertEqual(self.guest.get(ROOT+'advertisements/').json()['count'],0)
        self.assertEqual(process_batch(),(0,0))
        self.assertEqual(OpportunityEvent.objects.count(),0)
        Advertisement.objects.filter(pk=row['id']).update(starts_at=now-timedelta(seconds=1))
        self.assertEqual(process_batch(),(1,0))
        self.assertEqual(Notification.objects.filter(kind='advertisement.available').count(),2)
        self.assertEqual(self.guest.get(ROOT+'advertisements/').json()['count'],1)
        self.assertEqual(process_batch(),(0,0))
        self.publish(row,'inactive');self.publish(row)
        self.assertEqual(process_batch(),(0,0))
        self.assertEqual(OpportunityEvent.objects.filter(kind='advertisement.available').count(),1)
        Advertisement.objects.filter(pk=row['id']).update(ends_at=now)
        self.assertEqual(self.guest.get(ROOT+'advertisements/').json()['count'],0)
        self.assertIsNone(self.oc.get(ROOT+'notifications/').json()['results'][0]['target_url'])
    def test_notification_recipient_matrix_and_links(self):
        r=self.request();a=self.application(service_id=self.service.pk)
        draft=self.ad()
        self.assertEqual(process_batch(),(2,0))
        self.assertEqual(Notification.objects.filter(recipient=self.manager).count(),2)
        self.assertEqual(Notification.objects.filter(recipient=self.owner).count(),0)
        self.assertEqual(Notification.objects.filter(recipient=self.tech).count(),0)
        paths=[x['target_url'] for x in self.mc.get(ROOT+'notifications/').json()['results']]
        self.assertTrue(any('staff_application' in p for p in paths))
        self.assertTrue(any('staff_ad_request' in p for p in paths))
        self.publish(draft)
        self.assertEqual(process_batch(),(1,0))
        event=OpportunityEvent.objects.get(kind='advertisement.available')
        self.assertEqual(set(Notification.objects.filter(event_id=event.pk).values_list('recipient_id',flat=True)),{self.owner.pk,self.other.pk})
        results=self.oc.get(ROOT+'notifications/').json()['results']
        self.assertEqual(results[0]['target_url'],f'/notifications/target/public_advertisement/{draft["id"]}/')
        OpportunityEvent.objects.filter(pk=event.pk).update(processed_at=None)
        process_batch()
        self.assertEqual(Notification.objects.filter(event_id=event.pk).count(),2)
    def test_withdrawn_before_worker_does_not_send_stale_ad(self):
        row=self.ad();self.publish(row);self.publish(row,'inactive')
        self.assertEqual(process_batch(),(1,0))
        self.assertEqual(Notification.objects.count(),0)
    def test_submission_rollback(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                self.request();self.application(service_id=self.service.pk)
                raise RuntimeError('rollback')
        self.assertEqual(OpportunityEvent.objects.count(),0)
        self.assertEqual(AdvertisementRequest.objects.count(),0)
        self.assertEqual(TechnicianApplication.objects.count(),0)
    def test_cannot_relink_campaign_and_unknown_fields(self):
        r=self.request();a=AdvertisementRequest.objects.get(reference=r['reference'])
        self.decision('advertisement-requests',a.pk,'approved')
        row=self.ad(request_id=a.pk)
        res=self.mc.patch(ROOT+f'staff/advertisements/{row["id"]}/',{'request_id':None},format='json')
        self.assertEqual(res.status_code,400)
        self.request(expected=400,status='approved')
        self.assertEqual(self.guest.get(ROOT+'applications/').status_code,405)
    def test_database_schedule_and_application_constraints(self):
        row=self.ad()
        with self.assertRaises(IntegrityError),transaction.atomic():
            Advertisement.objects.filter(pk=row['id']).update(ends_at=timezone.now()-timedelta(days=1))
        a=self.application(service_id=self.service.pk)
        with self.assertRaises(IntegrityError),transaction.atomic():
            TechnicianApplication.objects.filter(reference=a['reference']).update(other_field='Other')

class ConcurrentPublicationTests(TransactionTestCase):
    def test_scheduler_workers_create_one_availability_event(self):
        users,service=fixtures()
        ad=save_ad(title='Future',description='Campaign',starts_at=timezone.now()+timedelta(hours=1))
        set_ad_status(ad.pk,'published')
        Advertisement.objects.filter(pk=ad.pk).update(starts_at=timezone.now()-timedelta(seconds=1))
        barrier=Barrier(2)
        def run():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return activate_due()
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool: result=list(pool.map(lambda _:run(),range(2)))
        self.assertEqual(sum(result),1)
        self.assertEqual(OpportunityEvent.objects.filter(advertisement=ad).count(),1)
