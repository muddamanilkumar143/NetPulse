import logging
import os
import time
from pathlib import Path

import requests
import yaml
from pysnmp.hlapi import (
    ContextData,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    UsmUserData,
    getCmd,
    usmAesCfb128Protocol,
    usmHMACSHAAuthProtocol,
)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
API_URL = os.getenv("API_URL", "http://backend:8000").rstrip("/")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL_SECONDS", "60"))
AUTH_USERNAME = os.getenv("SNMPV3_USERNAME", "")
AUTH_KEY = os.getenv("SNMPV3_AUTH_KEY", "")
PRIV_KEY = os.getenv("SNMPV3_PRIV_KEY", "")
DEVICES_FILE = Path(os.getenv("DEVICES_FILE", "/etc/netpulse/devices.yaml"))
SYS_NAME_OID = "1.3.6.1.2.1.1.5.0"


def load_devices() -> list[dict[str, str]]:
    with DEVICES_FILE.open(encoding="utf-8") as source:
        config = yaml.safe_load(source) or {}
    return config.get("devices", [])


def check_device(device: dict[str, str]) -> str:
    if not all((AUTH_USERNAME, AUTH_KEY, PRIV_KEY)):
        raise RuntimeError("SNMPv3 username, authentication key, and privacy key are required")
    auth = UsmUserData(
        AUTH_USERNAME,
        AUTH_KEY,
        PRIV_KEY,
        authProtocol=usmHMACSHAAuthProtocol,
        privProtocol=usmAesCfb128Protocol,
    )
    iterator = getCmd(
        SnmpEngine(),
        auth,
        UdpTransportTarget((device["host"], int(device.get("port", 161))), timeout=3, retries=1),
        ContextData(),
        ObjectType(ObjectIdentity(SYS_NAME_OID)),
    )
    error_indication, error_status, error_index, var_binds = next(iterator)
    if error_indication:
        raise RuntimeError(str(error_indication))
    if error_status:
        raise RuntimeError(f"{error_status.prettyPrint()} at index {error_index}")
    return var_binds[0][1].prettyPrint()


def publish_alert(device: dict[str, str], message: str) -> None:
    response = requests.post(
        f"{API_URL}/alerts",
        json={"device_id": device["device_id"], "message": message},
        timeout=5,
    )
    response.raise_for_status()


def publish_device(device: dict[str, str]) -> None:
    payload = {
        "device_id": device["device_id"],
        "name": device.get("name", device["device_id"]),
        "device_type": device.get("device_type", "router"),
        "ip_address": device["host"],
        "status": "online",
        "location": device.get("location"),
    }
    response = requests.post(f"{API_URL}/devices", json=payload, timeout=5)
    if response.status_code == 409:
        return
    response.raise_for_status()


def poll() -> None:
    for device in load_devices():
        try:
            sys_name = check_device(device)
            publish_device(device)
            logging.info("SNMPv3 poll succeeded for %s (%s)", device["device_id"], sys_name)
        except Exception as error:
            logging.warning("SNMPv3 poll failed for %s: %s", device.get("device_id", "unknown"), error)
            try:
                publish_alert(device, f"SNMPv3 poll failed: {error}")
            except requests.RequestException:
                logging.exception("Could not publish alert for %s", device.get("device_id", "unknown"))


if __name__ == "__main__":
    while True:
        try:
            poll()
        except Exception:
            logging.exception("Poll cycle failed")
        time.sleep(POLL_INTERVAL)
