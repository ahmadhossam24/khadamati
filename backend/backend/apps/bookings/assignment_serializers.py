from rest_framework import serializers
from apps.accounts.models import User
from .models import TechnicianAssignment, CompletionTechnician

def technician_name(user):
    return user.get_full_name() or f'Technician #{user.pk}'

class TechnicianSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    def get_name(self,obj): return technician_name(obj)
    class Meta:
        model = User
        fields = ['id','name','phone_number']

class AssignmentSerializer(serializers.ModelSerializer):
    technician_name = serializers.SerializerMethodField()
    is_active = serializers.SerializerMethodField()
    def get_technician_name(self,obj): return technician_name(obj.technician)
    def get_is_active(self,obj): return obj.unassigned_at is None
    class Meta:
        model = TechnicianAssignment
        fields = ['id','booking_id','technician_id','technician_name','assigned_by_id','assigned_at','unassigned_by_id','unassigned_at','end_reason','is_active']

class CompletionSerializer(serializers.ModelSerializer):
    technician_name = serializers.SerializerMethodField()
    def get_technician_name(self,obj): return technician_name(obj.technician)
    class Meta:
        model = CompletionTechnician
        fields = ['technician_id','technician_name','captured_at']

class AddAssignmentSerializer(serializers.Serializer):
    technician_id = serializers.IntegerField(min_value=1)

class RemoveAssignmentSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default='')

class ReplaceAssignmentSerializer(AddAssignmentSerializer, RemoveAssignmentSerializer):
    pass
