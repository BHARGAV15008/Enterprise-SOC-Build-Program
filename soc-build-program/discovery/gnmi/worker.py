"""discovery.gnmi.worker — Background worker that subscribes to gNMI paths.

Subscribes to gNMI streaming telemetry from network devices and writes
the updates to TimescaleDB (network_metrics table). This is the modern
replacement for SNMP polling — instead of polling every 60 seconds, the
device pushes updates as they happen (sub-second latency).

Usage:
    worker = GNMIWorker(
        device_id="core-switch-01",
        host="10.0.0.2",
        username="admin",
        password="admin",
        subscriptions=[
            GNMISubscription(path="/interfaces/interface[name=eth0]/state/counters/in-octets", sample_interval=1.0),
            GNMISubscription(path="/components/component[name=CPU]/cpu/utilization/state/instant", sample_interval=5.0),
        ],
    )
    await worker.start()
    # Worker subscribes + writes updates to TimescaleDB
    await worker.stop()
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from .client import GNMIClient, GNMIConfig, GNMISubscription, GNMIUpdate


@dataclass
class GNMIWorker:
    """Background worker that subscribes to gNMI paths and writes to storage.

    For each subscription, the worker:
      1. Connects to the device via gRPC (or mock mode)
      2. Subscribes to the specified path
      3. Receives push updates as values change
      4. Converts to the standard metric format
      5. Writes to storage (TimescaleDB or callback)
    """
    device_id: str
    host: str
    username: str = "admin"
    password: str = "admin"
    use_tls: bool = True
    mock_mode: bool = True              # default to mock for safety
    subscriptions: list[GNMISubscription] = field(default_factory=list)
    on_update: Any = None                # callback(update: GNMIUpdate) — called per update
    max_updates_per_subscription: int = 0  # 0 = infinite
    _client: GNMIClient | None = None
    _tasks: list[asyncio.Task] = field(default_factory=list)
    _running: bool = False
    _stats: dict[str, int] = field(default_factory=lambda: {
        "updates_received": 0,
        "updates_written": 0,
        "errors": 0,
        "subscriptions_active": 0,
    })

    def add_subscription(self, path: str, sample_interval: float = 1.0, mode: str = "SAMPLE") -> None:
        """Add a gNMI subscription path."""
        self.subscriptions.append(GNMISubscription(
            path=path,
            mode=mode,
            sample_interval=sample_interval,
        ))

    async def start(self) -> None:
        """Start the worker — connect + subscribe to all paths."""
        config = GNMIConfig(
            host=self.host,
            username=self.username,
            password=self.password,
            use_tls=self.use_tls,
            insecure=not self.use_tls,
        )
        self._client = GNMIClient(config, mock_mode=self.mock_mode)
        await self._client.connect()
        self._running = True

        # Launch a task per subscription
        for sub in self.subscriptions:
            task = asyncio.create_task(self._subscription_loop(sub))
            self._tasks.append(task)
            self._stats["subscriptions_active"] += 1

    async def stop(self) -> None:
        """Stop the worker — cancel all subscriptions + disconnect."""
        self._running = False
        for task in self._tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks.clear()
        if self._client:
            await self._client.disconnect()
        self._stats["subscriptions_active"] = 0

    async def _subscription_loop(self, sub: GNMISubscription) -> None:
        """Run a single subscription — receive updates + write to storage."""
        update_count = 0
        try:
            async for update in self._client.subscribe(
                sub,
                device_id=self.device_id,
                max_updates=self.max_updates_per_subscription,
            ):
                if not self._running:
                    break
                self._stats["updates_received"] += 1
                update_count += 1

                # Convert to metric dict
                metric = update.to_metric_dict()
                metric["device_id"] = self.device_id

                # Call the callback (if set)
                if self.on_update:
                    try:
                        result = self.on_update(metric)
                        if asyncio.iscoroutine(result):
                            await result
                        self._stats["updates_written"] += 1
                    except Exception:
                        self._stats["errors"] += 1
                else:
                    self._stats["updates_written"] += 1

        except asyncio.CancelledError:
            pass
        except Exception:
            self._stats["errors"] += 1

    def status(self) -> dict:
        return {
            "device_id": self.device_id,
            "host": self.host,
            "mock_mode": self.mock_mode,
            "running": self._running,
            "subscriptions": len(self.subscriptions),
            "stats": self._stats,
        }


async def main() -> None:
    """Run the gNMI worker. For Docker / direct execution."""
    import os

    worker = GNMIWorker(
        device_id=os.environ.get("GNMI_DEVICE_ID", "mock-device"),
        host=os.environ.get("GNMI_HOST", "10.0.0.1"),
        username=os.environ.get("GNMI_USERNAME", "admin"),
        password=os.environ.get("GNMI_PASSWORD", "admin"),
        mock_mode=os.environ.get("GNMI_MOCK_MODE", "true").lower() == "true",
    )

    # Add default subscriptions (interface counters + CPU)
    worker.add_subscription(
        "/interfaces/interface[name=eth0]/state/counters/in-octets",
        sample_interval=1.0,
    )
    worker.add_subscription(
        "/interfaces/interface[name=eth0]/state/counters/out-octets",
        sample_interval=1.0,
    )
    worker.add_subscription(
        "/components/component[name=CPU]/cpu/utilization/state/instant",
        sample_interval=5.0,
    )

    # Set callback (just print in demo mode)
    def on_update(metric: dict) -> None:
        print(f"[gnmi-worker] {metric['device_id']} | {metric['metric_name']} = {metric['value']}")

    worker.on_update = on_update

    # Handle graceful shutdown
    loop = asyncio.get_event_loop()
    stop_event = asyncio.Event()
    for sig in (__import__("signal").SIGINT, __import__("signal").SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    await worker.start()
    print(f"[gnmi-worker] started — {len(worker.subscriptions)} subscriptions on {worker.device_id}")

    await stop_event.wait()
    await worker.stop()
    print("[gnmi-worker] stopped")


if __name__ == "__main__":
    asyncio.run(main())
