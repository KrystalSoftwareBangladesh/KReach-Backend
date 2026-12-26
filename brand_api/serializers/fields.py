from rest_framework import serializers

from brand_api.models import Role

ROLE_NAMES = {role.value: role.name.lower() for role in Role}


class RoleField(serializers.ChoiceField):
    """Roles travel as names: viewer, editor, sender, admin."""

    def __init__(self, **kwargs):
        super().__init__(choices=list(ROLE_NAMES.values()), **kwargs)

    def to_internal_value(self, data):
        return Role[super().to_internal_value(data).upper()]

    def to_representation(self, value):
        return ROLE_NAMES[value]
