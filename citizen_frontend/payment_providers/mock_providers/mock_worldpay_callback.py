import logging

from django.http import JsonResponse
from django.views.decorators.http import require_POST

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@require_POST
def callback(request):
    try:
        return JsonResponse(status=200, data="Hit mock worldpay callback url", safe=False)
    except Exception as e:
        logger.error(e)
        return JsonResponse(status=500, data="Hitting exception from button click! in the callback", safe=False)
