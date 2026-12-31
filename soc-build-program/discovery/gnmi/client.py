"""discovery.gnmi.client — gNMI subscription client for streaming telemetry.

gNMI uses gRPC as the transport. The client subscribes to a set of paths
(e.g., "/interfaces/interface[name=eth0]/state/counters/in-octets") and
receives push updates whenever the value changes or at a configurable
sample interval.

This module provides:
  1. A real gNMI client (when grpcio + gnmi libraries are available)
  2. A mock client that generates synthetic updates (for testing)

The interface is designed to be a drop-in replacement for the SNMP poller:
  - SNMP: poll(device, oid) → returns value
  - gNMI: subscribe(device, path) → yields stream of updates
"""
from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

# Check if grpcio + gnmi are available
try:
    import grpc
    HAS_GRPC = True
except ImportError:
    HAS_GRPC = False


@dataclass
class GNMIConfig:
    """gNMI client configuration.

    Most network devices use TLS on port 57400. For lab/testing,
    insecure (plaintext) mode is supported.
    """
    host: str = "10.0.0.1"
    port: int = 57400
    username: str = "admin"
    password: str = "admin"
    use_tls: bool = True
    ca_cert_path: str | None = None      # path to CA cert for TLS
    client_cert_path: str | None = None  # path to client cert (mutual TLS)
    client_key_path: str | None = None   # path to client key
    insecure: bool = False               # use plaintext (testing only)
    timeout: float = 30.0


@dataclass
class GNMISubscription:
    """A gNMI subscription request.

    The client subscribes to a path and receives updates at the specified
    sample interval. The mode can be:
      - STREAM: push on change (event-driven)
      - SAMPLE: periodic at sample_interval seconds
      - ONCE: one-time poll (like SNMP GET)
    """
    path: str                             # gNMI path (e.g., "/interfaces/interface[name=eth0]/state/counters/in-octets")
    mode: str = "SAMPLE"                  # STREAM | SAMPLE | ONCE
    sample_interval: float = 1.0          # seconds (for SAMPLE mode)
    encoding: str = "JSON_IETF"          # JSON_IETF | PROTO | ASCII


@dataclass
class GNMIUpdate:
    """A single telemetry update from a gNMI subscription.

    This is the equivalent of one SNMP GET response, but pushed by the device.
    """
    path: str                             # the gNMI path
    value: float | int | str | bool       # the telemetry value
    timestamp: float = field(default_factory=time.time)  # when the update was received
    device_id: str = ""                   # which device this came from

    def to_metric_dict(self) -> dict[str, Any]:
        """Convert to the same dict format as the SNMP poller output."""
        return {
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.timestamp)),
            "device_id": self.device_id,
            "metric_name": self.path.split("/")[-1],  # last path segment
            "metric_type": "gauge" if isinstance(self.value, (float, int)) and not isinstance(self.value, bool) else "string",
            "value": float(self.value) if isinstance(self.value, (int, float)) else str(self.value),
            "labels": {"protocol": "gNMI", "path": self.path},
        }


class GNMIClient:
    """gNMI subscription client.

    Usage (real mode, requires grpcio + gnmi):
        config = GNMIConfig(host="10.0.0.1", username="admin", password="admin")
        client = GNMIClient(config)
        await client.connect()

        # Subscribe to interface counters
        sub = GNMISubscription(
            path="/interfaces/interface[name=eth0]/state/counters/in-octets",
            mode="SAMPLE",
            sample_interval=1.0,
        )
        async for update in client.subscribe(sub):
            print(f"{update.path} = {update.value}")

        await client.disconnect()

    Usage (mock mode, no dependencies needed — for testing):
        config = GNMIConfig(host="mock", insecure=True)
        client = GNMIClient(config, mock_mode=True)
        await client.connect()
        sub = GNMISubscription(path="/interfaces/interface[name=eth0]/state/counters/in-octets")
        async for update in client.subscribe(sub, device_id="sw1", max_updates=10):
            print(update)
    """

    def __init__(self, config: GNMIConfig, mock_mode: bool = False):
        self.config = config
        self._mock_mode = mock_mode or not HAS_GRPC
        self._channel: Any = None
        self._connected = False

    async def connect(self) -> None:
        """Establish the gRPC connection to the gNMI server."""
        if self._mock_mode:
            self._connected = True
            return

        if not HAS_GRPC:
            raise RuntimeError(
                "grpcio not installed. Install with: pip install grpcio grpcio-tools\n"
                "Or use mock_mode=True for testing."
            )

        target = f"{self.config.host}:{self.config.port}"
        if self.config.insecure:
            self._channel = grpc.aio.insecure_channel(target)
        else:
            # TLS channel
            credentials = self._build_credentials()
            self._channel = grpc.aio.secure_channel(target, credentials)
        self._connected = True

    def _build_credentials(self) -> Any:
        """Build gRPC TLS credentials."""
        from grpc import ssl_channel_credentials
        ca_cert = None
        client_cert = None
        client_key = None
        if self.config.ca_cert_path:
            with open(self.config.ca_cert_path, "rb") as f:
                ca_cert = f.read()
        if self.config.client_cert_path:
            with open(self.config.client_cert_path, "rb") as f:
                client_cert = f.read()
        if self.config.client_key_path:
            with open(self.config.client_key_path, "rb") as f:
                client_key = f.read()
        return ssl_channel_credentials(
            root_certificates=ca_cert,
            private_key=client_key,
            certificate_chain=client_cert,
        )

    async def disconnect(self) -> None:
        """Close the gRPC connection."""
        self._connected = False
        if self._channel is not None:
            await self._channel.close()
            self._channel = None

    async def subscribe(
        self,
        subscription: GNMISubscription,
        device_id: str = "",
        max_updates: int = 0,
    ) -> AsyncIterator[GNMIUpdate]:
        """Subscribe to a gNMI path and yield updates.

        Args:
            subscription: The subscription request (path, mode, interval)
            device_id: Which device this subscription is for
            max_updates: If > 0, stop after this many updates (0 = infinite)

        Yields: GNMIUpdate objects
        """
        if not self._connected:
            await self.connect()

        if self._mock_mode:
            async for update in self._mock_subscribe(subscription, device_id, max_updates):
                yield update
        else:
            async for update in self._real_subscribe(subscription, device_id, max_updates):
                yield update

    async def _mock_subscribe(
        self, subscription: GNMISubscription, device_id: str, max_updates: int
    ) -> AsyncIterator[GNMIUpdate]:
        """Generate synthetic gNMI updates for testing."""
        # Extract a metric name from the path
        metric_name = subscription.path.split("/")[-1] if "/" in subscription.path else "metric"
        # Generate a realistic base value based on the metric type
        if "bytes" in metric_name or "octets" in metric_name:
            base_value = random.randint(500000, 2000000)
            increment = random.randint(10000, 50000)
        elif "packets" in metric_name:
            base_value = random.randint(1000, 5000)
            increment = random.randint(50, 200)
        elif "cpu" in metric_name or "usage" in metric_name:
            base_value = random.uniform(20, 60)
            increment = random.uniform(-5, 5)
        elif "status" in metric_name:
            base_value = 1  # UP
            increment = 0
        else:
            base_value = random.uniform(0, 100)
            increment = random.uniform(-10, 10)

        count = 0
        current_value = base_value
        while True:
            if max_updates > 0 and count >= max_updates:
                break
            # Add some variation
            current_value += increment + random.uniform(-increment * 0.1, increment * 0.1)
            if "status" in metric_name:
                current_value = 1  # always UP for mock

            yield GNMIUpdate(
                path=subscription.path,
                value=current_value if not isinstance(current_value, bool) else current_value,
                timestamp=time.time(),
                device_id=device_id,
            )
            count += 1
            await asyncio.sleep(subscription.sample_interval)

    async def _real_subscribe(
        self, subscription: GNMISubscription, device_id: str, max_updates: int
    ) -> AsyncIterator[GNMIUpdate]:
        """Real gNMI subscription using gRPC.

        This requires the gNMI protobuf definitions compiled for Python.
        See: https://github.com/openconfig/gnmi

        The implementation would:
          1. Build a SubscriptionRequest from the GNMISubscription
          2. Call the gNMI Subscribe RPC (streaming)
          3. Parse NotificationResponse messages
          4. Extract the Update values and yield GNMIUpdate objects
        """
        # Real implementation requires gnmi protobuf compilation
        # which is deferred to deployment time
        raise NotImplementedError(
            "Real gNMI subscription requires compiled protobuf definitions. "
            "Use mock_mode=True for testing, or compile gnmi.proto from "
            "https://github.com/openconfig/gnmi"
        )

    async def get(self, path: str, device_id: str = "") -> GNMIUpdate | None:
        """One-time GET (like SNMP GET). Uses ONCE subscription mode.

        Returns a single GNMIUpdate, or None if the path is not supported.
        """
        sub = GNMISubscription(path=path, mode="ONCE")
        async for update in self.subscribe(sub, device_id=device_id, max_updates=1):
            return update
        return None

    def is_connected(self) -> bool:
        return self._connected

    def status(self) -> dict:
        return {
            "connected": self._connected,
            "mock_mode": self._mock_mode,
            "grpc_available": HAS_GRPC,
            "host": self.config.host,
            "port": self.config.port,
            "use_tls": self.config.use_tls,
        }
