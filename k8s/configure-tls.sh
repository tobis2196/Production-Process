#!/bin/sh
set -eu

DOMAIN=${DOMAIN:-}
LETSENCRYPT_EMAIL=${LETSENCRYPT_EMAIL:-}

if [ -z "$DOMAIN" ] || [ -z "$LETSENCRYPT_EMAIL" ]; then
    echo "Set DOMAIN and LETSENCRYPT_EMAIL before running this script." >&2
    exit 1
fi

case "$DOMAIN" in
    *[!a-zA-Z0-9.-]*|.*|*.)
        echo "DOMAIN must be a DNS hostname without http:// or a path." >&2
        exit 1
        ;;
esac

case "$LETSENCRYPT_EMAIL" in
    *@*.*) ;;
    *)
        echo "LETSENCRYPT_EMAIL does not look like an email address." >&2
        exit 1
        ;;
esac

for command_name in helm kubectl; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "$command_name is required." >&2
        exit 1
    }
done

ingress_ip=$(kubectl get service ingress-nginx-controller \
    --namespace ingress-nginx \
    --output jsonpath='{.status.loadBalancer.ingress[0].ip}')

if [ -z "$ingress_ip" ]; then
    echo "The ingress load balancer does not have a public IP yet." >&2
    exit 1
fi

echo "Ingress public IP: $ingress_ip"
echo "The DNS A record for $DOMAIN must point to this IP."

helm upgrade --install cert-manager cert-manager \
    --repo https://charts.jetstack.io \
    --namespace cert-manager \
    --create-namespace \
    --set crds.enabled=true \
    --version v1.21.1 \
    --wait \
    --timeout 5m

kubectl apply -f - <<EOF
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-production
spec:
  acme:
    email: $LETSENCRYPT_EMAIL
    server: https://acme-v02.api.letsencrypt.org/directory
    privateKeySecretRef:
      name: letsencrypt-production-account
    solvers:
      - http01:
          ingress:
            ingressClassName: nginx
EOF

configure_ingress() {
    namespace=$1
    ingress_name=$2
    secret_name=$3

    kubectl annotate ingress "$ingress_name" \
        --namespace "$namespace" \
        cert-manager.io/cluster-issuer=letsencrypt-production \
        nginx.ingress.kubernetes.io/ssl-redirect=true \
        --overwrite
    kubectl patch ingress "$ingress_name" \
        --namespace "$namespace" \
        --type=json \
        --patch="[\
{\"op\":\"replace\",\"path\":\"/spec/rules/0/host\",\"value\":\"$DOMAIN\"},\
{\"op\":\"add\",\"path\":\"/spec/tls\",\"value\":[{\"hosts\":[\"$DOMAIN\"],\"secretName\":\"$secret_name\"}]}]"
}

configure_ingress video-sharing video-sharing video-sharing-tls
configure_ingress logging kibana kibana-tls

echo "Waiting for Let's Encrypt certificates. DNS propagation can delay this step."
kubectl wait --for=condition=Ready certificate/video-sharing \
    --namespace video-sharing --timeout=10m
kubectl wait --for=condition=Ready certificate/kibana \
    --namespace logging --timeout=10m

kubectl set env deployment/user-auth deployment/video-front deployment/comments \
    SESSION_COOKIE_SECURE=true \
    --namespace video-sharing

kubectl rollout status deployment/user-auth --namespace video-sharing --timeout=5m
kubectl rollout status deployment/video-front --namespace video-sharing --timeout=5m
kubectl rollout status deployment/comments --namespace video-sharing --timeout=5m

echo "TLS is ready at https://$DOMAIN"
echo "Grafana: https://$DOMAIN/grafana"
echo "Kibana:  https://$DOMAIN/kibana"
