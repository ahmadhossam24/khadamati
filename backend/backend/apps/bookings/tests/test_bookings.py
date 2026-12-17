import io
import tempfile
from datetime import timedelta
from unittest.mock import patch
from PIL import Image
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.accounts.roles import assign_role
from apps.catalog.models import Service
from apps.bookings.models import Booking, BookingEvent, BookingStatusHistory, BookingAttachment
from apps.bookings.services import create_booking

ROOT='/api/v1/'

def photo():
    buffer=io.BytesIO(); Image.new('RGB',(16,16),'blue').save(buffer,format='PNG')
    return SimpleUploadedFile('problem.png',buffer.getvalue(),content_type='image/png')

class BookingTests(TestCase):
    def setUp(self):
        cache.clear()
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        override=override_settings(MEDIA_ROOT=tmp.name); override.enable(); self.addCleanup(override.disable)
        self.service=Service.objects.create(name='Plumbing',slug='plumbing',short_description='Repairs',description='Repair pipes',is_published=True)
        self.hidden=Service.objects.create(name='Hidden',slug='hidden',short_description='Draft',description='Draft')
        self.users={}
        for i,role in enumerate(['Customer','Customer','Manager','Technician','Support']):
            user=User.objects.create_user(f'+1202555012{i}'); assign_role(user,role); self.users[i]=user
        self.data=dict(service_id=self.service.pk,customer_name='Test Customer',contact_phone='+12025550129',address='Example address',description='Leaking pipe')
    def client_for(self,i=None):
        c=APIClient(enforce_csrf_checks=True)
        if i is not None: c.force_login(self.users[i])
        token=c.get(ROOT+'auth/csrf/').json()['csrf_token']
        c.credentials(HTTP_X_CSRFTOKEN=token)
        return c
    def create(self,i=None,**overrides):
        return self.client_for(i).post(ROOT+'bookings/',self.data|overrides,format='json')
    def booking(self,i=0):
        r=self.create(i); self.assertEqual(r.status_code,201,r.content); return Booking.objects.latest('id')
    def test_public_services_only(self):
        c=self.client_for(); self.assertEqual(c.get(ROOT+'services/').json()['count'],1)
        self.assertEqual(c.get(ROOT+'services/hidden/').status_code,404)
        self.assertEqual(c.get(ROOT+'services/plumbing/').status_code,200)
    def test_guest_creation_private_confirmation(self):
        r=self.create(); self.assertEqual(r.status_code,201,r.content)
        self.assertEqual(set(r.json()),{'reference','status','status_label'})
        b=Booking.objects.get(); self.assertIsNone(b.customer_id); self.assertEqual(b.status,'under_review')
        self.assertEqual(b.history.count(),1); self.assertEqual(b.events.get().kind,'booking.created')
        c=self.client_for(); self.assertEqual(c.get(ROOT+'bookings/').status_code,403)
        self.assertEqual(c.get(ROOT+f'bookings/{b.pk}/').status_code,403)
    def test_guest_csrf_required(self):
        self.assertEqual(APIClient(enforce_csrf_checks=True).post(ROOT+'bookings/',self.data,format='json').status_code,403)
    def test_required_validation(self):
        for key in ('customer_name','contact_phone','address','description','service_id'):
            with self.subTest(key=key):
                d=self.data.copy(); del d[key]; self.assertEqual(self.client_for().post(ROOT+'bookings/',d,format='json').status_code,400)
        self.assertEqual(self.create(contact_phone='123').status_code,400)
        self.assertFalse(Booking.objects.exists())
    def test_hidden_and_missing_service(self):
        self.assertEqual(self.create(service_id=self.hidden.pk).status_code,400)
        self.assertEqual(self.create(service_id=999999).status_code,400)
    def test_internal_fields_rejected(self):
        self.assertEqual(self.create(0,customer_id=self.users[1].pk).status_code,400)
        self.assertEqual(self.create(status='finished').status_code,400)
    def test_customer_ownership_and_guest_not_claimed(self):
        b=self.booking(); self.create(contact_phone=self.users[0].phone_number)
        c=self.client_for(0); other=self.client_for(1)
        self.assertEqual(c.get(ROOT+'bookings/').json()['count'],1)
        self.assertEqual(other.get(ROOT+'bookings/').json()['count'],0)
        for suffix in ('','history/'):
            self.assertEqual(other.get(ROOT+f'bookings/{b.pk}/'+suffix).status_code,404)
        self.assertEqual(other.post(ROOT+f'bookings/{b.pk}/cancel/',{},format='json').status_code,404)
    def test_cancel_only_under_review(self):
        b=self.booking(); c=self.client_for(0)
        self.assertEqual(c.post(ROOT+f'bookings/{b.pk}/cancel/',{},format='json').status_code,200)
        b.refresh_from_db(); self.assertEqual(b.status,'canceled'); self.assertIsNotNone(b.canceled_at)
        self.assertEqual(c.post(ROOT+f'bookings/{b.pk}/cancel/',{},format='json').status_code,409)
        self.assertEqual(b.history.count(),2); self.assertEqual(b.events.count(),2)
    def test_manager_transitions(self):
        b=self.booking(); c=self.client_for(2); url=ROOT+f'staff/bookings/{b.pk}/transition/'
        self.assertEqual(c.post(url,{'status':'finished'},format='json').status_code,409)
        self.assertEqual(c.post(url,{'status':'processing'},format='json').status_code,200)
        self.assertEqual(self.client_for(0).post(ROOT+f'bookings/{b.pk}/cancel/',{},format='json').status_code,409)
        self.assertEqual(c.post(url,{'status':'finished'},format='json').status_code,200)
        self.assertEqual(c.post(url,{'status':'processing'},format='json').status_code,409)
        b.refresh_from_db(); self.assertIsNotNone(b.completed_at); self.assertEqual(b.events.count(),3)
        self.assertEqual(list(b.history.values_list('new_status',flat=True)),['under_review','processing','finished'])
    def test_roles(self):
        b=self.booking()
        for i in [0,1,3,4]:
            c=self.client_for(i); self.assertEqual(c.get(ROOT+'staff/bookings/').status_code,403)
            self.assertEqual(c.post(ROOT+f'staff/bookings/{b.pk}/transition/',{'status':'processing'},format='json').status_code,403)
            self.assertEqual(c.get(ROOT+'staff/services/').status_code,403)
        self.assertEqual(self.create(3).status_code,403)
    def test_staff_search_filters_pagination(self):
        self.booking(); self.create(customer_name='Guest Name'); c=self.client_for(2)
        self.assertEqual(c.get(ROOT+'staff/bookings/?guest=true').json()['count'],1)
        self.assertEqual(c.get(ROOT+'staff/bookings/?search=Guest').json()['count'],1)
        r=c.get(ROOT+'staff/bookings/?page_size=1').json(); self.assertEqual(r['count'],2); self.assertEqual(len(r['results']),1); self.assertTrue(r['next'])
    def test_schedule(self):
        b=self.booking(); c=self.client_for(2); url=ROOT+f'staff/bookings/{b.pk}/schedule/'
        self.assertEqual(c.post(url,{'scheduled_at':(timezone.now()-timedelta(days=1)).isoformat()},format='json').status_code,400)
        self.assertEqual(c.post(url,{'scheduled_at':(timezone.now()+timedelta(days=1)).isoformat()},format='json').status_code,200)
        b.refresh_from_db(); self.assertIsNotNone(b.scheduled_at)
    def test_private_upload(self):
        c=self.client_for(0); r=c.post(ROOT+'bookings/',self.data|{'images':[photo()]},format='multipart'); self.assertEqual(r.status_code,201,r.content)
        a=BookingAttachment.objects.get(); url=ROOT+f'bookings/attachments/{a.pk}/'
        self.assertTrue(a.image.storage.exists(a.image.name))
        for i in [0,2]:
            r=self.client_for(i).get(url); self.assertEqual(r.status_code,200)
            # Exhaust the stream so Django test client performs its guarded cleanup.
            self.assertTrue(b"".join(r.streaming_content).startswith(b"\xff\xd8"))
        self.assertEqual(self.client_for(1).get(url).status_code,404)
        self.assertEqual(self.client_for().get(url).status_code,403)
    def test_invalid_upload_rejected(self):
        bad=SimpleUploadedFile('bad.png',b'<html>bad</html>',content_type='image/png')
        r=self.client_for().post(ROOT+'bookings/',self.data|{'images':[bad]},format='multipart'); self.assertEqual(r.status_code,400,r.content); self.assertFalse(Booking.objects.exists())
    def test_service_manager(self):
        c=self.client_for(2); r=c.post(ROOT+'staff/services/',dict(name='New',slug='new',short_description='Short',description='Details',is_published=True),format='json'); self.assertEqual(r.status_code,201,r.content)
        self.assertEqual(c.patch(ROOT+f'staff/services/{r.json()["id"]}/',{'is_published':False},format='json').status_code,200)
        self.assertEqual(self.client_for().get(ROOT+'services/new/').status_code,404)
    def test_event_rollback(self):
        with patch('apps.bookings.services.record_event',side_effect=RuntimeError('fail')):
            with self.assertRaises(RuntimeError): create_booking(customer=None,images=[],**self.data)
        self.assertFalse(Booking.objects.exists()); self.assertFalse(BookingStatusHistory.objects.exists()); self.assertFalse(BookingEvent.objects.exists())
    def test_database_status_constraint(self):
        b=self.booking()
        with self.assertRaises(IntegrityError),transaction.atomic(): Booking.objects.filter(pk=b.pk).update(status='invalid')
