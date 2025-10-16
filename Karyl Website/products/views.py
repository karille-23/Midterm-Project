from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.shortcuts import render
from .models import Lotion
from .serializers import TechnologySerializer


class TechnologyViewSet(viewsets.ModelViewSet):
    queryset = Lotion.objects.order_by('-created_at')
    serializer_class = TechnologySerializer
    permission_classes = [permissions.AllowAny]

    @action(detail=False, methods=['delete'], url_path='bulk-delete')
    def bulk_delete(self, request):
        count = Lotion.objects.count()
        Lotion.objects.all().delete()
        return Response({'deleted': count})


def directory(request):
    return render(request, 'products/directory.html')


