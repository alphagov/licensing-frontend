import logging

from django.http import JsonResponse

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


# @require_POST
def callback(request):
    try:
        logger.error(request.get_host())
        return JsonResponse(status=200, data="Hit mock worldpay callback url", safe=False)
    except Exception as ex:
        logger.error(ex)
        return JsonResponse(status=500, data="Hitting exception from button click! in the callback", safe=False)
