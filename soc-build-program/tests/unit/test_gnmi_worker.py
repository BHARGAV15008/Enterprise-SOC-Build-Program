"""tests.unit.test_gnmi_worker — gNMI background worker tests."""
from __future__ import annotations

import asyncio
import pytest

from discovery.gnmi.client import GNMIClient, GNMIConfig, GNMISubscription
from discovery.gnmi.worker import GNMIWorker


@pytest.fixture
def mock_worker():
    """A gNMI worker in mock mode (no real device needed)."""
    return GNMIWorker(
        device_id="sw1",
        host="mock-device",
        mock_mode=True,
    )


class TestGNMIWorker:
    def test_worker_creation(self, mock_worker):
        assert mock_worker.device_id == "sw1"
        assert mock_worker.mock_mode is True
        assert len(mock_worker.subscriptions) == 0

    def test_add_subscription(self, mock_worker):
        mock_worker.add_subscription(
            "/interfaces/interface[name=eth0]/state/counters/in-octets",
            sample_interval=1.0,
        )
        assert len(mock_worker.subscriptions) == 1
        assert mock_worker.subscriptions[0].path == "/interfaces/interface[name=eth0]/state/counters/in-octets"

    def test_add_multiple_subscriptions(self, mock_worker):
        mock_worker.add_subscription("/interfaces/interface[name=eth0]/state/counters/in-octets")
        mock_worker.add_subscription("/interfaces/interface[name=eth0]/state/counters/out-octets")
        mock_worker.add_subscription("/components/component[name=CPU]/cpu/utilization/state/instant")
        assert len(mock_worker.subscriptions) == 3

    @pytest.mark.asyncio
    async def test_worker_start_stop(self, mock_worker):
        mock_worker.add_subscription("/test/path", sample_interval=0.1)
        mock_worker.max_updates_per_subscription = 3  # stop after 3 updates
        await mock_worker.start()
        assert mock_worker._running is True
        assert mock_worker._stats["subscriptions_active"] == 1
        # Wait for updates to flow
        await asyncio.sleep(0.5)
        await mock_worker.stop()
        assert mock_worker._running is False
        assert mock_worker._stats["subscriptions_active"] == 0
        assert mock_worker._stats["updates_received"] > 0

    @pytest.mark.asyncio
    async def test_worker_callback_called(self, mock_worker):
        """The on_update callback should be called for each update."""
        received_updates = []
        def callback(metric):
            received_updates.append(metric)
        mock_worker.on_update = callback
        mock_worker.add_subscription("/test/path", sample_interval=0.05)
        mock_worker.max_updates_per_subscription = 5
        await mock_worker.start()
        await asyncio.sleep(0.5)
        await mock_worker.stop()
        assert len(received_updates) > 0
        assert "metric_name" in received_updates[0]
        assert "device_id" in received_updates[0]

    @pytest.mark.asyncio
    async def test_worker_async_callback(self, mock_worker):
        """Async callbacks should be awaited."""
        received_updates = []
        async def async_callback(metric):
            received_updates.append(metric)
        mock_worker.on_update = async_callback
        mock_worker.add_subscription("/test/path", sample_interval=0.05)
        mock_worker.max_updates_per_subscription = 3
        await mock_worker.start()
        await asyncio.sleep(0.5)
        await mock_worker.stop()
        assert len(received_updates) > 0

    @pytest.mark.asyncio
    async def test_worker_stats(self, mock_worker):
        mock_worker.add_subscription("/test/path", sample_interval=0.05)
        mock_worker.max_updates_per_subscription = 5
        await mock_worker.start()
        await asyncio.sleep(0.5)
        await mock_worker.stop()
        status = mock_worker.status()
        assert status["device_id"] == "sw1"
        assert status["mock_mode"] is True
        assert status["subscriptions"] == 1
        assert status["stats"]["updates_received"] > 0
        assert status["stats"]["updates_written"] > 0

    @pytest.mark.asyncio
    async def test_worker_multiple_subscriptions(self, mock_worker):
        """Multiple subscriptions should each receive updates."""
        mock_worker.add_subscription("/path1", sample_interval=0.05)
        mock_worker.add_subscription("/path2", sample_interval=0.05)
        mock_worker.max_updates_per_subscription = 3
        await mock_worker.start()
        assert mock_worker._stats["subscriptions_active"] == 2
        await asyncio.sleep(0.5)
        await mock_worker.stop()
        # Each subscription should have received updates
        assert mock_worker._stats["updates_received"] >= 6  # 3 per subscription × 2

    @pytest.mark.asyncio
    async def test_worker_stop_cancels_tasks(self, mock_worker):
        mock_worker.add_subscription("/test/path", sample_interval=0.1)
        await mock_worker.start()
        assert len(mock_worker._tasks) == 1
        await mock_worker.stop()
        assert len(mock_worker._tasks) == 0
