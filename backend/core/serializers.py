from django.contrib.gis.geos import Point
from rest_framework import serializers


class PointSerializer(serializers.Serializer):
    """Punkt na mapie jako `{"lat": 51.207, "lng": 16.161}`, czyli tak, jak przyjmuje go Leaflet."""

    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)

    def to_internal_value(self, data):
        values = super().to_internal_value(data)
        # Przy PATCH DRF pomija brakujące pola także tutaj, a pół punktu nie ma sensu.
        missing = self.fields.keys() - values.keys()
        if missing:
            raise serializers.ValidationError(
                {name: [self.fields[name].error_messages["required"]] for name in missing}
            )
        return Point(values["lng"], values["lat"], srid=4326)

    def to_representation(self, point):
        return {"lat": point.y, "lng": point.x}
