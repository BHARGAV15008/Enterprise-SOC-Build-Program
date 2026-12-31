"""tests.unit.test_notification_service — Push notification service tests."""
from __future__ import annotations

import pytest
import pytest_asyncio

from enterprise.notification_service import (
    NotificationService, PushSubscription, NotificationPreferences, Notification,
)


@pytest.fixture
def service():
    return NotificationService(vapid_private_key="")


class TestPushSubscription:
    def test_register_subscription(self, service):
        sub = service.register_subscription(
            endpoint="https://fcm.googleapis.com/test",
            keys={"p256dh": "key1", "auth": "key2"},
            user_id="analyst1",
            tenant_id="orga-acme",
            device_name="iPhone 15",
        )
        assert isinstance(sub, PushSubscription)
        assert sub.user_id == "analyst1"
        assert sub.active is True
        assert sub.device_name == "iPhone 15"

    def test_unregister_subscription(self, service):
        sub = service.register_subscription(
            endpoint="https://fcm.googleapis.com/test",
            keys={"p256dh": "k", "auth": "k"},
            user_id="analyst1",
        )
        success = service.unregister_subscription(sub.subscription_id)
        assert success is True
        assert service._subscriptions[sub.subscription_id].active is False

    def test_list_subscriptions(self, service):
        service.register_subscription(endpoint="ep1", keys={}, user_id="u1", device_name="Phone")
        service.register_subscription(endpoint="ep2", keys={}, user_id="u2", device_name="Desktop")
        all_subs = service.list_subscriptions()
        assert len(all_subs) == 2
        u1_subs = service.list_subscriptions(user_id="u1")
        assert len(u1_subs) == 1


class TestNotificationPreferences:
    def test_default_preferences(self, service):
        prefs = service.get_preferences("analyst1")
        assert prefs.min_severity == "high"
        assert prefs.push_enabled is True
        assert prefs.incident_open is True

    def test_update_preferences(self, service):
        prefs = NotificationPreferences(
            user_id="analyst1",
            min_severity="critical",
            push_enabled=False,
        )
        service.set_preferences("analyst1", prefs)
        fetched = service.get_preferences("analyst1")
        assert fetched.min_severity == "critical"
        assert fetched.push_enabled is False

    def test_preferences_to_dict(self):
        prefs = NotificationPreferences(user_id="test")
        d = prefs.to_dict()
        assert "min_severity" in d
        assert "push_enabled" in d
        assert "quiet_hours_start" in d


class TestNotificationCreation:
    def test_create_notification(self, service):
        notif = service.create_notification(
            title="Critical: LSASS access",
            body="Non-Microsoft process accessed LSASS memory",
            severity="critical",
            url="/incidents/inc-abc",
        )
        assert isinstance(notif, Notification)
        assert notif.title == "Critical: LSASS access"
        assert notif.severity == "critical"
        assert notif.dispatched is False
        assert "incident" in notif.tag or notif.tag == ""

    def test_notification_to_push_payload(self, service):
        notif = service.create_notification(
            title="Test", body="Body", severity="high",
            url="/test", tag="incident-1",
        )
        payload = notif.to_push_payload()
        assert "notification" in payload
        assert payload["notification"]["title"] == "Test"
        assert payload["notification"]["data"]["url"] == "/test"
        assert "actions" in payload["notification"]

    def test_notification_has_actions(self, service):
        notif = service.create_notification(title="T", body="B")
        payload = notif.to_push_payload()
        actions = payload["notification"]["actions"]
        assert any(a["action"] == "acknowledge" for a in actions)
        assert any(a["action"] == "view" for a in actions)


class TestNotificationDispatch:
    @pytest.mark.asyncio
    async def test_dispatch_no_subscriptions(self, service):
        notif = service.create_notification(title="T", body="B")
        result = await service.dispatch(notif)
        assert result["delivered"] == 0
        assert result["no_subscriptions"] is True

    @pytest.mark.asyncio
    async def test_dispatch_to_registered_device(self, service):
        service.register_subscription(
            endpoint="https://fcm.googleapis.com/test",
            keys={"p256dh": "k", "auth": "k"},
            user_id="analyst1",
        )
        notif = service.create_notification(title="Critical Alert", body="Test", severity="critical")
        result = await service.dispatch(notif, user_id="analyst1")
        assert result["delivered"] >= 1

    @pytest.mark.asyncio
    async def test_dispatch_respects_severity_filter(self, service):
        """If user's min_severity is 'critical', low alerts should be skipped."""
        service.register_subscription(
            endpoint="ep", keys={}, user_id="analyst1",
        )
        service.set_preferences("analyst1", NotificationPreferences(
            user_id="analyst1", min_severity="critical",
        ))
        notif = service.create_notification(title="Low", body="B", severity="low")
        result = await service.dispatch(notif, user_id="analyst1")
        assert "skipped" in result

    @pytest.mark.asyncio
    async def test_dispatch_respects_push_disabled(self, service):
        """If push is disabled, notification should be skipped."""
        service.register_subscription(endpoint="ep", keys={}, user_id="u1")
        service.set_preferences("u1", NotificationPreferences(
            user_id="u1", push_enabled=False,
        ))
        notif = service.create_notification(title="T", body="B", severity="critical")
        result = await service.dispatch(notif, user_id="u1")
        assert "skipped" in result

    @pytest.mark.asyncio
    async def test_dispatch_incident_notification(self, service):
        """Convenience method for incident notifications."""
        service.register_subscription(
            endpoint="ep", keys={"p256dh": "k", "auth": "k"},
            user_id="analyst1",
        )
        result = await service.dispatch_incident_notification(
            incident_id="inc-abc",
            title="Critical: Ransomware detected",
            body="Mass file rename with .enc extension on app-server-01",
            severity="critical",
            user_id="analyst1",
        )
        assert result["delivered"] >= 1

    @pytest.mark.asyncio
    async def test_notification_marked_dispatched(self, service):
        service.register_subscription(endpoint="ep", keys={}, user_id="u1")
        notif = service.create_notification(title="T", body="B", severity="high")
        await service.dispatch(notif, user_id="u1")
        assert notif.dispatched is True
        assert notif.dispatched_at is not None


class TestNotificationQueries:
    def test_get_notifications(self, service):
        service.create_notification(title="N1", body="B1")
        service.create_notification(title="N2", body="B2")
        notifs = service.get_notifications()
        assert len(notifs) == 2
        assert notifs[-1]["title"] == "N2"

    def test_get_notifications_limit(self, service):
        for i in range(10):
            service.create_notification(title=f"N{i}", body="B")
        notifs = service.get_notifications(limit=5)
        assert len(notifs) == 5

    def test_status(self, service):
        service.register_subscription(endpoint="ep", keys={}, user_id="u1")
        status = service.status()
        assert "active_subscriptions" in status
        assert status["active_subscriptions"] == 1
        assert "stats" in status
