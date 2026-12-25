# Design patterns

How to apply the structure in [architecture.md](architecture.md). Examples are
illustrative; names are settled when the code is written.

Use a pattern when its "when" applies. Do not add layers in advance.

## 1. Service layer

**When:** any state change or multi-step operation. Views validate, call one
service and serialise the result.

```python
# campaign_api/services/campaigns.py
@transaction.atomic
def schedule(*, brand, campaign_id, at, user):
    campaign = (
        Campaign.objects.select_for_update()
        .get(brand=brand, pk=campaign_id)
    )
    campaign.schedule(at=at, user=user)
    return campaign
```

**Avoid:** business rules in views, serializers or `Model.save()`; services
that receive a `request`.

## 2. Brand scoping

**When:** every brand-owned resource. One base class resolves the brand from
the URL, checks membership and filters the queryset.

```python
class BrandScopedViewSet(ModelViewSet):
    required_roles = {}  # action -> minimum role

    def get_queryset(self):
        return super().get_queryset().filter(brand=self.brand)

    def perform_create(self, serializer):
        serializer.save(brand=self.brand)
```

Related ids in a serializer are filtered by the same brand.

**Avoid:** `Model.objects.get(pk=...)` without the brand; taking the brand from
the request body.

## 3. Provider strategy

**When:** talking to any SMS or email provider. One interface per channel,
chosen from a registry by the sender account.

```python
class Provider(ABC):
    @abstractmethod
    def send(self, message, account) -> SendResult: ...


class SendError(Exception):
    def __init__(self, detail, *, retry_safe):
        super().__init__(detail)
        self.retry_safe = retry_safe  # True only if certainly not accepted


PROVIDERS = {"console": ConsoleProvider, "smtp": SmtpProvider}
```

**Avoid:** `if provider == ...` outside the registry; letting provider
exceptions or credentials reach responses or logs.

## 4. State transitions in one place

**When:** campaign and message status. Each transition is a named method that
checks the current status.

```python
def schedule(self, *, at, user):
    if self.status not in (Status.DRAFT, Status.SCHEDULED):
        raise ValidationError("This campaign can no longer be scheduled.")
    self.status, self.scheduled_at, self.updated_by = Status.SCHEDULED, at, user
    self.save(update_fields=[
        "status", "scheduled_at", "updated_by", "updated_at"])
```

**Avoid:** assigning `status` elsewhere.

## 5. Atomic claim

**When:** a worker takes ownership of a message. The database decides the
winner.

```python
claimed = Message.objects.filter(pk=pk, status=Status.QUEUED).update(
    status=Status.SENDING, updated_at=timezone.now())
if not claimed:
    return
```

**Avoid:** reading the status, then saving it.

## 6. Lock, then change the locked row

**When:** an update can race with a worker or another user. Load with
`select_for_update()` inside a transaction, check, and modify **that**
instance.

**Avoid:** locking one instance and saving another that was read earlier, which
silently overwrites newer values. In DRF, assign the locked object to
`serializer.instance` before `save()`.

## 7. Enqueue after commit

**When:** a task depends on rows written in the current transaction.

```python
transaction.on_commit(lambda: send_message.delay(message.pk))
```

Task arguments are ids. The task reads everything else from the database, so
recovery can repeat it.

**Avoid:** passing content or context only through the task.

## 8. Write-only secrets

**When:** provider credentials.

```python
password = serializers.CharField(write_only=True, required=False)
has_password = serializers.BooleanField(read_only=True)
```

Leaving the field out of an update keeps the stored value.

## Do not use

- Signals for business logic. Call the service explicitly.
- A repository layer over the Django ORM.
- Separate SMS and email copies of campaign or message code.
- Base classes or interfaces with only one foreseeable implementation,
  except the provider interface.
