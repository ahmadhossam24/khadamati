from django.db.models import Q
from django.http import FileResponse,Http404
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from rest_framework import generics,serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.parsers import JSONParser,MultiPartParser,FormParser
from rest_framework.throttling import SimpleRateThrottle
from apps.catalog.views import StandardPagination
from apps.accounts.permissions import PortalPermission
from apps.bookings.services import WorkflowError
from .models import Advertisement,AdvertisementRequest,TechnicianApplication
from .serializers import (AdRequestInput,ApplicationInput,AdRequestDecision,ApplicationDecision,
    AdInput,AdStatusInput,PublicAdvertisementSerializer,StaffAdvertisementSerializer,AdRequestSerializer,ApplicationSerializer)
from .services import active_ads,submit_request,submit_application,decide,save_ad,set_ad_status
from .workflow import REQUEST_STATES,APPLICATION_STATES,AD_STATES,APPLICATION_TYPES

class IntakeThrottle(SimpleRateThrottle):
    scope='public_intake'
    rate='30/hour'
    def get_cache_key(self,request,view):
        ident=f'user:{request.user.pk}' if request.user.is_authenticated else f'peer:{request.META.get("REMOTE_ADDR","unknown")}'
        return self.cache_format % {'scope':self.scope,'ident':ident}

@method_decorator(csrf_protect,name='dispatch')
@method_decorator(never_cache,name='dispatch')
class Intake(APIView):
    permission_classes=[AllowAny]
    throttle_classes=[IntakeThrottle]
    parser_classes=[JSONParser,MultiPartParser,FormParser]
    input_class=None
    submitter=None
    def post(self,request):
        data=self.input_class(data=request.data);data.is_valid(raise_exception=True)
        actor=request.user if request.user.is_authenticated else None
        row=self.submitter(actor,**data.validated_data)
        return Response({'reference':row.reference,'status':row.status},status=201)

class SubmitAdRequest(Intake):
    input_class=AdRequestInput
    submitter=staticmethod(submit_request)

class SubmitApplication(Intake):
    input_class=ApplicationInput
    submitter=staticmethod(submit_application)

@method_decorator(never_cache,name='dispatch')
class PublicAds(generics.ListAPIView):
    permission_classes=[AllowAny]
    serializer_class=PublicAdvertisementSerializer
    pagination_class=StandardPagination
    def get_queryset(self): return active_ads()

@method_decorator(never_cache,name='dispatch')
class PublicAd(generics.RetrieveAPIView):
    permission_classes=[AllowAny]
    serializer_class=PublicAdvertisementSerializer
    def get_queryset(self): return active_ads()

def download(field,ctype,filename,attachment=True):
    if not field: raise Http404
    try: f=field.open('rb')
    except FileNotFoundError: raise Http404
    response=FileResponse(f,content_type=ctype,as_attachment=attachment,filename=filename)
    response['Cache-Control']='private, no-store'
    response['X-Content-Type-Options']='nosniff'
    return response

@method_decorator(never_cache,name='dispatch')
class PublicAdImage(APIView):
    permission_classes=[AllowAny]
    def get(self,request,pk):
        return download(get_object_or_404(active_ads(),pk=pk).image,'image/jpeg','advertisement.jpg',False)

class Staff:
    permission_classes=[PortalPermission]
    role='Manager'

def filter_state(request,qs,states):
    status=request.query_params.get('status','')
    if status:
        if status not in dict(states): raise serializers.ValidationError({'status':'Unknown status.'})
        qs=qs.filter(status=status)
    return qs

def search_intake(request,qs,application=False):
    term=request.query_params.get('search','').strip()[:160]
    if term:
        q=Q(reference__icontains=term)|Q(name__icontains=term)|Q(phone__icontains=term)
        if application: q|=Q(field_name__icontains=term)
        else: q|=Q(business_name__icontains=term)
        qs=qs.filter(q)
    return qs

@method_decorator(never_cache,name='dispatch')
class StaffAdRequests(Staff,generics.ListAPIView):
    serializer_class=AdRequestSerializer
    pagination_class=StandardPagination
    def get_queryset(self):
        return search_intake(self.request,filter_state(self.request,AdvertisementRequest.objects.select_related('advertisement'),REQUEST_STATES))

@method_decorator(never_cache,name='dispatch')
class StaffAdRequest(Staff,generics.RetrieveAPIView):
    serializer_class=AdRequestSerializer
    queryset=AdvertisementRequest.objects.select_related('advertisement')

@method_decorator(never_cache,name='dispatch')
class StaffApplications(Staff,generics.ListAPIView):
    serializer_class=ApplicationSerializer
    pagination_class=StandardPagination
    def get_queryset(self):
        qs=search_intake(self.request,filter_state(self.request,TechnicianApplication.objects.all(),APPLICATION_STATES),True)
        kind=self.request.query_params.get('application_type')
        if kind:
            if kind not in dict(APPLICATION_TYPES): raise serializers.ValidationError({'application_type':'Unknown type.'})
            qs=qs.filter(application_type=kind)
        return qs

@method_decorator(never_cache,name='dispatch')
class StaffApplication(Staff,generics.RetrieveAPIView):
    serializer_class=ApplicationSerializer
    queryset=TechnicianApplication.objects.all()

@method_decorator(never_cache,name='dispatch')
class Decision(Staff,APIView):
    input_class=None
    model=None
    output_class=None
    def post(self,request,pk):
        data=self.input_class(data=request.data);data.is_valid(raise_exception=True)
        try: row=decide(self.model,pk,request.user,**data.validated_data)
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(self.output_class(row).data)

class RequestDecision(Decision):
    input_class=AdRequestDecision
    model=AdvertisementRequest
    output_class=AdRequestSerializer

class TechDecision(Decision):
    input_class=ApplicationDecision
    model=TechnicianApplication
    output_class=ApplicationSerializer

@method_decorator(never_cache,name='dispatch')
class StaffRequestImage(Staff,APIView):
    def get(self,request,pk):
        return download(get_object_or_404(AdvertisementRequest,pk=pk).image,'image/jpeg','advertisement-request.jpg')

@method_decorator(never_cache,name='dispatch')
class StaffCV(Staff,APIView):
    def get(self,request,pk):
        return download(get_object_or_404(TechnicianApplication,pk=pk).cv,'application/pdf','technician-cv.pdf')

@method_decorator(never_cache,name='dispatch')
class StaffAds(Staff,generics.GenericAPIView):
    parser_classes=[JSONParser,MultiPartParser,FormParser]
    pagination_class=StandardPagination
    def get(self,request):
        qs=filter_state(request,Advertisement.objects.select_related('request'),AD_STATES)
        term=request.query_params.get('search','').strip()[:160]
        if term: qs=qs.filter(Q(title__icontains=term)|Q(request__reference__icontains=term))
        return self.get_paginated_response(StaffAdvertisementSerializer(self.paginate_queryset(qs),many=True).data)
    def post(self,request):
        data=AdInput(data=request.data);data.is_valid(raise_exception=True)
        try: ad=save_ad(**data.validated_data)
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(StaffAdvertisementSerializer(ad).data,status=201)

@method_decorator(never_cache,name='dispatch')
class StaffAd(Staff,APIView):
    parser_classes=[JSONParser,MultiPartParser,FormParser]
    def get(self,request,pk):
        return Response(StaffAdvertisementSerializer(get_object_or_404(Advertisement,pk=pk)).data)
    def patch(self,request,pk):
        data=AdInput(data=request.data,partial=True);data.is_valid(raise_exception=True)
        try: ad=save_ad(pk,**data.validated_data)
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(StaffAdvertisementSerializer(ad).data)

@method_decorator(never_cache,name='dispatch')
class StaffAdStatus(Staff,APIView):
    def post(self,request,pk):
        data=AdStatusInput(data=request.data);data.is_valid(raise_exception=True)
        try: ad=set_ad_status(pk,data.validated_data['status'])
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(StaffAdvertisementSerializer(ad).data)

@method_decorator(never_cache,name='dispatch')
class StaffAdImage(Staff,APIView):
    def get(self,request,pk):
        return download(get_object_or_404(Advertisement,pk=pk).image,'image/jpeg','advertisement.jpg',False)
