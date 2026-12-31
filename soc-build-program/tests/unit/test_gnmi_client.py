"""tests.unit.test_gnmi_client — gNMI subscription client tests.

Tests the mock mode (no gRPC server needed) + path resolution + interface compliance.
"""
from __future__ import annotations

import asyncio
import pytest

from discovery.gnmi.client import GNMIClient, GNMIConfig, GNMISubscription, GNMIUpdate
from discovery.gnmi.paths import COMMON_PATHS, get_path_for_metric


class TestGNMIPaths:
    def test_interface_in_bytes_path(self):
        path = get_path_for_metric("interface.in.bytes", iface="eth0")
        assert "interfaces" in path
        assert "eth0" in path
        assert "in-octets" in path

    def test_cpu_usage_path(self):
        path = get_path_for_metric("cpu.usage", comp="CPU")
        assert "cpu" in path.lower()
        assert "utilization" in path

    def test_bgp_peer_state_path(self):
        path = get_path_for_metric("bgp.peer.state", peer="10.0.0.1")
        assert "bgp" in path
        assert "10.0.0.1" in path
        assert "session-state" in path

    def test_unknown_metric_returns_none(self):
        assert get_path_for_metric("nonexistent.metric") is None

    def test_all_common_paths_are_valid(self):
        """Every path in COMMON_PATHS should be a non-empty string."""
        for metric_name, path_template in COMMON_PATHS.items():
            assert isinstance(path_template, str)
            assert len(path_template) > 0
            assert path_template.startswith("/")


class TestGNMIClientMockMode:
    @pytest.fixture
    def mock_client(self):
        config = GNMIConfig(host="mock-device", insecure=True)
        return GNMIClient(config, mock_mode=True)

    @pytest.mark.asyncio
    async def test_connect_mock(self, mock_client):
        await mock_client.connect()
        assert mock_client.is_connected() is True

    @pytest.mark.asyncio
    async def test_disconnect_mock(self, mock_client):
        await mock_client.connect()
        await mock_client.disconnect()
        assert mock_client.is_connected() is False

    @pytest.mark.asyncio
    async def test_subscribe_yields_updates(self, mock_client):
        """The mock subscribe should yield GNMIUpdate objects."""
        await mock_client.connect()
        sub = GNMISubscription(
            path="/interfaces/interface[name=eth0]/state/counters/in-octets",
            mode="SAMPLE",
            sample_interval=0.1,
        )
        updates = []
        async for update in mock_client.subscribe(sub, device_id="sw1", max_updates=5):
            updates.append(update)
        assert len(updates) == 5
        assert all(isinstance(u, GNMIUpdate) for u in updates)
        assert all(u.device_id == "sw1" for u in updates)
        await mock_client.disconnect()

    @pytest.mark.asyncio
    async def test_subscribe_byte_counter_increments(self, mock_client):
        """Byte counters should increment (not decrease)."""
        await mock_client.connect()
        sub = GNMISubscription(
            path="/interfaces/interface[name=eth0]/state/counters/in-octets",
            sample_interval=0.05,
        )
        updates = []
        async for update in mock_client.subscribe(sub, max_updates=3):
            updates.append(update)
        # Counter should be increasing
        assert updates[-1].value >= updates[0].value
        await mock_client.disconnect()

    @pytest.mark.asyncio
    async def test_get_one_time(self, mock_client):
        """The get() method should return a single update (ONCE mode)."""
        await mock_client.connect()
        update = await mock_client.get(
            path="/interfaces/interface[name=eth0]/state/oper-status",
            device_id="sw1",
        )
        assert update is not None
        assert isinstance(update, GNMIUpdate)
        assert update.path == "/interfaces/interface[name=eth0]/state/oper-status"
        await mock_client.disconnect()

    @pytest.mark.asyncio
    async def test_status(self, mock_client):
        await mock_client.connect()
        status = mock_client.status()
        assert status["connected"] is True
        assert status["mock_mode"] is True
        assert "host" in status
        assert "port" in status
        await mock_client.disconnect()


class TestGNMIUpdateSerialization:
    def test_to_metric_dict(self):
        update = GNMIUpdate(
            path="/interfaces/interface[name=eth0]/state/counters/in-octets",
            value=1234567,
            device_id="sw1",
        )
        d = update.to_metric_dict()
        assert d["device_id"] == "sw1"
        assert d["value"] == 1234567.0
        assert d["metric_type"] == "gauge"
        assert d["labels"]["protocol"] == "gNMI"

    def test_to_metric_dict_string_value(self):
        update = GNMIUpdate(
            path="/system/config/hostname",
            value="core-router-01",
            device_id="router1",
        )
        d = update.to_metric_dict()
        assert d["metric_type"] == "string"
        assert d["value"] == "core-router-01"

    def test_timestamp_is_set(self):
        update = GNMIUpdate(path="/test", value=42)
        assert update.timestamp > 0


class TestGNMIConfig:
    def test_default_config(self):
        config = GNMIConfig()
        assert config.port == 57400
        assert config.use_tls is True
        assert config.insecure is False

    def test_insecure_config(self):
        config = GNMIConfig(insecure=True)
        assert config.insecure is True

    def test_custom_port(self):
        config = GNMIConfig(port=50051)
        assert config.port == 50051
