from django.utils import timezone
from rest_framework import serializers

from .models import Todo


class TodoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Todo
        fields = ['id', 'text', 'done', 'done_at', 'due_date', 'position', 'created_at']
        read_only_fields = ['done_at', 'position', 'created_at']

    def validate_text(self, value):
        value = ' '.join(value.split())
        if not value:
            raise serializers.ValidationError('Write something to do.')
        return value

    def update(self, instance, validated):
        if 'done' in validated and validated['done'] != instance.done:
            validated['done_at'] = timezone.now() if validated['done'] else None
        return super().update(instance, validated)


class ReorderSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), max_length=500)
