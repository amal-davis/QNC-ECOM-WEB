from django.http import HttpResponse, JsonResponse


def editor(request):
    return HttpResponse("fake planner editor")


def ping(request):
    return JsonResponse({"planner": "ok"})
