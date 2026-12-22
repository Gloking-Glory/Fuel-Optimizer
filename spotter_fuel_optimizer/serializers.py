from rest_framework import serializers


class FuelOptimizationRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
    )
    destination = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
    )

    def validate_origin(self, value: str) -> str:
        if not value:
            raise serializers.ValidationError(
                "Origin cannot be empty."
            )
        return value

    def validate_destination(self, value: str) -> str:
        if not value:
            raise serializers.ValidationError(
                "Destination cannot be empty."
            )
        return value
