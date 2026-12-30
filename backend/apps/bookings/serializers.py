from rest_framework import serializers

_LOCAL_METADATA_FIELDS = (
    "customer_name",
    "customer_mobile",
    "service",
    "package_name",
    "estimated_fare",
    "flight_number",
)


class BookingLocationSerializer(serializers.Serializer):
    address = serializers.CharField(max_length=500)
    latitude = serializers.FloatField(required=False)
    longitude = serializers.FloatField(required=False)
    city = serializers.CharField(max_length=120, required=False, allow_null=True, allow_blank=True)


class LatLngSerializer(serializers.Serializer):
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()


class BookingCreateSerializer(serializers.Serializer):
    """Validates `POST /booking` payload. `package_id` is strictly required."""

    package_id = serializers.IntegerField(min_value=1)
    start_ts = serializers.DateTimeField()
    return_ts = serializers.DateTimeField(required=False, allow_null=True)
    start_location = BookingLocationSerializer()
    drop_location = BookingLocationSerializer(required=False, allow_null=True)
    visit_locations = BookingLocationSerializer(many=True, required=False)
    passengers = serializers.IntegerField(min_value=1, required=False)
    luggage = serializers.IntegerField(min_value=0, required=False)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)

    # Local-only metadata saved to Excel (stripped before forwarding to Pronto).
    customer_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    customer_mobile = serializers.CharField(max_length=32, required=False, allow_blank=True)
    service = serializers.CharField(max_length=64, required=False, allow_blank=True)
    package_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    estimated_fare = serializers.FloatField(min_value=0, required=False, allow_null=True)
    flight_number = serializers.CharField(max_length=32, required=False, allow_blank=True)

    def validate(self, attrs):
        start_ts = attrs.get("start_ts")
        return_ts = attrs.get("return_ts")
        if return_ts and start_ts and return_ts <= start_ts:
            raise serializers.ValidationError({"return_ts": "Return time must be after pickup time."})
        return attrs

    def to_provider_payload(self) -> dict:
        data = {k: v for k, v in self.validated_data.items() if k not in _LOCAL_METADATA_FIELDS}
        data["start_ts"] = data["start_ts"].isoformat().replace("+00:00", "Z")
        if data.get("return_ts"):
            data["return_ts"] = data["return_ts"].isoformat().replace("+00:00", "Z")
        else:
            data.pop("return_ts", None)
        if data.get("drop_location") is None:
            data.pop("drop_location", None)
        return data


class EnquiryCreateSerializer(serializers.Serializer):
    """Validates `POST /enquiry` payload (`package_id` is optional for Get a Fare)."""

    enquiry = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    trip_type = serializers.CharField(max_length=64)
    start_ts = serializers.DateTimeField()
    return_ts = serializers.DateTimeField(required=False, allow_null=True)
    start_location = LatLngSerializer(required=False, allow_null=True)
    start_location_address = serializers.CharField(max_length=500)
    drop_location = LatLngSerializer(required=False, allow_null=True)
    drop_location_address = serializers.CharField(max_length=500, required=False, allow_blank=True)
    vehicle_category = serializers.CharField(max_length=120, required=False, allow_blank=True)
    visit_locations = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        required=False,
    )
    passengers = serializers.IntegerField(min_value=1, required=False)
    luggage = serializers.IntegerField(min_value=0, required=False)
    package_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)

    # Local-only metadata saved to Excel (stripped before forwarding to Pronto).
    customer_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    customer_mobile = serializers.CharField(max_length=32, required=False, allow_blank=True)
    service = serializers.CharField(max_length=64, required=False, allow_blank=True)
    package_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    estimated_fare = serializers.FloatField(min_value=0, required=False, allow_null=True)
    flight_number = serializers.CharField(max_length=32, required=False, allow_blank=True)

    def validate(self, attrs):
        start_ts = attrs.get("start_ts")
        return_ts = attrs.get("return_ts")
        if return_ts and start_ts and return_ts <= start_ts:
            raise serializers.ValidationError({"return_ts": "Return time must be after pickup time."})
        return attrs

    def to_provider_payload(self) -> dict:
        data = {k: v for k, v in self.validated_data.items() if k not in _LOCAL_METADATA_FIELDS}
        data["start_ts"] = data["start_ts"].isoformat().replace("+00:00", "Z")
        if data.get("return_ts"):
            data["return_ts"] = data["return_ts"].isoformat().replace("+00:00", "Z")
        else:
            data.pop("return_ts", None)
        if not data.get("enquiry"):
            data["enquiry"] = f"{data['trip_type']} fare enquiry"
        for optional_key in ("start_location", "drop_location", "package_id"):
            if data.get(optional_key) is None:
                data.pop(optional_key, None)
        return data
