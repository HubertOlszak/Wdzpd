"""Konta widziane przez administratora: tylko dane potrzebne do decyzji (założenia, punkt 3.4)."""

from django.db.models import Exists, OuterRef
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from organizations.models import Membership, Organization

from .models import User


class AdminUserSerializer(serializers.ModelSerializer):
    blocked = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "blocked",
            "is_staff",
            "is_superuser",
            "date_joined",
        ]
        read_only_fields = fields
        extra_kwargs = {
            "is_staff": {"help_text": "Rola administratora."},
            "is_superuser": {
                "help_text": "Konto założone w konsoli; API nie zmienia jego blokady ani roli."
            },
        }

    def get_blocked(self, user) -> bool:
        return not user.is_active


class AdminUserOrganizationSerializer(serializers.ModelSerializer):
    only_organizer = serializers.BooleanField(
        help_text="Organizacja nie ma innego organizatora z niezablokowanym kontem."
    )

    class Meta:
        model = Organization
        fields = ["id", "name", "status", "blocked_at", "only_organizer"]
        read_only_fields = fields


class AdminUserDetailSerializer(AdminUserSerializer):
    """Z organizacjami, żeby przed blokadą było widać, które zostaną bez organizatora."""

    organizations = serializers.SerializerMethodField()

    class Meta(AdminUserSerializer.Meta):
        fields = [*AdminUserSerializer.Meta.fields, "organizations"]
        read_only_fields = fields

    @extend_schema_field(AdminUserOrganizationSerializer(many=True))
    def get_organizations(self, user):
        others = Membership.objects.filter(
            organization=OuterRef("pk"), user__is_active=True
        ).exclude(user=user)
        organizations = user.organizations.annotate(only_organizer=~Exists(others))
        return AdminUserOrganizationSerializer(organizations, many=True).data


class AdminUserFilterSerializer(serializers.Serializer):
    blocked = serializers.BooleanField(
        required=False, help_text="`true`: tylko zablokowane, `false`: tylko niezablokowane."
    )
    role = serializers.ChoiceField(
        choices=[("administrator", "administrator"), ("organizer", "organizator")],
        required=False,
        help_text="`administrator` albo `organizer`, czyli organizator dowolnej organizacji.",
    )
    organization = serializers.IntegerField(
        required=False, help_text="Id organizacji: tylko jej organizatorzy."
    )
