"""Eksport danych konta (założenia, punkt 3.4): wszystko, co system wie o użytkowniku."""

from allauth.socialaccount.models import SocialAccount
from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from organizations.models import Membership, Organization
from signups.serializers import SignupSerializer

from .serializers import UserSerializer


class ExportGoogleAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = SocialAccount
        fields = ["uid", "extra_data", "date_joined", "last_login"]
        read_only_fields = fields
        extra_kwargs = {
            "date_joined": {"help_text": "Kiedy połączono z kontem."},
            "extra_data": {"help_text": "Dane otrzymane od Google."},
        }


class ExportOrganizationSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="organization.id")
    name = serializers.CharField(source="organization.name")
    status = serializers.ChoiceField(
        source="organization.status", choices=Organization.Status.choices
    )

    class Meta:
        model = Membership
        fields = ["id", "name", "status", "joined_at"]
        read_only_fields = fields


class UserExportSerializer(UserSerializer):
    """Konto i profil w tej samej postaci co w `/auth/user/`, więc nowe pola trafią tu same."""

    exported_at = serializers.SerializerMethodField()
    google_accounts = ExportGoogleAccountSerializer(source="socialaccount_set", many=True)
    signups = serializers.SerializerMethodField(help_text="Wszystkie zgłoszenia, od najstarszego.")
    organizations = serializers.SerializerMethodField(
        help_text="Organizacje, w których użytkownik jest organizatorem."
    )

    class Meta(UserSerializer.Meta):
        fields = [
            "exported_at",
            *UserSerializer.Meta.fields,
            "terms_accepted_at",
            "date_joined",
            "last_login",
            "google_accounts",
            "signups",
            "organizations",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.DateTimeField)
    def get_exported_at(self, user):
        return serializers.DateTimeField().to_representation(timezone.now())

    @extend_schema_field(SignupSerializer(many=True))
    def get_signups(self, user):
        signups = user.signups.select_related("event__organization").with_waitlist_position()
        return SignupSerializer(signups, many=True, context=self.context).data

    @extend_schema_field(ExportOrganizationSerializer(many=True))
    def get_organizations(self, user):
        memberships = user.membership_set.select_related("organization").order_by("joined_at")
        return ExportOrganizationSerializer(memberships, many=True).data
