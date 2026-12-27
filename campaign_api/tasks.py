from celery import shared_task

from campaign_api.services import lifecycle


@shared_task(name="campaign_api.dispatch_campaigns", ignore_result=True)
def dispatch_campaigns():
    lifecycle.dispatch()
