from celery import shared_task


@shared_task
def ping():
    """Test task. Proves that a worker picks up and runs tasks."""
    return "pong"
