from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers

from core.uploads import name_by_format

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """The logged-in user's own data. Do not use it for other users: it exposes the email."""

    class Meta:
        model = User
        fields = ["id", "username", "email", "country", "avatar", "date_joined"]
        read_only_fields = fields


MAX_AVATAR_SIZE = 2 * 1024 * 1024
AVATAR_FORMATS = {"JPEG", "PNG", "WEBP"}


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """What a user can change about themselves. The name and email are not editable here."""

    avatar = serializers.ImageField(required=False)
    remove_avatar = serializers.BooleanField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ["avatar", "country", "remove_avatar"]

    def validate_avatar(self, value):
        if value.size > MAX_AVATAR_SIZE:
            raise serializers.ValidationError("Zdjęcie nie może być większe niż 2 MB.")
        # Django has already checked that the file is an image and read its format.
        image_format = getattr(getattr(value, "image", None), "format", None)
        if image_format not in AVATAR_FORMATS:
            raise serializers.ValidationError("Dozwolone formaty zdjęcia: JPEG, PNG i WebP.")
        name_by_format(value)  # the extension comes from the format, not from the file's name
        return value

    def update(self, instance, validated_data):
        remove = validated_data.pop("remove_avatar", False)
        old_name = instance.avatar.name if instance.avatar else ""
        if remove and "avatar" not in validated_data:
            validated_data["avatar"] = ""
        user = super().update(instance, validated_data)
        new_name = user.avatar.name if user.avatar else ""
        if old_name and old_name != new_name:
            # The replaced or removed file would otherwise stay on disk.
            user.avatar.storage.delete(old_name)
        return user


class RegisterSerializer(serializers.ModelSerializer):
    # Declared explicitly so that uniqueness is checked only in validate_*() below
    # (case-insensitive, with Polish messages) and not by the model's own validators.
    username = serializers.CharField(max_length=150, validators=[User.username_validator])
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    class Meta:
        model = User
        fields = ["username", "email", "password", "country"]

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("Użytkownik o tej nazwie już istnieje.")
        return value

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Konto z tym adresem e-mail już istnieje.")
        return value

    def validate(self, attrs):
        candidate = User(username=attrs["username"], email=attrs["email"])
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages})
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                # create_user() hashes the password.
                return User.objects.create_user(**validated_data)
        except IntegrityError:
            # Another request took the username or email after validation.
            raise serializers.ValidationError({"detail": "Nazwa użytkownika lub adres e-mail są już zajęte."})


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    def validate(self, attrs):
        user = self._find_user(attrs["uid"])
        if user is None or not default_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError(
                "Link do zresetowania hasła jest nieprawidłowy lub wygasł."
            )
        try:
            validate_password(attrs["password"], user=user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages})
        attrs["user"] = user
        return attrs

    @staticmethod
    def _find_user(uid):
        try:
            return User.objects.get(pk=force_str(urlsafe_base64_decode(uid)), is_active=True)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return None


def check_current_password(user, value):
    if not user.check_password(value):
        raise serializers.ValidationError("Obecne hasło jest nieprawidłowe.")
    return value


class PasswordChangeSerializer(serializers.Serializer):
    """The logged-in user's new password. Needs the user in the context."""

    current_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    def validate_current_password(self, value):
        return check_current_password(self.context["user"], value)

    def validate(self, attrs):
        if attrs["new_password"] == attrs["current_password"]:
            raise serializers.ValidationError({"new_password": "Nowe hasło musi się różnić od obecnego."})
        try:
            validate_password(attrs["new_password"], user=self.context["user"])
        except DjangoValidationError as error:
            raise serializers.ValidationError({"new_password": error.messages})
        return attrs


class UsernameChangeSerializer(serializers.Serializer):
    """The logged-in user's new username, checked like at registration. Needs the user in the context."""

    username = serializers.CharField(max_length=150, validators=[User.username_validator])
    current_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    def validate_current_password(self, value):
        return check_current_password(self.context["user"], value)

    def validate_username(self, value):
        user = self.context["user"]
        if value == user.username:
            raise serializers.ValidationError("To jest już Twoja nazwa użytkownika.")
        # A change of letter case only ("maria" -> "Maria") is allowed.
        if User.objects.filter(username__iexact=value).exclude(pk=user.pk).exists():
            raise serializers.ValidationError("Użytkownik o tej nazwie już istnieje.")
        return value

    def save(self):
        user = self.context["user"]
        user.username = self.validated_data["username"]
        try:
            with transaction.atomic():
                user.save(update_fields=["username"])
        except IntegrityError:
            # Another request took the name after validation.
            raise serializers.ValidationError({"username": ["Użytkownik o tej nazwie już istnieje."]})
        return user
