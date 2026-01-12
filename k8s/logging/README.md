# EFK Logging Stack (Elasticsearch, Fluent Bit, Kibana)

This directory contains manifests to deploy a lightweight EFK stack for local development on Docker Desktop Kubernetes.

## Components

1. `namespace.yaml` - Dedicated `logging` namespace
2. `elasticsearch.yaml` - Single-node Elasticsearch StatefulSet + Service
3. `kibana.yaml` - Kibana Deployment + Service + Ingress (available at `http://video-sharing.local/kibana`)
4. `fluent-bit-rbac.yaml` - RBAC: ServiceAccount, ClusterRole, ClusterRoleBinding
5. `fluent-bit-config.yaml` - ConfigMap + DaemonSet shipping container logs to Elasticsearch

## Apply Order

```bash
kubectl apply -f k8s/logging/namespace.yaml
kubectl apply -f k8s/logging/elasticsearch.yaml
kubectl apply -f k8s/logging/kibana.yaml
kubectl apply -f k8s/logging/fluent-bit-rbac.yaml
kubectl apply -f k8s/logging/fluent-bit-config.yaml
```

Wait until all pods are Ready:
```bash
kubectl get pods -n logging
```

## Verify Elasticsearch
```bash
kubectl port-forward -n logging svc/elasticsearch 9200:9200 &
curl -s localhost:9200 | jq .
```

List indices (after logs start flowing):
```bash
curl -s localhost:9200/_cat/indices?v
```

## Verify Fluent Bit
```bash
kubectl get pods -n logging -l app=fluent-bit
kubectl logs -n logging daemonset/fluent-bit | head
curl -s http://$(kubectl get pod -n logging -l app=fluent-bit -o jsonpath='{.items[0].status.podIP}'):2020/api/v1/metrics
```

## Access Kibana
Once Kibana is Ready, visit:
```
http://video-sharing.local/kibana
```
Create an index pattern `kubernetes-logs*` to see container logs.

## Index Naming
Fluent Bit writes to index: `kubernetes-logs` (daily rollover could be added later).

## Resource Considerations
- Single-node ES with 512Mi JVM heap (`ES_JAVA_OPTS -Xms512m -Xmx512m`).
- Suitable for local development; not production ready.

## Cleanup
```bash
kubectl delete -f k8s/logging --recursive
```

## Next Steps (Enhancements)
- Enable Elasticsearch security (xpack)
- Add index lifecycle management (ILM)
- Add Fluent Bit buffering + backpressure tuning
- Dashboards & visualizations in Kibana for error rates
- Integrate Prometheus exporters for ES cluster metrics
