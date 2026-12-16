from copy import deepcopy

from django.conf import settings
from rest_framework import serializers

from .models import ProyectoComercial, VacanteComercial


LANGUAGE_FIELDS = {
    VacanteComercial: ("title", "requirements", "contract_type"),
    ProyectoComercial: ("area", "norm", "title", "short", "scope"),
}
TRANSLATION_MODES = (("asincrono", "Asíncrono"), ("inmediato", "Inmediato"))


class ContenidoTraducibleSerializer(serializers.ModelSerializer):
    auto_traducir = serializers.BooleanField(write_only=True, required=False, default=False)
    modo_traduccion = serializers.ChoiceField(
        choices=TRANSLATION_MODES, write_only=True, required=False, default="asincrono"
    )
    idiomas_destino = serializers.ListField(
        child=serializers.CharField(max_length=12), read_only=True
    )
    campos_traducidos_automaticamente = serializers.JSONField(read_only=True)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        auto_traducir = attrs.pop("auto_traducir", False)
        modo_traduccion = attrs.pop("modo_traduccion", "asincrono")
        base_language = attrs.get(
            "idioma_base",
            self.instance.idioma_base if self.instance else settings.TRANSLATION_BASE_LANGUAGE,
        )
        active_languages = set(settings.TRANSLATION_ACTIVE_LANGUAGES)
        if base_language not in active_languages:
            raise serializers.ValidationError({
                "idioma_base": "El idioma base debe estar activo en la plataforma."
            })

        model = self.instance.__class__ if self.instance else self.Meta.model
        for field in LANGUAGE_FIELDS[model]:
            translations = attrs.get(field)
            if translations is None:
                if self.instance is None:
                    raise serializers.ValidationError({field: "Este campo es obligatorio."})
                continue
            if not isinstance(translations, dict):
                raise serializers.ValidationError({field: "Debe ser un objeto por idioma."})
            unsupported = set(translations) - active_languages
            if unsupported:
                raise serializers.ValidationError({
                    field: "Incluye idiomas que no están activos en la plataforma."
                })
            if not any(
                isinstance(value, str) and value.strip()
                for value in translations.values()
            ):
                if self.instance is None:
                    raise serializers.ValidationError({
                        field: "Incluye al menos un texto fuente no vacío."
                    })

        attrs["idioma_base"] = base_language
        self.context["opciones_traduccion"] = {
            "auto_traducir": auto_traducir,
            "modo_traduccion": modo_traduccion,
            "idioma_base": base_language,
            "idiomas_destino": sorted(active_languages - {base_language}),
        }
        return attrs

    def create(self, validated_data):
        return super().create(validated_data)

    def update(self, instance, validated_data):
        generated = deepcopy(instance.campos_traducidos_automaticamente)
        for field in LANGUAGE_FIELDS[type(instance)]:
            incoming = validated_data.get(field)
            if incoming is None:
                continue
            merged = deepcopy(getattr(instance, field))
            field_generated = generated.setdefault(field, {})
            for language, value in incoming.items():
                if not isinstance(value, str) or not value.strip():
                    continue
                old_value = merged.get(language, "")
                if value.strip() != old_value:
                    field_generated.pop(language, None)
                merged[language] = value.strip()
            validated_data[field] = merged
            if not field_generated:
                generated.pop(field, None)
        validated_data["campos_traducidos_automaticamente"] = generated
        return super().update(instance, validated_data)


class VacanteComercialSerializer(ContenidoTraducibleSerializer):
    class Meta:
        model = VacanteComercial
        fields = [
            "id", "area", "location", "title", "requirements", "contract_type",
            "status", "idioma_base", "idiomas_destino", "estado_traduccion",
            "traducido_automaticamente", "campos_traducidos_automaticamente",
            "error_traduccion", "created_at", "updated_at", "creado_por",
            "actualizado_por", "auto_traducir", "modo_traduccion",
        ]
        read_only_fields = [
            "id", "estado_traduccion", "traducido_automaticamente",
            "campos_traducidos_automaticamente", "error_traduccion",
            "created_at", "updated_at", "creado_por", "actualizado_por",
        ]


class ProyectoComercialSerializer(ContenidoTraducibleSerializer):
    class Meta:
        model = ProyectoComercial
        fields = [
            "id", "category", "status", "location", "area", "norm", "year",
            "title", "short", "scope", "visibility", "idioma_base",
            "idiomas_destino", "estado_traduccion", "traducido_automaticamente",
            "campos_traducidos_automaticamente", "error_traduccion", "created_at",
            "updated_at", "creado_por", "actualizado_por", "auto_traducir",
            "modo_traduccion",
        ]
        read_only_fields = [
            "id", "estado_traduccion", "traducido_automaticamente",
            "campos_traducidos_automaticamente", "error_traduccion",
            "created_at", "updated_at", "creado_por", "actualizado_por",
        ]
