import io
import tempfile
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from PIL import Image
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, close_old_connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.accounts.roles import assign_role
from apps.catalog.models import Service
from apps.bookings.models import Booking, TechnicianAssignment, CompletionTechnician, BookingAttachment
from apps.bookings.services import create_booking, transition_booking, WorkflowError
from apps.bookings.assignment_services import add_assignment

ROOT = '/api/v1/'

def fixtures():
    users = []
    for i, role in enumerate(['Customer','Manager','Technician','Technician','Technician','Support']):
        user=User.objects.create_user(f'+1202555013{i}',first_name=f'Test {i}')
        assign_role(user,role); users.append(user)
    service=Service.objects.create(name='Test service',slug='test-service',short_description='Short',description='Description',is_published=True)
    return users, service

def create(service, customer=None, images=()):
    return create_booking(customer=customer, service_id=service.pk, images=images,
        customer_name='Customer', contact_phone='+12025550139', address='Test address',
        description='Leaking pipe', contact_email='private@example.com')

def client(user=None):
    c=APIClient(enforce_csrf_checks=True)
    if user is not None: c.force_login(user)
    token=c.get(ROOT+'auth/csrf/').json()['csrf_token']
    c.credentials(HTTP_X_CSRFTOKEN=token)
    return c

class AssignmentTests(TestCase):
    def setUp(self):
        cache.clear()
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        override=override_settings(MEDIA_ROOT=tmp.name); override.enable(); self.addCleanup(override.disable)
        self.users,self.service=fixtures()
        self.owner,self.manager,self.a,self.b,self.c,self.support=self.users
        self.booking=create(self.service,self.owner)
        self.guest=create(self.service)
        self.manager_client=client(self.manager)
        self.base=ROOT+f'staff/bookings/{self.booking.pk}/assignments/'
    def add(self,tech,expected=201,booking=None):
        path=ROOT+f'staff/bookings/{(booking or self.booking).pk}/assignments/'
        r=self.manager_client.post(path,{'technician_id':tech.pk},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def remove(self,row,expected=200,reason='Removed'):
        r=self.manager_client.post(self.base+f'{row["id"]}/unassign/',{'reason':reason},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def transition(self,target,expected=200):
        r=self.manager_client.post(ROOT+f'staff/bookings/{self.booking.pk}/transition/',{'status':target},format='json')
        self.assertEqual(r.status_code,expected,r.content)
    def detail(self,user,b=None):
        return client(user).get(ROOT+f'technician/bookings/{(b or self.booking).pk}/')
    def test_multiple_technicians_and_guest(self):
        one=self.add(self.a); two=self.add(self.b); self.add(self.a,booking=self.guest)
        self.assertNotEqual(one['id'],two['id'])
        self.assertEqual(self.booking.assignments.filter(unassigned_at__isnull=True).count(),2)
        self.assertEqual(client(self.a).get(ROOT+'technician/bookings/').json()['count'],2)
        self.assertEqual(client(self.b).get(ROOT+'technician/bookings/').json()['count'],1)
        self.assertEqual(self.detail(self.b,self.guest).status_code,404)
    def test_duplicate_active_and_database_constraint(self):
        self.add(self.a);self.add(self.a,409)
        with self.assertRaises(IntegrityError),transaction.atomic():
            TechnicianAssignment.objects.create(booking=self.booking,technician=self.a,assigned_by=self.manager)
        self.assertEqual(self.booking.assignments.count(),1)
    def test_remove_and_reassign_history(self):
        old=self.add(self.a); r=self.remove(old)
        self.assertFalse(r['is_active']);self.assertEqual(r['unassigned_by_id'],self.manager.pk)
        self.assertEqual(r['end_reason'],'Removed')
        self.assertEqual(self.detail(self.a).status_code,404)
        self.remove(old,404)
        new=self.add(self.a)
        self.assertNotEqual(old['id'],new['id'])
        self.assertEqual(self.booking.assignments.count(),2)
        self.assertEqual(self.detail(self.a).status_code,200)
    def test_atomic_replace_and_duplicate_rejection(self):
        old=self.add(self.a); self.add(self.b)
        url=self.base+f'{old["id"]}/replace/'
        r=self.manager_client.post(url,{'technician_id':self.b.pk},format='json');self.assertEqual(r.status_code,409)
        self.assertTrue(self.booking.assignments.get(pk=old['id']).unassigned_at is None)
        r=self.manager_client.post(url,{'technician_id':self.c.pk,'reason':'New team'},format='json');self.assertEqual(r.status_code,200,r.content)
        self.assertEqual(r.json()['technician_id'],self.c.pk)
        self.assertEqual(self.detail(self.a).status_code,404);self.assertEqual(self.detail(self.c).status_code,200)
        self.assertEqual(self.booking.assignments.get(pk=old['id']).end_reason,'New team')
    def test_assignment_belongs_to_booking(self):
        r=self.add(self.a,booking=self.guest)
        self.remove(r,404)
        url=self.base+f'{r["id"]}/replace/'
        self.assertEqual(self.manager_client.post(url,{'technician_id':self.b.pk},format='json').status_code,404)
        self.assertTrue(self.guest.assignments.get(pk=r['id']).unassigned_at is None)
    def test_directory_and_invalid_target(self):
        self.b.is_active=False; self.b.save(update_fields=['is_active'])
        result=self.manager_client.get(ROOT+'staff/technicians/').json()
        self.assertEqual({t['id'] for t in result['results']},{self.a.pk,self.c.pk})
        self.assertEqual(self.manager_client.get(ROOT+'staff/technicians/?search=Test%202').json()['count'],1)
        for user in [self.owner,self.manager,self.support,self.b]:self.add(user,409)
        self.assertFalse(self.booking.assignments.exists())
    def test_permission_boundaries(self):
        row=self.add(self.a)
        for user in [None,self.owner,self.a,self.support]:
            c=client(user)
            self.assertEqual(c.get(ROOT+'staff/technicians/').status_code,403)
            self.assertEqual(c.get(self.base).status_code,403)
            self.assertEqual(c.post(self.base,{'technician_id':self.b.pk},format='json').status_code,403)
            self.assertEqual(c.post(self.base+f'{row["id"]}/unassign/',{},format='json').status_code,403)
            self.assertEqual(c.post(self.base+f'{row["id"]}/replace/',{'technician_id':self.b.pk},format='json').status_code,403)
        for user in [None,self.owner,self.manager,self.support]:
            self.assertEqual(client(user).get(ROOT+'technician/bookings/').status_code,403)
        c=client(self.a)
        self.assertEqual(c.get(ROOT+'staff/bookings/').status_code,403)
        self.assertEqual(c.post(ROOT+f'staff/bookings/{self.booking.pk}/transition/',{'status':'processing'},format='json').status_code,403)
        self.assertEqual(c.patch(ROOT+f'technician/bookings/{self.booking.pk}/',{'status':'finished'},format='json').status_code,405)
    def test_csrf_required(self):
        c=APIClient(enforce_csrf_checks=True);c.force_login(self.manager)
        self.assertEqual(c.post(self.base,{'technician_id':self.a.pk},format='json').status_code,403)
    def test_customer_team_names_only(self):
        self.add(self.a);self.add(self.b)
        result=client(self.owner).get(ROOT+f'bookings/{self.booking.pk}/').json()['technicians']
        self.assertEqual({t['id'] for t in result},{self.a.pk,self.b.pk})
        self.assertTrue(all(set(t)=={'id','name'} for t in result))
        self.assertNotIn('contact_email',self.detail(self.a).json())
    def test_snapshot_and_terminal_rules(self):
        old=self.add(self.a);self.add(self.b);self.remove(old);self.add(self.c)
        self.transition('processing');self.transition('finished')
        self.assertEqual(set(self.booking.completion_technicians.values_list('technician_id',flat=True)),{self.b.pk,self.c.pk})
        self.add(self.a,409)
        row=self.booking.assignments.get(technician=self.b,unassigned_at__isnull=True)
        self.remove({'id':row.pk})
        self.assertEqual(self.detail(self.b).status_code,404)
        self.assertEqual(set(self.booking.completion_technicians.values_list('technician_id',flat=True)),{self.b.pk,self.c.pk})
        data=client(self.owner).get(ROOT+f'bookings/{self.booking.pk}/').json()
        self.assertEqual({t['id'] for t in data['technicians']},{self.b.pk,self.c.pk})
        self.transition('processing',409)
    def test_cancel_ends_current_assignments(self):
        self.add(self.a);self.add(self.b)
        r=client(self.owner).post(ROOT+f'bookings/{self.booking.pk}/cancel/',{},format='json')
        self.assertEqual(r.status_code,200,r.content)
        self.assertFalse(self.booking.assignments.filter(unassigned_at__isnull=True).exists())
        self.assertEqual(self.booking.assignments.filter(unassigned_by=self.owner).count(),2)
        self.assertFalse(self.booking.completion_technicians.exists())
        self.assertEqual(self.detail(self.a).status_code,404)
        self.add(self.c,409)
    def test_attachment_authorization_after_removal(self):
        b=io.BytesIO();Image.new('RGB',(8,8)).save(b,format='PNG')
        uploaded=SimpleUploadedFile('photo.png',b.getvalue(),content_type='image/png')
        from apps.catalog.media import clean_image
        booking=create(self.service,self.owner,[clean_image(uploaded)])
        path=ROOT+f'bookings/attachments/{booking.attachments.get().pk}/'
        self.assertEqual(client(self.a).get(path).status_code,404)
        row=self.add(self.a,booking=booking)
        r=client(self.a).get(path);self.assertEqual(r.status_code,200)
        # Exhaust the stream so Django test client performs its guarded cleanup.
        self.assertTrue(b"".join(r.streaming_content).startswith(b"\xff\xd8"))
        r=self.manager_client.post(ROOT+f'staff/bookings/{booking.pk}/assignments/{row["id"]}/unassign/',{},format='json')
        self.assertEqual(r.status_code,200)
        self.assertEqual(client(self.a).get(path).status_code,404)
    def test_outbox_transaction_rollback(self):
        with patch('apps.bookings.assignment_services.record_event',side_effect=RuntimeError('failure')):
            with self.assertRaises(RuntimeError):add_assignment(self.booking.pk,self.manager,self.a.pk)
        self.assertFalse(self.booking.assignments.exists())
        self.assertEqual(self.booking.events.count(),1)
    def test_completion_rollback(self):
        self.add(self.a); transition_booking(self.booking.pk,self.manager,'processing',manager=True)
        with patch('apps.bookings.services.record_event',side_effect=RuntimeError('failure')):
            with self.assertRaises(RuntimeError):transition_booking(self.booking.pk,self.manager,'finished',manager=True)
        self.booking.refresh_from_db();self.assertEqual(self.booking.status,'processing')
        self.assertFalse(self.booking.completion_technicians.exists())
    def test_events_and_manager_history(self):
        one=self.add(self.a); self.remove(one)
        history=self.manager_client.get(self.base).json()
        self.assertEqual(len(history['assignments']),1)
        self.assertEqual(history['assignments'][0]['assigned_by_id'],self.manager.pk)
        self.assertEqual(set(self.booking.events.values_list('kind',flat=True)),{'booking.created','booking.technician_assigned','booking.technician_unassigned'})

class ConcurrentAssignmentTests(TransactionTestCase):
    def setUp(self):
        self.users,self.service=fixtures()
        self.manager=self.users[1]; self.a=self.users[2]
        self.booking=create(self.service,self.users[0])
    def test_concurrent_duplicate(self):
        barrier=Barrier(2)
        def worker():
            close_old_connections()
            try:
                actor=User.objects.get(pk=self.manager.pk)
                barrier.wait(timeout=10)
                try: add_assignment(self.booking.pk,actor,self.a.pk);return 'created'
                except WorkflowError:return 'conflict'
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as ex:
            results=list(ex.map(lambda _:worker(),range(2)))
        self.assertCountEqual(results,['created','conflict'])
        self.assertEqual(self.booking.assignments.count(),1)
    def test_concurrent_completion_and_assignment(self):
        transition_booking(self.booking.pk,self.manager,'processing',manager=True)
        barrier=Barrier(2)
        def worker(kind):
            close_old_connections()
            try:
                actor=User.objects.get(pk=self.manager.pk)
                barrier.wait(timeout=10)
                if kind=='finish':
                    transition_booking(self.booking.pk,actor,'finished',manager=True);return 'finished'
                try:add_assignment(self.booking.pk,actor,self.a.pk);return 'assigned'
                except WorkflowError:return 'conflict'
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as ex:
            results=list(ex.map(worker,['finish','assign']))
        self.booking.refresh_from_db();self.assertEqual(self.booking.status,'finished')
        expected={self.a.pk} if 'assigned' in results else set()
        self.assertEqual(set(self.booking.completion_technicians.values_list('technician_id',flat=True)),expected)
