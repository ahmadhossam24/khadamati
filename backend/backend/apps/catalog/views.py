from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from rest_framework.pagination import PageNumberPagination
from apps.accounts.permissions import PortalPermission
from .models import Service
from .serializers import PublicServiceSerializer, StaffServiceSerializer

class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100

class PublicServices(generics.ListAPIView):
    permission_classes = [AllowAny]
    queryset = Service.objects.filter(is_published=True)
    serializer_class = PublicServiceSerializer
    pagination_class = StandardPagination

class PublicService(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    queryset = Service.objects.filter(is_published=True)
    serializer_class = PublicServiceSerializer
    lookup_field = 'slug'

def cover(request, slug):
    service = get_object_or_404(Service, slug=slug, is_published=True)
    if not service.cover_image: raise Http404
    try: f = service.cover_image.open('rb')
    except FileNotFoundError: raise Http404
    response = FileResponse(f, content_type='image/jpeg')
    response['Cache-Control'] = 'no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response

class StaffServiceBase:
    role = 'Manager'
    permission_classes = [PortalPermission]
    queryset = Service.objects.all()
    serializer_class = StaffServiceSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    pagination_class = StandardPagination

class StaffServices(StaffServiceBase, generics.ListCreateAPIView):
    pass

class StaffService(StaffServiceBase, generics.RetrieveUpdateAPIView):
    http_method_names = ['get','patch','head','options']
