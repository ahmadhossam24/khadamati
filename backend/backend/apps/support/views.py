from django.db import transaction
from django.db.models import Count, F, Q, OuterRef, Subquery, PositiveIntegerField, Value, Max
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied, ValidationError, APIException
from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.views import manager
from apps.catalog.views import StandardPagination
from .models import Conversation, ConversationBooking, Message, ReadState, SupportEvent, ACTIVE, STATUS
from .services import staff, support, owner_role, agents, name
from apps.realtime.events import support_changed

class Conflict(APIException):
    status_code=409
    default_detail='Conversation has changed. Refresh and try again.'

def parse(request, fields):
    if set(request.data)-set(fields):
        raise ValidationError({'detail':'Unexpected fields.'})
    s=serializers.Serializer(data=request.data)
    for key,field in fields.items(): s.fields[key]=field
    s.is_valid(raise_exception=True)
    return s.validated_data

def scope(user):
    if staff(user): return Conversation.objects.all()
    if owner_role(user): return Conversation.objects.filter(customer=user)
    raise PermissionDenied('Support or customer access required.')

def get_conv(user, pk, lock=False):
    qs=scope(user)
    if lock: qs=qs.select_for_update()
    return get_object_or_404(qs,pk=pk)

def active(conv):
    if conv.status not in ACTIVE: raise Conflict('Conversation is closed. Start a new conversation.')

def event(conv,kind,**payload):
    SupportEvent.objects.create(conversation=conv,kind='support.'+kind,payload=payload)
    support_changed(conv.customer_id)

def touch(conv, fields=()):
    conv.updated_at=timezone.now()
    conv.save(update_fields=['updated_at',*fields])

def list_query(user,qs):
    opposite='customer' if staff(user) else 'staff'
    marker=ReadState.objects.filter(conversation_id=OuterRef('pk'),user=user).values('last_read_sequence')[:1]
    return qs.select_related('customer','assigned_to').annotate(
        read_through=Coalesce(Subquery(marker,output_field=PositiveIntegerField()),Value(0),output_field=PositiveIntegerField()),
        unread_count=Count('messages',filter=Q(messages__sender_side=opposite,messages__sequence__gt=F('read_through'))),
    ).order_by('-updated_at','-id')

def booking_summary(b):
    return {'id':b.pk,'reference':b.reference,'service_name':b.service.name,'status':b.status,'status_label':b.get_status_display()}

def serialize(conv,user,detail=False):
    is_staff=staff(user)
    data={'id':conv.pk,'status':conv.status,'status_label':conv.get_status_display(),
          'created_at':conv.created_at,'updated_at':conv.updated_at,'closed_at':conv.closed_at,
          'last_message_sequence':conv.last_message_sequence,'unread_count':conv.unread_count,
          'read_through':conv.read_through,'assigned':bool(conv.assigned_to_id)}
    if is_staff:
        data.update(customer_name=name(conv.customer),customer_phone=conv.customer.phone_number,
                    assigned_to_id=conv.assigned_to_id,assigned_name=name(conv.assigned_to) if conv.assigned_to else None)
    if detail:
        data['bookings']=[booking_summary(link.booking) for link in conv.booking_links.filter(booking__customer_id=conv.customer_id).select_related('booking__service').order_by('id')]
        data['opposite_read_through']=conv.read_states.filter(side='customer' if is_staff else 'staff').aggregate(n=Max('last_read_sequence'))['n'] or 0
    return data

def detail(user,pk):
    return serialize(list_query(user,scope(user)).get(pk=pk),user,True)

def own_booking(user,pk):
    return get_object_or_404(Booking.objects.filter(customer=user),pk=pk)

def link(conv,booking):
    _,created=ConversationBooking.objects.get_or_create(conversation=conv,booking=booking)
    return created

@method_decorator(never_cache,name='dispatch')
class Base(APIView):
    pass

class Conversations(Base):
    def get(self,request):
        user=request.user; qs=scope(user)
        state=request.query_params.get('status')
        if state:
            if state not in dict(STATUS): raise ValidationError({'status':'Unknown status.'})
            qs=qs.filter(status=state)
        assignment=request.query_params.get('assignment','all')
        if assignment not in ('all','mine','unassigned'): raise ValidationError({'assignment':'Unknown filter.'})
        if staff(user):
            if assignment=='mine': qs=qs.filter(assigned_to=user)
            if assignment=='unassigned': qs=qs.filter(assigned_to__isnull=True)
            search=request.query_params.get('search','').strip()[:160]
            if search:
                qs=qs.filter(Q(customer__first_name__icontains=search)|Q(customer__last_name__icontains=search)|Q(customer__phone_number__icontains=search)|Q(booking_links__booking__reference__icontains=search)).distinct()
                # Use ID subquery to avoid inflated message counts from joined booking links.
                qs=Conversation.objects.filter(pk__in=qs.order_by().values('pk'))
        p=StandardPagination()
        page=p.paginate_queryset(list_query(user,qs),request,view=self)
        return p.get_paginated_response([serialize(c,user) for c in page])

class Start(Base):
    @transaction.atomic
    def post(self,request):
        user=request.user
        if not owner_role(user): raise PermissionDenied('Customer access required.')
        d=parse(request,{'booking_id':serializers.IntegerField(min_value=1,required=False)})
        # Stable customer lock serializes simultaneous starts even before a conversation exists.
        User.objects.select_for_update().get(pk=user.pk)
        booking=own_booking(user,d['booking_id']) if 'booking_id' in d else None
        conv=Conversation.objects.select_for_update().filter(customer=user,status__in=ACTIVE).first()
        created=conv is None
        if created:
            conv=Conversation.objects.create(customer=user)
            event(conv,'opened')
        if booking and link(conv,booking) and not created:
            touch(conv); event(conv,'booking_linked')
        return Response(detail(user,conv.pk),status=201 if created else 200)

class Detail(Base):
    def get(self,request,pk):
        get_conv(request.user,pk)
        return Response(detail(request.user,pk))

class Bookings(Base):
    @transaction.atomic
    def post(self,request,pk):
        user=request.user
        if not owner_role(user): raise PermissionDenied('Customer access required.')
        d=parse(request,{'booking_id':serializers.IntegerField(min_value=1)})
        conv=get_conv(user,pk,True); active(conv)
        if link(conv,own_booking(user,d['booking_id'])):
            touch(conv);event(conv,'booking_linked')
        return Response(detail(user,pk))

class LinkedBooking(Base):
    def get(self,request,pk,booking_id):
        conv=get_conv(request.user,pk)
        b=get_object_or_404(Booking.objects.select_related('service').filter(customer_id=conv.customer_id,support_links__conversation=conv),pk=booking_id)
        return Response(booking_summary(b)|{'description':b.description,'preferred_date':b.preferred_date,'scheduled_at':b.scheduled_at,'created_at':b.created_at,'customer_name':b.customer_name,'contact_phone':b.contact_phone,'address':b.address})

def message_data(m,user,opposite_read):
    return {'id':m.pk,'sequence':m.sequence,'sender_side':m.sender_side,'is_mine':m.sender_id==user.pk,
            'text':m.text,'created_at':m.created_at,'seen':m.sequence<=opposite_read if (m.sender_side=='staff')==staff(user) else None}

class Messages(Base):
    def get(self,request,pk):
        user=request.user; conv=get_conv(user,pk)
        s=serializers.Serializer(data=request.query_params)
        for k in ('before','after'): s.fields[k]=serializers.IntegerField(required=False,min_value=0)
        s.fields['limit']=serializers.IntegerField(required=False,min_value=1,max_value=100,default=50)
        s.is_valid(raise_exception=True); d=s.validated_data
        if 'before' in d and 'after' in d: raise ValidationError('Use before or after, not both.')
        qs=conv.messages.all()
        ascending='after' in d
        if ascending: qs=qs.filter(sequence__gt=d['after']).order_by('sequence')
        else:
            if 'before' in d: qs=qs.filter(sequence__lt=d['before'])
            qs=qs.order_by('-sequence')
        rows=list(qs[:d['limit']+1]); has_more=len(rows)>d['limit']; rows=rows[:d['limit']]
        if not ascending: rows.reverse()
        opposite=conv.read_states.filter(side='customer' if staff(user) else 'staff').aggregate(n=Max('last_read_sequence'))['n'] or 0
        return Response({'results':[message_data(m,user,opposite) for m in rows],'has_more':has_more})

    @transaction.atomic
    def post(self,request,pk):
        user=request.user
        d=parse(request,{'text':serializers.CharField(max_length=4000,trim_whitespace=True),'client_id':serializers.UUIDField()})
        conv=get_conv(user,pk,True)
        previous=conv.messages.filter(sender=user,client_id=d['client_id']).first()
        if previous:
            if previous.text!=d['text']: raise Conflict('Message ID already used for different text.')
            return Response(message_data(previous,user,0))
        active(conv)
        side='staff' if staff(user) else 'customer'
        conv.last_message_sequence+=1
        m=Message.objects.create(conversation=conv,sender=user,sender_side=side,sequence=conv.last_message_sequence,**d)
        fields=['last_message_sequence']
        if side=='customer' and conv.status=='pending':
            conv.status='open';fields.append('status')
        touch(conv,fields)
        event(conv,'message',side=side)
        return Response(message_data(m,user,0),status=201)

class Read(Base):
    @transaction.atomic
    def post(self,request,pk):
        user=request.user
        d=parse(request,{'through_sequence':serializers.IntegerField(min_value=0)})
        conv=get_conv(user,pk,True)
        n=d['through_sequence']
        if n>conv.last_message_sequence: raise ValidationError({'through_sequence':'Cannot mark a future message read.'})
        r,created=ReadState.objects.get_or_create(conversation=conv,user=user,defaults={'side':'staff' if staff(user) else 'customer'})
        if n>r.last_read_sequence:
            r.last_read_sequence=n;r.updated_at=timezone.now();r.save(update_fields=['last_read_sequence','updated_at'])
            support_changed(conv.customer_id)
        return Response({'read_through':r.last_read_sequence})

class Status(Base):
    @transaction.atomic
    def post(self,request,pk):
        user=request.user
        if not staff(user): raise PermissionDenied()
        d=parse(request,{'status':serializers.ChoiceField(choices=STATUS)})
        conv=get_conv(user,pk,True)
        target=d['status']
        if target!=conv.status:
            active(conv);conv.status=target
            conv.closed_at=timezone.now() if target=='closed' else None
            touch(conv,['status','closed_at']);event(conv,'status_changed',status=target)
        return Response(detail(user,pk))

class Assignment(Base):
    @transaction.atomic
    def post(self,request,pk):
        user=request.user
        if not staff(user): raise PermissionDenied()
        d=parse(request,{'agent_id':serializers.IntegerField(min_value=1,allow_null=True)})
        conv=get_conv(user,pk,True);active(conv)
        target=d['agent_id']
        if not manager(user):
            if target==user.pk and conv.assigned_to_id not in (None,user.pk): raise Conflict('Already assigned to another agent.')
            if target is None and conv.assigned_to_id not in (None,user.pk): raise PermissionDenied('Only release your own assignment.')
            if target not in (None,user.pk): raise PermissionDenied('Only managers can assign other agents.')
        if target is not None and not agents().filter(pk=target).exists():
            raise ValidationError({'agent_id':'Select an active support agent.'})
        if target!=conv.assigned_to_id:
            conv.assigned_to_id=target;touch(conv,['assigned_to'])
            if target is not None and target!=user.pk: event(conv,'assigned',agent_id=target)
            else: support_changed(conv.customer_id)
        return Response(detail(user,pk))

class Agents(Base):
    def get(self,request):
        if not manager(request.user): raise PermissionDenied()
        p=StandardPagination()
        qs=agents().order_by('first_name','last_name','pk')
        page=p.paginate_queryset(qs,request,view=self)
        return p.get_paginated_response([{'id':u.pk,'name':name(u)} for u in page])
