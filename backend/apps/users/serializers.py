import json
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    """Public sign-up. Always creates a `guest` (role/is_staff are not accepted fields)."""

    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'first_name', 'last_name']
        extra_kwargs = {
            'password': {'write_only': True},
            'username': {'required': False},
            'first_name': {'required': False},
            'last_name': {'required': False},
        }

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return value

    def validate(self, attrs):
        try:
            validate_password(attrs['password'], user=User(
                email=attrs['email'], username=attrs.get('username', ''),
                first_name=attrs.get('first_name', ''), last_name=attrs.get('last_name', ''),
            ))
        except DjangoValidationError as e:
            raise serializers.ValidationError({'password': list(e.messages)})
        return attrs

    def create(self, validated_data):
        base = validated_data.get('username') or validated_data['email'].split('@')[0][:140] or 'user'
        username, n = base, 1
        while User.objects.filter(username=username).exists():  # alice@a.com and alice@b.com must not 500
            n += 1
            username = f'{base}{n}'

        return User.objects.create_user(
            username=username,
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data.get('first_name', '').strip(),
            last_name=validated_data.get('last_name', '').strip(),
        )


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)

    INVALID = 'This reset link is invalid or has expired. Request a new one.'

    def validate(self, attrs):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_str
        from django.utils.http import urlsafe_base64_decode
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(attrs['uid'])), is_active=True)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            user = None
        if user is None or not default_token_generator.check_token(user, attrs['token']):
            raise serializers.ValidationError({'token': self.INVALID})
        try:
            validate_password(attrs['new_password'], user=user)
        except DjangoValidationError as e:
            raise serializers.ValidationError({'new_password': list(e.messages)})
        attrs['user'] = user
        return attrs

PREFERENCE_KEYS = {'template', 'dashboard', 'clocks'}
THEME_TEMPLATES = ['ledger', 'glacier', 'rhododendron', 'terai', 'midnight', 'contrast']


class MeSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    department = serializers.SerializerMethodField()
    designation = serializers.SerializerMethodField()
    photo = serializers.SerializerMethodField()
    ai = serializers.SerializerMethodField()
    server = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'username', 'first_name', 'last_name', 'full_name',
            'role', 'clearance', 'is_staff', 'department', 'designation', 'photo', 'theme', 'preferences', 'ai', 'server',
        ]
        read_only_fields = ['id', 'email', 'username', 'role', 'clearance', 'is_staff']

    def validate_preferences(self, value):
        """Merged into what is stored, so a client can PATCH one key. Only known keys, small values."""
        if not isinstance(value, dict) or set(value) - PREFERENCE_KEYS:
            raise serializers.ValidationError(f'Use only: {", ".join(sorted(PREFERENCE_KEYS))}.')
        if 'template' in value and value['template'] not in THEME_TEMPLATES:
            raise serializers.ValidationError({'template': f'Choose one of: {", ".join(THEME_TEMPLATES)}.'})
        if 'clocks' in value and not isinstance(value['clocks'], bool):
            raise serializers.ValidationError({'clocks': 'Use true or false.'})
        if 'dashboard' in value:
            d = value['dashboard']
            ok = isinstance(d, dict) and set(d) <= {'order', 'hidden', 'size'}
            ok = ok and all(isinstance(d.get(k, []), list) and all(isinstance(i, str) and len(i) <= 40 for i in d.get(k, []))
                            for k in ('order', 'hidden'))
            ok = ok and isinstance(d.get('size', {}), dict) and all(
                isinstance(k, str) and len(k) <= 40 and v in (1, 2, 3) for k, v in d.get('size', {}).items())
            if not ok or len(d.get('order', [])) > 50:
                raise serializers.ValidationError({'dashboard': 'Send {order: [ids], hidden: [ids], size: {id: 1|2|3}}.'})
        merged = {**(self.instance.preferences if self.instance else {}), **value}
        if len(json.dumps(merged)) > 8000:
            raise serializers.ValidationError('Preferences are too large.')
        return merged

    def _profile(self, user):
        return getattr(user, 'profile', None)

    def get_ai(self, user) -> dict:
        from apps.ai.access import flags
        return flags(user)

    def get_server(self, user) -> dict:
        """Server health: on the access list (see and operate), and whether they manage that list."""
        from apps.server.services import can_manage_access, has_access
        return {'access': has_access(user), 'manage': can_manage_access(user)}

    def get_department(self, user):
        p = self._profile(user)
        return {'id': p.department_id, 'name': p.department.name} if p and p.department else None

    def get_designation(self, user):
        p = self._profile(user)
        return p.designation if p else ''

    def get_photo(self, user):
        p = self._profile(user)
        if not (p and p.photo):
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(p.photo.url) if request else p.photo.url
