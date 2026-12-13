import json
import subprocess

FABRIC_LINKS = [
    {"id": "s1-l1", "src": "spine-1", "src_intf": "eth1", "dst": "leaf-1", "dst_intf": "eth1", "subnet": "10.0.11.0/24"},
    {"id": "s1-l2", "src": "spine-1", "src_intf": "eth2", "dst": "leaf-2", "dst_intf": "eth1", "subnet": "10.0.12.0/24"},
    {"id": "s1-l3", "src": "spine-1", "src_intf": "eth3", "dst": "leaf-3", "dst_intf": "eth1", "subnet": "10.0.13.0/24"},
    {"id": "s2-l1", "src": "spine-2", "src_intf": "eth1", "dst": "leaf-1", "dst_intf": "eth2", "subnet": "10.0.21.0/24"},
    {"id": "s2-l2", "src": "spine-2", "src_intf": "eth2", "dst": "leaf-2", "dst_intf": "eth2", "subnet": "10.0.22.0/24"},
    {"id": "s2-l3", "src": "spine-2", "src_intf": "eth3", "dst": "leaf-3", "dst_intf": "eth2", "subnet": "10.0.23.0/24"},
]


def _discover_nodes():
    """Returns active container node names sorted with spines first, then leaves."""
    try:
        cmd = ["docker", "ps", "--format", "{{.Names}}", "--filter", "name=clab-netdevops-pro-"]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        nodes = [name.replace("clab-netdevops-pro-", "") for name in res.stdout.strip().split("\n") if name]
        return sorted(nodes, key=lambda n: (0 if n.startswith("spine") else 1, n))
    except Exception as e:
        print(f"Failed to discover nodes: {e}")
        return []


def get_ospf_neighbors(node_name):
    """Executes a vtysh command inside the container and returns parsed JSON."""
    command = [
        "docker", "exec", f"clab-netdevops-pro-{node_name}",
        "vtysh", "-c", "show ip ospf neighbor json",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        if not result.stdout.strip():
            return {}
        return json.loads(result.stdout)
    except subprocess.CalledProcessError as e:
        return {"error": f"Connection failed: {e.stderr}"}
    except json.JSONDecodeError:
        return {"error": "Failed to parse JSON output."}


def get_fabric_state():
    """Loops through all fabric nodes dynamically and aggregates their OSPF state."""
    fabric_state = {}
    for node in _discover_nodes():
        fabric_state[node] = get_ospf_neighbors(node)
    return fabric_state


def check_interface_status(node_name):
    """Helper to check interface operational states."""
    command = ["docker", "exec", f"clab-netdevops-pro-{node_name}", "vtysh", "-c", "show interface json"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        if not result.stdout.strip():
            print(f"[!] Empty output from FRR for {node_name}")
            return {}
        return json.loads(result.stdout)
    except subprocess.CalledProcessError as e:
        print(f"[!] Docker command failed for {node_name}: {e.stderr}")
        return {}
    except json.JSONDecodeError:
        print(f"[!] JSON parsing failed for {node_name}. Raw output: {result.stdout}")
        return {}
    except Exception as e:
        print(f"[!] Unexpected error checking interfaces on {node_name}: {str(e)}")
        return {}


def check_ospf_interfaces(node_name):
    """Pulls detailed OSPF interface configurations from FRR."""
    cmd = ["docker", "exec", f"clab-netdevops-pro-{node_name}", "vtysh", "-c", "show ip ospf interface json"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return json.loads(res.stdout) if res.stdout.strip() else {}
    except Exception:
        return {}


def _index_neighbors_by_iface(ospf_state):
    """Maps interface short name (e.g. 'eth1') -> neighbor state string."""
    by_iface = {}
    neighbors = ospf_state.get("neighbors", {}) if isinstance(ospf_state, dict) else {}
    for nbr_id, details in neighbors.items():
        if not isinstance(details, list) or not details:
            continue
        entry = details[0]
        iface_name = str(entry.get("ifaceName", "")).split(":")[0]
        if iface_name:
            by_iface[iface_name] = {
                "neighbor_id": nbr_id,
                "state": entry.get("nbrState", "Unknown"),
                "uptime": entry.get("upTime", ""),
            }
    return by_iface


def get_topology_state():
    """Returns unified node, link, and KPI telemetry for the live Spine-Leaf topology view."""
    nodes = _discover_nodes()
    fabric_state = {}
    interfaces_by_node = {}
    neighbors_by_iface = {}
    ospf_intf_by_node = {}

    for node in nodes:
        state = get_ospf_neighbors(node)
        fabric_state[node] = state
        interfaces_by_node[node] = check_interface_status(node)
        neighbors_by_iface[node] = _index_neighbors_by_iface(state)
        ospf_intf_by_node[node] = check_ospf_interfaces(node).get("interfaces", {})

    node_summaries = []
    total_full_adjacencies = 0
    for node in nodes:
        state = fabric_state.get(node, {})
        intfs = interfaces_by_node.get(node, {})
        nbrs = state.get("neighbors", {}) if isinstance(state, dict) else {}
        full_count = sum(
            1 for details in nbrs.values()
            if isinstance(details, list) and details and str(details[0].get("nbrState", "")).startswith("Full")
        )
        total_full_adjacencies += full_count
        down_intfs = [
            name for name, info in intfs.items()
            if name != "lo" and (
                str(info.get("operationalStatus", "up")).lower() == "down"
                or str(info.get("administrativeStatus", "up")).lower() == "down"
            )
        ]
        expected_nbrs = 3 if node.startswith("spine") else 2
        if "error" in state or down_intfs:
            health = "critical"
        elif full_count < expected_nbrs:
            health = "degraded"
        else:
            health = "healthy"

        node_summaries.append({
            "name": node,
            "role": "spine" if node.startswith("spine") else "leaf",
            "health": health,
            "full_neighbors": full_count,
            "expected_neighbors": expected_nbrs,
            "down_interfaces": down_intfs,
        })

    links = []
    healthy_links = 0
    for link in FABRIC_LINKS:
        src, src_intf = link["src"], link["src_intf"]
        dst, dst_intf = link["dst"], link["dst_intf"]

        src_if_info = interfaces_by_node.get(src, {}).get(src_intf, {})
        dst_if_info = interfaces_by_node.get(dst, {}).get(dst_intf, {})
        src_up = str(src_if_info.get("operationalStatus", "down")).lower() == "up"
        dst_up = str(dst_if_info.get("operationalStatus", "down")).lower() == "up"

        src_nbr = neighbors_by_iface.get(src, {}).get(src_intf)
        dst_nbr = neighbors_by_iface.get(dst, {}).get(dst_intf)
        src_full = bool(src_nbr and str(src_nbr["state"]).startswith("Full"))
        dst_full = bool(dst_nbr and str(dst_nbr["state"]).startswith("Full"))

        src_ospf = ospf_intf_by_node.get(src, {}).get(src_intf, {})
        dst_ospf = ospf_intf_by_node.get(dst, {}).get(dst_intf, {})

        if not (src_up and dst_up):
            status = "down"
            reason = f"Link down ({src}:{src_intf}={'UP' if src_up else 'DOWN'}, {dst}:{dst_intf}={'UP' if dst_up else 'DOWN'})"
        elif src_full and dst_full:
            status = "healthy"
            reason = "OSPF Full"
            healthy_links += 1
        else:
            status = "degraded"
            if src_ospf.get("timerPassiveIface") or dst_ospf.get("timerPassiveIface"):
                reason = "Passive OSPF interface"
            elif src_ospf.get("timerMsecs", 10000) != dst_ospf.get("timerMsecs", 10000):
                reason = "OSPF timer mismatch"
            else:
                reason = "OSPF adjacency not Full"

        links.append({
            **link,
            "status": status,
            "reason": reason,
        })

    if any(l["status"] == "down" for l in links) or any(n["health"] == "critical" for n in node_summaries):
        fabric_status = "critical"
    elif any(l["status"] == "degraded" for l in links) or any(n["health"] == "degraded" for n in node_summaries):
        fabric_status = "degraded"
    else:
        fabric_status = "healthy"

    return {
        "nodes": node_summaries,
        "links": links,
        "summary": {
            "nodes_online": len(node_summaries),
            "nodes_total": 5,
            "full_adjacencies": total_full_adjacencies,
            "expected_adjacencies": 12,
            "healthy_links": healthy_links,
            "total_links": len(links),
            "fabric_status": fabric_status,
        },
    }


def get_diagnostics():
    """Performs an exhaustive diagnostic scan of the routing fabric."""
    state = get_fabric_state()
    diagnostics = []

    for node, info in state.items():
        if "error" in info:
            diagnostics.append({
                "node": node,
                "severity": "critical",
                "issue": "Container unreachable or FRRouting daemon crashed.",
                "solution": f"Run 'docker restart clab-netdevops-pro-{node}' to restore the container.",
                "command": f"docker restart clab-netdevops-pro-{node}",
            })
            continue

        # 1. CHECK INTERFACE HEALTH FIRST
        intf_data = check_interface_status(node)
        for intf_name, intf_info in intf_data.items():
            if intf_name != "lo":
                metric_status = intf_info.get("operationalStatus", "up")
                admin_status = intf_info.get("administrativeStatus", "up")
                if metric_status.lower() == "down" or admin_status.lower() == "down":
                    diagnostics.append({
                        "node": node,
                        "severity": "critical",
                        "issue": f"Interface {intf_name} is physically or administratively DOWN.",
                        "solution": f"Access {node} via vtysh, enable the interface with 'no shutdown', and restore the Linux link if forced down.",
                        "command": f"configure terminal\ninterface {intf_name}\nno shutdown\nend\nwrite memory",
                    })

        # 2. CHECK OSPF ADJACENCIES SECOND
        if not info.get("neighbors"):
            diagnostics.append({
                "node": node,
                "severity": "critical",
                "issue": "No active OSPF neighbors found.",
                "solution": "Ensure network interface declarations match the area 0 configurations.",
                "command": "show ip ospf interface\nshow running-config",
            })
        else:
            for neighbor_id, details in info["neighbors"].items():
                if details and "nbrState" in details[0]:
                    nbr_state = details[0]["nbrState"]
                    if not nbr_state.startswith("Full"):
                        diagnostics.append({
                            "node": node,
                            "severity": "warning",
                            "issue": f"OSPF adjacency with {neighbor_id} is in state {nbr_state}.",
                            "solution": "Check underlying subnet mask matches, area IDs, hello/dead timers, or MTU mismatches.",
                            "command": "show ip ospf neighbor detail",
                        })

        # 3. CHECK OSPF CONFIGURATIONS (Timers & Passive - FRR 10.5.4 JSON fields)
        ospf_intf_data = check_ospf_interfaces(node)
        if ospf_intf_data and "interfaces" in ospf_intf_data:
            for intf_name, intf_details in ospf_intf_data["interfaces"].items():
                is_passive = (
                    intf_details.get("timerPassiveIface", False)
                    or intf_details.get("isPassiveInterface", False)
                    or intf_details.get("passiveInterface", False)
                    or "Passive" in str(intf_details.get("state", ""))
                )
                if is_passive:
                    diagnostics.append({
                        "node": node,
                        "severity": "warning",
                        "issue": f"Interface {intf_name} is configured as a passive OSPF interface.",
                        "solution": f"Remove passive-interface on {intf_name} inside router ospf so OSPF Hello packets can be transmitted.",
                        "command": f"configure terminal\nrouter ospf\nno passive-interface {intf_name}\nend\nwrite memory",
                    })

                hello_timer = intf_details.get(
                    "timerMsecs",
                    intf_details.get("timerMsec", intf_details.get("timerHello", 10000)),
                )
                if hello_timer not in (10000, 10):
                    diagnostics.append({
                        "node": node,
                        "severity": "warning",
                        "issue": f"OSPF Hello Timer mismatch on {intf_name} (Current value: {hello_timer} ms, expected 10000 ms).",
                        "solution": f"Restore default 10s hello-interval on {intf_name} in {node} to re-establish adjacency.",
                        "command": f"configure terminal\ninterface {intf_name}\nno ip ospf hello-interval\nend\nwrite memory",
                    })

    if not diagnostics:
        return {"status": "healthy", "alerts": []}
    return {"status": "issues_found", "alerts": diagnostics}
