#!/bin/bash

echo "========================================"
echo "🚀 NetDevOps PRO - Lab Startup Sequence"
echo "========================================"

echo ""
echo "🧹 Step 1: Cleaning up any old container states..."
sudo containerlab destroy -t network/topology.clab.yml

echo ""
echo "🏗️ Step 2: Deploying the network fabric..."
sudo containerlab deploy -t network/topology.clab.yml

echo ""
echo "⏳ Step 3: Waiting 10 seconds for FRR daemons to initialize..."
sleep 10

echo ""
echo "⚙️ Step 4: Pushing OSPF IP and Routing Configurations..."

docker exec -i clab-netdevops-pro-spine-1 vtysh << 'EOF'
configure terminal
interface eth1
 ip address 10.0.11.1/24
exit
interface eth2
 ip address 10.0.12.1/24
exit
interface eth3
 ip address 10.0.13.1/24
exit
router ospf
 ospf router-id 1.1.1.1
 network 10.0.11.0/24 area 0
 network 10.0.12.0/24 area 0
 network 10.0.13.0/24 area 0
exit
end
write memory
EOF

docker exec -i clab-netdevops-pro-spine-2 vtysh << 'EOF'
configure terminal
interface eth1
 ip address 10.0.21.1/24
exit
interface eth2
 ip address 10.0.22.1/24
exit
interface eth3
 ip address 10.0.23.1/24
exit
router ospf
 ospf router-id 2.2.2.2
 network 10.0.21.0/24 area 0
 network 10.0.22.0/24 area 0
 network 10.0.23.0/24 area 0
exit
end
write memory
EOF

docker exec -i clab-netdevops-pro-leaf-1 vtysh << 'EOF'
configure terminal
interface eth1
 ip address 10.0.11.2/24
exit
interface eth2
 ip address 10.0.21.2/24
exit
router ospf
 ospf router-id 10.1.1.1
 network 10.0.11.0/24 area 0
 network 10.0.21.0/24 area 0
exit
end
write memory
EOF

docker exec -i clab-netdevops-pro-leaf-2 vtysh << 'EOF'
configure terminal
interface eth1
 ip address 10.0.12.2/24
exit
interface eth2
 ip address 10.0.22.2/24
exit
router ospf
 ospf router-id 10.2.2.2
 network 10.0.12.0/24 area 0
 network 10.0.22.0/24 area 0
exit
end
write memory
EOF

docker exec -i clab-netdevops-pro-leaf-3 vtysh << 'EOF'
configure terminal
interface eth1
 ip address 10.0.13.2/24
exit
interface eth2
 ip address 10.0.23.2/24
exit
router ospf
 ospf router-id 10.3.3.3
 network 10.0.13.0/24 area 0
 network 10.0.23.0/24 area 0
exit
end
write memory
EOF

echo "✅ Configurations pushed successfully!"

echo ""
echo "🌐 Step 5: Starting the Flask Dashboard..."
# Use the Python executable from your virtual environment
./venv/bin/python backend/app.py


# to activate script use command ./start_lab.sh
# source ./venv/bin/activate