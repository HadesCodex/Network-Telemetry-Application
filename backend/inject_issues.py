import subprocess
import sys

from logger import log_event

def execute_vtysh(node_name, commands):
    cmd_string = "\n".join(commands)
    full_command = ["docker", "exec", "-i", f"clab-netdevops-pro-{node_name}", "vtysh"]
    try:
        subprocess.run(full_command, input=cmd_string, text=True, check=True)
        print(f"Successfully applied configuration to {node_name}.")
    except subprocess.CalledProcessError as e:
        print(f"Failed to configure {node_name}: {e}")

def break_ospf(node_name):
    print(f"Injecting OSPF network statement loss on {node_name}...")
    commands = [
        "configure terminal",
        "router ospf",
        "no network 10.0.11.0/24 area 0",
        "exit", "end", "write memory"
    ]
    execute_vtysh(node_name, commands)

def heal_ospf(node_name):
    print(f"Restoring OSPF network statement on {node_name}...")
    commands = [
        "configure terminal",
        "router ospf",
        "network 10.0.11.0/24 area 0",
        "exit", "end", "write memory"
    ]
    execute_vtysh(node_name, commands)

def break_interface(node_name, interface_name):
    print(f"Shutting down interface {interface_name} on {node_name}...")
    commands = [
        "configure terminal",
        f"interface {interface_name}",
        "shutdown",
        "exit", "end", "write memory"
    ]
    execute_vtysh(node_name, commands)

def heal_interface(node_name, interface_name):
    print(f"Bringing up interface {interface_name} on {node_name}...")
    commands = [
        "configure terminal",
        f"interface {interface_name}",
        "no shutdown",
        "exit", "end", "write memory"
    ]
    execute_vtysh(node_name, commands)
def break_timers(node_name, interface_name):
    print(f"Altering OSPF timers on {interface_name} of {node_name}...")
    commands = [
        "configure terminal",
        f"interface {interface_name}",
        "ip ospf hello-interval 50",
        "exit", "end", "write memory"
    ]
    execute_vtysh(node_name, commands)
    log_event(node_name, "FAULT_INJECTED", f"Changed OSPF hello timer to 50s on {interface_name}.")

def heal_timers(node_name, interface_name):
    print(f"Restoring OSPF timers on {interface_name} of {node_name}...")
    commands = [
        "configure terminal",
        f"interface {interface_name}",
        "no ip ospf hello-interval",
        "exit", "end", "write memory"
    ]
    execute_vtysh(node_name, commands)
    log_event(node_name, "NETWORK_HEALED", f"Restored default OSPF hello timer on {interface_name}.")

def break_passive(node_name, interface_name):
    print(f"Setting {interface_name} on {node_name} as passive...")
    commands = [
        "configure terminal",
        "router ospf",
        f"passive-interface {interface_name}",
        "exit", "end", "write memory"
    ]
    execute_vtysh(node_name, commands)
    log_event(node_name, "FAULT_INJECTED", f"Set {interface_name} to passive on {node_name}.")

def heal_passive(node_name, interface_name):
    print(f"Removing passive state from {interface_name} on {node_name}...")
    commands = [
        "configure terminal",
        "router ospf",
        f"no passive-interface {interface_name}",
        "exit", "end", "write memory"
    ]
    execute_vtysh(node_name, commands)
    log_event(node_name, "NETWORK_HEALED", f"Removed passive state from {interface_name} on {node_name}.")





def break_linux_interface(node_name, interface_name):
    print(f"Brought down Linux link {interface_name} on {node_name}...")
    cmd = ["docker", "exec", f"clab-netdevops-pro-{node_name}", "ip", "link", "set", interface_name, "down"]
    try:
        subprocess.run(cmd, check=True)
        log_event(node_name, "FAULT_INJECTED", f"Forced Linux interface {interface_name} down on {node_name}.")
    except Exception as e:
        print(f"Failed to bring interface down: {e}")

def heal_linux_interface(node_name, interface_name):
    print(f"Restoring Linux link {interface_name} on {node_name}...")
    cmd = ["docker", "exec", f"clab-netdevops-pro-{node_name}", "ip", "link", "set", interface_name, "up"]
    try:
        subprocess.run(cmd, check=True)
        log_event(node_name, "NETWORK_HEALED", f"Restored Linux interface {interface_name} on {node_name}.")
    except Exception as e:
        print(f"Failed to bring interface up: {e}")






if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 backend/inject_issues.py [action] [node_name] [interface (optional)]")
        sys.exit(1)
        
    action = sys.argv[1]
    node = sys.argv[2]
    # Default to eth1 if no interface is provided
    interface = sys.argv[3] if len(sys.argv) > 3 else "eth1"
    
    if action == "break_ospf":
        break_ospf(node)
    elif action == "heal_ospf":
        heal_ospf(node)
    elif action == "break_intf":
        break_interface(node, interface)
    elif action == "heal_intf":
        heal_interface(node, interface)
    elif action == "break_timers":
        break_timers(node, interface)
    elif action == "heal_timers":
        heal_timers(node, interface)
    elif action == "break_passive":
        break_passive(node, interface)
    elif action == "heal_passive":
        heal_passive(node, interface)
    elif action == "break_linux_intf":
        break_linux_interface(node, interface)
    elif action == "heal_linux_intf":
        heal_linux_interface(node, interface)
    