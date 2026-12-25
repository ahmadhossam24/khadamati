from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import IntegrityError, close_old_connections, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.accounts.roles import assign_role
from apps.bookings.tests.test_assignments import fixtures,create,client,ROOT
from apps.bookings.models import BookingEvent
from apps.bookings.services import transition_booking
from apps.bookings.assignment_services import add_assignment,remove_assignment,replace_assignment
from apps.feedback.models import ComplaintEvent
from apps.feedback.services import create_complaint,reply,change_status
from apps.notifications.models import Notification
from apps.notifications.services import process_batch,process_event,deliver

BASE=ROOT+'notifications/'

class NotificationTests(TestCase):
    def setUp(self):
        self.users,self.service=fixtures()
        self.owner,self.manager,self.a,self.b,self.c,self.support=self.users
        self.other=User.objects.create_user('+12025550149');assign_role(self.other,'Customer')
        self.admin=User.objects.create_superuser('+12025550148')
        self.inactive=User.objects.create_user('+12025550147');assign_role(self.inactive,'Manager')
        self.inactive.is_active=False;self.inactive.save(update_fields=['is_active'])
    def notices(self,user):
        return Notification.objects.filter(recipient=user)
    def complaint(self,booking=None):
        return create_complaint(self.owner,'Private complaint',[],booking_id=booking.pk if booking else None,service_id=self.service.pk)
    def test_booking_created_guest_and_registered_manager_admin_only(self):
        a=create(self.service,self.owner);b=create(self.service)
        self.assertEqual(Notification.objects.count(),0)
        self.assertEqual(process_batch(),(2,0))
        for u in [self.manager,self.admin]:
            self.assertEqual(self.notices(u).count(),2)
            self.assertEqual(set(self.notices(u).values_list('target_id',flat=True)),{a.pk,b.pk})
            self.assertEqual(set(self.notices(u).values_list('kind',flat=True)),{'booking.created'})
        for u in [self.owner,self.other,self.a,self.support,self.inactive]:
            self.assertEqual(self.notices(u).count(),0)
        self.assertEqual(BookingEvent.objects.filter(processed_at__isnull=False).count(),2)
    def test_direct_permission_and_multiple_grants_deduplicated(self):
        perm=Permission.objects.get(codename='access_manager_portal',content_type__app_label='accounts')
        self.manager.user_permissions.add(perm)
        direct=User.objects.create_user('+12025550146'); direct.user_permissions.add(perm)
        create(self.service,self.owner);process_batch()
        self.assertEqual(self.notices(self.manager).count(),1)
        self.assertEqual(self.notices(direct).count(),1)
    def test_status_events_use_event_snapshot_not_latest_status(self):
        b=create(self.service,self.owner)
        transition_booking(b.pk,self.manager,'processing',manager=True)
        transition_booking(b.pk,self.manager,'finished',manager=True)
        process_batch()
        rows=self.notices(self.owner).order_by('occurred_at','id')
        self.assertEqual(list(rows.values_list('message',flat=True)),['Your booking changed to Processing.','Your booking changed to Finished.'])
        self.assertEqual(self.notices(self.other).count(),0)
        self.assertEqual(self.notices(self.manager).count(),1)
        guest=create(self.service)
        transition_booking(guest.pk,self.manager,'processing',manager=True)
        process_batch()
        self.assertEqual(self.notices(self.owner).count(),2)
    def test_assignment_replacement_and_removed_target_revocation(self):
        b=create(self.service,self.owner)
        row=add_assignment(b.pk,self.manager,self.a.pk);process_batch()
        n=client(self.a).get(BASE).json()['results'][0]
        self.assertEqual(n['target_url'],f'/notifications/target/technician_booking/{b.pk}/')
        replacement=replace_assignment(b.pk,row.pk,self.manager,self.b.pk,'replace')
        process_batch()
        self.assertEqual(set(self.notices(self.a).values_list('kind',flat=True)),{'booking.technician_assigned','booking.technician_unassigned'})
        results=client(self.a).get(BASE).json()['results']
        self.assertTrue(all(x['target_url'] is None for x in results))
        self.assertEqual(client(self.a).get(ROOT+f'technician/bookings/{b.pk}/').status_code,404)
        self.assertEqual(self.notices(self.b).count(),1)
        self.assertIsNotNone(client(self.b).get(BASE).json()['results'][0]['target_url'])
        remove_assignment(b.pk,replacement.pk,self.manager,'done')
        process_batch()
        self.assertEqual(self.notices(self.b).count(),2)
    def test_complaint_recipients_service_only_follow_up_and_status(self):
        c=self.complaint()
        reply(c.pk,self.owner,False,'private customer response')
        reply(c.pk,self.manager,True,'private staff response')
        change_status(c.pk,self.manager,'in_progress')
        change_status(c.pk,self.manager,'resolved')
        process_batch()
        self.assertEqual(set(self.notices(self.manager).values_list('kind',flat=True)),{'complaint.created','complaint.replied'})
        self.assertEqual(self.notices(self.admin).count(),2)
        self.assertEqual(self.notices(self.owner).count(),3)
        self.assertEqual(self.notices(self.other).count(),0)
        self.assertEqual(self.notices(self.support).count(),0)
        self.assertEqual(client(self.owner).get(BASE).json()['results'][0]['target_url'],f'/notifications/target/customer_complaint/{c.pk}/')
        for n in Notification.objects.all():
            self.assertNotIn('private',n.message)
    def test_inactive_and_changed_role_customer_not_targeted(self):
        b=create(self.service,self.owner)
        transition_booking(b.pk,self.manager,'processing',manager=True)
        self.owner.is_active=False; self.owner.save(update_fields=['is_active'])
        process_batch()
        self.assertEqual(self.notices(self.owner).count(),0)
        self.owner.is_active=True;self.owner.save(update_fields=['is_active'])
        assign_role(self.owner,'Support')
        transition_booking(b.pk,self.manager,'finished',manager=True)
        process_batch()
        self.assertEqual(self.notices(self.owner).count(),0)
    def test_retry_replay_and_unique_constraint(self):
        b=create(self.service,self.owner)
        event=BookingEvent.objects.get(booking=b)
        self.assertTrue(process_event('booking',event.pk))
        self.assertFalse(process_event('booking',event.pk))
        self.assertEqual(Notification.objects.count(),2)
        BookingEvent.objects.filter(pk=event.pk).update(processed_at=None)
        self.assertTrue(process_event('booking',event.pk))
        self.assertEqual(Notification.objects.count(),2)
        n=self.notices(self.manager).get()
        with self.assertRaises(IntegrityError),transaction.atomic():
            Notification.objects.create(recipient=n.recipient,event_source=n.event_source,event_id=n.event_id,
                kind=n.kind,target_type=n.target_type,target_id=n.target_id,title=n.title,message=n.message,occurred_at=n.occurred_at)
    def test_failure_rolls_back_delivery_and_persists_retry(self):
        b=create(self.service,self.owner);later=create(self.service)
        event=BookingEvent.objects.get(booking=b)
        def partial(source,event_arg,*args):
            deliver(source,event_arg,*args)
            if event_arg.pk==event.pk: raise RuntimeError('simulated failure after insert')
        with patch('apps.notifications.services.deliver',side_effect=partial):
            self.assertEqual(process_batch(),(1,1))
        event.refresh_from_db()
        self.assertIsNone(event.processed_at)
        self.assertEqual(event.attempt_count,1)
        self.assertGreater(event.next_attempt_at,timezone.now())
        self.assertEqual(Notification.objects.filter(event_id=event.pk).count(),0)
        self.assertEqual(Notification.objects.filter(target_id=later.pk).count(),2)
        self.assertEqual(process_batch(),(0,0))
        BookingEvent.objects.filter(pk=event.pk).update(next_attempt_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(process_batch(),(1,0))
        event.refresh_from_db();self.assertIsNotNone(event.processed_at)
        self.assertIsNone(event.next_attempt_at)
        self.assertEqual(Notification.objects.filter(event_id=event.pk).count(),2)
    def test_domain_rollback_no_outbox_or_notification(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                create(self.service,self.owner)
                self.complaint()
                raise RuntimeError('abort')
        self.assertEqual(BookingEvent.objects.count(),0)
        self.assertEqual(ComplaintEvent.objects.count(),0)
        self.assertEqual(process_batch(),(0,0))
        self.assertEqual(Notification.objects.count(),0)
    def test_unknown_event_is_preserved_for_future_handler(self):
        b=create(self.service,self.owner)
        unknown=BookingEvent.objects.create(booking=b,kind='booking.future',payload={})
        self.assertEqual(process_batch(),(1,0))
        unknown.refresh_from_db();self.assertIsNone(unknown.processed_at)
    def test_inbox_order_pagination_unread_and_privacy(self):
        b=create(self.service,self.owner)
        transition_booking(b.pk,self.manager,'processing',manager=True)
        transition_booking(b.pk,self.manager,'finished',manager=True)
        process_batch()
        oc=client(self.owner)
        response=oc.get(BASE+'?page_size=1').json()
        self.assertEqual(response['count'],2)
        self.assertEqual(response['unread_count'],2)
        self.assertIsNotNone(response['next'])
        first=response['results'][0]
        self.assertEqual(first['message'],'Your booking changed to Finished.')
        self.assertEqual(set(first),{'id','kind','title','message','occurred_at','created_at','read_at','target_url'})
        self.assertEqual(oc.get(BASE+'unread-count/').json(),{'unread_count':2})
        self.assertEqual(client(self.other).get(BASE).json()['count'],0)
        self.assertEqual(oc.get(BASE+'?unread=invalid').status_code,400)
        noauth=client()
        self.assertEqual(noauth.get(BASE).status_code,403)
        self.assertEqual(noauth.get(BASE+'unread-count/').status_code,403)
    def test_mark_read_idempotent_ownership_and_csrf(self):
        create(self.service,self.owner);process_batch()
        n=self.notices(self.manager).get(); mc=client(self.manager)
        self.assertEqual(client(self.owner).post(BASE+f'{n.pk}/read/',{},format='json').status_code,404)
        self.assertEqual(client(self.admin).post(BASE+f'{n.pk}/read/',{},format='json').status_code,404)
        c=APIClient(enforce_csrf_checks=True);c.force_login(self.manager)
        self.assertEqual(c.post(BASE+f'{n.pk}/read/',{},format='json').status_code,403)
        self.assertEqual(mc.post(BASE+f'{n.pk}/read/',{'recipient':self.owner.pk},format='json').status_code,400)
        one=mc.post(BASE+f'{n.pk}/read/',{},format='json');self.assertEqual(one.status_code,200)
        two=mc.post(BASE+f'{n.pk}/read/',{},format='json');self.assertEqual(two.json()['read_at'],one.json()['read_at'])
        self.assertEqual(mc.get(BASE+'?unread=true').json()['count'],0)
        self.assertEqual(mc.get(BASE).json()['count'],1)
        self.assertEqual(self.notices(self.admin).filter(read_at__isnull=True).count(),1)
    def test_mark_all_and_persistence_across_sessions(self):
        create(self.service,self.owner);create(self.service);process_batch()
        mc=client(self.manager)
        self.assertEqual(mc.get(BASE+'unread-count/').json()['unread_count'],2)
        read=mc.post(BASE+'read-all/',{},format='json')
        self.assertEqual(read.json(),{'marked_count':2,'unread_count':0})
        self.assertEqual(client(self.manager).get(BASE+'?unread=true').json()['count'],0)
        self.assertEqual(client(self.manager).get(BASE).json()['count'],2)
        self.assertEqual(client(self.admin).get(BASE+'unread-count/').json()['unread_count'],2)
        self.assertEqual(mc.post(BASE+'read-all/',{},format='json').json()['marked_count'],0)
        create(self.service);process_batch()
        self.assertEqual(mc.get(BASE+'unread-count/').json()['unread_count'],1)
    def test_link_permissions_rechecked_after_role_change(self):
        b=create(self.service,self.owner);process_batch()
        self.assertEqual(client(self.manager).get(BASE).json()['results'][0]['target_url'],f'/notifications/target/staff_booking/{b.pk}/')
        assign_role(self.manager,'Support')
        row=client(self.manager).get(BASE).json()['results'][0]
        self.assertIsNone(row['target_url'])
        self.assertEqual(client(self.manager).get(ROOT+f'staff/bookings/{b.pk}/').status_code,403)
class ConcurrentNotificationTests(TransactionTestCase):
    def test_command_once_and_limit(self):
        users,service=fixtures();owner=users[0]
        create(service,owner);create(service)
        call_command('process_notifications',once=True,limit=1)
        self.assertEqual(BookingEvent.objects.filter(processed_at__isnull=True).count(),1)
        call_command('process_notifications',once=True,limit=1)
        self.assertEqual(BookingEvent.objects.filter(processed_at__isnull=True).count(),0)

    def test_worker_cannot_see_uncommitted_event(self):
        users,service=fixtures();owner=users[0]
        def run():
            close_old_connections()
            try: return process_batch()
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                create(service,owner)
                self.assertEqual(pool.submit(run).result(timeout=10),(0,0))
                self.assertEqual(Notification.objects.count(),0)
            self.assertEqual(pool.submit(run).result(timeout=10),(1,0))
        self.assertEqual(Notification.objects.count(),1)

    def test_two_workers_deliver_once(self):
        users,service=fixtures();owner,manager,*_=users
        booking=create(service,owner);event=BookingEvent.objects.get(booking=booking)
        barrier=Barrier(2)
        def run():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return process_event('booking',event.pk)
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:run(),range(2)))
        self.assertEqual(sum(results),1)
        self.assertEqual(Notification.objects.filter(event_id=event.pk,recipient=manager).count(),1)
        event.refresh_from_db();self.assertIsNotNone(event.processed_at)
