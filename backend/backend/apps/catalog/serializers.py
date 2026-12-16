from rest_framework import serializers
from .models import Service
from .media import clean_image

class PublicServiceSerializer(serializers.ModelSerializer):
    cover_url = serializers.SerializerMethodField()
    def get_cover_url(self, obj):
        return f'/api/v1/services/{obj.slug}/cover/' if obj.cover_image else None
    class Meta:
        model = Service
        fields = ['id','name','slug','short_description','description','icon_key','cover_url','display_order']

class StaffServiceSerializer(PublicServiceSerializer):
    description = serializers.CharField(max_length=10000)
    cover_image = serializers.FileField(required=False, write_only=True)
    class Meta(PublicServiceSerializer.Meta):
        fields = PublicServiceSerializer.Meta.fields + ['cover_image','is_published','created_at','updated_at']
    def validate_cover_image(self, value):
        try: return clean_image(value)
        except ValueError as exc: raise serializers.ValidationError(str(exc))
