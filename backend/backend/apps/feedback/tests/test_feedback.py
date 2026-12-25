import io
import tempfile
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from apps.accounts.models import User
from apps.accounts.roles import assign_role
from apps.bookings.tests.test_assignments import fixtures, create, client, ROOT
from apps.bookings.assignment_services import add_assignment, remove_assignment
from apps.bookings.services import transition_booking
from apps.catalog.models import Service
from apps.feedback.models import Review, Complaint, ComplaintEvent

class FeedbackTests(TestCase):
    def setUp(self):
        self.users,self.service=fixtures()
        self.owner,self.manager,self.a,self.b,self.c,self.support=self.users
        self.other=User.objects.create_user('+12025550149')
        assign_role(self.other,'Customer')
        self.oc,self.mc,self.otherc=client(self.owner),client(self.manager),client(self.other)
        self.booking=create(self.service,self.owner)
        self.review_url=ROOT+f'bookings/{self.booking.pk}/review/'
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        override=override_settings(MEDIA_ROOT=self.tmp.name);override.enable();self.addCleanup(override.disable)

    def finish(self, booking=None, technicians=()):
        booking=booking or self.booking
        for t in technicians: add_assignment(booking.pk,self.manager,t.pk)
        transition_booking(booking.pk,self.manager,'processing',manager=True)
        transition_booking(booking.pk,self.manager,'finished',manager=True)
    def review(self,rating=5,comment='Great work',version=0,expected=201,url=None):
        r=self.oc.put(url or self.review_url,{'rating':rating,'comment':comment,'version':version},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def moderate(self,row,status='published',featured=False,expected=200):
        r=self.mc.post(ROOT+f'staff/reviews/{row["id"]}/moderate/',{'status':status,'is_featured':featured,'version':row['version']},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def complaint(self,expected=201,**data):
        r=self.oc.post(ROOT+'complaints/',{'description':'Please investigate',**data},format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def staff_action(self,row,action,data,expected=200):
        r=self.mc.post(ROOT+f'staff/complaints/{row["id"]}/{action}/',data,format='json')
        self.assertEqual(r.status_code,expected,r.content)
        return r.json()
    def report(self):
        r=self.mc.get(ROOT+'staff/reports/technicians/')
        self.assertEqual(r.status_code,200,r.content)
        return {x['technician_id']:x for x in r.json()['results']}
    def test_owner_finished_validation_and_uniqueness(self):
        self.review(expected=409)
        self.finish()
        self.review(rating=0,expected=400)
        self.review(rating=6,expected=400)
        self.assertEqual(self.otherc.put(self.review_url,{'rating':5,'version':0},format='json').status_code,404)
        self.assertEqual(client().put(self.review_url,{'rating':5,'version':0},format='json').status_code,403)
        row=self.review()
        self.review(expected=409)
        self.assertEqual(Review.objects.count(),1)
        self.assertEqual(self.oc.get(ROOT+'my/reviews/').json()['count'],1)
        self.assertEqual(self.otherc.get(ROOT+'my/reviews/').json()['count'],0)
        self.assertEqual(self.oc.get(self.review_url).json()['id'],row['id'])
    def test_guest_and_canceled_not_eligible(self):
        guest=create(self.service);self.finish(guest)
        self.assertEqual(self.oc.put(ROOT+f'bookings/{guest.pk}/review/',{'rating':4,'version':0},format='json').status_code,404)
        transition_booking(self.booking.pk,self.manager,'canceled',manager=True)
        self.review(expected=409)
    def test_moderation_public_privacy_edit_and_stale(self):
        self.finish();row=self.review()
        self.assertEqual(client().get(ROOT+'reviews/').json()['count'],0)
        self.moderate(row,status='pending',featured=True,expected=400)
        published=self.moderate(row,featured=True)
        public=client().get(ROOT+'reviews/?featured=true').json()
        self.assertEqual(public['count'],1)
        self.assertEqual(public['summary']['average_rating'],5)
        self.assertEqual(set(public['results'][0]),{'id','service_name','rating','comment','created_at'})
        self.moderate(row,expected=409)
        self.review(version=row['version'],expected=409)
        updated=self.review(rating=3,version=published['version'],expected=200)
        self.assertEqual(updated['status'],'pending')
        self.assertFalse(updated['is_featured'])
        self.assertEqual(client().get(ROOT+'reviews/').json()['count'],0)
        hidden=self.moderate(updated,'hidden')
        self.assertEqual(hidden['status'],'hidden')
        self.assertEqual(client().get(ROOT+'reviews/').json()['count'],0)
    def test_staff_review_access_and_filters(self):
        self.finish();row=self.review()
        for c in (self.oc,client(self.a),client(self.support)):
            self.assertEqual(c.get(ROOT+'staff/reviews/').status_code,403)
            self.assertEqual(c.get(ROOT+'staff/reports/technicians/').status_code,403)
            self.assertEqual(c.post(ROOT+f'staff/reviews/{row["id"]}/moderate/',{'status':'published','is_featured':False,'version':1},format='json').status_code,403)
        self.assertEqual(self.mc.get(ROOT+'staff/reviews/?status=pending&search='+self.booking.reference).json()['count'],1)
        self.assertEqual(self.mc.get(ROOT+'staff/reviews/?status=hidden').json()['count'],0)
    def test_snapshot_multiple_technicians_and_no_ratings(self):
        self.finish(technicians=[self.a,self.b]);row=self.review(rating=4)
        # Removing a current assignment after completion must not remove historical attribution.
        assignment=self.booking.assignments.get(technician=self.a)
        remove_assignment(self.booking.pk,assignment.pk,self.manager,'Post-completion cleanup')
        second=create(self.service,self.owner);self.finish(second,[self.a])
        self.review(rating=2,url=ROOT+f'bookings/{second.pk}/review/')
        self.moderate(row,'hidden')
        report=self.report()
        self.assertEqual((report[self.a.pk]['review_count'],report[self.a.pk]['average_rating']),(2,3))
        self.assertEqual((report[self.b.pk]['review_count'],report[self.b.pk]['average_rating']),(1,4))
        self.assertEqual((report[self.c.pk]['review_count'],report[self.c.pk]['average_rating']),(0,None))
        self.a.is_active=False; self.a.save(update_fields=['is_active'])
        self.assertFalse(self.report()[self.a.pk]['is_active'])
    def test_report_edit_and_legacy_unattributed(self):
        self.finish(technicians=[self.a]);row=self.review(rating=1)
        self.review(rating=5,version=row['version'],expected=200)
        old=create(self.service,self.owner);self.finish(old)
        self.review(rating=1,url=ROOT+f'bookings/{old.pk}/review/')
        self.assertEqual(self.report()[self.a.pk]['average_rating'],5)
        self.assertEqual(self.report()[self.a.pk]['review_count'],1)
    def test_database_constraints(self):
        self.finish();self.review()
        with self.assertRaises(IntegrityError),transaction.atomic():
            Review.objects.create(booking=self.booking,rating=4)
        with self.assertRaises(IntegrityError),transaction.atomic():
            Review.objects.filter(booking=self.booking).update(rating=6)
        with self.assertRaises(IntegrityError),transaction.atomic():
            Review.objects.filter(booking=self.booking).update(is_featured=True)
    def test_complaint_relationship_owner_guest(self):
        other_booking=create(self.service,self.other)
        self.complaint(expected=400)
        self.complaint(expected=404,booking_id=other_booking.pk)
        other_service=Service.objects.create(name='Other',slug='other',short_description='x',description='x',is_published=True)
        self.complaint(expected=409,booking_id=self.booking.pk,service_id=other_service.pk)
        row=self.complaint(booking_id=self.booking.pk)
        self.assertEqual(row['service_id'],self.service.pk)
        service_only=self.complaint(service_id=self.service.pk)
        self.assertIsNone(service_only['booking_id'])
        self.assertEqual(ComplaintEvent.objects.filter(kind='complaint.created').count(),2)
        self.assertEqual(client().post(ROOT+'complaints/',{'service_id':self.service.pk,'description':'x'},format='json').status_code,403)
        self.assertEqual(self.otherc.get(ROOT+'complaints/').json()['count'],0)
        self.assertEqual(self.otherc.get(ROOT+f'complaints/{row["id"]}/').status_code,404)
        self.assertEqual(self.otherc.post(ROOT+f'complaints/{row["id"]}/reply/',{'text':'x'},format='json').status_code,404)
    def test_unpublished_service_own_booking(self):
        self.service.is_published=False; self.service.save()
        self.complaint(expected=404,service_id=self.service.pk)
        self.complaint(booking_id=self.booking.pk)
    def test_complaint_history_reply_status_archive(self):
        row=self.complaint(booking_id=self.booking.pk)
        self.staff_action(row,'archive',{},409)
        self.staff_action(row,'status',{'status':'in_progress'})
        self.staff_action(row,'reply',{'text':'We are checking'},201)
        path=ROOT+f'complaints/{row["id"]}/'
        r=self.oc.post(path+'reply/',{'text':'Thanks'},format='json')
        self.assertEqual(r.status_code,201,r.content)
        self.assertEqual([x['is_staff'] for x in r.json()['responses']],[True,False])
        closed=self.staff_action(row,'status',{'status':'resolved'})
        self.assertEqual([h['new_status'] for h in closed['history']],['under_review','in_progress','resolved'])
        self.staff_action(row,'status',{'status':'in_progress'},409)
        self.assertEqual(self.oc.post(path+'reply/',{'text':'Late'},format='json').status_code,409)
        archived=self.staff_action(row,'archive',{})
        self.assertIsNotNone(archived['archived_at'])
        self.assertEqual(self.mc.get(ROOT+'staff/complaints/').json()['count'],0)
        self.assertEqual(self.mc.get(ROOT+'staff/complaints/?archived=true').json()['count'],1)
        self.assertEqual(self.oc.get(path).status_code,200)
        self.assertEqual(ComplaintEvent.objects.count(),5)
    def test_complaint_roles_and_search(self):
        row=self.complaint(service_id=self.service.pk)
        for c in (self.oc,client(self.a),client(self.support)):
            self.assertEqual(c.get(ROOT+'staff/complaints/').status_code,403)
            self.assertEqual(c.post(ROOT+f'staff/complaints/{row["id"]}/status/',{'status':'resolved'},format='json').status_code,403)
        self.assertEqual(self.mc.get(ROOT+'staff/complaints/?search='+row['reference']).json()['count'],1)
    def test_complaint_attachment_permission_and_validation(self):
        raw=io.BytesIO();Image.new('RGB',(10,10)).save(raw,format='PNG')
        r=self.oc.post(ROOT+'complaints/',{'service_id':self.service.pk,'description':'Photo','images':[SimpleUploadedFile('a.png',raw.getvalue(),content_type='image/png')]},format='multipart')
        self.assertEqual(r.status_code,201,r.content)
        url=r.json()['attachments'][0]['url']
        for c in (self.oc,self.mc):
            response=c.get(url); self.assertEqual(response.status_code,200)
            self.assertTrue(b''.join(response.streaming_content).startswith(b'\xff\xd8'))
        self.assertEqual(self.otherc.get(url).status_code,404)
        self.assertEqual(client(self.a).get(url).status_code,404)
        bad=self.oc.post(ROOT+'complaints/',{'service_id':self.service.pk,'description':'Bad','images':[SimpleUploadedFile('bad.png',b'bad')]},format='multipart')
        self.assertEqual(bad.status_code,400)
        self.assertEqual(Complaint.objects.count(),1)
    def test_csrf_and_internal_field_rejection(self):
        from rest_framework.test import APIClient
        c=APIClient(enforce_csrf_checks=True);c.force_login(self.owner)
        self.assertEqual(c.post(ROOT+'complaints/',{'service_id':self.service.pk,'description':'x'},format='json').status_code,403)
        self.complaint(expected=400,service_id=self.service.pk,status='resolved')
        self.finish()
        self.assertEqual(self.oc.put(self.review_url,{'rating':5,'version':0,'is_featured':True},format='json').status_code,400)
