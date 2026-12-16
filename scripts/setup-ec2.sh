#!/bin/bash
# One-time setup on the Jenkins EC2 instance (Amazon Linux 2023), run as ec2-user:
#   bash scripts/setup-ec2.sh
# Installs kubectl and Minikube, and starts a Minikube cluster owned by the
# jenkins user so that the pipeline can run kubectl and minikube commands.
set -e

echo "===== Installing kubectl ====="
curl -fsSLo /tmp/kubectl "https://dl.k8s.io/release/$(curl -fsSL https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -o root -g root -m 0755 /tmp/kubectl /usr/bin/kubectl
kubectl version --client

echo "===== Installing Minikube ====="
curl -fsSLo /tmp/minikube https://github.com/kubernetes/minikube/releases/latest/download/minikube-linux-amd64
sudo install -o root -g root -m 0755 /tmp/minikube /usr/bin/minikube
minikube version

echo "===== Allowing Jenkins to use Docker ====="
sudo usermod -aG docker jenkins

echo "===== Starting Minikube as the jenkins user ====="
sudo -u jenkins -H minikube start --driver=docker --cpus=2 --memory=5000mb
sudo -u jenkins -H minikube addons enable metrics-server
sudo -u jenkins -H kubectl get nodes

echo "===== Restarting Jenkins ====="
sudo systemctl restart jenkins
echo "Setup complete. Run cluster commands as: sudo -u jenkins -H kubectl get pods -A"
