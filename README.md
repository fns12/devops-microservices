# Notes Microservices – Automated, Scalable and Resilient Deployment with Jenkins, Docker, Kubernetes, Prometheus and Grafana

CSC336 Parallel and Distributed Computing (DevOps) – Final Project

## Application

A notes application split into three interdependent Python (Flask) microservices and a PostgreSQL database.

```
                  Browser / Selenium / Locust
                             |
                             v
                 +-----------------------+
                 |  frontend  (port 5000)|   web UI, NodePort 30080
                 +-----------------------+
                   |                   |
       list/add/delete notes      statistics page
                   v                   v
     +---------------------+   +----------------------+
     | notes-service (5001)|-->| stats-service (5002) |   (notes-service reports
     | REST API for notes  |   | events + statistics  |    every create/delete)
     +---------------------+   +----------------------+
                   \                   /
                    v                 v
              +--------------------------------+
              | PostgreSQL 16 (port 5432)      |
              | PersistentVolume + PVC (1 GiB) |
              +--------------------------------+
```

| Service | Responsibility | Endpoints |
|---|---|---|
| frontend | Web pages; calls the other two services | `/`, `/add`, `/delete/<id>`, `/stats`, `/api/status`, `/health`, `/metrics` |
| notes-service | Stores notes in PostgreSQL; notifies stats-service | `GET/POST /api/notes`, `DELETE /api/notes/<id>`, `/health`, `/metrics` |
| stats-service | Records events; computes statistics (CPU-intensive, autoscaled) | `POST /api/events`, `GET /api/stats`, `/health`, `/metrics` |
| postgres | Persistent storage for notes and events | port 5432 |

Every service exposes Prometheus metrics (request count, response-time histogram) at `/metrics`.

## Repository layout

```
frontend/ notes-service/ stats-service/   app code, Dockerfile, requirements.txt, tests/ (pytest)
functional-tests/                         Selenium tests + Dockerfile (screenshots of failed tests)
load-tests/                               Locust load test + Dockerfile
k8s/                                      Namespace, ConfigMap, Secret, PV/PVC, Deployments, Services, HPA
monitoring/                               kube-state-metrics, Prometheus, Grafana manifests
monitoring/config/                        prometheus.yml and the Grafana dashboard JSON
scripts/                                  EC2 setup script, load-test comparison script
Jenkinsfile                               CI/CD pipeline
```

## Pipeline stages

1. **Code Fetch** – checkout from GitHub (webhook-triggered), print repository, branch, commit and status
2. **Code Build** – install dependencies of each service inside a `python:3.12-slim` Docker agent
3. **Unit Testing** – pytest for each service, JUnit results published in Jenkins
4. **Docker Image Creation** – build, tag (`<build number>` and `latest`) and push images to Docker Hub
5. **Functional Testing** – run the whole app in containers; Selenium tests with HTML/JUnit reports and screenshots of failures
6. **Kubernetes Deployment** – deploy to Minikube; verify; fault tolerance (pod deletion, database pod recovery with PV); rolling update with availability measurement
7. **Prometheus/Grafana** – deploy monitoring, verify targets and dashboard; Locust workload before and after enabling the HPA, with a performance comparison
8. **Cleanup** – after a configurable delay, remove Kubernetes resources, monitoring, containers and images

## Access (from the EC2 instance)

| What | URL |
|---|---|
| Frontend | `http://$(minikube ip):30080` – or `http://<EC2-IP>:8081` through the pipeline's port-forward |
| Prometheus | `http://$(minikube ip):30090` – or `http://<EC2-IP>:9090` |
| Grafana | `http://$(minikube ip):30300` – or `http://<EC2-IP>:3000` (admin / admin123) |
