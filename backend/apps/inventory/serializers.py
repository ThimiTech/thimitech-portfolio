import re
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_image_file_extension
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from .models import Category, Asset, Assignment, ResourceRequest

MAX_ASSET_PHOTO_BYTES = 8 * 1024 * 1024


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'description']


class AssignedStaffSerializer(serializers.Serializer):
    assignment = serializers.IntegerField()
    id = serializers.IntegerField()
    name = serializers.CharField()
    due_back = serializers.DateField(allow_null=True)


def photo_url(request, field):
    if not field:
        return None
    return request.build_absolute_uri(field.url) if request else field.url


class AssetSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    assigned_to = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()
    remove_photo = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Asset
        fields = ['id', 'tag', 'name', 'category', 'category_name', 'serial_number', 'location', 'purchase_date', 'purchase_cost', 'currency', 'status', 'notes', 'photo', 'photo_url', 'remove_photo', 'assigned_to', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']
        extra_kwargs = {'photo': {'write_only': True, 'required': False}}

    def get_photo_url(self, asset) -> str | None:
        return photo_url(self.context.get('request'), asset.photo)

    def validate_photo(self, f):
        if f:
            if f.size > MAX_ASSET_PHOTO_BYTES:
                raise serializers.ValidationError('Photos must be 8 MB or smaller.')
            try:  # the extension decides the Content-Type /media serves it with
                validate_image_file_extension(f)
            except DjangoValidationError as e:
                raise serializers.ValidationError(list(e.messages))
        return f

    def create(self, validated):
        validated.pop('remove_photo', None)
        return super().create(validated)

    def update(self, instance, validated):
        remove, old = validated.pop('remove_photo', False), instance.photo.name
        if remove and not validated.get('photo'):
            validated['photo'] = None
        asset = super().update(instance, validated)
        if old and old != (asset.photo.name or ''):
            instance.photo.storage.delete(old)
        return asset

    @extend_schema_field(AssignedStaffSerializer(allow_null=True))
    def get_assigned_to(self, asset):
        assignment = next((a for a in asset.assignments.all() if a.returned_at is None), None)
        if not assignment:
            return None
        return {'assignment': assignment.pk, 'id': assignment.employee_id, 'name': assignment.employee.get_full_name() or assignment.employee.email, 'due_back': assignment.due_back}

    def validate_currency(self, value):
        if not re.fullmatch('[A-Z]{3}', value):
            raise serializers.ValidationError('Use an uppercase three-letter currency code.')
        return value

    def validate_status(self, value):
        active = self.instance and self.instance.assignments.filter(returned_at__isnull=True).exists()
        if value == 'assigned' and not active:
            raise serializers.ValidationError('Use an assignment to check out an asset.')
        if active and value != 'assigned':
            raise serializers.ValidationError('Return the current assignment before changing availability.')
        return value


class AssignmentSerializer(serializers.ModelSerializer):
    employee = serializers.PrimaryKeyRelatedField(queryset=get_user_model().objects.filter(is_active=True).exclude(role='guest'))
    employee_name = serializers.CharField(source='employee.get_full_name', read_only=True)
    asset_name = serializers.CharField(source='asset.name', read_only=True)
    asset_tag = serializers.CharField(source='asset.tag', read_only=True)

    class Meta:
        model = Assignment
        fields = ['id', 'asset', 'asset_name', 'asset_tag', 'employee', 'employee_name', 'assigned_at', 'due_back', 'notes', 'returned_at', 'return_note', 'return_condition', 'assigned_by', 'returned_by']
        read_only_fields = ['assigned_at', 'returned_at', 'return_note', 'return_condition', 'assigned_by', 'returned_by']
        validators = []  # Availability is checked under the asset row lock in perform_create.

    def validate_due_back(self, value):
        if value and value < timezone.localdate():
            raise serializers.ValidationError('Return date cannot be in the past.')
        return value


class MyAssignmentSerializer(serializers.ModelSerializer):
    """An employee's view of their own assignment: no cost, no internal asset notes."""
    asset_name = serializers.CharField(source='asset.name', read_only=True)
    asset_tag = serializers.CharField(source='asset.tag', read_only=True)
    category = serializers.CharField(source='asset.category.name', read_only=True)
    serial_number = serializers.CharField(source='asset.serial_number', read_only=True)
    asset_photo = serializers.SerializerMethodField()

    class Meta:
        model = Assignment
        fields = ['id', 'asset_name', 'asset_tag', 'category', 'serial_number', 'asset_photo', 'assigned_at', 'due_back', 'notes',
                  'returned_at', 'return_condition']
        read_only_fields = fields

    def get_asset_photo(self, a) -> str | None:
        return photo_url(self.context.get('request'), a.asset.photo)


class IssueReportSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=2000)


class ReturnSerializer(serializers.Serializer):
    condition = serializers.ChoiceField(choices=['available', 'maintenance', 'retired'], default='available')
    return_note = serializers.CharField(max_length=5000, required=False, allow_blank=True, default='')


class InventorySummarySerializer(serializers.Serializer):
    total = serializers.IntegerField()
    available = serializers.IntegerField()
    assigned = serializers.IntegerField()
    maintenance = serializers.IntegerField()
    retired = serializers.IntegerField()
    overdue = serializers.IntegerField()


class ResourceRequestSerializer(serializers.ModelSerializer):
    requester_name = serializers.CharField(source='requester.full_name', read_only=True)
    requester_department = serializers.SerializerMethodField()
    category_name = serializers.CharField(source='category.name', read_only=True, default='')
    decided_by_name = serializers.SerializerMethodField()
    asset = serializers.SerializerMethodField()

    class Meta:
        model = ResourceRequest
        fields = ['id', 'requester', 'requester_name', 'requester_department', 'item', 'category', 'category_name', 'quantity',
                  'reason', 'urgency', 'status', 'decision_note', 'decided_by_name', 'decided_at', 'asset', 'fulfilled_at',
                  'created_at', 'updated_at']
        read_only_fields = ['requester', 'status', 'decision_note', 'decided_at', 'fulfilled_at', 'created_at', 'updated_at']

    def get_requester_department(self, r) -> str:
        p = getattr(r.requester, 'profile', None)
        return p.department.name if p and p.department else ''

    def get_decided_by_name(self, r) -> str:
        return r.decided_by.full_name if r.decided_by else ''

    def get_asset(self, r) -> dict | None:
        a = r.assignment.asset if r.assignment_id else None
        return {'id': a.pk, 'tag': a.tag, 'name': a.name} if a else None

    def validate_quantity(self, value):
        if not 1 <= value <= 100:
            raise serializers.ValidationError('Ask for between 1 and 100.')
        return value


class RequestDecisionSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True, default='')


class FulfilSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True, default='')
    asset = serializers.PrimaryKeyRelatedField(queryset=Asset.objects.all(), required=False, allow_null=True,
                                               help_text='Hand over this asset (it must be available).')
    due_back = serializers.DateField(required=False, allow_null=True)

    def validate_due_back(self, value):
        if value and value < timezone.localdate():
            raise serializers.ValidationError('Return date cannot be in the past.')
        return value
