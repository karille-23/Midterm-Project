from rest_framework import serializers
from .models import Lotion


class TechnologySerializer(serializers.ModelSerializer):
    class Meta:
        model = Lotion
        # Only expose the required fields for Technology: name, brand, price
        fields = ['id', 'name', 'brand', 'price']


