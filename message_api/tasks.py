from celery import shared_task

from message_api.services import sending


@shared_task(
    name="message_api.send_message", queue="kreach-send", ignore_result=True,
    acks_late=False, soft_time_limit=60, time_limit=90)
def send_message(message_id):
    sending.process(message_id)


@shared_task(name="message_api.recover_messages", ignore_result=True)
def recover_messages():
    sending.recover()
