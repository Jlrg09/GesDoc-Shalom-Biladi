from django.urls import reverse
from rest_framework import serializers

from .file_security import (
    _upload_name_parts,
    scan_upload,
    standardized_upload_name,
    validate_upload_content,
)


class ProtectedFileModelSerializer(serializers.ModelSerializer):
    protected_file_field = None
    protected_file_route = None

    def validate(self, attrs):
        attrs = super().validate(attrs)
        field_name = self.protected_file_field
        upload = attrs.get(field_name) if field_name else None
        if upload is None:
            return attrs

        try:
            validate_upload_content(upload)
            scan_upload(upload)
        except serializers.ValidationError as error:
            raise serializers.ValidationError({field_name: error.detail}) from error

        file_type, name = _upload_name_parts(self, attrs)
        upload.name = standardized_upload_name(file_type, name, upload.name)
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        file_field = getattr(instance, self.protected_file_field) if self.protected_file_field else None
        if not file_field:
            return data
        url = reverse(self.protected_file_route, kwargs={"pk": instance.pk})
        request = self.context.get("request")
        data[self.protected_file_field] = request.build_absolute_uri(url) if request else url
        return data
