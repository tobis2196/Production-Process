# HTTPS and certificates

TLS is configured after the AKS deployment because the certificate requires a
real DNS hostname. Create an A record pointing the chosen hostname to the NGINX
ingress public IP, then run:

```sh
export DOMAIN=videos.example.com
export LETSENCRYPT_EMAIL=owner@example.com
./k8s/configure-tls.sh
```

The script installs cert-manager, creates a Let's Encrypt production issuer,
updates both application and Kibana ingresses, waits for their certificates and
then enables the Secure flag on Flask session cookies.

Check the result with:

```sh
kubectl get certificate -A
curl -I "https://$DOMAIN/health"
```

Do not use a made-up hostname. Let's Encrypt HTTP-01 validation requires public
DNS to resolve to the ingress load balancer before certificates can become
Ready.
