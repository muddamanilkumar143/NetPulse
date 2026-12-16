# NetPulse Dockerization and Kubernetes Lab

This standalone lab packages the FastAPI/PostgreSQL API, React/Vite dashboard, and SNMPv3 poller as separate images. Nginx serves the frontend and proxies `/api/*` to the backend with the `/api/` prefix removed.

## Dashboard Preview

The screenshot below shows the sample dashboard output with three devices and three recent alerts.

![NetPulse dashboard showing device inventory and recent alerts](dashboard.png)

## Docker Compose

From this directory:

```sh
cp .env.example .env
# Edit .env with your local PostgreSQL and SNMPv3 credentials.
# Add actual SNMPv3 targets to poller/devices.yaml.
docker compose up --build -d
docker compose ps
```

Open `http://localhost:8080`; direct API health is at `http://localhost:8000/health`. Check logs with `docker compose logs -f backend`. Shut down with `docker compose down`. Do not add `-v` unless you intend to delete the PostgreSQL data volume.

The poller uses SNMPv3 authPriv (SHA authentication and AES privacy). Its target list is empty by default. Configure a matching SNMPv3 user on each Cisco device before adding its address to the YAML file.

## Kubernetes / Minikube

Build local images and load them into Minikube:

```sh
docker build -t netpulse-backend:local ./backend
docker build -t netpulse-frontend:local ./frontend
docker build -t netpulse-poller:local ./poller
minikube start --driver=docker --cpus=2 --memory=4096
minikube image load netpulse-backend:local
minikube image load netpulse-frontend:local
minikube image load netpulse-poller:local
```

Before deployment, edit `k8s/01-config-secret.yaml`. Replace every `CHANGE_ME_BEFORE_DEPLOY` value; `POSTGRES_PASSWORD` must match the password in `DATABASE_URL`. Add configured devices to the `devices.yaml` ConfigMap. Never use example credentials in a shared or production cluster; use a secret manager for real deployments.

Apply manifests in order:

```sh
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-config-secret.yaml
kubectl apply -f k8s/02-postgres.yaml
kubectl apply -f k8s/03-backend.yaml
kubectl apply -f k8s/04-frontend.yaml
kubectl apply -f k8s/05-poller.yaml
kubectl get pods -n netpulse -w
minikube service frontend -n netpulse
```

The frontend is a NodePort on `30080`. PostgreSQL requires a working default StorageClass for its PVC. Local Kubernetes exercises:

```sh
kubectl get pods -n netpulse -l app=backend
kubectl scale deployment/backend -n netpulse --replicas=2
kubectl logs -n netpulse deployment/poller --tail=30
kubectl rollout status deployment/backend -n netpulse
```

## API routes

- `GET /health`
- `GET /devices` and `POST /devices`
- `GET /alerts` and `POST /alerts`
- `POST /ai-explainer` (basic diagnostic fallback; optionally forwards to `AI_EXPLAINER_URL`)
