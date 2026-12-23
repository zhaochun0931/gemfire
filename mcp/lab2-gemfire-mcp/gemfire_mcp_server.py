import os
import logging
from urllib.parse import quote
import httpx
from mcp.server.mcpserver import MCPServer

logging.getLogger("httpx").setLevel(logging.WARNING)

GF_URL = os.getenv("GF_URL", "http://127.0.0.1:7070").rstrip("/")
GF_API_PREFIX = os.getenv("GF_API_PREFIX", "/management/v1").rstrip("/")
GF_USER = os.getenv("GF_USER", "")
GF_PASS = os.getenv("GF_PASS", "")
GF_VERIFY_SSL = os.getenv("GF_VERIFY_SSL", "true").lower() == "true"

mcp = MCPServer("gemfire-monitor")


def _auth():
    return (GF_USER, GF_PASS) if GF_USER else None


async def _request(method: str, path: str, payload: dict | None = None):
    url = f"{GF_URL}{GF_API_PREFIX}{path}"
    async with httpx.AsyncClient(
        auth=_auth(),
        timeout=15.0,
        trust_env=False,
        verify=GF_VERIFY_SSL,
    ) as client:
        resp = await client.request(method, url, json=payload)
        resp.raise_for_status()
        if not resp.content:
            return {"status_code": resp.status_code}
        return resp.json()


def _unwrap_group(item: dict) -> tuple[dict, dict]:
    """兼容 GemFire Management API 将 configuration/runtimeInfo 嵌套在 groups[0] 下的结构"""
    groups = item.get("groups", [])
    group = groups[0] if groups else item
    config = group.get("configuration", {})
    runtime_list = group.get("runtimeInfo", [])
    runtime = runtime_list[0] if runtime_list else {}
    return config, runtime


@mcp.tool()
async def get_cluster_status() -> dict:
    """查看 GemFire 集群成员列表（Locator 与 Server）及整体运行状态"""
    data = await _request("GET", "/members")
    results = data.get("result", [])
    members = []
    for item in results:
        config, runtime = _unwrap_group(item)

        is_server = runtime.get("server", False)
        locator_port = runtime.get("locatorPort", 0) or 0
        is_locator = (not is_server) or (locator_port > 0)

        members.append({
            "id": item.get("id") or config.get("id") or runtime.get("memberName"),
            "role": "locator" if is_locator else "server",
            "is_locator": is_locator,
            "is_server": is_server,
            "is_coordinator": runtime.get("coordinator", False),
            "status": runtime.get("status"),
            "host": runtime.get("host"),
            "locator_port": locator_port if locator_port > 0 else None,
            "http_port": runtime.get("httpServicePort"),
            "heap_used_mb": runtime.get("heapUsage"),
            "heap_max_mb": runtime.get("maxHeapSize"),
            "client_count": runtime.get("clientCount", 0),
            "hosted_regions": runtime.get("hostedRegions", []),
            "cpu_usage": runtime.get("cpuUsage"),
        })

    return {
        "status_code": data.get("statusCode", "OK"),
        "member_count": len(members),
        "locator_count": sum(1 for m in members if m["is_locator"]),
        "server_count": sum(1 for m in members if m["is_server"]),
        "members": members,
    }


@mcp.tool()
async def list_regions() -> list[dict]:
    """列出 GemFire 中所有的 Region（区域）及其类型、条目数量和副本数"""
    data = await _request("GET", "/regions")
    results = data.get("result", [])
    regions = []
    for item in results:
        config, runtime = _unwrap_group(item)
        regions.append({
            "name": config.get("name") or item.get("id"),
            "type": config.get("type"),
            "entry_count": runtime.get("entryCount", 0),
            "entry_size": runtime.get("entrySize"),
            "disk_store_name": config.get("diskStoreName"),
            "redundancy": config.get("redundantCopies"),
        })
    return regions


@mcp.tool()
async def get_region_detail(region_name: str) -> dict:
    """查询指定 Region 的详细配置与运行时统计信息"""
    name = quote(region_name.lstrip("/"), safe="")
    return await _request("GET", f"/regions/{name}")


@mcp.tool()
async def list_gateways() -> dict:
    """查看跨集群复制（WAN）的 Gateway Sender 和 Gateway Receiver 状态"""
    senders = await _request("GET", "/gateways/senders")
    receivers = await _request("GET", "/gateways/receivers")
    return {
        "senders": senders.get("result", []),
        "receivers": receivers.get("result", []),
    }


@mcp.tool()
async def list_indexes() -> list[dict]:
    """列出所有 OQL 索引（Indexes）"""
    data = await _request("GET", "/indexes")
    return data.get("result", [])


@mcp.tool()
async def get_alerts() -> list[str]:
    """检查 GemFire 集群健康状态与告警（成员离线、堆内存过高）"""
    alerts = []
    try:
        cluster = await get_cluster_status()
        for m in cluster.get("members", []):
            name = m.get("id") or m.get("host")
            if m.get("status") and m["status"].lower() not in ("online", "running", "ok"):
                alerts.append(f"⚠️ 成员 `{name}` 状态异常：{m['status']}")
            used = m.get("heap_used_mb")
            max_mem = m.get("heap_max_mb")
            if isinstance(used, (int, float)) and isinstance(max_mem, (int, float)) and max_mem > 0:
                ratio = used / max_mem
                if ratio >= 0.85:
                    alerts.append(
                        f"⚠️ 成员 `{name}` JVM 堆内存使用率过高：{ratio * 100:.1f}% ({used}/{max_mem} MB)"
                    )
    except Exception as e:
        alerts.append(f"❌ 无法获取集群成员状态：{e}")

    return alerts or ["✅ 当前 GemFire 集群运行正常，无告警。"]


@mcp.tool()
async def create_region(
    region_name: str,
    region_type: str = "PARTITION",
    redundant_copies: int = 1,
    confirm: bool = False,
) -> dict:
    """在 GemFire 中创建新的 Region（支持 PARTITION / REPLICATE 等）。除非用户明确确认，否则保持 confirm=False。"""
    if not confirm:
        return {
            "status": "blocked",
            "warning": (
                f"⚠️ 即将创建 Region `{region_name}`（类型: {region_type}，副本数: {redundant_copies}）。"
                f"请先向用户确认，用户同意后再以 confirm=True 重新调用此工具。"
            ),
        }

    payload = {
        "name": region_name.lstrip("/"),
        "type": region_type.upper(),
    }
    if region_type.upper().startswith("PARTITION"):
        payload["redundantCopies"] = redundant_copies

    resp = await _request("POST", "/regions", payload=payload)
    return {"status": "created", "detail": resp}


@mcp.tool()
async def delete_region(region_name: str, confirm: bool = False) -> dict:
    """【危险操作】永久删除指定的 GemFire Region 及其所有数据。除非用户明确确认，否则必须保持 confirm=False。"""
    if not confirm:
        return {
            "status": "blocked",
            "warning": (
                f"⚠️ 危险操作提醒：即将永久删除 Region `{region_name}` 及其中的全部数据（无法撤销）。"
                f"请先向用户确认，用户同意后再以 confirm=True 重新调用此工具。"
            ),
        }

    name = quote(region_name.lstrip("/"), safe="")
    resp = await _request("DELETE", f"/regions/{name}")
    return {"status": "deleted", "region_name": region_name, "detail": resp}


if __name__ == "__main__":
    mcp.run()
