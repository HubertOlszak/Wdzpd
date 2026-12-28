from rest_framework import serializers

from .models import DUPLICATE_NAME, Category, Skill, normalize_name


class DictionaryEntrySerializer(serializers.ModelSerializer):
    def validate_name(self, name):
        name = normalize_name(name)
        same = self.Meta.model.objects.filter(name__iexact=name)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError(DUPLICATE_NAME)
        return name


class SkillSerializer(DictionaryEntrySerializer):
    class Meta:
        model = Skill
        fields = ["id", "name"]


class CategorySerializer(DictionaryEntrySerializer):
    class Meta:
        model = Category
        fields = ["id", "name"]
