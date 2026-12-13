import subprocess

class RouterCLI:
    # Configurable list of noisy container warnings to filter out
    IGNORED_WARNINGS = [
        "vtysh.conf",
        "processing failure: 11"
    ]

    def __init__(self, node_name):
        self.node_name = node_name.lower()
        self.container_name = f"clab-netdevops-pro-{self.node_name}"
        
        # Dispatch table mapping base commands to specific handler methods
        self.command_map = {
            "ping": self._handle_ping,
            "traceroute": self._handle_traceroute
        }

    def execute(self, raw_command):
        """Main entry point that routes the command to the correct executor."""
        parts = raw_command.strip().split()
        if not parts:
            return "Error: Empty command."
            
        base_cmd = parts[0].lower()

        # If it's a known Linux command, use its specific handler
        if base_cmd in self.command_map:
            cmd_list = self.command_map[base_cmd](parts)
        else:
            # Default fallback: send it to the FRRouting vtysh shell
            cmd_list = self._handle_vtysh(raw_command)
            
        return self._run_subprocess(cmd_list)

    # --- Command Handlers ---

    def _handle_vtysh(self, raw_command):
        cmd_list = ["docker", "exec", self.container_name, "vtysh"]
        commands = raw_command.strip().split('\n')
        for c in commands:
            if c.strip():
                cmd_list.extend(["-c", c.strip()])
        return cmd_list

    def _handle_ping(self, parts):
        target = parts[1] if len(parts) > 1 else ""
        if not target:
            return ["echo", "Error: Ping requires a destination IP."]
        return ["docker", "exec", self.container_name, "ping", "-c", "4", target]
        
    def _handle_traceroute(self, parts):
        target = parts[1] if len(parts) > 1 else ""
        if not target:
            return ["echo", "Error: Traceroute requires a destination IP."]
        return ["docker", "exec", self.container_name, "traceroute", "-m", "15", target]

    # --- Execution Engine ---

    def _run_subprocess(self, cmd_list):
        try:
            result = subprocess.run(cmd_list, capture_output=True, text=True, timeout=10)
            raw_output = result.stdout if result.stdout else result.stderr
            
            clean_lines = []
            for line in raw_output.split('\n'):
                # Dynamically check against the class-level configuration list
                if any(warning in line for warning in self.IGNORED_WARNINGS):
                    continue
                clean_lines.append(line)
                
            return '\n'.join(clean_lines).strip()
            
        except subprocess.TimeoutExpired:
            return "Error: Command execution timed out."
        except Exception as e:
            return f"Error: {str(e)}"