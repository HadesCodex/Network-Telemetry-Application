import subprocess
from flask import Flask, jsonify, render_template, request
import monitor
from monitor import get_fabric_state, get_diagnostics, get_topology_state
from logger import log_event, get_logs
from cli_handler import RouterCLI

app = Flask(
    __name__,
    template_folder="../frontend/templates",
    static_folder="../frontend/static",
)

@app.route("/")
def dashboard():
    return render_template("index.html")


@app.route("/troubleshoot")
def troubleshoot():
    return render_template("troubleshoot.html")


@app.route("/operations")
def operations():
    return render_template("operations.html")


@app.route("/api/state")
def api_state():
    return jsonify(get_fabric_state())


@app.route("/api/topology")
def api_topology():
    return jsonify(get_topology_state())


@app.route("/api/diagnostics")
def api_diagnostics():
    return jsonify(get_diagnostics())


@app.route("/api/logs")
def api_logs():
    return jsonify(get_logs())


@app.route("/api/nodes")
def api_nodes():
    try:
        cmd = ["docker", "ps", "--format", "{{.Names}}", "--filter", "name=clab-netdevops-pro-"]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        nodes = [name.replace("clab-netdevops-pro-", "") for name in res.stdout.strip().split("\n") if name]
        return jsonify(sorted(nodes, key=lambda n: (0 if n.startswith("spine") else 1, n)))
    except Exception:
        return jsonify([])


@app.route("/api/ping", methods=["POST"])
def api_ping():
    data = request.get_json()
    source_node = data.get("source")
    target_ip = data.get("target")

    cmd = ["docker", "exec", f"clab-netdevops-pro-{source_node}", "ping", "-c", "3", target_ip]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        success = res.returncode == 0
        status_text = "Successful" if success else "Failed"
        log_event(source_node, "PING_TEST", f"Ping to {target_ip} was {status_text}.")
        return jsonify({"success": success, "output": res.stdout or res.stderr})
    except Exception as e:
        log_event(source_node, "PING_ERROR", f"Execution failed: {str(e)}")
        return jsonify({"success": False, "output": f"Ping failed: {str(e)}"})


@app.route("/node/<node_name>")
def node_stats(node_name):
    """Dynamically generates a stats page for a specific router."""
    try:
        interfaces = monitor.check_interface_status(node_name)
        fabric_state = monitor.get_fabric_state()
        ospf_data = fabric_state.get(node_name, {})
        return render_template(
            "node_stats.html",
            node=node_name.upper(),
            interfaces=interfaces,
            ospf_data=ospf_data,
        )
    except Exception as e:
        return f"Error loading stats for {node_name}: {str(e)}", 500


@app.route("/api/cli/<node_name>", methods=["POST"])
def run_cli(node_name):
    """Executes live vtysh commands using the modular RouterCLI dispatcher."""
    data = request.get_json()
    command = data.get("command")
    if not command:
        return jsonify({"error": "Empty command provided."}), 400
    cli = RouterCLI(node_name)
    output = cli.execute(command)
    return jsonify({"output": output})


if __name__ == "__main__":
    app.run(host="0.0.0.0", debug=True, port=5000)
